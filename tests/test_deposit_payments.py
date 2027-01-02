"""Issue #571, ADR 0166: the money for a deposit is recorded on the deposit,
held until it is paid back, and never counted as income."""
import base64
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app.accounting_statement import compute_cash_accounting_statement
from app.bookings import list_bookings
from app.database import AsyncSessionLocal
from app.models import (
    AccountTransaction, ClubSetting, DepositPayment, DepositPaymentKind, FinanceAccount, FinanceAccountType,
    ParcelDeposit, User, UserRole,
)
from app.services.parcel_agreements import end_agreements
from app.services.parcel_deposits import add_payment, deposit_states
from tests.conftest import auth_header, login
from tests.test_applicant_parcel_handover import web_login
from tests.test_parcel_agreements import TODAY, _plot

START = TODAY - timedelta(days=100)


async def _deposit(amount=250, *tenancies) -> tuple[str, str]:
    """(parcel, deposit) in a club that uses deposits and finances."""
    parcel_id, _ = await _plot(*(tenancies or ((START, None),)))
    async with AsyncSessionLocal() as db:
        deposit = ParcelDeposit(parcel_id=parcel_id, amount=amount, valid_from=START)
        db.add_all([deposit, ClubSetting(key="modul_deposits", value="true"), ClubSetting(key="modul_finances", value="true")])
        await db.commit()
        return parcel_id, deposit.id


async def _account() -> str:
    async with AsyncSessionLocal() as db:
        account = FinanceAccount(name="Giro", account_type=FinanceAccountType.BANK)
        db.add(account)
        await db.commit()
        return account.id


async def _state(deposit_id: str):
    async with AsyncSessionLocal() as db:
        [state] = await deposit_states(db, deposit_id=deposit_id)
        return state


async def _pay(client, deposit_id: str, kind: str, amount, **more):
    response = await client.post(f"/deposits/{deposit_id}/payments", data={
        "kind": kind, "amount": str(amount), "paid_on": TODAY.isoformat(), **more})
    return response.headers["location"].partition("deposit_error=parcels.deposit.errors.")[2].removesuffix("#deposit")


async def test_received_paid_back_and_kept(client, admin_user):
    parcel_id, deposit_id = await _deposit()
    await web_login(client, "admin@example.com")
    assert (await _state(deposit_id)).status == "unpaid"
    assert await _pay(client, deposit_id, "RECEIVED", 100) == ""
    state = await _state(deposit_id)
    assert (state.status, state.outstanding, state.held) == ("partly_paid", 150, 100)
    assert await _pay(client, deposit_id, "PAID_BACK", "100.01") == "more_than_held"
    assert await _pay(client, deposit_id, "RECEIVED", 150) == ""
    assert (await _state(deposit_id)).status == "held"

    async with AsyncSessionLocal() as db:  # the leaseholders change
        await end_agreements(db, parcel_id, TODAY)
        await db.commit()
    assert (await _state(deposit_id)).status == "pay_back"
    page = (await client.get("/deposits")).text
    assert "M0 Test" in page and "To be paid back" in page
    assert await _pay(client, deposit_id, "KEPT", 50) == "reason_missing"
    assert await _pay(client, deposit_id, "KEPT", 50, note="<b>Hut</b> removed") == ""
    assert await _pay(client, deposit_id, "PAID_BACK", 200) == ""
    state = await _state(deposit_id)
    assert (state.status, state.held, state.kept) == ("settled", 0, 50)
    assert "&lt;b&gt;Hut&lt;/b&gt; removed" in (await client.get(f"/parcels/{parcel_id}")).text
    assert "M0 Test" not in (await client.get("/deposits")).text
    assert "M0 Test" in (await client.get("/deposits?status=settled")).text

    received = next(p for p in state.payments if p.amount == 150)
    refund = next(p for p in state.payments if p.kind == DepositPaymentKind.PAID_BACK)
    url = f"/deposits/{deposit_id}/payments"
    assert "already_paid_back" in (await client.post(f"{url}/{received.id}/delete")).headers["location"]
    await client.post(f"{url}/{refund.id}/delete")
    assert (await _state(deposit_id)).held == 200


async def test_invalid_payments(client, admin_user):
    _, deposit_id = await _deposit()
    await web_login(client, "admin@example.com")
    for amount, more, error in ((0, {}, "amount_invalid"), (-5, {}, "amount_invalid"), ("x", {}, "amount_invalid"),
                                (5, {"paid_on": (TODAY + timedelta(days=1)).isoformat()}, "date_invalid"),
                                (5, {"paid_on": ""}, "date_invalid"), (5, {"account_id": "nope"}, "account_not_found")):
        assert await _pay(client, deposit_id, "RECEIVED", amount, **more) == error
    assert (await client.post(f"/deposits/{deposit_id}/payments", data={"kind": "GIFT", "amount": "5"})).status_code == 422
    assert (await client.post("/deposits/nope/payments", data={"kind": "RECEIVED", "amount": "5"})).status_code == 404
    assert (await _state(deposit_id)).payments == []


async def test_a_deposit_that_ended_without_a_payment_stays_visible():
    parcel_id, deposit_id = await _deposit()
    async with AsyncSessionLocal() as db:
        await end_agreements(db, parcel_id, TODAY)
        await db.commit()
    assert (await _state(deposit_id)).status == "no_payment"
    async with AsyncSessionLocal() as db:
        (await db.get(ParcelDeposit, deposit_id)).amount = 0
        await db.commit()
    assert (await _state(deposit_id)).status == "settled"


async def test_each_tenancy_keeps_its_own_leaseholders_and_money():
    parcel_id, old_id = await _deposit(100, (START, TODAY), (TODAY, None))
    async with AsyncSessionLocal() as db:
        (await db.get(ParcelDeposit, old_id)).ended_on = TODAY
        db.add(ParcelDeposit(parcel_id=parcel_id, amount=250, valid_from=TODAY))
        await add_payment(db, old_id, kind=DepositPaymentKind.RECEIVED, amount=100, paid_on=START, user_id=None)
        await db.commit()
        old, new = await deposit_states(db, parcel_id=parcel_id)
    assert (old.names, old.status) == (["M0 Test"], "pay_back")
    assert (new.names, new.status, new.held) == (["M1 Test"], "unpaid", 0)


async def test_never_income_but_on_the_account(client, admin_user):
    _, deposit_id = await _deposit()
    account_id = await _account()
    await web_login(client, "admin@example.com")
    await _pay(client, deposit_id, "RECEIVED", 250, account_id=account_id)
    await _pay(client, deposit_id, "PAID_BACK", 30, account_id=account_id)
    async with AsyncSessionLocal() as db:
        statement = await compute_cash_accounting_statement(db, TODAY.year)
        assert (statement.income_total, statement.expense_total) == (0, 0)
        assert await list_bookings(db) == []
    rows = (await client.get(f"/finances/accounts/{account_id}/bookings.json?assigned=yes")).json()["rows"]
    assert sorted((r["amount"], r["reference"]) for r in rows) == [(-30, "Deposit A1"), (250, "Deposit A1")]
    assert "Deposit A1" in (await client.get(f"/finances/accounts/{account_id}/bookings")).text
    assert "Deposit A1" in (await client.get(f"/finances/accounts/{account_id}/bookings/export.csv")).text
    await client.post(f"/finances/accounts/{account_id}/delete")  # has bookings
    async with AsyncSessionLocal() as db:
        assert await db.get(FinanceAccount, account_id) is not None


async def test_bank_statement_rows_are_matched(client, admin_user):
    parcel_id, deposit_id = await _deposit()
    account_id = await _account()
    await web_login(client, "admin@example.com")
    day = TODAY.isoformat()
    csv = (f"date;amount;text;name\n{day};250.00;Deposit plot A1;Somebody\n{day};250.00;Deposit plot A12;Other\n"
           f"{day};250.00;;M0 Test\n")
    form = {"csv_content_b64": base64.b64encode(csv.encode()).decode(), "delimiter": ";",
            "map_0": "date", "map_1": "amount", "map_2": "description", "map_3": "counterparty"}
    url = f"/finances/accounts/{account_id}/bookings"
    option = f'value="deposit:{deposit_id}"'
    page = (await client.get("/deposits")).text  # module on
    assert "A1" in page
    page = (await client.post(f"{url}/import/match", data=form)).text
    # preselected by reference and by name, only offered for plot A12's row
    assert (page.count(option), page.count(f"{option} selected")) == (3, 2)
    choice = f"deposit:{deposit_id}"
    await client.post(f"{url}/import/finalize", data={**form, "match_0": choice, "match_1": "none", "match_2": choice})
    state = await _state(deposit_id)
    assert [p.amount for p in state.payments] == [250]  # the second one would have been too much
    async with AsyncSessionLocal() as db:
        assert len((await db.scalars(select(AccountTransaction))).all()) == 1
        await end_agreements(db, parcel_id, TODAY)
        await db.commit()
    manual = {"booking_date": day, "amount": "-250.00", "description": "", "counterparty": "M0 Test"}
    assert option in (await client.post(f"{url}/manual/preview", data=manual)).text
    await client.post(f"{url}/manual/confirm", data={**manual, "match_choice": choice})
    assert (await _state(deposit_id)).status == "settled"
    await client.post(f"{url}/manual/confirm", data={**manual, "match_choice": choice})  # a stale form
    assert (await _state(deposit_id)).held == 0


async def test_payment_request(client, admin_user):
    parcel_id, deposit_id = await _deposit(250, (START, None), (START, None))
    await web_login(client, "admin@example.com")
    url = f"/deposits/{deposit_id}/request.pdf"
    assert "no_bank_account" in (await client.get(url)).headers["location"]
    async with AsyncSessionLocal() as db:
        db.add(ClubSetting(key="bank_iban", value="DE00 1234"))
        await db.commit()
    response = await client.get(url)
    assert response.headers["content-type"] == "application/pdf" and response.content.startswith(b"%PDF")
    await _pay(client, deposit_id, "RECEIVED", 250)
    assert "nothing_outstanding" in (await client.get(url)).headers["location"]


async def test_only_for_people_who_may_see_finances(client, admin_user):
    parcel_id, deposit_id = await _deposit()
    await web_login(client, "admin@example.com")
    await _pay(client, deposit_id, "RECEIVED", 77, note="secret note")
    async with AsyncSessionLocal() as db:
        (await db.scalar(select(User).where(User.email == "admin@example.com"))).role = UserRole.READONLY
        await db.commit()
    page = (await client.get(f"/parcels/{parcel_id}")).text
    assert 'id="deposit"' in page and "secret note" not in page and "77" not in page.split('id="deposit"')[1].split("</ul>")[0]
    assert (await client.get("/deposits")).status_code == 403
    assert (await client.get(f"/deposits/{deposit_id}/request.pdf")).status_code == 403
    response = await client.post(f"/deposits/{deposit_id}/payments", data={"kind": "RECEIVED", "amount": "5", "paid_on": TODAY.isoformat()})
    assert response.status_code == 403
    [payment] = (await _state(deposit_id)).payments
    assert (await client.post(f"/deposits/{deposit_id}/payments/{payment.id}/delete")).status_code == 403


async def test_switched_off(client, admin_user):
    _, deposit_id = await _deposit()
    async with AsyncSessionLocal() as db:
        (await db.scalar(select(ClubSetting).where(ClubSetting.key == "modul_deposits"))).value = "false"
        await db.commit()
    await web_login(client, "admin@example.com")
    assert (await client.get("/deposits")).status_code in (403, 404)
    assert 'href="/deposits"' not in (await client.get("/finances/")).text


async def test_works_without_the_finances_module(client, admin_user):
    parcel_id, deposit_id = await _deposit()
    async with AsyncSessionLocal() as db:
        (await db.scalar(select(ClubSetting).where(ClubSetting.key == "modul_finances"))).value = "false"
        await db.commit()
    await web_login(client, "admin@example.com")
    page = (await client.get("/deposits")).text
    assert 'href="/deposits"' in page and 'href="/finances/runs"' not in page
    assert await _pay(client, deposit_id, "RECEIVED", 250) == ""
    assert "account_id" not in (await client.get(f"/parcels/{parcel_id}")).text


async def test_api(client, admin_user):
    parcel_id, deposit_id = await _deposit()
    other_id, _ = await _plot_b()
    headers = auth_header(await login(client, "admin@example.com"))
    url = f"/api/v1/parcels/{parcel_id}/deposits/{deposit_id}/payments"
    data = {"kind": "RECEIVED", "amount": "250.00", "paid_on": TODAY.isoformat()}
    created = await client.post(url, json=data, headers=headers)
    assert created.status_code == 201 and Decimal(created.json()["amount"]) == 250
    assert (await client.get(url, headers=headers)).json() == [created.json()]
    assert (await client.post(url, json={**data, "kind": "PAID_BACK", "amount": "300"}, headers=headers)).status_code == 400
    wrong = f"/api/v1/parcels/{other_id}/deposits/{deposit_id}/payments"
    assert (await client.get(wrong, headers=headers)).status_code == 404
    assert (await client.delete(f"{wrong}/{created.json()['id']}", headers=headers)).status_code == 404
    assert (await client.delete(f"{url}/{created.json()['id']}", headers=headers)).status_code == 204
    async with AsyncSessionLocal() as db:
        assert (await db.scalars(select(DepositPayment))).all() == []


async def _plot_b() -> tuple[str, None]:
    from app.models import Parcel
    async with AsyncSessionLocal() as db:
        parcel = Parcel(plot_number="B2")
        db.add(parcel)
        await db.commit()
        return parcel.id, None
