"""
Issue #242: from the filtered /members/ list, write to exactly those
members -- by email, and by letter for those without an email address
(ADR 0095). Reuses the announcements module: a "targeted" announcement
stores the member-list filter (MemberListFilter) and offers EMAIL and
LETTER instead of EMAIL/BLOG/PRINT.
"""
import urllib.parse

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database import AsyncSessionLocal
from app.models import Announcement, AnnouncementChannel, Member, MemberEmail
from app.services.members import tag_member
from tests.conftest import auth_header, login
from tests.test_announcements import _enable_module, web_login


async def _setup(client):
    await _enable_module(client, auth_header(await login(client, "admin@example.com")))
    await web_login(client, "admin@example.com")
    async with AsyncSessionLocal() as db:
        def member(first, last, email=None, street=None, opted_in=True):
            m = Member(first_name=first, last_name=last, email_notifications=opted_in,
                       street=street, postal_code="04109" if street else None, city="Leipzig" if street else None)
            if email:
                m.email_addresses.append(MemberEmail(address=email, is_primary=True))
            db.add(m)
            return m

        opted_out = member("Olga", "Optout", email="olga@example.org", street="Weg 1", opted_in=False)
        paper = member("Paul", "Papier", street="Gartenweg 2")
        nowhere = member("Nina", "Nirgends")
        outsider = member("Udo", "Unbeteiligt", email="udo@example.org")
        await db.commit()
        for m in (opted_out, paper, nowhere):
            tag = await tag_member(db, m.id, name="Wasser")
        await db.commit()
        return tag.id, {m.last_name: m.id for m in (opted_out, paper, nowhere, outsider)}


async def _create_targeted(client, tag_id, title="Wasser abstellen", **extra):
    response = await client.post("/announcements/new", data={
        "title": title, "body_markdown": "Am **Samstag** wird das Wasser abgestellt.",
        "audience": "1", "audience_query": f"tag={tag_id}", **extra,
    })
    assert response.status_code == 303, response.text
    return response.headers["location"].split("/")[2]


async def _announcement(announcement_id):
    async with AsyncSessionLocal() as db:
        return (await db.execute(
            select(Announcement).where(Announcement.id == announcement_id).options(selectinload(Announcement.deliveries))
        )).scalar_one()


async def test_write_to_filtered_members_by_email_and_letter(client, admin_user, monkeypatch):
    tag_id, ids = await _setup(client)

    members_page = await client.get(f"/members/?tag={tag_id}")
    link = f"/announcements/new?audience=1&amp;audience_query={urllib.parse.quote('tag=' + tag_id, safe='')}"
    assert link in members_page.text

    preview = await client.get(f"/announcements/new?audience=1&audience_query=tag%3D{tag_id}")
    assert preview.status_code == 200
    assert "Nina Nirgends" in preview.text  # unreachable, named so the board can fix the record

    announcement_id = await _create_targeted(client, tag_id)
    stored = await _announcement(announcement_id)
    assert stored.is_targeted and stored.audience_filter["tag"] == tag_id

    edit = await client.get(f"/announcements/{announcement_id}/edit")
    assert edit.status_code == 200
    assert f"/announcements/{announcement_id}/letters" in edit.text

    sent_to = []

    async def fake_send_email(to, subject, html_body, text_body=None, db=None):
        sent_to.append(to)
        return True

    monkeypatch.setattr("app.announcement_mailer.send_email", fake_send_email)
    await client.post(f"/announcements/{announcement_id}/send/email")
    # Issue #403 (association law): email only with consent. Olga has an
    # address but opted out of email, so she gets a letter instead.
    assert sent_to == []

    letters = await client.post(f"/announcements/{announcement_id}/letters")
    assert letters.status_code == 200
    assert letters.headers["content-type"] == "application/pdf" and letters.content.startswith(b"%PDF")
    delivery = (await _announcement(announcement_id)).delivery_for(AnnouncementChannel.LETTER)
    assert delivery.status.value == "SENT"
    # Olga (no email consent) and Paul (no email); no names are stored.
    assert delivery.error_message == "2 letter(s) generated."


async def test_letters_for_everyone_and_header_safe_file_name(client, admin_user):
    tag_id, _ = await _setup(client)
    announcement_id = await _create_targeted(
        client, tag_id, title='Wasser — Ablesung "2026"', letters_for_all="true",
    )
    letters = await client.post(f"/announcements/{announcement_id}/letters")
    assert letters.status_code == 200
    disposition = letters.headers["content-disposition"]
    assert disposition.isascii() and disposition.count('"') == 2
    delivery = (await _announcement(announcement_id)).delivery_for(AnnouncementChannel.LETTER)
    assert delivery.error_message == "2 letter(s) generated."  # Olga (has email) and Paul


async def test_club_news_has_a_letter_channel_too(client, admin_user):
    """Issue #399: club news can go out as letters as well."""
    await _setup(client)
    create = await client.post("/announcements/new", data={"title": "News", "body_markdown": "Hallo"})
    announcement_id = create.headers["location"].split("/")[2]
    assert not (await _announcement(announcement_id)).is_targeted
    edit = (await client.get(f"/announcements/{announcement_id}/edit")).text
    assert f"/announcements/{announcement_id}/send/blog" in edit and f"/announcements/{announcement_id}/letters" in edit


async def test_unfiltered_list_is_club_news_not_a_targeted_message(client, admin_user):
    """Review finding: an empty filter would reach everyone while
    ignoring the email-info opt-out -- it must become club news."""
    await _setup(client)
    assert "audience_query=" not in (await client.get("/members/")).text
    response = await client.post("/announcements/new", data={
        "title": "Alle", "body_markdown": "Hallo", "audience": "1", "audience_query": "",
    })
    assert not (await _announcement(response.headers["location"].split("/")[2])).is_targeted


async def test_hand_picked_members_for_export_and_message(client, admin_user, monkeypatch):
    """Issue #337: filter the list (here: all with email), tick some rows
    by hand, then export or write to exactly those. The picked ids
    intersect with the filter and are stored with it."""
    from app.member_filters import MemberListFilter

    tag_id, ids = await _setup(client)
    picked = [ids["Optout"], ids["Unbeteiligt"]]

    page = await client.get(f"/members/?tag={tag_id}")
    assert 'id="member-pick"' in page.text and 'name="ids"' in page.text

    # The pick form's export: filter fields + ticked ids. Udo isn't tagged,
    # so he drops out although he was "picked".
    export = await client.get("/members/export/csv", params=[("tag", tag_id), *[("ids", i) for i in picked]])
    assert export.status_code == 200
    assert "Optout" in export.text and "Papier" not in export.text and "Unbeteiligt" not in export.text

    # Without a tag filter both picked members are in, nobody else.
    export = await client.get("/members/export/csv", params=[("ids", i) for i in picked])
    assert "Optout" in export.text and "Unbeteiligt" in export.text and "Papier" not in export.text

    # The list shows only the picked ones, with a way back.
    page = await client.get("/members/", params=[("ids", i) for i in picked])
    assert "Unbeteiligt" in page.text and "Papier" not in page.text and "Show the whole list" in page.text

    # "Write to selected": the pick form sends audience_query + ids.
    preview = await client.get("/announcements/new", params=[
        ("audience", "1"), ("audience_query", ""), *[("ids", i) for i in picked],
    ])
    assert preview.status_code == 200 and "2 picked by hand" in preview.text

    response = await client.post("/announcements/new", data={
        "title": "Picked", "body_markdown": "Nur an euch.", "audience": "1",
        "audience_query": MemberListFilter(ids=tuple(picked)).query_string(),
    })
    assert response.status_code == 303
    stored = await _announcement(response.headers["location"].split("/")[2])
    assert sorted(stored.audience_filter["ids"]) == sorted(picked)

    sent_to = []

    async def fake_send_email(to, subject, html_body, text_body=None, db=None):
        sent_to.append(to)
        return True

    monkeypatch.setattr("app.announcement_mailer.send_email", fake_send_email)
    assert (await client.post(f"/announcements/{stored.id}/send/email")).status_code == 303
    assert sent_to == ["udo@example.org"]  # Olga opted out of email (#403)


def test_member_filter_ids_round_trip_and_cleaning():
    import pytest
    from fastapi import HTTPException
    from app.member_filters import MAX_PICKED_MEMBERS, MemberListFilter

    f = MemberListFilter(email_info_only=True, ids=("a", "a", " ", "x" * 37, "b"))
    assert f.ids == ("a", "b")
    assert MemberListFilter.from_dict(f.to_dict()) == f  # stored JSON list comes back as the same filter
    assert f.query_string() == "email_info_only=true&ids=a&ids=b"
    assert f.without_ids() == MemberListFilter(email_info_only=True)
    assert not MemberListFilter(ids=("a",)).is_empty() and MemberListFilter.from_dict({"ids": []}).is_empty()
    with pytest.raises(HTTPException):
        MemberListFilter(ids=tuple(str(i) for i in range(MAX_PICKED_MEMBERS + 1)))


async def test_write_to_one_member_from_the_detail_page(client, admin_user, monkeypatch):
    """Issue #344: "Write to this member" on /members/{id} starts a
    message to exactly that member -- a former member included."""
    import html
    from datetime import date, timedelta

    _, ids = await _setup(client)
    async with AsyncSessionLocal() as db:
        former = Member(first_name="Fritz", last_name="Frueher", member_until=date.today() - timedelta(days=30))
        former.email_addresses.append(MemberEmail(address="fritz@example.org", is_primary=True))
        db.add(former)
        await db.commit()
        ids["Frueher"] = former.id

    sent_to = []

    async def fake_send_email(to, subject, html_body, text_body=None, db=None):
        sent_to.append(to)
        return True

    monkeypatch.setattr("app.announcement_mailer.send_email", fake_send_email)

    for last_name, email in (("Unbeteiligt", "udo@example.org"), ("Frueher", "fritz@example.org")):
        page = (await client.get(f"/members/{ids[last_name]}")).text
        assert "Write to this member" in page
        href = html.unescape(page.split('href="/announcements/new?', 1)[1].split('"', 1)[0])
        params = urllib.parse.parse_qs(href)
        preview = await client.get("/announcements/new?" + href)
        assert preview.status_code == 200 and "1 picked by hand" in preview.text

        response = await client.post("/announcements/new", data={
            "title": f"An {last_name}", "body_markdown": "Nur an dich.",
            "audience": "1", "audience_query": params["audience_query"][0],
        })
        assert response.status_code == 303
        announcement_id = response.headers["location"].split("/")[2]
        sent_to.clear()
        assert (await client.post(f"/announcements/{announcement_id}/send/email")).status_code == 303
        assert sent_to == [email]


async def test_no_write_button_without_the_announcements_module(client, admin_user):
    await web_login(client, "admin@example.com")
    async with AsyncSessionLocal() as db:
        member = Member(first_name="Anna", last_name="Allein")
        db.add(member)
        await db.commit()
    assert "Write to this member" not in (await client.get(f"/members/{member.id}")).text


async def test_member_messages_email_only_with_consent_and_one_letter_per_address(client, admin_user, monkeypatch):
    """Issue #403 (association law, ADR 0142): Anna consented -> email.
    Bernd lives with her but didn't consent -> a letter anyway. Berta,
    at the same address without email, shares Bernd's letter. Carl
    elsewhere without consent -> his own letter."""
    import io
    from pypdf import PdfReader
    from app.member_filters import MemberListFilter

    await _enable_module(client, auth_header(await login(client, "admin@example.com")))
    await web_login(client, "admin@example.com")
    async with AsyncSessionLocal() as db:
        def member(first, email=None, consent=True, street="Lindenweg 1"):
            m = Member(first_name=first, last_name="Haus", street=street, postal_code="04103", city="Leipzig",
                       email_notifications=consent)
            if email:
                m.email_addresses.append(MemberEmail(address=email, is_primary=True))
            db.add(m)
            return m
        people = [member("Anna", "anna@example.org"), member("Bernd", "bernd@example.org", consent=False),
                  member("Berta", consent=False), member("Carl", consent=False, street="Am Hang 7")]
        await db.commit()
        ids = [m.id for m in people]

    response = await client.post("/announcements/new", data={
        "title": "Einladung", "body_markdown": "Mitgliederversammlung.", "audience": "1",
        "audience_query": MemberListFilter(ids=tuple(ids)).query_string(),
    })
    announcement_id = response.headers["location"].split("/")[2]
    sent_to = []

    async def fake_send_email(to, subject, html_body, text_body=None, db=None):
        sent_to.append(to)
        return True

    monkeypatch.setattr("app.announcement_mailer.send_email", fake_send_email)
    await client.post(f"/announcements/{announcement_id}/send/email")
    assert sent_to == ["anna@example.org"]

    letters = await client.post(f"/announcements/{announcement_id}/letters")
    pages = [" ".join(p.extract_text().split()) for p in PdfReader(io.BytesIO(letters.content)).pages]
    assert len(pages) == 2
    household = next(p for p in pages if "Bernd Haus" in p)
    assert "Berta Haus" in household and "Anna Haus" not in household
    assert any("Carl Haus" in p and "Am Hang 7" in p for p in pages)


async def test_letters_can_be_created_when_everyone_gets_the_email(client, admin_user):
    """Issue #536: there was no button at all, and no explanation."""
    _, ids = await _setup(client)
    create = await client.post("/announcements/new", data={
        "title": "Post", "body_markdown": "Hallo", "audience": "1", "audience_query": f"ids={ids['Unbeteiligt']}",
    })
    announcement_id = create.headers["location"].split("/")[2]
    page = (await client.get(f"/announcements/{announcement_id}/edit")).text
    assert "None of the recipients has a postal address." in page and "/letters" not in page  # Udo: email only

    async with AsyncSessionLocal() as db:
        udo = await db.get(Member, ids["Unbeteiligt"])
        udo.street, udo.postal_code, udo.city = "Weg 9", "04109", "Leipzig"
        await db.commit()
    page = (await client.get(f"/announcements/{announcement_id}/edit")).text
    assert "Letters to everyone (1)" in page and "Generate 0 letter(s)" not in page

    letters = await client.post(f"/announcements/{announcement_id}/letters", data={"to_all": "true"})
    assert letters.status_code == 200 and letters.content.startswith(b"%PDF")
    stored = await _announcement(announcement_id)
    assert stored.letters_for_all is False  # this click only
    assert stored.delivery_for(AnnouncementChannel.LETTER).error_message == "1 letter(s) generated."


async def test_letters_offer_both_groups(client, admin_user):
    tag_id, ids = await _setup(client)
    async with AsyncSessionLocal() as db:
        udo = await db.get(Member, ids["Unbeteiligt"])
        udo.street, udo.postal_code, udo.city = "Weg 9", "04109", "Leipzig"
        await db.commit()
    create = await client.post("/announcements/new", data={"title": "News", "body_markdown": "Hallo"})
    url = f"/announcements/{create.headers['location'].split('/')[2]}"
    page = (await client.get(f"{url}/edit")).text
    assert "Generate 2 letter(s)" in page and "Letters to everyone (3)" in page
    for data, count in (({}, 2), ({"to_all": "true"}, 3)):
        assert (await client.post(f"{url}/letters", data=data)).status_code == 200
        delivery = (await _announcement(url.split("/")[2])).delivery_for(AnnouncementChannel.LETTER)
        assert delivery.error_message == f"{count} letter(s) generated."
