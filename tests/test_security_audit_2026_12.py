"""Regression tests for the security audit of 2026-12-29 (ADR 0163). The
settings API has its own file, tests/test_api_club_settings_secrets.py."""
import pytest

from app import body_limit
from app.csrf import tokens_match
from app.csv_utils import csv_safe
from app.ics_utils import verify_ics_token
from app.public_api_auth import verify_public_api_token
from app.signatures.docuseal import DocuSealProvider
from tests.test_detail_page_navigation import web_login

FORM = {"content-type": "application/x-www-form-urlencoded"}


async def _chunks(size):
    """An async generator is sent without a Content-Length."""
    for _ in range(size // 65536 + 1):
        yield b"a" * 65536


@pytest.mark.parametrize("path", ["/auth/login", "/api/v1/auth/login"])
@pytest.mark.parametrize("chunked", [False, True])
async def test_oversized_body_is_refused_before_login(raw_client, path, chunked):
    size = body_limit.ANONYMOUS_MAX_BYTES + 1
    response = await raw_client.post(path, content=_chunks(size) if chunked else b"a" * size, headers=FORM)
    assert response.status_code == 413
    assert "content-security-policy" in response.headers


async def test_a_forged_session_cookie_does_not_raise_the_limit(raw_client):
    response = await raw_client.post(
        "/auth/login", content=b"a" * (body_limit.ANONYMOUS_MAX_BYTES + 1),
        headers={**FORM, "cookie": "session=made-up"},
    )
    assert response.status_code == 413


async def test_logged_in_upload_may_be_larger(client, admin_user):
    await web_login(client, "admin@example.com")
    response = await client.post(
        "/parcels/import/preview",
        files={"file": ("p.csv", b"Gartennummer;Notizen\n" + b"1;aaaa\n" * (body_limit.ANONYMOUS_MAX_BYTES // 7 + 1), "text/csv")},
    )
    assert response.status_code == 200


async def test_non_ascii_tokens_are_refused_not_a_500(client):
    assert (await client.get("/calendar/birthdays.ics?token=%C3%BC")).status_code == 403
    assert not verify_ics_token("ü", "abc")
    assert not verify_public_api_token("ü", "abc")
    assert not tokens_match("ü", "abc")
    provider = DocuSealProvider("https://sign.example.org", "token", "secret")
    assert not provider.verify_webhook({"x-docuseal-signature": "1000.ü"}, b"{}", now=1000)


@pytest.mark.parametrize("start", ["=", "+", "-", "@", "\t", "\r"])
def test_csv_safe_covers_every_formula_start(start):
    assert csv_safe(start + "1") == "'" + start + "1"
