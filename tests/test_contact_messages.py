"""
Issue #521: tick external contacts on /contacts/ (or take everything the
filter matches), export exactly those, or write to them by email or
letter through the announcements module.
"""
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.announcement_mailer import resolve_audience
from app.database import AsyncSessionLocal
from app.models import Announcement, ExternalContact, ExternalContactEmail, ExternalContactKind
from app.routers.external_contacts import CONTACTS_PER_PAGE
from tests.conftest import auth_header, login
from tests.test_announcements import _enable_module, web_login

COMPANY, PERSON = ExternalContactKind.COMPANY, ExternalContactKind.PERSON
BOX = 'class="form-check-input pick-contact"'


async def _setup(client) -> dict:
    await _enable_module(client, auth_header(await login(client, "admin@example.com")))
    await web_login(client, "admin@example.com")
    async with AsyncSessionLocal() as db:
        bauhof = ExternalContact(kind=COMPANY, company_name="Bauhof", street="Markt 1", postal_code="12345", city="Ulm")
        contacts = {
            "bauhof": bauhof,  # no email: a letter
            "bea": ExternalContact(kind=PERSON, first_name="Bea", last_name="Bagger", company=bauhof),  # letter via the company
            "ben": ExternalContact(kind=PERSON, first_name="Ben", last_name="Bagger", company=bauhof, email_addresses=[
                ExternalContactEmail(address="old@example.org"), ExternalContactEmail(address="ben@example.org", is_primary=True),
            ]),
            "shared": ExternalContact(kind=COMPANY, company_name="Zweitfirma",
                                      email_addresses=[ExternalContactEmail(address="BEN@example.org")]),
            "lost": ExternalContact(kind=COMPANY, company_name="Verschollen"),
        }
        db.add_all(contacts.values())
        await db.commit()
        return {k: c.id for k, c in contacts.items()}


async def _stored(announcement_id):
    async with AsyncSessionLocal() as db:
        announcement = await db.scalar(
            select(Announcement).where(Announcement.id == announcement_id).options(selectinload(Announcement.deliveries))
        )
        return announcement, await resolve_audience(db, announcement)


async def _create(client, **data):
    response = await client.post("/announcements/new", data={
        "title": "Baustelle", "body_markdown": "Am Montag geht es los.", "audience_kind": "contacts", **data,
    })
    assert response.status_code == 303, response.text
    return response.headers["location"].split("/")[2]


async def test_write_to_picked_contacts_by_email_and_letter(client, admin_user, monkeypatch):
    ids = await _setup(client)
    picked = list(ids.values())
    for path in ("/announcements/new", "/announcements/compose"):
        preview = await client.get(path, params={"audience_kind": "contacts", "ids": picked})
        text = preview.text if path.endswith("new") else preview.json()["html"]
        assert preview.status_code == 200 and "Message to 5 external contact(s)" in text
        assert text.count('name="ids"') == 5  # what the form posts back
        assert "Verschollen" in text and f"/contacts/{ids['lost']}" in text

    announcement_id = await _create(client, ids=picked)
    stored, audience = await _stored(announcement_id)
    assert stored.is_contact_message and stored.is_targeted and set(stored.audience_contact_ids) == set(picked)
    # The primary address; the second contact with the same one is merged.
    assert len(audience.email) == 1 and audience.email[0][1].lower() == "ben@example.org" and audience.duplicates == 1
    assert {c.id for c in audience.letter} == {ids["bauhof"], ids["bea"]}
    assert [c.id for c in audience.unreachable] == [ids["lost"]]
    windows = sorted([r.full_name for r in group] for group in audience.letter_groups)
    assert windows == [["Bauhof"], ["Bauhof", "Bea Bagger"]]
    assert {r.street for group in audience.letter_groups for r in group} == {"Markt 1"}

    edit = await client.get(f"/announcements/{announcement_id}/edit")
    assert edit.status_code == 200 and "Generate 2 letter(s)" in edit.text
    assert "External contacts" in (await client.get("/announcements/")).text

    sent_to = []

    async def fake_send_email(to, subject, html_body, text_body=None, db=None):
        sent_to.append(to.lower())
        return True

    monkeypatch.setattr("app.announcement_mailer.send_email", fake_send_email)
    assert (await client.post(f"/announcements/{announcement_id}/send/email")).status_code == 303
    assert sent_to == ["ben@example.org"]
    letters = await client.post(f"/announcements/{announcement_id}/letters")
    assert letters.status_code == 200 and letters.content.startswith(b"%PDF")


async def test_a_ticked_company_does_not_stand_for_its_people(client, admin_user):
    ids = await _setup(client)
    announcement_id = await _create(client, ids=[ids["bauhof"]], letters_for_all="true")
    _, audience = await _stored(announcement_id)
    assert not audience.email and [c.id for c in audience.letter] == [ids["bauhof"]]


async def test_all_matching_takes_exactly_what_the_filter_matches(client, admin_user):
    ids = await _setup(client)
    page = (await client.get("/contacts/?search=Bagger")).text
    # The matches' company is shown and can be ticked, but isn't a match.
    assert page.count(BOX) == 3 and page.count("data-match>") + page.count("data-match\n") == 2
    assert "Write to these 2 contacts" in page
    assert "Write to these" not in (await client.get("/contacts/")).text

    announcement_id = await _create(client, all_matching="1", search="Bagger")
    stored, _ = await _stored(announcement_id)
    assert set(stored.audience_contact_ids) == {ids["bea"], ids["ben"]}

    export = await client.get("/contacts/export/csv", params={"all_matching": "1", "search": "Bagger"})
    assert "Bea" in export.text and "Ben" in export.text and "\r\nFirma;" not in export.text


async def test_export_selected(client, admin_user):
    ids = await _setup(client)
    export = await client.get("/contacts/export/csv", params={"ids": [ids["bea"], ids["lost"]]})
    assert "Bea" in export.text and "Verschollen" in export.text
    assert "Ben;" not in export.text and "Zweitfirma" not in export.text


async def test_empty_unknown_or_deleted_selection_is_refused(client, admin_user):
    ids = await _setup(client)
    await client.post(f"/contacts/{ids['lost']}/delete")
    for params in ({}, {"ids": "00000000-0000-0000-0000-000000000000"}, {"ids": ids["lost"]},
                   {"all_matching": "1", "search": "nothing like this"}):
        response = await client.get("/announcements/new", params={"audience_kind": "contacts", **params})
        assert response.status_code == 400, params


async def test_list_is_paged_and_offers_writing_only_with_announcements(client, admin_user):
    await web_login(client, "admin@example.com")
    async with AsyncSessionLocal() as db:
        db.add_all(ExternalContact(kind=COMPANY, company_name=f"Firma {i:03d}") for i in range(CONTACTS_PER_PAGE + 5))
        await db.commit()
    first = (await client.get("/contacts/")).text
    assert first.count(BOX) == CONTACTS_PER_PAGE and "Export selected" in first and "Write to selected" not in first
    assert "Showing 1–50 of 55" in first
    assert "Select all 55 matching the filter" in first and "55 contact(s)" in first
    second = (await client.get("/contacts/?page=2")).text
    assert second.count(BOX) == 5
    last_id = second.split('name="ids" value="')[-1][:36]
    assert 'href="/contacts/?page=2"' in (await client.get(f"/contacts/{last_id}")).text

    await _enable_module(client, auth_header(await login(client, "admin@example.com")))
    assert "Write to selected" in (await client.get("/contacts/")).text
