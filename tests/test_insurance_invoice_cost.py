"""
The "insurance cost" invoice item (ADR 0162): paid in advance, so a run
bills the year after its own, plus the run's own year for contracts that
started during it. Without manual parcel scoping (issues #87/#89): an
insured parcel left out of the scope is billed anyway, an uninsured one
never. One line per insurance and part (issue #93).
"""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database import AsyncSessionLocal
from app.models import ClubSetting, Invoice, MeteringMedium, MeteringPriceConfiguration
from app.services import insurance as service
from tests.test_insurance import contracts, make_contract, make_package, make_parcel, web_login


async def _setup(client):
    await web_login(client, "admin@example.com")
    async with AsyncSessionLocal() as session:
        session.add(ClubSetting(key="modul_finances", value="true", description="test"))
        session.add(ClubSetting(key="modul_insurance", value="true", description="test"))
        await session.commit()


async def bill(client, year: int, **item) -> dict:
    """Finalizes a run for `year`: {plot number: {line name: total}}."""
    r = await client.post("/finances/runs", data={
        "year": year, "subject": "Insurance", "issued_date": f"{year + 1}-01-15",
        "due_date": f"{year + 1}-02-15", "footer_text": "",
    })
    run_id = r.headers["location"].rstrip("/").split("/")[-1]
    r = await client.post(f"/finances/runs/{run_id}/items", data={
        "order_number": "10", "name": "Insurance cost", "description": "", "pricing_mode": "insurance_cost", **item,
    })
    assert r.status_code in (302, 303)
    assert f"paid in advance for {year + 1}" in (await client.get(f"/finances/runs/{run_id}")).text
    r = await client.post(f"/finances/runs/{run_id}/finalize")
    assert r.status_code in (302, 303), r.text
    async with AsyncSessionLocal() as session:
        invoices = (await session.scalars(
            select(Invoice).options(selectinload(Invoice.parcel), selectinload(Invoice.line_items))
            .where(Invoice.invoice_run_id == run_id)
        )).all()
    return {i.parcel.plot_number: {li.name: float(li.line_total) for li in i.line_items} for i in invoices}


async def test_run_bills_the_following_year_with_one_line_per_part(client, admin_user):
    await _setup(client)
    prop = await make_package("Property", "Basic", 2026, 60)
    accident = await make_package("Accident", "Family", 2026, 20, additional=10)
    insured, leaser_id, mate_id = await make_parcel("INSURED")
    declined, _, declined_mate = await make_parcel("DECLINED")
    bare, *_ = await make_parcel("BARE")
    await make_contract(insured, prop)
    await make_contract(insured, accident, additional=[mate_id])
    await make_contract(declined, accident, household=[], additional=[declined_mate])  # issue #204

    # Scoped to the uninsured parcel only, which must make no difference.
    assert await bill(client, 2026, parcel_ids=[bare]) == {
        "INSURED": {
            "Property 2027 – Basic": 60.0, "Accident 2027 – Family": 20.0,
            "Accident 2027 – +1 additional person(s)": 10.0,
        },
        "DECLINED": {"Accident 2027 – +1 additional person(s)": 10.0},
    }


async def test_contracts_carry_on_and_years_are_billed_once(client, admin_user):
    await _setup(client)
    package_id = await make_package("Property", "Basic", 2026, 60)
    parcel_id, *_ = await make_parcel("P1")
    # Started in 2026, but 2026 isn't charged: this is the first run with insurance.
    await make_contract(parcel_id, package_id, date(2026, 3, 1))
    assert await bill(client, 2026) == {"P1": {"Property 2027 – Basic": 60.0}}

    # A second run for the same year only picks up what's missing.
    late, *_ = await make_parcel("LATE")
    await make_contract(late, package_id, date(2027, 1, 1))
    assert await bill(client, 2026) == {"LATE": {"Property 2027 – Basic": 60.0}}

    # Nobody touched anything: the next year is billed by itself. LATE
    # started in 2027, but that year is already paid.
    assert await bill(client, 2027) == {
        "P1": {"Property 2028 – Basic": 60.0}, "LATE": {"Property 2028 – Basic": 60.0},
    }


async def test_contract_started_during_the_year_is_billed_for_it_in_full(client, admin_user):
    await _setup(client)
    package_id = await make_package("Property", "Basic", 2026, 60)
    first, *_ = await make_parcel("P1")
    await make_contract(first, package_id, date(2027, 1, 1))
    await bill(client, 2026)

    newcomer, *_ = await make_parcel("P2")
    await make_contract(newcomer, package_id, date(2027, 5, 1))
    assert (await bill(client, 2027))["P2"] == {"Property 2027 – Basic": 60.0, "Property 2028 – Basic": 60.0}


async def test_changed_package_is_billed_from_its_year_and_billed_years_are_fixed(client, admin_user):
    await _setup(client)
    basic = await make_package("Property", "Basic", 2026, 60)
    extended = await make_package("Property", "Extended", 2026, 90)
    parcel_id, leaser_id, _ = await make_parcel("P1")
    contract_id = await make_contract(parcel_id, basic, date(2026, 1, 1))
    await bill(client, 2026)

    def url(action):
        return f"/insurance/contracts/{contract_id}/{action}"

    # 2027 is paid: no switch to another package for it, by whichever way.
    for action, data in (
        ("change", {"from_year": 2027, "package_id": extended}),
        ("save", {"package_id": extended, "valid_from": "2026-01-01"}),
        ("delete", {}),
    ):
        r = await client.post(url(action), data={"year": 2027, **data})
        assert "error=" in r.headers["location"], action
    # The covered persons can still be corrected.
    r = await client.post(url("save"), data={
        "year": 2027, "package_id": basic, "valid_from": "2026-01-01", "household_members": [leaser_id]})
    assert "error=" not in r.headers["location"]

    await client.post(url("change"), data={"year": 2027, "from_year": 2028, "package_id": extended})
    assert [c.package_id for c in await contracts(parcel_id)] == [basic, extended]
    assert await bill(client, 2027) == {"P1": {"Property 2028 – Extended": 90.0}}


async def test_package_without_a_price_is_not_billed(client, admin_user):
    await _setup(client)
    package_id = await make_package("Property", "Basic", 2028, 60)
    parcel_id, *_ = await make_parcel("P1")
    await make_contract(parcel_id, package_id)
    assert await bill(client, 2026) == {}
    assert "no price for 2027" in (await client.get("/insurance/?year=2027")).text
