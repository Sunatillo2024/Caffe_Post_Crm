"""Money & quantity math (BUSINESS_RULES M1–M6)."""

from __future__ import annotations

from decimal import Decimal

from app.core.money import (
    from_decimal,
    line_total,
    percent_of,
    qty_units,
    round_money,
    to_decimal,
    weighted_average_cost,
)


def test_minor_major_round_trip():
    assert to_decimal(1250) == Decimal("12.50")
    assert from_decimal(Decimal("12.50")) == 1250
    assert from_decimal(Decimal("12.505")) == 1251  # 1250.5 → HALF_UP
    assert from_decimal(Decimal("12.515")) == 1252


def test_line_total_half_up():
    assert line_total(1000, 1500) == 1500
    assert line_total(123, 1500) == 185  # 184.5 → HALF_UP
    assert line_total(100, 1) == 0  # 0.1 → 0
    assert line_total(999, 1) == 1  # 0.999 → 1
    assert line_total(1, 500) == 1  # 0.5 → 1


def test_percent_discount_half_up():
    assert percent_of(10000, Decimal(10)) == 1000
    assert percent_of(999, Decimal(5)) == 50  # 49.95 → 50
    assert percent_of(0, Decimal(50)) == 0


def test_weighted_average_cost():
    assert weighted_average_cost(1000, 100, 1000, 200) == 150
    assert weighted_average_cost(1500, 120, 500, 300) == 165
    # opening an empty stock level takes the incoming cost unchanged
    assert weighted_average_cost(0, 0, 2000, 350) == 350


def test_qty_units_and_rounding_helpers():
    assert qty_units(1500) == Decimal("1.5")
    assert round_money(Decimal("10.4")) == 10
    assert round_money(Decimal("10.5")) == 11


def test_financial_helpers_return_exact_integers():
    for value in (line_total(333, 333), percent_of(777, Decimal("12.5"))):
        assert isinstance(value, int)
