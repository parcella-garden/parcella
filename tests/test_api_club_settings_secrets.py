"""
GET /api/v1/club-settings must never hand out credentials or tokens:
any API account could read the list, and the plaintext ICS feed token
alone exposes every member's birthday (security audit 2026-10-19).
"""
from sqlalchemy import select

from app.auth import hash_password
from app.database import AsyncSessionLocal
from app.models import ClubSetting, Group, GroupMembership, User, UserRole
from app.routers.api_club_settings import is_secret_setting
from tests.conftest import auth_header, login

SECRETS = {
    "ics_secret_token": "ics-plaintext-token",
    "public_signup_api_token": "form-plaintext-token",
    "smtp_password": "gAAAAencrypted",
    "freescout_api_key": "gAAAAencrypted",
    "cloud_storage_s3_secret_access_key": "gAAAAencrypted",
}


async def _readonly_token(client):
    async with AsyncSessionLocal() as db:
        db.add(User(email="readonly@example.com", name="Read Only",
                    password_hash=hash_password("testpasswort123"), role=UserRole.READONLY))
        db.add_all([ClubSetting(key=k, value=v, description="test") for k, v in SECRETS.items()])
        db.add(ClubSetting(key="verein_name", value="KGV Test", description="test"))
        await db.commit()
    return auth_header(await login(client, "readonly@example.com"))


async def test_list_and_get_hide_secrets(client, admin_user):
    headers = await _readonly_token(client)

    listed = await client.get("/api/v1/club-settings", headers=headers)
    assert listed.status_code == 200
    keys = {entry["key"] for entry in listed.json()}
    assert "verein_name" in keys
    assert not keys & set(SECRETS)
    for value in SECRETS.values():
        assert value not in listed.text

    for key in SECRETS:
        assert (await client.get(f"/api/v1/club-settings/{key}", headers=headers)).status_code == 404
    assert (await client.get("/api/v1/club-settings/verein_name", headers=headers)).json()["value"] == "KGV Test"


async def test_admin_cannot_overwrite_secrets_through_the_api(client, admin_user):
    await _readonly_token(client)
    headers = auth_header(await login(client, "admin@example.com"))

    response = await client.put("/api/v1/club-settings/smtp_password", json={"value": "plain"}, headers=headers)
    assert response.status_code == 403
    assert (await client.put("/api/v1/club-settings/verein_name", json={"value": "Neu"}, headers=headers)).status_code == 200


def test_every_provider_secret_is_hidden():
    """A provider field marked secret whose key the naming rule misses would
    be readable by every API account (the S3 key was, audit 2026-12-29)."""
    from app.cloud_storage import CLOUD_STORAGE
    from app.helpdesk.registry import HELPDESK
    from app.signatures.registry import SIGNATURES
    from app.website_connectors.registry import WEBSITE

    keys = [
        registry.setting_key(provider_type, field.key)
        for registry in (CLOUD_STORAGE, HELPDESK, SIGNATURES, WEBSITE)
        for provider_type, cls in registry.providers.items()
        for field in cls.config_fields if field.kind == "secret"
    ]
    assert "cloud_storage_s3_secret_access_key" in keys
    assert [key for key in keys if not is_secret_setting(key)] == []


async def test_board_cannot_write_settings(client, admin_user, board_user):
    """Same rule as the admin panel: these keys decide where Parcella sends
    its stored credentials and backups (audit 2026-12-29)."""
    headers = auth_header(await login(client, board_user.email))
    for key in ("cloud_storage_nextcloud_base_url", "smtp_host", "cloud_backup_enabled", "modul_mcp",
                "mcp_release_tag", "verein_name"):
        response = await client.put(f"/api/v1/club-settings/{key}", json={"value": "x"}, headers=headers)
        assert response.status_code == 403, key
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(ClubSetting.key).where(ClubSetting.key == "smtp_host")) is None


async def test_only_system_admins_read_settings_beyond_master_data(client, admin_user):
    headers = await _readonly_token(client)
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="smtp_host", value="mail.example.org", description="test"))
        await db.commit()

    listed = (await client.get("/api/v1/club-settings", headers=headers)).json()
    assert [entry["key"] for entry in listed] == ["verein_name"]
    assert (await client.get("/api/v1/club-settings/smtp_host", headers=headers)).status_code == 403

    # A system-admin group counts like the ADMIN role, as in the admin panel.
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "readonly@example.com"))
        group = Group(name="Administrators", grants_system_admin=True)
        db.add(group)
        await db.flush()
        db.add(GroupMembership(user_id=user.id, group_id=group.id))
        await db.commit()
    assert (await client.get("/api/v1/club-settings/smtp_host", headers=headers)).status_code == 200
    response = await client.put("/api/v1/club-settings/smtp_host", json={"value": "new"}, headers=headers)
    assert response.status_code == 200
