"""Exact Decimal arithmetic helpers for financial reconciliation.

Floating-point numbers are explicitly rejected to prevent binary rounding drift.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

_QUANTUM = Decimal("0.01")


def to_decimal(value: str | int | Decimal) -> Decimal:
    """Convert a string, int, or Decimal into a 2-decimal-place Decimal.

    Raises TypeError if a float is passed.
    """
    if isinstance(value, float):
        raise TypeError("float is not allowed for monetary values; pass str, int, or Decimal.")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid monetary value: {value!r}") from exc
    return dec.quantize(_QUANTUM, rounding=ROUND_HALF_UP)


def sum_money(values: Iterable[Decimal]) -> Decimal:
    """Sum Decimal values with exact 2-decimal-place quantization."""
    total = Decimal("0.00")
    for val in values:
        total += val
    return total.quantize(_QUANTUM, rounding=ROUND_HALF_UP)
