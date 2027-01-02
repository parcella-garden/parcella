"""Issue #568, ADR 0164: special agreements live on the parcel, for all its
leaseholders, and end with their tenancy -- with no signature tool at all."""
from datetime import date, timedelta

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import ChangeHistory, Member, MemberParcel, Parcel, ParcelAgreement
from tests.conftest import auth_header, login
from tests.test_applicant_parcel_handover import _setup, web_login

TODAY = date.today()


async def _plot(*tenancies) -> tuple[str, list[str]]:
    """One tenant per (assigned_from, assigned_until)."""
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number="A1")
        members = [Member(first_name=f"M{i}", last_name="Test") for i in range(len(tenancies) + 1)]
        db.add_all([parcel, *members])
        await db.flush()
        db.add_all(MemberParcel(parcel_id=parcel.id, member_id=m.id, assigned_from=a, assigned_until=b)
                   for m, (a, b) in zip(members, tenancies))
        await db.commit()
        return parcel.id, [m.id for m in members]


async def _agree(parcel_id: str, text: str, valid_from: date) -> None:
    async with AsyncSessionLocal() as db:
        db.add(ParcelAgreement(parcel_id=parcel_id, text=text, valid_from=valid_from))
        await db.commit()


async def _ends(parcel_id: str) -> dict:
    async with AsyncSessionLocal() as db:
        return {a.text: a.ended_on for a in
                await db.scalars(select(ParcelAgreement).where(ParcelAgreement.parcel_id == parcel_id))}


async def test_add_change_and_end_on_the_parcel_page(client, admin_user):
    parcel_id, (first, second, other) = await _plot((TODAY - timedelta(days=9), None), (None, None))
    await web_login(client, "admin@example.com")
    url = f"/parcels/{parcel_id}"
    assert "No special agreements." in (await client.get(url)).text

    response = await client.post(f"{url}/agreements", data={"text": "The <b>cherry</b> may stay.\r\nReally.", "valid_from": TODAY.isoformat()})
    assert response.headers["location"] == f"{url}#agreements"
    async with AsyncSessionLocal() as db:
        agreement = await db.scalar(select(ParcelAgreement))
    assert agreement.text == "The <b>cherry</b> may stay.\nReally."
    shown = "The &lt;b&gt;cherry&lt;/b&gt; may stay."
    assert shown in (await client.get(url)).text
    for member_id, expected in ((first, True), (second, True), (other, False)):
        assert (shown in (await client.get(f"/members/{member_id}")).text) is expected

    for data, key in (({"text": " "}, "text_missing"), ({"text": "x" * 2001}, "too_long"),
                      ({"text": "x", "valid_from": TODAY.isoformat(), "ended_on": "2000-01-01"}, "ended_before_start")):
        response = await client.post(f"{url}/agreements/{agreement.id}", data=data)
        assert f"agreement_error=parcels.agreements.errors.{key}" in response.headers["location"]
    assert "The end can" in (await client.get(response.headers["location"])).text

    await client.post(f"{url}/agreements/{agreement.id}", data={
        "text": agreement.text, "valid_from": TODAY.isoformat(), "ended_on": TODAY.isoformat()})
    page = (await client.get(url)).text
    assert "No special agreements." in page and "Former agreements (1)" in page
    assert shown not in (await client.get(f"/members/{first}")).text
    async with AsyncSessionLocal() as db:
        assert len((await db.scalars(select(ChangeHistory).where(ChangeHistory.field_name == "agreement"))).all()) == 2


async def test_an_agreement_of_another_parcel_is_not_found(client, admin_user):
    parcel_id, _ = await _plot()
    async with AsyncSessionLocal() as db:
        other = Parcel(plot_number="B2")
        db.add(other)
        await db.commit()
    await _agree(parcel_id, "Mine.", TODAY)
    async with AsyncSessionLocal() as db:
        agreement_id = await db.scalar(select(ParcelAgreement.id))
    headers = auth_header(await login(client, "admin@example.com"))
    response = await client.put(f"/api/v1/parcels/{other.id}/agreements/{agreement_id}", json={"text": "x"}, headers=headers)
    assert response.status_code == 404
    assert await _ends(parcel_id) == {"Mine.": None}


async def test_api(client, admin_user):
    parcel_id, _ = await _plot((None, None))
    url = f"/api/v1/parcels/{parcel_id}/agreements"
    assert (await client.get(url)).status_code == 401
    headers = auth_header(await login(client, "admin@example.com"))
    created = await client.post(url, json={"text": "Shed."}, headers=headers)
    assert created.status_code == 201 and created.json()["valid_from"] == TODAY.isoformat()
    changed = await client.put(f"{url}/{created.json()['id']}", json={"ended_on": TODAY.isoformat()}, headers=headers)
    assert changed.json()["text"] == "Shed." and changed.json()["ended_on"] == TODAY.isoformat()
    assert (await client.get(url, headers=headers)).json() == [changed.json()]
    assert (await client.post(url, json={"text": ""}, headers=headers)).status_code == 400


async def test_they_end_only_when_the_last_leaseholder_leaves(client, admin_user):
    start = TODAY - timedelta(days=9)
    parcel_id, _ = await _plot((start, None), (start, None))
    await _agree(parcel_id, "Old.", start)
    headers = auth_header(await login(client, "admin@example.com"))
    async with AsyncSessionLocal() as db:
        ids = (await db.scalars(select(MemberParcel.id))).all()
    for assignment_id, expected in zip(ids, (None, TODAY)):
        await client.delete(f"/api/v1/parcels/{parcel_id}/assignments/{assignment_id}", headers=headers)
        assert await _ends(parcel_id) == {"Old.": expected}


async def test_a_following_tenant_does_not_inherit_them(client, admin_user):
    """The old tenancy runs out by its date -- nobody clicks on that day."""
    until = TODAY + timedelta(days=30)
    parcel_id, (_, new) = await _plot((None, until))
    await _agree(parcel_id, "Old.", TODAY - timedelta(days=9))
    headers = auth_header(await login(client, "admin@example.com"))
    response = await client.post(f"/api/v1/parcels/{parcel_id}/assignments", headers=headers, json={
        "parcel_id": parcel_id, "member_id": new, "assigned_from": until.isoformat()})
    assert response.status_code == 201
    assert await _ends(parcel_id) == {"Old.": until}
    await web_login(client, "admin@example.com")
    assert "Old." not in (await client.get(f"/members/{new}")).text


async def test_a_second_leaseholder_shares_them(client, admin_user):
    parcel_id, (_, new) = await _plot((None, None))
    await _agree(parcel_id, "Shared.", TODAY - timedelta(days=9))
    headers = auth_header(await login(client, "admin@example.com"))
    await client.post(f"/api/v1/parcels/{parcel_id}/assignments", headers=headers, json={
        "parcel_id": parcel_id, "member_id": new, "assigned_from": TODAY.isoformat()})
    assert await _ends(parcel_id) == {"Shared.": None}


async def test_handover_ends_the_old_and_starts_the_new(client, admin_user):
    ids = await _setup()
    day = TODAY + timedelta(days=14)
    await _agree(ids["parcel"], "Old one.", TODAY - timedelta(days=9))
    await web_login(client, "admin@example.com")
    data = {"parcel_id": ids["parcel"], "handover_date": day.isoformat()}
    url = f"/applicants/{ids['xaver']}/assign-parcel"
    response = await client.post(f"{url}/agreement", data={**data, "text": "New one."})
    preview = (await client.get(response.headers["location"])).text
    ending, new = preview.split("These end on the handover date.")[1].split("</ul>")[:2]
    assert "Old one." in ending and "New one." not in ending and "New one." in new
    assert await _ends(ids["parcel"]) == {"Old one.": None, "New one.": None}

    assert (await client.post(url, data=data)).status_code == 303
    assert await _ends(ids["parcel"]) == {"Old one.": day, "New one.": None}
    async with AsyncSessionLocal() as db:
        new = await db.scalar(select(MemberParcel.member_id).where(
            MemberParcel.parcel_id == ids["parcel"], MemberParcel.assigned_from == day))
    page = (await client.get(f"/members/{new}")).text
    assert "New one." in page and "Old one." not in page


async def test_reading_is_not_writing(client, admin_user):
    from app.models import User, UserRole
    from app.auth import hash_password
    async with AsyncSessionLocal() as db:
        db.add(User(email="reader@example.com", name="Reader", password_hash=hash_password("testpasswort123"),
                    role=UserRole.READONLY))
        await db.commit()
    parcel_id, _ = await _plot((None, None))
    await _agree(parcel_id, "Visible.", TODAY)
    await web_login(client, "reader@example.com")
    page = (await client.get(f"/parcels/{parcel_id}")).text
    assert "Visible." in page and f"/parcels/{parcel_id}/agreements" not in page
    response = await client.post(f"/parcels/{parcel_id}/agreements", data={"text": "x"})
    assert response.status_code in (302, 303, 403)
    assert await _ends(parcel_id) == {"Visible.": None}
