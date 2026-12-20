"""Car partners end to end (D-136, D-137, P-16, SHARIA R-8), each scenario rolled back."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.core.errors import AppError
from app.domain.car_partners import CarPartnerBuyoutIn, CarPartnerIn, CarPartnerTxIn
from app.domain.partners import PartnerIn
from app.domain.sales import SaleCancelIn, SaleDraftIn
from app.domain.vehicles import PurchaseIn
from app.reports import partner_statement
from app.services import car_partners, partners, sales, vehicles
from tests.integration.conftest import NOUR, auth
from tests.integration.test_vehicles_sales import (
    DAY,
    NOUR_BANK,
    NOUR_CASH,
    OWNER_ID,
    _car_ledger,
    _customer,
    _expense,
    _NoCipher,
    _owner_tx,
    _Rollback,
    _vehicle,
)

D = Decimal


def _bought_car(conn: Connection, price: str = "400000") -> uuid.UUID:
    car = _vehicle(conn, "Nissan", "Patrol", 2021)
    vehicles.record_purchase(
        conn,
        car,
        PurchaseIn.model_validate(
            {
                "seller_customer_id": _customer(conn, "بائع"),
                "purchase_date": DAY,
                "price": price,
                "payments": [{"cash_account_id": NOUR_BANK, "amount": price}],
                "ready_for_sale": True,
            }
        ),
    )
    return car


def _car_partner(conn: Connection, car: uuid.UUID, *, pct: str = "10", paid_in: str = "200000") -> uuid.UUID:
    partner = partners.create_partner(conn, PartnerIn(name_ar="شريك السيارة"), _NoCipher())  # type: ignore[arg-type]
    car_partners.add(conn, car, CarPartnerIn(partner_id=partner.id, management_share_pct=D(pct)))
    car_partners.record_tx(
        conn,
        car,
        CarPartnerTxIn(kind="CONTRIBUTION", tx_date=DAY, amount=D(paid_in), cash_account_id=NOUR_CASH),
    )
    return partner.id


def _draft(conn: Connection, car: uuid.UUID, price: str, **extra: Any) -> uuid.UUID:
    payload: dict[str, Any] = {
        "vehicle_id": car,
        "buyer_customer_id": _customer(conn, "مشتري"),
        "sale_date": DAY,
        "list_price": price,
        "payments": [{"cash_account_id": NOUR_BANK, "amount": price}],
    }
    payload.update(extra)
    return sales.create_draft(
        conn, SaleDraftIn.model_validate(payload), viewer_id=OWNER_ID, see_all_drafts=True, with_profit=True
    ).id


def test_cash_sale_settles_the_partner_and_a_cancellation_undoes_it(client: TestClient) -> None:
    """Car 400,000; partner pays 200,000 (50%), showroom manages for 10%; sold for 480,000.
    Profit 80,000: management 8,000, the partner 36,000, the showroom 44,000.
    His balance becomes 236,000; cancelling the sale takes it back to 200,000."""

    def scenario() -> None:
        with _owner_tx(client) as conn:
            car = _bought_car(conn)
            partner_id = _car_partner(conn, car)
            with pytest.raises(AppError) as early:
                car_partners.record_tx(
                    conn, car, CarPartnerTxIn(kind="PAYOUT", tx_date=DAY, amount=D(1), cash_account_id=NOUR_CASH)
                )
            assert early.value.code == "CAR_PARTNER_NOT_SETTLED"

            sale_id = _draft(conn, car, "480000")
            preview = sales.preview_post(conn, sale_id, with_lines=True, with_profit=True)
            assert "شريك السيارة" in preview.summary_ar
            sale = sales.post_sale(conn, sale_id, user_id=OWNER_ID, with_profit=True).document
            assert _car_ledger(conn, car, "CAR_PARTNER_PROFIT_SHARE") == D("36000.00")
            state = car_partners.get_for_vehicle(conn, car)
            assert state is not None
            assert (state.status, state.capital, state.balance) == ("SETTLED", D(200000), D("236000.00"))
            assert state.profit_share == D("36000.00")
            position = partners.positions(conn, [partner_id])[partner_id]
            assert position.car_partner_balance == D("236000.00")

            sales.cancel_sale(conn, sale.id, SaleCancelIn(reason="العميل تراجع"), user_id=OWNER_ID, with_profit=True)
            state = car_partners.get_for_vehicle(conn, car)
            assert state is not None
            assert (state.status, state.balance) == ("ACTIVE", D("200000.00"))
            assert _car_ledger(conn, car, "CAR_PARTNER_PROFIT_SHARE") == D("0.00")
            raise _Rollback

    with pytest.raises(_Rollback):
        scenario()


def test_expenses_reduce_the_profit_but_not_his_share(client: TestClient) -> None:
    """D-138: car 400,000, he pays 200,000 (50%); 20,000 of repairs go to the cost.
    Sold for 480,000: profit 60,000, management 10% = 6,000, his half of 54,000 = 27,000."""

    def scenario() -> None:
        with _owner_tx(client) as conn:
            car = _bought_car(conn)
            _car_partner(conn, car)
            _expense(conn, car, "maintenance", "20000")
            state = car_partners.get_for_vehicle(conn, car)
            assert state is not None
            assert (state.capital_ratio_pct, state.purchase_price) == (D("50.00"), D("400000.00"))
            sales.post_sale(conn, _draft(conn, car, "480000"), user_id=OWNER_ID, with_profit=True)
            state = car_partners.get_for_vehicle(conn, car)
            assert state is not None
            assert state.profit_share == D("27000.00")
            raise _Rollback

    with pytest.raises(_Rollback):
        scenario()


def test_a_loss_is_shared_by_capital_and_paid_partner_blocks_cancelling(client: TestClient) -> None:
    def scenario() -> None:
        with _owner_tx(client) as conn:
            car = _bought_car(conn)
            _car_partner(conn, car, pct="15", paid_in="100000")
            sale = sales.post_sale(conn, _draft(conn, car, "360000"), user_id=OWNER_ID, with_profit=True).document
            # Loss 40,000; he paid 25% of the cost: he bears 10,000, no management share.
            state = car_partners.get_for_vehicle(conn, car)
            assert state is not None
            assert (state.profit_share, state.balance) == (D("-10000.00"), D("90000.00"))
            car_partners.record_tx(
                conn, car, CarPartnerTxIn(kind="PAYOUT", tx_date=DAY, amount=D(90000), cash_account_id=NOUR_CASH)
            )
            with pytest.raises(AppError) as paid:
                sales.cancel_sale(conn, sale.id, SaleCancelIn(reason="تجربة"), user_id=OWNER_ID, with_profit=True)
            assert paid.value.code == "CAR_PARTNER_PAID"
            raise _Rollback

    with pytest.raises(_Rollback):
        scenario()


def test_installment_sale_needs_the_partners_share_bought_first(client: TestClient) -> None:
    """SHARIA R-8: the showroom buys his share (230,000 for 200,000 paid in; the 30,000
    is added to the car's cost), then sells the whole car on installments."""

    def scenario() -> None:
        with _owner_tx(client) as conn:
            car = _bought_car(conn)
            _car_partner(conn, car)
            plan = {"frequency": "MONTHLY", "count": 4, "first_due_date": date(2026, 11, 1)}
            sale_id = _draft(
                conn, car, "480000", payments=[{"cash_account_id": NOUR_BANK, "amount": "80000"}], installments=plan
            )
            with pytest.raises(AppError) as blocked:
                sales.post_sale(conn, sale_id, user_id=OWNER_ID, with_profit=True)
            assert blocked.value.code == "CAR_PARTNER_BUYOUT_REQUIRED"

            car_partners.buyout(conn, car, CarPartnerBuyoutIn(buyout_date=DAY, price=D(230000)))
            state = car_partners.get_for_vehicle(conn, car)
            assert state is not None
            assert (state.status, state.balance) == ("BOUGHT_OUT", D("230000.00"))
            assert vehicles.inventory_cost(conn, car) == D("430000.00")

            sold = sales.post_sale(conn, sale_id, user_id=OWNER_ID, with_profit=True).document
            assert sold.status == "POSTED"
            assert _car_ledger(conn, car, "CAR_PARTNER_PROFIT_SHARE") == D("0.00")
            raise _Rollback

    with pytest.raises(_Rollback):
        scenario()


def test_one_partner_per_car_and_not_more_than_the_cost(client: TestClient) -> None:
    def scenario() -> None:
        with _owner_tx(client) as conn:
            car = _bought_car(conn)
            partner_id = _car_partner(conn, car, paid_in="400000")
            with pytest.raises(AppError) as twice:
                car_partners.add(conn, car, CarPartnerIn(partner_id=partner_id))
            assert twice.value.code == "CAR_PARTNER_EXISTS"
            with pytest.raises(AppError) as over:
                car_partners.record_tx(
                    conn,
                    car,
                    CarPartnerTxIn(kind="CONTRIBUTION", tx_date=DAY, amount=D(1), cash_account_id=NOUR_CASH),
                )
            assert over.value.code == "CAR_PARTNER_OVER_COST"
            assert conn.execute(text("select count(*) from public.vehicle_partners")).scalar_one() >= 1
            raise _Rollback

    with pytest.raises(_Rollback):
        scenario()


def test_sales_staff_cannot_see_car_partners(client: TestClient) -> None:
    car = uuid.uuid4()
    staff = client.get(f"/api/v1/vehicles/{car}/partner", headers=auth("sales@nour.example", NOUR))
    assert staff.status_code == 403
    owner = client.get(f"/api/v1/vehicles/{car}/partner", headers=auth("owner@nour.example", NOUR))
    assert owner.status_code == 200
    assert owner.json() is None


def test_partner_statement_exports_with_car_lines(client: TestClient) -> None:
    """The statement (JSON, Excel) knows the car-partner bucket (D-137)."""

    def scenario() -> None:
        with _owner_tx(client) as conn:
            car = _bought_car(conn)
            partner_id = _car_partner(conn, car)
            statement = partners.statement(conn, partner_id, date(2026, 1, 1), DAY)
            assert [line.bucket for line in statement.lines] == ["CAR"]
            assert statement.closing.car_partner_balance == D("200000.00")
            assert statement.closing.net == D("200000.00")
            assert partner_statement.render_xlsx(statement, "ar")
            raise _Rollback

    with pytest.raises(_Rollback):
        scenario()
