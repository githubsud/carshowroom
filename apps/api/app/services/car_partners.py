"""Car partners (DECISIONS D-136, D-137; ACCOUNTING P-16; SHARIA S-5, R-8).

An outside partner pays part of one specific car (at most one partner per car).
At a cash sale his capital and his share of the profit (or loss) go to his balance
(account 2610); before an installment sale the showroom must first buy his share
(R-8). He takes money out of his balance when he wants; a balance earns nothing.
"""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import Connection, text

from app.core.errors import AppError, not_found
from app.domain.car_partners import (
    CarPartnerBuyoutIn,
    CarPartnerIn,
    CarPartnerOut,
    CarPartnerTermsIn,
    CarPartnerTxIn,
    CarPartnerTxOut,
    ShareSplit,
    split_profit,
)
from app.domain.finance import EntryRef, PostingResult, Preview, PreviewEffect
from app.domain.ledger import ZERO, EntryDraft
from app.domain.money import format_money
from app.services import finance, vehicles
from app.services.posting import engine, rules

_HUNDRED = Decimal(100)


def _money(amount: Decimal, info: finance.TenantInfo, language: Literal["ar", "en"]) -> str:
    return format_money(amount, info.currency, language)


_ROW = text(
    """
    select vp.*, p.name_ar as partner_name_ar, p.name_en as partner_name_en, p.archived_at as partner_archived_at
      from public.vehicle_partners vp join public.partners p on p.id = vp.partner_id
     where vp.vehicle_id = :vehicle
    """
)


def _row(conn: Connection, vehicle_id: UUID, *, lock: bool = False) -> Any:
    if lock:
        conn.execute(text("select 1 from public.vehicle_partners where vehicle_id = :v for update"), {"v": vehicle_id})
    return conn.execute(_ROW, {"vehicle": vehicle_id}).mappings().first()


def _required(conn: Connection, vehicle_id: UUID, *, lock: bool = False) -> Any:
    row = _row(conn, vehicle_id, lock=lock)
    if row is None:
        raise not_found("car partner")
    return row


def capital(conn: Connection, vehicle_partner_id: UUID) -> Decimal:
    """What the partner has paid in for the car."""
    value = conn.execute(
        text(
            "select coalesce(sum(amount), 0) from public.vehicle_partner_transactions "
            "where vehicle_partner_id = :id and kind = 'CONTRIBUTION'"
        ),
        {"id": vehicle_partner_id},
    ).scalar_one()
    return Decimal(value)


def balance(conn: Connection, partner_id: UUID, vehicle_id: UUID) -> Decimal:
    """What the showroom owes the partner for this car (2610, credit balance)."""
    value = conn.execute(
        text(
            """
            select coalesce(sum(l.credit - l.debit), 0)
              from public.journal_lines l join public.ledger_accounts a on a.id = l.ledger_account_id
             where a.system_key = 'CAR_PARTNER_BALANCE' and l.partner_id = :partner and l.vehicle_id = :vehicle
            """
        ),
        {"partner": partner_id, "vehicle": vehicle_id},
    ).scalar_one()
    return Decimal(value)


def purchase_price(conn: Connection, vehicle_id: UUID) -> Decimal:
    """What the car was bought for (or taken in part-exchange at); D-138 shares follow it."""
    value = conn.execute(
        text(
            "select coalesce(sum(price), 0) from public.vehicle_purchases "
            "where vehicle_id = :vehicle and status = 'POSTED'"
        ),
        {"vehicle": vehicle_id},
    ).scalar_one()
    return Decimal(value)


def _transactions(conn: Connection, vehicle_partner_id: UUID) -> list[CarPartnerTxOut]:
    rows = conn.execute(
        text(
            """
            select t.id, t.kind, t.tx_date, t.amount, t.cash_account_id, c.name_ar as cash_account_name_ar,
                   c.name_en as cash_account_name_en, t.notes, t.journal_entry_id, e.entry_no as journal_entry_no,
                   t.created_at
              from public.vehicle_partner_transactions t
              join public.cash_accounts c on c.id = t.cash_account_id
              join public.journal_entries e on e.id = t.journal_entry_id
             where t.vehicle_partner_id = :id
             order by t.tx_date, t.created_at
            """
        ),
        {"id": vehicle_partner_id},
    ).mappings()
    return [CarPartnerTxOut.model_validate(dict(r)) for r in rows]


def _out(conn: Connection, row: Any) -> CarPartnerOut:
    vehicle = vehicles.vehicle_ref(conn, row["vehicle_id"])
    paid_in = capital(conn, row["id"])
    car_cost: Decimal | None
    if row["status"] == "ACTIVE":
        car_cost = vehicles.inventory_cost(conn, row["vehicle_id"])
    else:
        car_cost = row["car_cost_at_close"]
    price = purchase_price(conn, row["vehicle_id"])
    ratio = None
    if price > 0:
        ratio = (min(paid_in, price) * _HUNDRED / price).quantize(Decimal("0.01"))
    return CarPartnerOut(
        id=row["id"],
        vehicle_id=row["vehicle_id"],
        stock_no=vehicle.stock_no,
        vehicle_label=vehicle.label,
        partner_id=row["partner_id"],
        partner_name_ar=row["partner_name_ar"],
        partner_name_en=row["partner_name_en"],
        is_trader=row["is_trader"],
        management_share_pct=row["management_share_pct"],
        status=row["status"],
        notes=row["notes"],
        capital=paid_in,
        balance=balance(conn, row["partner_id"], row["vehicle_id"]),
        purchase_price=price if price > 0 else None,
        car_cost=car_cost,
        capital_ratio_pct=ratio,
        sale_id=row["sale_id"],
        profit_share=row["profit_share"],
        closed_on=row["closed_on"],
        transactions=_transactions(conn, row["id"]),
    )


def get_for_vehicle(conn: Connection, vehicle_id: UUID) -> CarPartnerOut | None:
    row = _row(conn, vehicle_id)
    return _out(conn, row) if row is not None else None


def list_for_partner(conn: Connection, partner_id: UUID) -> list[CarPartnerOut]:
    ids = conn.execute(
        text("select vehicle_id from public.vehicle_partners where partner_id = :p order by created_at"),
        {"p": partner_id},
    ).scalars()
    return [_out(conn, _required(conn, vid)) for vid in ids]


# --- The partner record ---------------------------------------------------------------------------


def _check_car_open(vehicle: vehicles.VehicleRef) -> None:
    if vehicle.ownership_type == "CONSIGNED_IN":
        raise AppError("CAR_PARTNER_CONSIGNED", "A consigned car belongs to its owner; it has no partner")
    if vehicle.status in ("SOLD", "DELIVERED", "ARCHIVED"):
        raise AppError("VEHICLE_ALREADY_SOLD", "This vehicle has already been sold", status_code=409)


def add(conn: Connection, vehicle_id: UUID, payload: CarPartnerIn) -> CarPartnerOut:
    vehicle = vehicles.vehicle_ref(conn, vehicle_id, lock=True)
    _check_car_open(vehicle)
    if _row(conn, vehicle_id) is not None:
        # D-136: at most one outside partner per car.
        raise AppError("CAR_PARTNER_EXISTS", "This car already has a partner", status_code=409)
    partner = conn.execute(
        text("select archived_at from public.partners where id = :id"), {"id": payload.partner_id}
    ).first()
    if partner is None or partner.archived_at is not None:
        raise AppError("PARTNER_INVALID", "Unknown or archived partner", status_code=422)
    conn.execute(
        text(
            """
            insert into public.vehicle_partners
              (tenant_id, vehicle_id, partner_id, is_trader, management_share_pct, notes)
            values (private.current_tenant_id(), :vehicle, :partner, :is_trader, :pct, :notes)
            """
        ),
        {
            "vehicle": vehicle_id,
            "partner": payload.partner_id,
            "is_trader": payload.is_trader,
            "pct": payload.management_share_pct,
            "notes": payload.notes,
        },
    )
    return _out(conn, _required(conn, vehicle_id))


def _active(row: Any) -> None:
    if row["status"] != "ACTIVE":
        raise AppError("CAR_PARTNER_CLOSED", "The partner's share of this car is already settled", status_code=409)


def update_terms(conn: Connection, vehicle_id: UUID, payload: CarPartnerTermsIn) -> CarPartnerOut:
    row = _required(conn, vehicle_id, lock=True)
    _active(row)
    conn.execute(
        text(
            "update public.vehicle_partners set is_trader = :is_trader, management_share_pct = :pct, notes = :notes "
            "where id = :id"
        ),
        {
            "is_trader": payload.is_trader,
            "pct": payload.management_share_pct,
            "notes": payload.notes,
            "id": row["id"],
        },
    )
    return _out(conn, _required(conn, vehicle_id))


def remove(conn: Connection, vehicle_id: UUID) -> None:
    row = _required(conn, vehicle_id, lock=True)
    _active(row)
    if _transactions(conn, row["id"]):
        raise AppError(
            "CAR_PARTNER_HAS_MONEY", "The partner has paid in; settle or buy out his share instead", status_code=409
        )
    conn.execute(text("delete from public.vehicle_partners where id = :id"), {"id": row["id"]})


# --- Paying in and out ----------------------------------------------------------------------------


@dataclass(frozen=True)
class _TxPlan:
    row: Any
    draft: EntryDraft
    cash: finance.ActiveCashAccount
    limit: Decimal


def _plan_tx(conn: Connection, info: finance.TenantInfo, vehicle_id: UUID, payload: CarPartnerTxIn) -> _TxPlan:
    finance.check_entry_date(info, payload.tx_date)
    row = _required(conn, vehicle_id)
    vehicle = vehicles.vehicle_ref(conn, vehicle_id)
    cash = finance.active_cash_account(conn, payload.cash_account_id)
    if payload.kind == "CONTRIBUTION":
        _active(row)
        _check_car_open(vehicle)
        price = purchase_price(conn, vehicle_id)
        if price <= 0:
            raise AppError("VEHICLE_COST_MISSING", "Record the purchase of this car first", status_code=422)
        limit = price - capital(conn, row["id"])
        if payload.amount > limit:
            # His share cannot be more than the whole car (D-138: of its purchase price).
            raise AppError(
                "CAR_PARTNER_OVER_COST",
                "The partner cannot pay in more than the car's purchase price",
                status_code=422,
                details={"outstanding": f"{max(limit, ZERO):.2f}"},
            )
        description = f"مساهمة {row['partner_name_ar']} في {vehicle.label} ({vehicle.stock_no})"
    else:
        if row["status"] == "ACTIVE":
            raise AppError(
                "CAR_PARTNER_NOT_SETTLED",
                "The partner is paid after the car is sold or his share bought",
                status_code=409,
            )
        limit = balance(conn, row["partner_id"], vehicle_id)
        if payload.amount > limit:
            raise AppError(
                "CAR_PARTNER_OVERPAYMENT",
                "This is more than the partner is owed",
                status_code=422,
                details={"outstanding": f"{limit:.2f}"},
            )
        description = f"صرف إلى {row['partner_name_ar']} عن {vehicle.label} ({vehicle.stock_no})"
    draft = rules.car_partner_money(
        kind=payload.kind,
        entry_date=payload.tx_date,
        amount=payload.amount,
        partner_id=row["partner_id"],
        vehicle_id=vehicle_id,
        cash=cash.ref,
        description=payload.notes or description,
        source_id=None,
    )
    return _TxPlan(row=row, draft=draft, cash=cash, limit=limit)


def preview_tx(conn: Connection, vehicle_id: UUID, payload: CarPartnerTxIn, *, with_lines: bool) -> Preview:
    info = finance.tenant_info(conn)
    plan = _plan_tx(conn, info, vehicle_id, payload)
    finance.ensure_period_open(conn, payload.tx_date)
    name = plan.row["partner_name_ar"]
    name_en = plan.row["partner_name_en"] or name
    amount_ar, amount_en = _money(payload.amount, info, "ar"), _money(payload.amount, info, "en")
    rest_ar = _money(plan.limit - payload.amount, info, "ar")
    rest_en = _money(plan.limit - payload.amount, info, "en")
    if payload.kind == "CONTRIBUTION":
        summary_ar = (
            f"سيتم استلام {amount_ar} من {name} في «{plan.cash.name_ar}» مساهمةً في السيارة. "
            f"يبقى من تكلفتها {rest_ar} لم يساهم فيه."
        )
        summary_en = (
            f"{amount_en} will be received from {name_en} into “{plan.cash.name_en}” for his share of the car. "
            f"{rest_en} of its cost is not covered by him."
        )
        direction: Literal["IN", "OUT"] = "IN"
    else:
        summary_ar = f"سيتم صرف {amount_ar} إلى {name} من «{plan.cash.name_ar}». يبقى له {rest_ar}."
        summary_en = f"{amount_en} will be paid to {name_en} from “{plan.cash.name_en}”. {rest_en} remains owed to him."
        direction = "OUT"
    return Preview(
        summary_ar=summary_ar,
        summary_en=summary_en,
        effects=[
            PreviewEffect(
                direction=direction, label_ar=plan.cash.name_ar, label_en=plan.cash.name_en, amount=payload.amount
            )
        ],
        warnings=finance.check_cash(conn, info, plan.draft.cash_effects(), lock=False),
        lines=finance.preview_lines(conn, plan.draft) if with_lines else None,
    )


def record_tx(conn: Connection, vehicle_id: UUID, payload: CarPartnerTxIn) -> PostingResult[CarPartnerOut]:
    info = finance.tenant_info(conn)
    _required(conn, vehicle_id, lock=True)
    plan = _plan_tx(conn, info, vehicle_id, payload)
    warnings = finance.check_cash(conn, info, plan.draft.cash_effects(), lock=True)
    tx_id = uuid4()
    posted = engine.post(conn, replace(plan.draft, source_id=tx_id))
    conn.execute(
        text(
            """
            insert into public.vehicle_partner_transactions
              (id, tenant_id, vehicle_partner_id, kind, tx_date, amount, cash_account_id, notes, journal_entry_id)
            values (:id, private.current_tenant_id(), :vp, :kind, :tx_date, :amount, :cash_account_id, :notes, :entry)
            """
        ),
        {**payload.model_dump(), "id": tx_id, "vp": plan.row["id"], "entry": posted.id},
    )
    return PostingResult[CarPartnerOut](
        document=_out(conn, _required(conn, vehicle_id)),
        journal_entries=[EntryRef(id=posted.id, entry_no=posted.entry_no)],
        warnings=warnings,
    )


# --- Buyout before an installment sale (SHARIA R-8) ------------------------------------------------


@dataclass(frozen=True)
class _BuyoutPlan:
    row: Any
    vehicle: vehicles.VehicleRef
    capital: Decimal
    car_cost: Decimal
    draft: EntryDraft | None


def _plan_buyout(
    conn: Connection, info: finance.TenantInfo, vehicle_id: UUID, payload: CarPartnerBuyoutIn
) -> _BuyoutPlan:
    finance.check_entry_date(info, payload.buyout_date)
    row = _required(conn, vehicle_id)
    _active(row)
    vehicle = vehicles.vehicle_ref(conn, vehicle_id)
    _check_car_open(vehicle)
    paid_in = capital(conn, row["id"])
    if paid_in <= 0:
        raise AppError("CAR_PARTNER_NO_CAPITAL", "The partner has not paid in; remove him instead", status_code=422)
    difference = payload.price - paid_in
    draft = None
    if difference != 0:
        draft = rules.car_partner_buyout(
            entry_date=payload.buyout_date,
            vehicle_id=vehicle_id,
            partner_id=row["partner_id"],
            difference=difference,
            description=payload.notes
            or f"شراء المعرض نصيب {row['partner_name_ar']} في {vehicle.label} ({vehicle.stock_no})",
            source_id=row["id"],
        )
    return _BuyoutPlan(
        row=row, vehicle=vehicle, capital=paid_in, car_cost=vehicles.inventory_cost(conn, vehicle_id), draft=draft
    )


def preview_buyout(conn: Connection, vehicle_id: UUID, payload: CarPartnerBuyoutIn, *, with_lines: bool) -> Preview:
    info = finance.tenant_info(conn)
    plan = _plan_buyout(conn, info, vehicle_id, payload)
    finance.ensure_period_open(conn, payload.buyout_date)
    name = plan.row["partner_name_ar"]
    name_en = plan.row["partner_name_en"] or name
    gain = payload.price - plan.capital
    summary_ar = (
        f"سيشتري المعرض نصيب {name} في {plan.vehicle.label} ({plan.vehicle.stock_no}) بمبلغ "
        f"{_money(payload.price, info, 'ar')} (مساهمته {_money(plan.capital, info, 'ar')}، والفرق "
        f"{_money(gain, info, 'ar')} يُضاف إلى تكلفة السيارة). يصبح المبلغ رصيداً له يصرفه متى شاء، "
        "وتصبح السيارة كلها للمعرض فيبيعها بالتقسيط لحسابه."
    )
    summary_en = (
        f"The showroom will buy {name_en}'s share of {plan.vehicle.label} ({plan.vehicle.stock_no}) for "
        f"{_money(payload.price, info, 'en')} (he paid in {_money(plan.capital, info, 'en')}; the difference of "
        f"{_money(gain, info, 'en')} is added to the car's cost). The price becomes his balance to draw when he "
        "wants, and the whole car is the showroom's to sell on installments."
    )
    return Preview(
        summary_ar=summary_ar,
        summary_en=summary_en,
        effects=[],
        lines=finance.preview_lines(conn, plan.draft) if with_lines and plan.draft else None,
    )


def buyout(conn: Connection, vehicle_id: UUID, payload: CarPartnerBuyoutIn) -> PostingResult[CarPartnerOut]:
    info = finance.tenant_info(conn)
    vehicles.vehicle_ref(conn, vehicle_id, lock=True)
    _required(conn, vehicle_id, lock=True)
    plan = _plan_buyout(conn, info, vehicle_id, payload)
    posted = engine.post(conn, plan.draft) if plan.draft is not None else None
    conn.execute(
        text(
            """
            update public.vehicle_partners
               set status = 'BOUGHT_OUT', capital_at_close = :capital, car_cost_at_close = :cost,
                   profit_share = :share, close_entry_id = :entry, closed_on = :d
             where id = :id
            """
        ),
        {
            "capital": plan.capital,
            "cost": plan.car_cost,
            "share": payload.price - plan.capital,
            "entry": posted.id if posted else None,
            "d": payload.buyout_date,
            "id": plan.row["id"],
        },
    )
    return PostingResult[CarPartnerOut](
        document=_out(conn, _required(conn, vehicle_id)),
        journal_entries=[EntryRef(id=posted.id, entry_no=posted.entry_no)] if posted else [],
    )


# --- At the sale ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class SaleSettlement:
    vehicle_partner_id: UUID
    partner_id: UUID
    partner_name_ar: str
    partner_name_en: str
    capital: Decimal
    split: ShareSplit
    management_pct: Decimal


def plan_sale(
    conn: Connection, vehicle_id: UUID, *, profit: Decimal, cost: Decimal, on_installments: bool
) -> SaleSettlement | None:
    """Called while planning a sale of an owned car. None when the car has no active partner."""
    row = _row(conn, vehicle_id)
    if row is None or row["status"] != "ACTIVE":
        return None
    if on_installments:
        # SHARIA R-8: the partnership does not sell on installments and then sell his part of
        # the debt; the showroom first buys his share of the car.
        raise AppError(
            "CAR_PARTNER_BUYOUT_REQUIRED",
            "Buy the partner's share of this car before selling it on installments",
            status_code=409,
            details={"partner_name": row["partner_name_ar"]},
        )
    paid_in = capital(conn, row["id"])
    price = purchase_price(conn, vehicle_id)
    split = split_profit(
        profit=profit,
        capital=min(paid_in, price),
        car_price=price,
        management_pct=Decimal(row["management_share_pct"]),
    )
    return SaleSettlement(
        vehicle_partner_id=row["id"],
        partner_id=row["partner_id"],
        partner_name_ar=row["partner_name_ar"],
        partner_name_en=row["partner_name_en"] or row["partner_name_ar"],
        capital=paid_in,
        split=split,
        management_pct=Decimal(row["management_share_pct"]),
    )


def settlement_draft(
    settlement: SaleSettlement, *, vehicle_id: UUID, entry_date: date, label: str, sale_id: UUID
) -> EntryDraft | None:
    share = settlement.split.partner_share
    if share == 0:
        return None
    return rules.car_partner_share(
        entry_date=entry_date,
        vehicle_id=vehicle_id,
        partner_id=settlement.partner_id,
        share=share,
        description=f"نصيب {settlement.partner_name_ar} من {'ربح' if share > 0 else 'خسارة'} {label}",
        source_id=sale_id,
    )


def settle_sale(
    conn: Connection,
    settlement: SaleSettlement,
    *,
    vehicle_id: UUID,
    sale_id: UUID,
    sale_date: date,
    cost: Decimal,
    label: str,
) -> EntryRef | None:
    draft = settlement_draft(settlement, vehicle_id=vehicle_id, entry_date=sale_date, label=label, sale_id=sale_id)
    posted = engine.post(conn, draft) if draft is not None else None
    conn.execute(
        text(
            """
            update public.vehicle_partners
               set status = 'SETTLED', sale_id = :sale, capital_at_close = :capital, car_cost_at_close = :cost,
                   profit_share = :share, close_entry_id = :entry, closed_on = :d
             where id = :id
            """
        ),
        {
            "sale": sale_id,
            "capital": settlement.capital,
            "cost": cost,
            "share": settlement.split.partner_share,
            "entry": posted.id if posted else None,
            "d": sale_date,
            "id": settlement.vehicle_partner_id,
        },
    )
    return EntryRef(id=posted.id, entry_no=posted.entry_no) if posted else None


def check_cancel(conn: Connection, sale_id: UUID) -> None:
    """A sale whose partner has already been paid from his balance is not cancelled."""
    row = conn.execute(
        text("select id, closed_on from public.vehicle_partners where sale_id = :sale and status = 'SETTLED'"),
        {"sale": sale_id},
    ).first()
    if row is None:
        return
    paid = conn.execute(
        text(
            "select coalesce(sum(amount), 0) from public.vehicle_partner_transactions "
            "where vehicle_partner_id = :id and kind = 'PAYOUT'"
        ),
        {"id": row.id},
    ).scalar_one()
    if Decimal(paid) > 0:
        raise AppError(
            "CAR_PARTNER_PAID",
            "The car's partner has already been paid; reverse that payment first",
            status_code=409,
            details={"paid": f"{Decimal(paid):.2f}"},
        )


def reverse_sale(conn: Connection, sale_id: UUID, reason: str, on_date: date) -> EntryRef | None:
    row = conn.execute(
        text("select id, close_entry_id from public.vehicle_partners where sale_id = :sale and status = 'SETTLED'"),
        {"sale": sale_id},
    ).first()
    if row is None:
        return None
    reversed_entry = engine.reverse(conn, row.close_entry_id, reason, on_date) if row.close_entry_id else None
    conn.execute(
        text(
            """
            update public.vehicle_partners
               set status = 'ACTIVE', sale_id = null, capital_at_close = null, car_cost_at_close = null,
                   profit_share = null, close_entry_id = null, closed_on = null
             where id = :id
            """
        ),
        {"id": row.id},
    )
    return EntryRef(id=reversed_entry.id, entry_no=reversed_entry.entry_no) if reversed_entry else None
