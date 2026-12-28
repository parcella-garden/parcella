"""Tests for the insurance module (ADR 0162). Billing: test_insurance_invoice_cost.py."""
import re
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models import Insurance, InsuranceContract, InsurancePackage, InsurancePackagePrice, InsurancePricingMode, Member, MemberParcel, Parcel, ParcelStatus
from app.services import insurance as service
from tests.conftest import login, auth_header


async def web_login(client, email: str, password: str = "testpasswort123") -> None:
    response = await client.post("/auth/login", data={"email": email, "password": password})
    assert response.status_code in (302, 303)


async def make_package(insurance="Property insurance", name="Basic", year=2026, amount=40, additional=None, mode=None) -> str:
    """A package with a price; reuses the insurance if the name exists."""
    async with AsyncSessionLocal() as db:
        row = await db.scalar(select(Insurance).where(Insurance.name == insurance))
        if row is None:
            row = Insurance(name=insurance)
            db.add(row)
            await db.flush()
        package = InsurancePackage(insurance_id=row.id, name=name)
        db.add(package)
        await db.flush()
        db.add(InsurancePackagePrice(
            package_id=package.id, year=year, amount_eur=amount, additional_person_amount_eur=additional,
            pricing_mode=mode or (
                InsurancePricingMode.FIXED_PER_PARCEL if additional is None else InsurancePricingMode.PER_HOUSEHOLD
            ),
        ))
        await db.commit()
        return package.id


async def make_parcel(plot_number: str, status=ParcelStatus.ACTIVE) -> tuple:
    """(parcel, leaser, mate): two tenants at different addresses. The
    leaser's address sorts first, so they are the detected household."""
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number=plot_number, status=status)
        leaser = Member(first_name="Leaser", last_name=plot_number, street="Main St 1", postal_code="1", city="A")
        partner = Member(first_name="Partner", last_name=plot_number, street="Main St 1", postal_code="1", city="A")
        mate = Member(first_name="Mate", last_name=plot_number, street="Elsewhere 1", postal_code="2", city="B")
        db.add_all([parcel, leaser, partner, mate])
        await db.flush()
        for member in (leaser, partner, mate):
            db.add(MemberParcel(member_id=member.id, parcel_id=parcel.id, is_invoice_address=member is leaser))
        await db.commit()
        return parcel.id, leaser.id, mate.id


async def make_contract(parcel_id, package_id, valid_from=date(2026, 1, 1), household=None, additional=()) -> str:
    async with AsyncSessionLocal() as db:
        contract = await service.create_contract(
            db, parcel_id=parcel_id, package_id=package_id, valid_from=valid_from,
            household_member_ids=household, additional_person_member_ids=list(additional),
        )
        await db.commit()
        return contract.id


async def contracts(parcel_id) -> list:
    async with AsyncSessionLocal() as db:
        return await service.get_contracts(db, parcel_id=parcel_id)


def checked(body: str, element_id: str) -> bool:
    start = body.index(f'id="{element_id}"')
    return "checked" in body[start:body.index(">", start)]


# --- Setting up ------------------------------------------------------------

async def test_set_up_and_insure_a_parcel_in_the_browser(client, admin_user):
    """The happy path through every form."""
    await web_login(client, "admin@example.com")
    parcel_id, leaser_id, mate_id = await make_parcel("HAPPY-1")

    await client.post("/insurance/configuration/insurances/new", data={"year": 2027, "name": "Accident"})
    async with AsyncSessionLocal() as db:
        insurance_id = await db.scalar(select(Insurance.id))
    await client.post(f"/insurance/configuration/insurances/{insurance_id}/packages/new", data={
        "year": 2027, "name": "Family", "pricing_mode": "per_household", "amount_eur": "20,50", "additional_person_amount_eur": "8",
    })
    async with AsyncSessionLocal() as db:
        package_id = await db.scalar(select(InsurancePackage.id))

    # A new contract offers the household ticked, others not (issue #204).
    body = (await client.get(f"/insurance/parcels/{parcel_id}?year=2027")).text
    assert checked(body, f"new-{insurance_id}-{leaser_id}")
    assert not checked(body, f"new-{insurance_id}-{mate_id}")
    assert 'value="2027-01-01"' in body

    r = await client.post(f"/insurance/parcels/{parcel_id}/contracts/new", data={
        "year": 2027, "package_id": package_id, "valid_from": "2027-01-01",
        "household_members": [leaser_id], "additional_persons": [mate_id],
    })
    assert "error" not in r.headers["location"]
    for url in ("/insurance/?year=2027", "/insurance/parcels?year=2027", f"/insurance/parcels/{parcel_id}?year=2027",
                "/insurance/evaluation?year=2027", "/insurance/configuration?year=2027"):
        page = await client.get(url)
        assert page.status_code == 200, url
        if "configuration" not in url:
            assert re.search(r"28[.,]50", page.text), url
    assert "HAPPY-1;Accident;Family;2027-01-01;1;28,50" in (await client.get("/insurance/evaluation/csv?year=2027")).text


async def test_household_is_covered_unless_unticked(client, admin_user):
    """Issue #204: the household is covered by default, but the leaser can
    opt out while a person outside the household stays insured."""
    package_id = await make_package("Accident", amount=20, additional=10)
    default_parcel, *_ = await make_parcel("204-1")
    parcel_id, leaser_id, mate_id = await make_parcel("204-2")
    await make_contract(default_parcel, package_id)
    await make_contract(parcel_id, package_id, household=[], additional=[mate_id])

    async with AsyncSessionLocal() as db:
        default, declined = await service.get_evaluation(db, 2026)
    assert (default["household"], default["total"], default["insured"]) == (2, Decimal("20"), True)
    # Issue #208: only the mate is covered, so the parcel doesn't count as insured.
    assert (declined["household"], declined["total"], declined["insured"]) == (0, Decimal("10"), False)

    await web_login(client, "admin@example.com")
    contract_id = (await contracts(parcel_id))[0].id
    body = (await client.get(f"/insurance/parcels/{parcel_id}?year=2026")).text
    assert not checked(body, f"p-{contract_id}-{leaser_id}")
    assert checked(body, f"p-{contract_id}-{mate_id}")
    footer = (await client.get("/insurance/parcels?year=2026")).text.split("<tfoot>")[1]
    assert "<td>1</td>" in footer


async def test_last_price_applies_until_a_new_one(client, admin_user):
    package_id = await make_package(year=2026, amount=40)
    parcel_id, *_ = await make_parcel("PRICE-1")
    await make_contract(parcel_id, package_id)
    await web_login(client, "admin@example.com")
    url = f"/insurance/configuration/packages/{package_id}/edit"

    # Renaming in 2028 doesn't pin 2026's price to 2028; a new amount does.
    await client.post(url, data={"year": 2028, "name": "Renamed", "pricing_mode": "fixed_per_parcel", "amount_eur": "40.00"})
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(InsurancePackagePrice.year))).all() == [2026]
    await client.post(url, data={"year": 2028, "name": "Renamed", "pricing_mode": "fixed_per_parcel", "amount_eur": "45"})
    async with AsyncSessionLocal() as db:
        totals = [(await service.get_evaluation(db, year))[0]["total"] for year in (2026, 2027, 2028, 2029)]
    assert totals == [40, 40, 45, 45]


@pytest.mark.parametrize("amount", ["", "abc", "-1", "NaN", "1e9"])
async def test_unreadable_price_is_refused(client, admin_user, amount):
    """An unreadable price used to be saved as 0."""
    package_id = await make_package(amount=40)
    await web_login(client, "admin@example.com")
    r = await client.post(f"/insurance/configuration/packages/{package_id}/edit", data={
        "year": 2026, "name": "Changed", "pricing_mode": "fixed_per_parcel", "amount_eur": amount,
    })
    assert "error=" in r.headers["location"]
    async with AsyncSessionLocal() as db:
        assert await db.scalar(select(InsurancePackagePrice.amount_eur)) == 40
        assert await db.scalar(select(InsurancePackage.name)) == "Basic"


async def test_insurance_and_package_in_use_cannot_be_deleted(client, admin_user):
    package_id = await make_package()
    unused_id = await make_package("Unused")
    parcel_id, *_ = await make_parcel("DEL-1")
    await make_contract(parcel_id, package_id)
    headers = auth_header(await login(client, "admin@example.com"))
    insurances = {i["name"]: i["id"] for i in (await client.get("/api/v1/insurance/insurances", headers=headers)).json()}

    assert (await client.delete(f"/api/v1/insurance/packages/{package_id}", headers=headers)).status_code == 409
    assert (await client.delete(f"/api/v1/insurance/insurances/{insurances['Property insurance']}", headers=headers)).status_code == 409
    assert (await client.delete(f"/api/v1/insurance/insurances/{insurances['Unused']}", headers=headers)).status_code == 204
    async with AsyncSessionLocal() as db:
        assert await db.get(InsurancePackage, unused_id) is None


# --- Contracts over time ---------------------------------------------------

async def test_change_takes_effect_on_1_january(client, admin_user):
    basic, extended = await make_package(name="Basic", amount=40), await make_package(name="Extended", amount=65)
    parcel_id, leaser_id, _ = await make_parcel("CHANGE-1")
    contract_id = await make_contract(parcel_id, basic, date(2027, 5, 1), household=[leaser_id])
    await web_login(client, "admin@example.com")
    url = f"/insurance/contracts/{contract_id}/change"

    r = await client.post(url, data={"year": 2027, "from_year": 2027, "package_id": extended})
    assert "error=" in r.headers["location"], "never within the year the contract started"

    await client.post(url, data={"year": 2027, "from_year": 2028, "package_id": extended})
    old, new = await contracts(parcel_id)
    assert (old.valid_from, old.valid_until) == (date(2027, 5, 1), date(2027, 12, 31))
    assert (new.valid_from, new.valid_until, new.package_id) == (date(2028, 1, 1), None, extended)
    assert [p.member_id for p in new.persons] == [leaser_id], "covered persons carry over"

    # End from 2030, take it back, then delete the change: the first carries on.
    await client.post(f"/insurance/contracts/{new.id}/change", data={"year": 2027, "from_year": 2030, "package_id": ""})
    assert (await contracts(parcel_id))[1].valid_until == date(2029, 12, 31)
    await client.post(f"/insurance/contracts/{new.id}/reopen", data={"year": 2027})
    assert (await contracts(parcel_id))[1].valid_until is None
    await client.post(f"/insurance/contracts/{new.id}/delete", data={"year": 2027})
    (only,) = await contracts(parcel_id)
    assert (only.id, only.valid_until) == (old.id, None)


async def test_contracts_cannot_overlap_or_mix_insurances():
    basic, extended = await make_package(name="Basic"), await make_package(name="Extended")
    accident = await make_package("Accident")
    parcel_id, leaser_id, _ = await make_parcel("RULES-1")
    other_parcel, stranger_id, _ = await make_parcel("RULES-2")
    contract_id = await make_contract(parcel_id, basic)
    await make_contract(parcel_id, accident)  # another insurance is fine

    async def error(action):
        async with AsyncSessionLocal() as db:
            contract = await service.get_contract(db, contract_id)
            with pytest.raises(service.InsuranceError) as e:
                await action(db, contract)
            return e.value.key

    assert await error(lambda db, c: service.create_contract(
        db, parcel_id=parcel_id, package_id=extended, valid_from=date(2028, 1, 1))) == "overlap"
    assert await error(lambda db, c: service.change_contract(db, c, from_year=2028, package_id=accident)) == "wrong_insurance"
    assert await error(lambda db, c: service.correct_contract(
        db, c, package_id=accident, valid_from=c.valid_from, household_member_ids=[], additional_person_member_ids=[],
    )) == "wrong_insurance"
    assert await error(lambda db, c: service.correct_contract(
        db, c, package_id=basic, valid_from=c.valid_from, household_member_ids=[stranger_id], additional_person_member_ids=[],
    )) == "person_not_on_parcel"

    # A corrected start date mustn't reach into the contract before.
    async with AsyncSessionLocal() as db:
        contract = await service.get_contract(db, contract_id)
        new = await service.change_contract(db, contract, from_year=2028, package_id=extended)
        with pytest.raises(service.InsuranceError):
            await service.correct_contract(
                db, new, package_id=extended, valid_from=date(2027, 6, 1),
                household_member_ids=[], additional_person_member_ids=[],
            )


async def test_new_tenant_puts_a_check_mark_on_the_insurance(client, admin_user):
    package_id = await make_package("Accident", amount=20, additional=10)
    parcel_id, leaser_id, mate_id = await make_parcel("CHECK-1")
    contract_id = await make_contract(parcel_id, package_id, household=[leaser_id], additional=[mate_id])
    await web_login(client, "admin@example.com")
    only_check = "/insurance/parcels?year=2026&check=true"
    assert "CHECK-1" not in (await client.get(only_check)).text

    async with AsyncSessionLocal() as db:
        newcomer = Member(first_name="New", last_name="Tenant")
        db.add(newcomer)
        await db.flush()
        db.add(MemberParcel(member_id=newcomer.id, parcel_id=parcel_id))
        await db.commit()
    assert "CHECK-1" in (await client.get(only_check)).text
    assert "check=true" in (await client.get("/insurance/?year=2026")).text

    await client.post(f"/insurance/contracts/{contract_id}/save", data={
        "year": 2026, "package_id": package_id, "valid_from": "2026-01-01", "household_members": [leaser_id],
    })
    assert "CHECK-1" not in (await client.get(only_check)).text


async def test_persons_who_left_are_no_longer_counted():
    package_id = await make_package("Accident", amount=20, additional=10)
    parcel_id, leaser_id, mate_id = await make_parcel("LEFT-1")
    await make_contract(parcel_id, package_id, household=[leaser_id], additional=[mate_id])
    async with AsyncSessionLocal() as db:
        # Handed over on 1 January 2027: covered in 2026, not in 2027.
        assignment = await db.scalar(select(MemberParcel).where(MemberParcel.member_id == mate_id))
        assignment.assigned_until = date(2027, 1, 1)
        await db.commit()
        assert [(await service.get_evaluation(db, y))[0]["total"] for y in (2026, 2027)] == [30, 20]


# --- Lists -----------------------------------------------------------------

async def test_insurance_detail_page_shows_previous_and_next_navigation(client, admin_user):
    """Issue #203: Previous/Next buttons on /insurance/parcels/{UUID},
    analogous to the ones on /parcels/{id} (issue #202)."""
    from app.database import AsyncSessionLocal
    from app.models import Parcel, ParcelStatus

    async with AsyncSessionLocal() as session:
        parcels = [
            Parcel(plot_number=f"203-{i}", status=ParcelStatus.ACTIVE)
            for i in range(1, 4)
        ]
        session.add_all(parcels)
        await session.commit()
        for p in parcels:
            await session.refresh(p)
        first_id, middle_id, last_id = [p.id for p in parcels]

    await web_login(client, "admin@example.com")

    response = await client.get(f"/insurance/parcels/{middle_id}?year=2026")
    assert response.status_code == 200
    body = response.text
    assert f"/insurance/parcels/{first_id}?year=2026" in body
    assert f"/insurance/parcels/{last_id}?year=2026" in body

    response = await client.get(f"/insurance/parcels/{first_id}?year=2026")
    assert response.status_code == 200
    body = response.text
    assert f"/insurance/parcels/{middle_id}?year=2026" in body
    assert 'id="nav-prev-link"' in body
    prev_link_start = body.index('id="nav-prev-link"')
    prev_link_end = body.index("</a>", prev_link_start)
    assert 'aria-disabled="true"' in body[prev_link_start:prev_link_end]


async def test_terminated_parcels_stay_in_the_list(client, admin_user):
    """Issue #207: ending a lease doesn't cancel the external insurance contract."""
    await make_parcel("207-1", ParcelStatus.TERMINATED)
    await web_login(client, "admin@example.com")
    assert "207-1" in (await client.get("/insurance/parcels")).text


async def test_filters_and_sums(client, admin_user):
    """Issues #209 and #215."""
    basic, extended = await make_package(name="Basic", amount=40), await make_package(name="Extended", amount=65)
    accident = await make_package("Accident", amount=20, additional=10)
    first, _, mate_id = await make_parcel("FILTER-1")
    second, *_ = await make_parcel("FILTER-2")
    third, *_ = await make_parcel("FILTER-3")
    await make_contract(first, basic)
    await make_contract(first, accident, additional=[mate_id])
    await make_contract(second, extended)
    await make_contract(third, accident)
    await web_login(client, "admin@example.com")
    headers = auth_header(await login(client, "admin@example.com"))
    insurances = {i["name"]: i["id"] for i in (await client.get("/api/v1/insurance/insurances", headers=headers)).json()}

    async def plots(url):
        return set(re.findall(r"FILTER-\d", (await client.get(url)).text))

    parcels = "/insurance/parcels?year=2026&cover="
    assert await plots(parcels) == {"FILTER-1", "FILTER-2", "FILTER-3"}
    assert await plots(f"{parcels}any:{insurances['Accident']}") == {"FILTER-1", "FILTER-3"}
    assert await plots(f"{parcels}none:{insurances['Accident']}") == {"FILTER-2"}
    assert await plots(f"{parcels}package:{extended}") == {"FILTER-2"}
    footer = (await client.get(parcels)).text.split("<tfoot>")[1]
    assert re.search(r"155[.,]00", footer)

    evaluation = "/insurance/evaluation?year=2026"
    assert await plots(f"{evaluation}&insurance_id={insurances['Accident']}") == {"FILTER-1", "FILTER-3"}
    assert await plots(f"{evaluation}&package_id={basic}") == {"FILTER-1"}
    assert await plots(f"{evaluation}&additional_persons=with") == {"FILTER-1"}
    assert await plots(f"{evaluation}&additional_persons=without") == {"FILTER-3"}
    rows = (await client.get(
        f"/api/v1/insurance/evaluation/2026?insurance_id={insurances['Accident']}", headers=headers)).json()
    assert [float(r["total_cost_eur"]) for r in rows] == [30, 20]


# --- API -------------------------------------------------------------------

async def test_treasurer_without_group_grant_is_blocked_from_insurance_write_via_api(client):
    """ADR 0070: api_insurance.py used require_write_access (role-only)
    -- ANY TREASURER could write insurance data via the API regardless
    of Group configuration. Now the API checks the same Group-derived
    permission as HTML."""
    from app.database import AsyncSessionLocal
    from app.models import User, UserRole
    from app.auth import hash_password

    async with AsyncSessionLocal() as db:
        user = User(
            email="treasurer-no-group-insurance@example.com", name="Treasurer No Group",
            password_hash=hash_password("testpasswort123"), role=UserRole.TREASURER,
        )
        db.add(user)
        await db.commit()

    token = await login(client, "treasurer-no-group-insurance@example.com")
    response = await client.post(
        "/api/v1/insurance/insurances",
        json={"name": "Accident insurance"},
        headers=auth_header(token),
    )
    assert response.status_code == 403


async def test_readonly_with_group_grant_can_write_insurance_via_api(client):
    """Flip side: a READONLY user granted insurance:write via a Group
    could already write insurance data through the HTML UI, but the
    role-only API check blocked them regardless of Group membership."""
    from app.database import AsyncSessionLocal
    from app.models import User, UserRole, Group, GroupModulePermission, GroupMembership
    from app.auth import hash_password

    async with AsyncSessionLocal() as db:
        user = User(
            email="readonly-with-group-insurance@example.com", name="Readonly With Group",
            password_hash=hash_password("testpasswort123"), role=UserRole.READONLY,
        )
        db.add(user)
        await db.flush()

        group = Group(name="Insurance Handlers")
        db.add(group)
        await db.flush()
        db.add(GroupModulePermission(group_id=group.id, module="insurance", can_read=True, can_write=True))
        db.add(GroupMembership(user_id=user.id, group_id=group.id))
        await db.commit()

    token = await login(client, "readonly-with-group-insurance@example.com")
    response = await client.post(
        "/api/v1/insurance/insurances",
        json={"name": "Accident insurance"},
        headers=auth_header(token),
    )
    assert response.status_code == 201, response.text


async def test_api_round_trip(client, admin_user):
    headers = auth_header(await login(client, "admin@example.com"))
    api = "/api/v1/insurance"
    insurance = (await client.post(f"{api}/insurances", json={"name": "Accident"}, headers=headers)).json()
    package = (await client.post(f"{api}/insurances/{insurance['id']}/packages", json={"name": "A"}, headers=headers)).json()
    r = await client.put(f"{api}/packages/{package['id']}/prices/2027", headers=headers,
                         json={"pricing_mode": "per_household", "amount_eur": "3.00", "additional_person_amount_eur": "4.00"})
    assert r.status_code == 200, r.text
    parcel_id, leaser_id, mate_id = await make_parcel("API-1")
    body = {"parcel_id": parcel_id, "package_id": package["id"], "valid_from": "2027-01-01",
            "additional_person_member_ids": [mate_id]}
    r = await client.post(f"{api}/contracts", json=body, headers=headers)
    assert r.status_code == 201, r.text
    contract = r.json()
    assert len(contract["household_member_ids"]) == 2, "seeded with the household"
    assert (await client.post(f"{api}/contracts", json=body, headers=headers)).status_code == 409

    row = (await client.get(f"{api}/evaluation/2028", headers=headers)).json()[0]
    assert (float(row["total_cost_eur"]), row["additional_person_count"]) == (7.0, 1)
    r = await client.post(f"{api}/contracts/{contract['id']}/change", json={"from_year": 2028}, headers=headers)
    assert r.json()["valid_until"] == "2027-12-31"
    assert (await client.get(f"{api}/evaluation/2028", headers=headers)).json() == []
    r = await client.put(f"{api}/contracts/{contract['id']}", headers=headers, json={
        "package_id": package["id"], "valid_from": "2027-02-01", "household_member_ids": [leaser_id]})
    assert (r.json()["valid_from"], r.json()["household_member_ids"]) == ("2027-02-01", [leaser_id])
    assert (await client.post(f"{api}/contracts/{contract['id']}/reopen", headers=headers)).status_code == 200
    assert (await client.delete(f"{api}/contracts/{contract['id']}", headers=headers)).status_code == 204
    assert (await client.get(f"{api}/contracts?parcel_id={parcel_id}", headers=headers)).json() == []


async def test_levy_and_contracts_exclude_each_other(client, admin_user):
    """All leased parcels pay a levy, so its package never has contracts,
    whichever way somebody tries to get there."""
    await web_login(client, "admin@example.com")
    levy = await make_package("Club", "Levy", 2027, 100, mode=InsurancePricingMode.GENERAL_LEVY)
    basic = await make_package("Club", "Basic", 2026, 40)
    parcel_id, *_ = await make_parcel("LV-1")
    contract_id = await make_contract(parcel_id, basic, date(2026, 1, 1))

    async def refused(url, **data):
        r = await client.post(url, data={"year": 2027, **data})
        assert "general+levy" in r.headers["location"] or "general%20levy" in r.headers["location"], r.headers["location"]

    await refused(f"/insurance/contracts/{contract_id}/change", from_year=2027, package_id=levy)
    await refused(f"/insurance/contracts/{contract_id}/save", package_id=levy, valid_from="2027-01-01")
    await refused(f"/insurance/configuration/packages/{basic}/edit", name="Basic", pricing_mode="general_levy", amount_eur="40")
    assert [(c.package_id, c.valid_until) for c in await contracts(parcel_id)] == [(basic, None)]

    # After the contract has ended, the package may become one.
    await client.post(f"/insurance/contracts/{contract_id}/change", data={"year": 2027, "from_year": 2028, "package_id": ""})
    r = await client.post(f"/insurance/configuration/packages/{basic}/edit", data={
        "year": 2028, "name": "Basic", "pricing_mode": "general_levy", "amount_eur": "40",
    })
    assert "error" not in r.headers["location"]
    await refused(f"/insurance/contracts/{contract_id}/reopen")


async def test_levy_shows_on_every_page(client, admin_user):
    await web_login(client, "admin@example.com")
    await make_package("Club", "Levy", 2027, 100, mode=InsurancePricingMode.GENERAL_LEVY)
    parcel_id, *_ = await make_parcel("LV-1")
    for url in ("/insurance/?", "/insurance/parcels?", f"/insurance/parcels/{parcel_id}?", "/insurance/evaluation?"):
        body = (await client.get(f"{url}year=2027")).text
        assert "100,00" in body or "100.00" in body, url
        assert "Add contract" not in body
    assert "All leased parcels;Club;Levy;;;100,00" in (await client.get("/insurance/evaluation/csv?year=2027")).text
    assert "Levy" not in (await client.get("/insurance/evaluation/csv?year=2027&additional_persons=with")).text
