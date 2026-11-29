"""Textbook definitions; NOT verified against actual loan agreements or disclosures; synthetic use only; no thresholds or verdicts."""

from collections.abc import Mapping
from fractions import Fraction

__all__ = ["ratio", "lender_ratios", "maturity_shortfall", "RATIO_DEFINITIONS"]

RATIO_DEFINITIONS = {
    "ltv": ("loan_amount", "collateral_value"),
    "ltc": ("loan_amount", "total_project_cost"),
    "dscr": ("cash_flow_available", "debt_service"),
    "breakeven_sales_rate": ("debt_to_repay", "expected_sales_revenue"),
}


def _validate_amount(value):
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("amount must be an integer or None")
    if value < 0:
        raise ValueError("amount must be non-negative")


def ratio(numerator, denominator):
    """Textbook definitions; NOT verified against actual loan agreements or disclosures; synthetic use only; no thresholds or verdicts."""
    _validate_amount(numerator)
    _validate_amount(denominator)

    if numerator is None or denominator is None:
        return {"value": None, "bps": None, "reason": "MISSING_INPUT"}
    if denominator == 0:
        return {"value": None, "bps": None, "reason": "ZERO_DENOMINATOR"}
    return {
        "value": Fraction(numerator, denominator),
        "bps": numerator * 10000 // denominator,
        "reason": None,
    }


def lender_ratios(inputs):
    """Textbook definitions; NOT verified against actual loan agreements or disclosures; synthetic use only; no thresholds or verdicts."""
    if not isinstance(inputs, Mapping):
        raise TypeError("inputs must be a Mapping")

    valid_keys = {
        key
        for numerator_key, denominator_key in RATIO_DEFINITIONS.values()
        for key in (numerator_key, denominator_key)
    }
    for key in inputs:
        if not isinstance(key, str):
            raise TypeError("input keys must be strings")
        if key not in valid_keys:
            raise ValueError("unknown input key")

    results = {
        name: ratio(inputs.get(numerator_key), inputs.get(denominator_key))
        for name, (numerator_key, denominator_key) in RATIO_DEFINITIONS.items()
    }
    missing_inputs = sorted(
        key for key in valid_keys if key not in inputs or inputs.get(key) is None
    )
    results["missing_inputs"] = missing_inputs
    return results


def maturity_shortfall(outstanding_at_maturity, cash_available_at_maturity):
    """Textbook definitions; NOT verified against actual loan agreements or disclosures; synthetic use only; no thresholds or verdicts."""
    _validate_amount(outstanding_at_maturity)
    _validate_amount(cash_available_at_maturity)

    if outstanding_at_maturity is None or cash_available_at_maturity is None:
        return {
            "shortfall": None,
            "surplus": None,
            "reason": "MISSING_INPUT",
        }

    return {
        "shortfall": max(0, outstanding_at_maturity - cash_available_at_maturity),
        "surplus": max(0, cash_available_at_maturity - outstanding_at_maturity),
        "reason": None,
    }
