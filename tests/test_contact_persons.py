"""Contact persons for a member (issue #540, ADR 0161): external contacts
with the built-in tag, linked from the member or the contact page and
shown on the member's current parcels."""
import re
from datetime import date

import pytest
from sqlalchemy import func, select

from app.auth import hash_password
from app.database import AsyncSessionLocal
from app.models import (
    CONTACT_PERSON_TAG, ExternalContact, ExternalContactKind, ExternalContactPhone, ExternalContactTag, Group,
    GroupMembership, GroupModulePermission, Member, MemberContact, MemberParcel, Parcel, User, UserRole, external_contact_tag_links,
)
from app.services.external_contacts import merge_companies, set_contact_tags
from app.services.errors import ServiceError
from tests.conftest import auth_header, login
from tests.test_detail_page_navigation import web_login


@pytest.fixture
async def setup(client):
    """A tenant with a parcel, the system tag (a migration creates it in real life), a
    tagged daughter and an untagged supplier."""
    async with AsyncSessionLocal() as db:
        tag = ExternalContactTag(name="Contact person", system_key=CONTACT_PERSON_TAG)
        parcel = Parcel(plot_number="A-17")
        daughter = ExternalContact(kind=ExternalContactKind.PERSON, first_name="Dora", last_name="Daughter")
        supplier = ExternalContact(kind=ExternalContactKind.COMPANY, company_name="Mower Shop")
        tenant = Member(first_name="Otto", last_name="Oldtimer", member_since=date(1980, 1, 1))
        db.add_all([tag, parcel, tenant, daughter, supplier])
        await db.flush()
        db.add(MemberParcel(member_id=tenant.id, parcel_id=parcel.id))
        db.add(ExternalContactPhone(contact_id=daughter.id, number="030 555"))
        await db.execute(external_contact_tag_links.insert().values(contact_id=daughter.id, tag_id=tag.id))
        await db.commit()
        return {"tag": tag.id, "parcel": parcel.id, "tenant": tenant.id, "daughter": daughter.id, "supplier": supplier.id}


async def _links():
    async with AsyncSessionLocal() as db:
        return [(link.member_id, link.contact_id, link.remark) for link in await db.scalars(select(MemberContact))]


async def test_link_from_member_page_and_remove(client, admin_user, setup):
    await web_login(client, "admin@example.com")
    url = f"/members/{setup['tenant']}"
    page = (await client.get(url)).text
    options = re.search(r'<select name="contact_id".*?</select>', page, re.S)[0]
    assert "Dora Daughter" in options and "Mower Shop" not in options

    r = await client.post(f"{url}/contacts/add", data={"contact_id": setup["daughter"], "remark": " has a key "})
    assert r.status_code == 303
    assert await _links() == [(setup["tenant"], setup["daughter"], "has a key")]
    page = (await client.get(url)).text
    assert "Dora Daughter" in page and "has a key" in page and "tel:030 555" in page
    # Never a member: only the tenant is one.
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Member)) == 1

    await client.post(f"{url}/contacts/{setup['daughter']}/remove")
    assert await _links() == []


async def test_only_tagged_contacts_can_be_linked(client, admin_user, setup):
    await web_login(client, "admin@example.com")
    r = await client.post(f"/members/{setup['tenant']}/contacts/add", data={"contact_id": setup["supplier"]})
    assert "error=" in r.headers["location"]
    await client.post(f"/contacts/{setup['supplier']}/members/add", data={"member_id": setup["tenant"]})
    assert await _links() == []
    assert 'id="members"' not in (await client.get(f"/contacts/{setup['supplier']}")).text
    assert 'id="members"' in (await client.get(f"/contacts/{setup['daughter']}")).text


async def test_link_from_contact_page_twice_replaces_the_remark(client, admin_user, setup):
    await web_login(client, "admin@example.com")
    url = f"/contacts/{setup['daughter']}"
    for remark in ("daughter", "daughter, has a key"):
        assert (await client.post(f"{url}/members/add", data={"member_id": setup["tenant"], "remark": remark})).status_code == 303
    assert await _links() == [(setup["tenant"], setup["daughter"], "daughter, has a key")]
    page = (await client.get(url)).text
    assert "A-17" in page and "daughter, has a key" in page
    await client.post(f"{url}/members/{setup['tenant']}/remove")
    assert await _links() == []


async def test_system_tag_is_protected(client, admin_user, setup):
    await web_login(client, "admin@example.com")
    daughter, tag = setup["daughter"], setup["tag"]
    await client.post(f"/contacts/{daughter}/members/add", data={"member_id": setup["tenant"]})

    r = await client.post(f"/contacts/tags/{tag}/delete")
    assert "error=" in r.headers["location"]
    r = await client.post(f"/contacts/{daughter}/tags/{tag}/remove")
    assert "Oldtimer" in r.headers["location"]
    # Unticked in the contact form: refused with a message, the rest is saved.
    r = await client.post(f"/contacts/{daughter}/edit", data={"first_name": "Dorothea", "last_name": "Daughter", "tags_present": "1"})
    assert "/edit?error=" in r.headers["location"]
    page = (await client.get(r.headers["location"])).text
    assert "still a contact person for Otto Oldtimer" in page and "Dorothea" in page
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(external_contact_tag_links)) == 1
        with pytest.raises(ServiceError):
            await set_contact_tags(db, daughter, tag_ids=[])

    # Without a link it can go; renaming is fine as well.
    await client.post(f"/contacts/{daughter}/members/{setup['tenant']}/remove")
    await client.post(f"/contacts/{daughter}/tags/{tag}/remove")
    await client.post(f"/contacts/tags/{tag}/rename", data={"name": "Helper"})
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(external_contact_tag_links)) == 0
        assert (await db.get(ExternalContactTag, tag)).name == "Helper"


async def test_deleting_the_contact_removes_the_link_and_merging_moves_it(client, admin_user, setup):
    await web_login(client, "admin@example.com")
    async with AsyncSessionLocal() as db:
        old, new = (ExternalContact(kind=ExternalContactKind.COMPANY, company_name=n) for n in ("Care Ltd", "Care Limited"))
        db.add_all([old, new])
        await db.flush()
        await db.execute(external_contact_tag_links.insert().values(contact_id=old.id, tag_id=setup["tag"]))
        db.add(MemberContact(member_id=setup["tenant"], contact_id=old.id, remark="nursing service"))
        await db.flush()
        await merge_companies(db, old, new)
        await db.commit()
        new_id = new.id
    assert await _links() == [(setup["tenant"], new_id, "nursing service")]
    await client.post(f"/contacts/{new_id}/delete")
    assert await _links() == []


async def test_parcel_page_shows_only_current_tenants_contacts(client, admin_user, setup):
    await web_login(client, "admin@example.com")
    await client.post(f"/members/{setup['tenant']}/contacts/add", data={"contact_id": setup["daughter"]})
    url = f"/parcels/{setup['parcel']}"
    page = (await client.get(url)).text
    assert "Dora Daughter" in page and "for Otto Oldtimer" in page and "tel:030 555" in page
    # Gone with the tenant, still there on the member's page.
    async with AsyncSessionLocal() as db:
        (await db.scalar(select(MemberParcel))).assigned_until = date.today()
        await db.commit()
    assert "Dora Daughter" not in (await client.get(url)).text
    assert "Dora Daughter" in (await client.get(f"/members/{setup['tenant']}")).text


async def test_deleted_member_no_longer_blocks_tag_or_merge(client, admin_user, setup):
    await web_login(client, "admin@example.com")
    url = f"/contacts/{setup['daughter']}"
    await client.post(f"{url}/members/add", data={"member_id": setup["tenant"]})
    await client.post(f"/members/{setup['tenant']}/delete")
    assert "Oldtimer" not in (await client.get(url)).text
    r = await client.post(f"{url}/tags/{setup['tag']}/remove")
    assert "error=" not in r.headers["location"]


async def test_needs_permission_for_contacts_and_members(client, setup):
    """Reading members is open to every signed-in user, contacts aren't."""
    async with AsyncSessionLocal() as db:
        user = User(email="reader@example.com", name="Reader", password_hash=hash_password("testpasswort123"), role=UserRole.READONLY)
        group = Group(name="Contacts")
        db.add_all([user, group, MemberContact(member_id=setup["tenant"], contact_id=setup["daughter"])])
        await db.flush()
        db.add(GroupMembership(group_id=group.id, user_id=user.id))
        await db.commit()
        group_id = group.id
    await web_login(client, "reader@example.com")
    url = f"/members/{setup['tenant']}"
    parcel_url = f"/parcels/{setup['parcel']}"
    assert "Dora" not in (await client.get(url)).text and "Dora" not in (await client.get(parcel_url)).text

    async with AsyncSessionLocal() as db:
        db.add(GroupModulePermission(group_id=group_id, module="external_contacts", can_read=True, can_write=True))
        await db.commit()
    page = (await client.get(url)).text
    assert "Dora" in (await client.get(parcel_url)).text and "Dora" in page and "/contacts/add" not in page
    assert (await client.post(f"{url}/contacts/{setup['daughter']}/remove")).status_code == 403
    assert (await client.post(f"/contacts/{setup['daughter']}/members/{setup['tenant']}/remove")).status_code == 403
    assert len(await _links()) == 1


async def test_api(client, admin_user, setup):
    headers = auth_header(await login(client, "admin@example.com"))
    url = f"/api/v1/external-contacts/{setup['daughter']}/members"
    r = await client.post(url, json={"member_id": setup["tenant"], "remark": "son"}, headers=headers)
    assert r.status_code == 201
    assert (await client.get(url, headers=headers)).json() == [{"member_id": setup["tenant"], "member_name": "Otto Oldtimer", "remark": "son"}]
    r = await client.post(f"/api/v1/external-contacts/{setup['supplier']}/members", json={"member_id": setup["tenant"]}, headers=headers)
    assert r.status_code == 422
    assert (await client.delete(f"/api/v1/external-contacts/tags/{setup['tag']}", headers=headers)).status_code == 409
    assert (await client.delete(f"{url}/{setup['tenant']}", headers=headers)).status_code == 204
    assert (await client.delete(f"{url}/{setup['tenant']}", headers=headers)).status_code == 404
