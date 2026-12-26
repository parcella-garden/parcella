"""
Issue #200: the dashboard's Members card counted and linked to
active_member_filter() (app/database.py) as "active", but that filter
deliberately still counts a blank member_since as active (issue #167,
kept unchanged for invoices/sign-in/dashboard totals). The member
list's own status badge already treats that same blank case as
"pending", not "active" (issue #170) -- so clicking the dashboard's
"active members" link landed on a list that visibly mixed active and
pending members, contradicting the card's own label.

Fix: a new active_only filter/view (member_since IS NOT NULL AND
active_member_filter()) that agrees with the "active" (not "pending")
badge exactly, used by /members/?active_only=true, the CSV export, and
the dashboard card's link + active count. Does not change
active_member_filter()/is_active themselves.
"""
import re
from datetime import date, timedelta

from app.database import AsyncSessionLocal
from app.models import Member


async def test_active_only_excludes_blank_member_since(client, admin_user):
    await client.post("/auth/login", data={"email": "admin@example.com", "password": "testpasswort123"})

    async with AsyncSessionLocal() as session:
        session.add(Member(first_name="Fresh", last_name="Applicant", member_since=None))
        session.add(Member(first_name="Confirmed", last_name="Member", member_since=date.today() - timedelta(days=1)))
        await session.commit()

    r = await client.get("/members/?active_only=true")
    assert r.status_code == 200
    assert "Applicant, Fresh" not in r.text, "a blank member_since ('pending' badge) must not show up as active_only"
    assert "Member, Confirmed" in r.text

    # Unfiltered default view still includes the blank-member_since member
    # (unchanged behavior, just badged "pending" -- see test_member_status_badge.py).
    r_default = await client.get("/members/")
    assert "Applicant, Fresh" in r_default.text


async def test_active_only_still_excludes_upcoming_and_expired_members(client, admin_user):
    await client.post("/auth/login", data={"email": "admin@example.com", "password": "testpasswort123"})

    async with AsyncSessionLocal() as session:
        session.add(Member(first_name="Upcoming", last_name="Applicant", member_since=date.today() + timedelta(days=30)))
        session.add(Member(first_name="Expired", last_name="Former", member_until=date.today() - timedelta(days=1)))
        await session.commit()

    r = await client.get("/members/?active_only=true")
    assert r.status_code == 200
    assert "Applicant, Upcoming" not in r.text
    assert "Former, Expired" not in r.text


async def test_csv_export_respects_active_only(client, admin_user):
    await client.post("/auth/login", data={"email": "admin@example.com", "password": "testpasswort123"})

    async with AsyncSessionLocal() as session:
        session.add(Member(first_name="Fresh", last_name="Applicant", member_since=None))
        session.add(Member(first_name="Confirmed", last_name="Member", member_since=date.today() - timedelta(days=1)))
        await session.commit()

    r = await client.get("/members/export/csv?active_only=true")
    assert r.status_code == 200
    assert "Confirmed" in r.text
    assert "Fresh" not in r.text


async def test_dashboard_members_card_links_to_active_only(client, admin_user):
    await client.post("/auth/login", data={"email": "admin@example.com", "password": "testpasswort123"})

    r = await client.get("/")
    assert r.status_code == 200
    assert "/members/?active_only=true" in r.text


async def test_dashboard_leaves_out_people_without_member_since(client, admin_user):
    """Issue #538: a plot's emergency contact is no member, so the
    dashboard must neither count nor list them."""
    await client.post("/auth/login", data={"email": "admin@example.com", "password": "testpasswort123"})

    async with AsyncSessionLocal() as session:
        session.add(Member(first_name="Emergency", last_name="Contact", member_since=None))
        session.add(Member(first_name="Confirmed", last_name="Member", member_since=date.today() - timedelta(days=1)))
        await session.commit()

    r = await client.get("/")
    assert r.status_code == 200
    members_card = r.text.split("/members/?active_only=true")[0]
    assert re.search(r"font-weight: 700[^>]*>(\d+)<", members_card)[1] == "1"
    assert "Confirmed Member" in r.text
    assert "Emergency Contact" not in r.text
