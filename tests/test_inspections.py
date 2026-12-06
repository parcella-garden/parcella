"""
Issue #469 (ADR 0154): parcel inspections. The checklist is custom fields
with target INSPECTION; RATING is a red/yellow/green traffic light. The
overall rating defaults to the worst checklist rating, a plot is checked
once per round, and each inspection is compared with the plot's previous one.
"""
from sqlalchemy import select

from app.auth import hash_password
from app.database import AsyncSessionLocal
from app.models import ClubSetting, CustomField, Inspection, Parcel, ParcelStatus, User, UserRole
from tests.conftest import auth_header, login
from tests.test_announcements import web_login


async def _setup(client):
    """Admin login, two RATING items and a text item, two active plots."""
    await web_login(client, "admin@example.com")
    ids = {}
    for label, kind in (("Hedges", "RATING"), ("Buildings", "RATING"), ("Remark", "TEXT")):
        r = await client.post("/admin/custom-fields", data={"target": "INSPECTION", "label": label, "kind": kind})
        assert r.status_code == 303 and "error=" not in r.headers["location"], r.headers["location"]
    async with AsyncSessionLocal() as db:
        for f in (await db.scalars(select(CustomField).where(CustomField.target == "INSPECTION"))).all():
            ids[f.label] = f.id
        parcels = [Parcel(plot_number="I-1", status=ParcelStatus.ACTIVE), Parcel(plot_number="I-2", status=ParcelStatus.ACTIVE)]
        db.add_all(parcels)
        await db.commit()
        ids["p1"], ids["p2"] = parcels[0].id, parcels[1].id
    return ids


async def _inspect(client, ids, parcel, day, hedges, buildings, round_id="", overall=""):
    r = await client.post("/inspections/new", data={
        "parcel_id": ids[parcel], "inspected_on": day, "round_id": round_id, "member_present": "yes",
        "seen_inside": "no", "overall": overall, "custom_fields_present": "1",
        f"cf_{ids['Hedges']}": hedges, f"cf_{ids['Buildings']}": buildings, f"cf_{ids['Remark']}": "all fine",
    })
    assert r.status_code == 303, r.text
    return r.headers["location"].rsplit("/", 1)[1]


async def test_round_inspection_overall_and_comparison(client, admin_user):
    ids = await _setup(client)
    r = await client.post("/inspections/rounds", data={"name": "Spring walk 2027", "planned_on": "2027-04-10"})
    round_id = r.headers["location"].rsplit("/", 1)[1]

    first = await _inspect(client, ids, "p1", "2026-09-01", "RED", "GREEN")
    second = await _inspect(client, ids, "p1", "2027-04-10", "GREEN", "YELLOW", round_id=round_id)
    async with AsyncSessionLocal() as db:
        a, b = await db.get(Inspection, first), await db.get(Inspection, second)
        # Overall left empty -> worst checklist rating.
        assert a.overall.value == "RED" and b.overall.value == "YELLOW"
        assert b.member_present is True and b.seen_inside is False

    page = await client.get(f"/inspections/{second}")
    assert page.status_code == 200
    assert "01.09.2026" in page.text  # compared with the previous one
    assert "better" in page.text and "worse" in page.text  # hedges up, buildings down

    progress = await client.get(f"/inspections/rounds/{round_id}")
    assert "1 of 2 plots checked" in progress.text
    assert f"parcel_id={ids['p2']}" in progress.text  # I-2 still open, with "Check now"

    # One check per plot and round.
    r = await client.post("/inspections/new", data={
        "parcel_id": ids["p1"], "inspected_on": "2027-04-11", "round_id": round_id})
    assert r.status_code == 400 and "already been checked" in r.text


async def test_manual_overall_and_filters(client, admin_user):
    ids = await _setup(client)
    green = await _inspect(client, ids, "p1", "2027-04-10", "GREEN", "GREEN")
    red = await _inspect(client, ids, "p2", "2027-04-10", "YELLOW", "RED")
    manual = await _inspect(client, ids, "p2", "2027-05-01", "RED", "RED", overall="YELLOW")
    async with AsyncSessionLocal() as db:
        assert (await db.get(Inspection, manual)).overall.value == "YELLOW"  # chosen by hand wins

    by_overall = await client.get("/inspections/", params={"overall": "RED"})
    assert f"/inspections/{red}" in by_overall.text and f"/inspections/{green}" not in by_overall.text
    by_item = await client.get("/inspections/", params={"cf_field": ids["Hedges"], "cf_value": "=RED"})
    assert f"/inspections/{manual}" in by_item.text and f"/inspections/{red}" not in by_item.text


async def test_invalid_rating_is_refused(client, admin_user):
    ids = await _setup(client)
    r = await client.post("/inspections/new", data={
        "parcel_id": ids["p1"], "inspected_on": "2027-04-10", "custom_fields_present": "1",
        f"cf_{ids['Hedges']}": "PURPLE",
    })
    assert r.status_code == 400 and "must be red, yellow or green" in r.text
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(Inspection))).first() is None


async def test_permission_and_module_flag(client, admin_user):
    async with AsyncSessionLocal() as db:
        db.add(User(email="ro@example.com", name="Read Only", password_hash=hash_password("testpasswort123"),
                    role=UserRole.READONLY))
        await db.commit()
    await web_login(client, "ro@example.com")
    assert (await client.get("/inspections/")).status_code == 403

    await web_login(client, "admin@example.com")
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="modul_inspections", value="false"))
        await db.commit()
    assert (await client.get("/inspections/")).status_code == 404
    page = await client.get("/admin/custom-fields")
    assert "target=INSPECTION" not in page.text  # checklist tab hidden with the module


async def test_api_round_trip(client, admin_user):
    ids = await _setup(client)
    headers = auth_header(await login(client, "admin@example.com"))
    fields = (await client.get("/api/v1/custom-fields", params={"target": "INSPECTION"}, headers=headers)).json()
    keys = {f["label"]: f["key"] for f in fields}

    r = await client.post("/api/v1/inspections", headers=headers, json={
        "parcel_id": ids["p1"], "inspected_on": "2027-04-10", "member_present": False,
        "checklist": {keys["Hedges"]: "YELLOW", keys["Buildings"]: "GREEN"},
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["overall"] == "YELLOW" and body["checklist"][keys["Hedges"]] == "YELLOW"

    r = await client.post("/api/v1/inspections", headers=headers, json={
        "parcel_id": ids["p1"], "inspected_on": "2027-04-10", "checklist": {keys["Hedges"]: "BLUE"}})
    assert r.status_code == 422

    listed = (await client.get("/api/v1/inspections", params={"overall": "YELLOW"}, headers=headers)).json()
    assert [i["id"] for i in listed] == [body["id"]]
    assert (await client.delete(f"/api/v1/inspections/{body['id']}", headers=headers)).status_code == 204
