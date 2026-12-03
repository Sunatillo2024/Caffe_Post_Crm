"""Money & quantity math — the ONLY place arithmetic happens on financial values.

Rules (BUSINESS_RULES.md §1):
- M1: money is integer minor units (tyiyn; 1 KGS = 100 tyiyn)
- M2: quantities are integer milli-units (1 unit = 1000 milli)
- M3: intermediate math uses Decimal; results rounded HALF_UP once per stored value
- M4: float is forbidden in financial paths
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

#: KGS is 2 decimal places.
CENTS = Decimal("0.01")

#: quantity precision: 1 unit = 1000 milli.
MILLI = Decimal(1000)


def to_decimal(minor: int) -> Decimal:
    """Integer minor units → Decimal major units."""
    return Decimal(minor) * CENTS


def from_decimal(value: Decimal) -> int:
    """Decimal major units → integer minor units (HALF_UP, single rounding)."""
    return int((value / CENTS).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def round_money(value: Decimal) -> int:
    """Round any Decimal amount (in minor units) to an integer, HALF_UP."""
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def line_total(unit_price_minor: int, qty_milli: int) -> int:
    """M5: line_total = round_half_up(price_minor × qty_milli / 1000)."""
    return round_money(Decimal(unit_price_minor) * Decimal(qty_milli) / MILLI)


def percent_of(base_minor: int, percent: Decimal) -> int:
    """Discount amount for `percent` of `base_minor` (HALF_UP)."""
    return round_money(Decimal(base_minor) * percent / Decimal(100))


def weighted_average_cost(
    old_qty_milli: int,
    old_avg_cost_minor: int,
    in_qty_milli: int,
    in_unit_cost_minor: int,
) -> int:
    """New WAC per base unit after a purchase (BUSINESS_RULES §7).

    avg_cost is stored per base unit (minor units). Internal math in Decimal.
    """
    total_qty = old_qty_milli + in_qty_milli
    if total_qty <= 0:
        return in_unit_cost_minor
    # Both quantities are in milli-units, so the ratio is unit-free and the
    # result stays in minor units per base unit.
    total_value = Decimal(old_qty_milli) * Decimal(old_avg_cost_minor) + Decimal(
        in_qty_milli
    ) * Decimal(in_unit_cost_minor)
    return round_money(total_value / Decimal(total_qty))


def qty_units(qty_milli: int) -> Decimal:
    """Milli-units → Decimal units."""
    return Decimal(qty_milli) / MILLI
