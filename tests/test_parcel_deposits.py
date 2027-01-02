"""Issue #570, ADR 0165: the deposit is worked out from the club's rates and
the parcel's connections, and then fixed for the tenancy."""
import re
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import (
    ChangeHistory, ClubSetting, MeteringMedium, MeteringPoint, MeteringPointType, ParcelDeposit,
)
from app.services.parcel_deposits import calculated_deposit, lease_deposit
from tests.conftest import auth_header, login
from tests.test_applicant_parcel_handover import _setup, web_login
from tests.test_parcel_agreements import TODAY, _plot


async def _switch_on() -> None:
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="modul_deposits", value="true"))
        await db.commit()


async def _rates(**rates) -> None:
    await _switch_on()
    async with AsyncSessionLocal() as db:
        db.add_all(ClubSetting(key=f"deposit_{k}", value=v) for k, v in rates.items())
        await db.commit()


async def _connect(parcel_id: str, medium: MeteringMedium, **more) -> None:
    async with AsyncSessionLocal() as db:
        db.add(MeteringPoint(parcel_id=parcel_id, medium=medium, type=MeteringPointType.PARCEL, **more))
        await db.commit()


async def _total(parcel_id: str):
    async with AsyncSessionLocal() as db:
        calculated = await calculated_deposit(db, parcel_id)
        return calculated and calculated["total"]


async def _deposits(parcel_id: str) -> list:
    async with AsyncSessionLocal() as db:
        return [(d.amount, d.valid_from, d.ended_on) for d in await db.scalars(
            select(ParcelDeposit).where(ParcelDeposit.parcel_id == parcel_id).order_by(ParcelDeposit.valid_from))]


async def test_calculation(client):
    parcel_id, _ = await _plot()
    assert await _total(parcel_id) is None  # a club without deposits
    await _rates(per_parcel="200.00", water="50.00", electricity="50.00")
    assert await _total(parcel_id) == 200
    await _connect(parcel_id, MeteringMedium.WATER, is_active=False)  # switched off for now: still a connection
    assert await _total(parcel_id) == 250
    await _connect(parcel_id, MeteringMedium.WATER)  # a second water meter isn't a second surcharge
    assert await _total(parcel_id) == 250
    await _connect(parcel_id, MeteringMedium.ELECTRICITY)
    assert await _total(parcel_id) == 300


async def test_settings_page_stores_the_rates(client, admin_user):
    await web_login(client, "admin@example.com")
    assert 'name="deposit_water"' not in (await client.get("/admin/settings")).text  # off by default
    await client.post("/admin/settings", data={"modul_deposits": "true"})
    await client.post("/admin/settings", data={"modul_deposits": "true", "deposit_per_parcel": "200", "deposit_water": "50,5", "deposit_electricity": ""})
    await client.post("/admin/settings", data={"modul_deposits": "true", "deposit_per_parcel": "-1", "deposit_water": "abc"})  # left alone
    async with AsyncSessionLocal() as db:
        stored = dict((await db.execute(select(ClubSetting.key, ClubSetting.value).where(ClubSetting.key.like("deposit%")))).all())
    assert stored == {"deposit_per_parcel": "200.00", "deposit_water": "50.50", "deposit_electricity": None}
    assert 'value="50.50"' in (await client.get("/admin/settings")).text


async def test_card_on_the_parcel_page(client, admin_user):
    parcel_id, _ = await _plot((TODAY - timedelta(days=9), None))
    await web_login(client, "admin@example.com")
    url = f"/parcels/{parcel_id}"
    assert 'id="deposit"' not in (await client.get(url)).text  # switched off: no card
    await _rates(per_parcel="200.00", water="50.00")
    await _connect(parcel_id, MeteringMedium.WATER)
    page = (await client.get(url)).text
    assert "No deposit recorded yet." in page and 'value="250.00"' in page

    assert (await client.post(f"{url}/deposits", data={"amount": "250.00"})).headers["location"] == f"{url}#deposit"
    for data, key in (({"amount": "1"}, "exists"), ({"amount": "-5"}, "amount_invalid"), ({"amount": ""}, "amount_invalid")):
        path = f"{url}/deposits" if key == "exists" else f"{url}/deposits/{await _id(parcel_id)}"
        response = await client.post(path, data=data)
        assert f"deposit_error=parcels.deposit.errors.{key}" in response.headers["location"]
        assert (await client.get(response.headers["location"])).status_code == 200
    async with AsyncSessionLocal() as db:  # later rates don't touch what was agreed
        (await db.scalar(select(ClubSetting).where(ClubSetting.key == "deposit_per_parcel"))).value = "500.00"
        await db.commit()
    assert await _deposits(parcel_id) == [(250, TODAY - timedelta(days=9), None)]


async def _id(parcel_id: str) -> str:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(ParcelDeposit.id).where(ParcelDeposit.parcel_id == parcel_id))


async def test_api_works_the_amount_out(client, admin_user):
    parcel_id, _ = await _plot((None, None))
    other_id = (await _setup())["parcel"]
    url = f"/api/v1/parcels/{parcel_id}/deposits"
    headers = auth_header(await login(client, "admin@example.com"))
    await _switch_on()
    assert (await client.post(url, json={}, headers=headers)).status_code == 400  # no rates, no amount
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="deposit_per_parcel", value="200.00"))
        await db.commit()
    created = await client.post(url, json={}, headers=headers)
    assert created.status_code == 201 and Decimal(created.json()["amount"]) == 200
    deposit_id = created.json()["id"]
    wrong = await client.put(f"/api/v1/parcels/{other_id}/deposits/{deposit_id}", json={"amount": 1}, headers=headers)
    assert wrong.status_code == 404
    changed = await client.put(f"{url}/{deposit_id}", json={"ended_on": TODAY.isoformat()}, headers=headers)
    assert Decimal(changed.json()["amount"]) == 200 and changed.json()["ended_on"] == TODAY.isoformat()
    assert (await client.get(url, headers=headers)).json() == [changed.json()]


async def test_handover_fixes_the_calculated_amount(client, admin_user):
    ids = await _setup()
    day = TODAY + timedelta(days=14)
    async with AsyncSessionLocal() as db:
        db.add(ParcelDeposit(parcel_id=ids["parcel"], amount=100, valid_from=date(2010, 1, 1)))
        await db.commit()
    await _rates(per_parcel="200.00", electricity="50.00")
    await _connect(ids["parcel"], MeteringMedium.ELECTRICITY)
    await web_login(client, "admin@example.com")
    data = {"parcel_id": ids["parcel"], "handover_date": day.isoformat()}
    url = f"/applicants/{ids['xaver']}/assign-parcel"
    assert re.search(r'name="amount"[^>]*value="250.00"', (await client.get(url, params=data)).text)
    async with AsyncSessionLocal() as db:
        assert await lease_deposit(db, ids["parcel"], day) == 250
        assert await lease_deposit(db, ids["parcel"]) == 100  # the current leaseholders keep theirs
    await client.post(url, data=data)
    assert await _deposits(ids["parcel"]) == [(100, date(2010, 1, 1), day), (250, day, None)]
    async with AsyncSessionLocal() as db:
        assert await lease_deposit(db, ids["parcel"]) == 250
        assert len((await db.scalars(select(ChangeHistory).where(ChangeHistory.field_name == "deposit"))).all()) == 2


async def test_handover_keeps_an_amount_entered_in_the_preview(client, admin_user):
    ids = await _setup()
    await _rates(per_parcel="200.00")
    await web_login(client, "admin@example.com")
    data = {"parcel_id": ids["parcel"], "handover_date": TODAY.isoformat()}
    url = f"/applicants/{ids['xaver']}/assign-parcel"
    for amount in ("120", "150"):  # saving again changes it, no second deposit
        response = await client.post(f"{url}/deposit", data={**data, "amount": amount})
    assert 'value="150.00"' in (await client.get(response.headers["location"])).text
    response = await client.post(f"{url}/deposit", data={**data, "amount": "x"})
    assert "Enter a valid amount." in (await client.get(response.headers["location"])).text
    await client.post(url, data=data)
    assert await _deposits(ids["parcel"]) == [(150, TODAY, None)]


async def test_handover_today_doesnt_pass_on_a_deposit_recorded_today(client, admin_user):
    ids = await _setup()
    await _rates(per_parcel="200.00")
    await web_login(client, "admin@example.com")
    await client.post(f"/parcels/{ids['parcel']}/deposits", data={"amount": "80"})
    await client.post(f"/applicants/{ids['xaver']}/assign-parcel",
                      data={"parcel_id": ids["parcel"], "handover_date": TODAY.isoformat()})
    assert await _deposits(ids["parcel"]) == [(80, date(2010, 1, 1), TODAY), (200, TODAY, None)]


async def test_switched_off_nothing_is_shown_recorded_or_printed(client, admin_user):
    ids = await _setup()
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="deposit_per_parcel", value="200.00"))
        await db.commit()
        assert await lease_deposit(db, ids["parcel"], TODAY) is None
    await web_login(client, "admin@example.com")
    data = {"parcel_id": ids["parcel"], "handover_date": TODAY.isoformat()}
    url = f"/applicants/{ids['xaver']}/assign-parcel"
    assert 'id="deposit"' not in (await client.get(url, params=data)).text
    headers = auth_header(await login(client, "admin@example.com"))
    assert (await client.get(f"/api/v1/parcels/{ids['parcel']}/deposits", headers=headers)).status_code in (403, 404)
    for path in (f"/parcels/{ids['parcel']}/deposits", f"{url}/deposit"):
        assert (await client.post(path, data={**data, "amount": "5"})).status_code in (403, 404)
    await client.post(url, data=data)
    assert await _deposits(ids["parcel"]) == []


async def test_without_rates_an_amount_can_be_entered(client, admin_user):
    ids = await _setup()
    await _switch_on()
    await web_login(client, "admin@example.com")
    data = {"parcel_id": ids["parcel"], "handover_date": TODAY.isoformat()}
    url = f"/applicants/{ids['xaver']}/assign-parcel"
    assert 'id="deposit-amount"' in (await client.get(url, params=data)).text
    assert "No deposit recorded yet." in (await client.get(f"/parcels/{ids['parcel']}")).text
    await client.post(f"{url}/deposit", data={**data, "amount": "75"})
    await client.post(url, data=data)
    assert await _deposits(ids["parcel"]) == [(75, TODAY, None)]
