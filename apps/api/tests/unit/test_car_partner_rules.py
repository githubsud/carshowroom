"""Car partners: the profit split (D-136, D-137, SHARIA S-5) and the P-16 entries."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domain.car_partners import CarPartnerIn, split_profit
from app.domain.ledger import Account, CashAccountRef, EntryDraft, LedgerRuleError
from app.services.posting import rules

D = Decimal
DAY = date(2026, 12, 20)
CAR = uuid.uuid4()
PARTNER = uuid.uuid4()
CASH = CashAccountRef(cash_account_id=uuid.uuid4(), ledger_account_id=uuid.uuid4())


def test_owner_example_half_capital_with_ten_percent_management() -> None:
    """The partner pays 500,000 of a 1,000,000 car sold for 1,200,000 (profit 200,000);
    the showroom takes 10% for managing (20,000), the rest 180,000 is split 50/50."""
    split = split_profit(profit=D(200000), capital=D(500000), car_price=D(1000000), management_pct=D(10))
    assert split.management_share == D("20000.00")
    assert split.partner_share == D("90000.00")
    assert split.showroom_share == D("110000.00")


def test_trader_partner_splits_by_capital_only() -> None:
    split = split_profit(profit=D(200000), capital=D(500000), car_price=D(1000000), management_pct=D(0))
    assert split.partner_share == D("100000.00")


def test_a_loss_follows_capital_and_takes_no_management_share() -> None:
    """SHARIA S-5: loss strictly by each side's share of the capital."""
    split = split_profit(profit=D(-60000), capital=D(500000), car_price=D(1000000), management_pct=D(15))
    assert split.management_share == D(0)
    assert split.partner_share == D("-30000.00")
    assert split.showroom_share == D("-30000.00")


def test_expenses_come_off_the_profit_and_never_change_the_shares() -> None:
    """D-138 (owner's answer): a 2,000,000 car, he paid 1,000,000; 100,000 of expenses
    are added to the cost, so the profit is smaller, but the split stays 50/50."""
    sale_price, full_cost = D(2400000), D(2100000)
    split = split_profit(profit=sale_price - full_cost, capital=D(1000000), car_price=D(2000000), management_pct=D(0))
    assert split.capital_ratio == D("0.5")
    assert split.partner_share == D("150000.00")


def test_rounding_is_half_up_to_cents() -> None:
    split = split_profit(profit=D("100.01"), capital=D(1), car_price=D(3), management_pct=D(0))
    assert split.partner_share == D("33.34")


def test_capital_above_the_cost_is_refused() -> None:
    with pytest.raises(ValueError, match="between zero"):
        split_profit(profit=D(1), capital=D(11), car_price=D(10), management_pct=D(0))


def test_a_trader_cannot_have_a_management_share() -> None:
    with pytest.raises(ValidationError):
        CarPartnerIn(partner_id=PARTNER, is_trader=True, management_share_pct=D(10))


def _keys(draft: EntryDraft) -> list[tuple[str | None, Decimal, Decimal]]:
    return [(line.account.system_key, line.debit, line.credit) for line in draft.lines]


def test_contribution_and_payout_entries() -> None:
    paid_in = rules.car_partner_money(
        kind="CONTRIBUTION",
        entry_date=DAY,
        amount=D(500000),
        partner_id=PARTNER,
        vehicle_id=CAR,
        cash=CASH,
        description="x",
        source_id=None,
    )
    assert paid_in.lines[0].account == CASH.account
    assert paid_in.lines[0].debit == D(500000)
    assert (paid_in.lines[1].account, paid_in.lines[1].credit) == (Account.system("CAR_PARTNER_BALANCE"), D(500000))
    assert paid_in.lines[1].partner_id == PARTNER
    assert paid_in.lines[1].vehicle_id == CAR

    payout = rules.car_partner_money(
        kind="PAYOUT",
        entry_date=DAY,
        amount=D(590000),
        partner_id=PARTNER,
        vehicle_id=CAR,
        cash=CASH,
        description="x",
        source_id=None,
    )
    assert _keys(payout)[0] == ("CAR_PARTNER_BALANCE", D(590000), D(0))
    assert payout.source_type == "CAR_PARTNER_PAYOUT"


def test_share_entry_for_profit_and_loss() -> None:
    profit = rules.car_partner_share(
        entry_date=DAY, vehicle_id=CAR, partner_id=PARTNER, share=D(90000), description="x", source_id=None
    )
    assert _keys(profit) == [
        ("CAR_PARTNER_PROFIT_SHARE", D(90000), D(0)),
        ("CAR_PARTNER_BALANCE", D(0), D(90000)),
    ]
    loss = rules.car_partner_share(
        entry_date=DAY, vehicle_id=CAR, partner_id=PARTNER, share=D(-30000), description="x", source_id=None
    )
    assert _keys(loss) == [
        ("CAR_PARTNER_BALANCE", D(30000), D(0)),
        ("CAR_PARTNER_PROFIT_SHARE", D(0), D(30000)),
    ]
    with pytest.raises(LedgerRuleError):
        rules.car_partner_share(
            entry_date=DAY, vehicle_id=CAR, partner_id=PARTNER, share=D(0), description="x", source_id=None
        )


def test_buyout_difference_goes_to_the_cars_cost() -> None:
    """SHARIA R-8: bought at 590,000 against 500,000 paid in: Dr 1300 90,000 / Cr 2610."""
    above = rules.car_partner_buyout(
        entry_date=DAY, vehicle_id=CAR, partner_id=PARTNER, difference=D(90000), description="x", source_id=None
    )
    assert _keys(above) == [("VEHICLE_INVENTORY", D(90000), D(0)), ("CAR_PARTNER_BALANCE", D(0), D(90000))]
    below = rules.car_partner_buyout(
        entry_date=DAY, vehicle_id=CAR, partner_id=PARTNER, difference=D(-10000), description="x", source_id=None
    )
    assert _keys(below) == [("CAR_PARTNER_BALANCE", D(10000), D(0)), ("VEHICLE_INVENTORY", D(0), D(10000))]
