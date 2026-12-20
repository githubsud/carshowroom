"""Car partners: an outside partner who pays part of one specific car
(DECISIONS D-136, D-137; ACCOUNTING P-16; SHARIA S-5, R-5, R-8).

The share calculation is pure and unit-tested in tests/unit/test_car_partner_rules.py.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.domain.ledger import ZERO
from app.domain.money import Money, PositiveMoney, quantize
from app.domain.vehicles import NoteText, StrictModel

CarPartnerStatus = Literal["ACTIVE", "SETTLED", "BOUGHT_OUT"]
CarPartnerTxKind = Literal["CONTRIBUTION", "PAYOUT"]
ManagementPct = Annotated[Decimal, Field(ge=0, lt=100, max_digits=5, decimal_places=2)]

_HUNDRED = Decimal(100)


@dataclass(frozen=True)
class ShareSplit:
    """How a car's profit or loss is split with its partner (D-136, SHARIA S-5)."""

    profit: Decimal
    capital_ratio: Decimal
    management_share: Decimal
    partner_share: Decimal

    @property
    def showroom_share(self) -> Decimal:
        return self.profit - self.partner_share


def split_profit(*, profit: Decimal, capital: Decimal, car_price: Decimal, management_pct: Decimal) -> ShareSplit:
    """D-138: his share is what he paid in ÷ the car's purchase price, fixed; expenses
    come off the profit (price - full cost) and never change the shares. A profit: the
    showroom first takes its management share (a % of the profit, never a fixed amount),
    the rest is split by the shares. A loss is split by the shares only, with no
    management share."""
    if car_price <= 0:
        raise ValueError("the car has no purchase price")
    if capital < 0 or capital > car_price:
        raise ValueError("the partner's capital must be between zero and the car's purchase price")
    ratio = capital / car_price
    if profit > 0:
        management = quantize(profit * management_pct / _HUNDRED)
        partner = quantize((profit - management) * ratio)
    else:
        management = ZERO
        partner = quantize(profit * ratio)
    return ShareSplit(profit=profit, capital_ratio=ratio, management_share=management, partner_share=partner)


class CarPartnerIn(StrictModel):
    partner_id: UUID
    is_trader: bool = False
    management_share_pct: ManagementPct = Decimal(0)
    notes: NoteText | None = None

    @model_validator(mode="after")
    def _trader_has_no_management_share(self) -> "CarPartnerIn":
        if self.is_trader and self.management_share_pct != 0:
            raise ValueError("a trader partner splits the profit by the shares only")
        return self


class CarPartnerTermsIn(StrictModel):
    is_trader: bool
    management_share_pct: ManagementPct
    notes: NoteText | None = None

    @model_validator(mode="after")
    def _trader_has_no_management_share(self) -> "CarPartnerTermsIn":
        if self.is_trader and self.management_share_pct != 0:
            raise ValueError("a trader partner splits the profit by the shares only")
        return self


class CarPartnerTxIn(StrictModel):
    kind: CarPartnerTxKind
    tx_date: date
    amount: PositiveMoney
    cash_account_id: UUID
    notes: NoteText | None = None


class CarPartnerBuyoutIn(StrictModel):
    """SHARIA R-8: the showroom buys the partner's share of the car, before an
    installment sale, for an agreed price; the price goes to his balance."""

    buyout_date: date
    price: Money = Field(ge=0)
    notes: NoteText | None = None


class CarPartnerTxOut(BaseModel):
    id: UUID
    kind: CarPartnerTxKind
    tx_date: date
    amount: Money
    cash_account_id: UUID
    cash_account_name_ar: str
    cash_account_name_en: str | None
    notes: str | None
    journal_entry_id: UUID
    journal_entry_no: int
    created_at: datetime


class CarPartnerOut(BaseModel):
    id: UUID
    vehicle_id: UUID
    stock_no: str
    vehicle_label: str
    partner_id: UUID
    partner_name_ar: str
    partner_name_en: str | None
    is_trader: bool
    management_share_pct: Decimal
    status: CarPartnerStatus
    notes: str | None
    capital: Money
    """What the partner has paid in."""
    balance: Money
    """What the showroom owes him now (account 2610 for this car)."""
    purchase_price: Money | None = None
    """His share of the car is what he paid in ÷ this price (D-138)."""
    car_cost: Money | None = None
    """The full cost with expenses; the expenses come off the profit."""
    capital_ratio_pct: Decimal | None = None
    sale_id: UUID | None
    profit_share: Money | None
    closed_on: date | None
    transactions: list[CarPartnerTxOut]
