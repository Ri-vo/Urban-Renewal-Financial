from copy import deepcopy
from fractions import Fraction

import pytest

from lender_ratio_helper import (
    RATIO_DEFINITIONS,
    lender_ratios,
    maturity_shortfall,
    ratio,
)


def test_ratio_calculates_exact_value_and_floored_basis_points():
    assert ratio(600, 1000) == {
        "value": Fraction(3, 5),
        "bps": 6000,
        "reason": None,
    }
    assert ratio(1, 3) == {
        "value": Fraction(1, 3),
        "bps": 3333,
        "reason": None,
    }
    assert ratio(0, 5) == {"value": Fraction(0, 1), "bps": 0, "reason": None}


def test_ratio_handles_missing_and_zero_denominator():
    assert ratio(5, 0) == {
        "value": None,
        "bps": None,
        "reason": "ZERO_DENOMINATOR",
    }
    assert ratio(None, 5) == {
        "value": None,
        "bps": None,
        "reason": "MISSING_INPUT",
    }
    assert ratio(None, 0) == {
        "value": None,
        "bps": None,
        "reason": "MISSING_INPUT",
    }
    assert ratio(5, None)["reason"] == "MISSING_INPUT"


@pytest.mark.parametrize("value", [True, 1.5, "10"])
def test_ratio_rejects_non_integer_values(value):
    with pytest.raises(TypeError):
        ratio(value, 10)
    with pytest.raises(TypeError):
        ratio(10, value)


def test_ratio_rejects_negative_values():
    with pytest.raises(ValueError):
        ratio(-1, 10)
    with pytest.raises(ValueError):
        ratio(10, -1)


def test_lender_ratios_calculates_all_textbook_ratios():
    result = lender_ratios(
        {
            "loan_amount": 600,
            "collateral_value": 1000,
            "total_project_cost": 800,
            "cash_flow_available": 130,
            "debt_service": 100,
            "debt_to_repay": 700,
            "expected_sales_revenue": 1000,
        }
    )

    assert {name: result[name]["bps"] for name in RATIO_DEFINITIONS} == {
        "ltv": 6000,
        "ltc": 7500,
        "dscr": 13000,
        "breakeven_sales_rate": 7000,
    }
    assert result["missing_inputs"] == []


def test_lender_ratios_reports_missing_fields_in_sorted_order():
    result = lender_ratios({"loan_amount": 600, "collateral_value": 1000})

    assert result["ltv"]["bps"] == 6000
    assert result["ltc"]["reason"] == "MISSING_INPUT"
    assert result["dscr"]["reason"] == "MISSING_INPUT"
    assert result["breakeven_sales_rate"]["reason"] == "MISSING_INPUT"
    assert result["missing_inputs"] == sorted(
        [
            "total_project_cost",
            "cash_flow_available",
            "debt_service",
            "debt_to_repay",
            "expected_sales_revenue",
        ]
    )


def test_lender_ratios_rejects_invalid_mappings_and_keys():
    with pytest.raises(TypeError):
        lender_ratios([("loan_amount", 600)])
    with pytest.raises(ValueError):
        lender_ratios({"ltv_limit": 600})
    with pytest.raises(TypeError):
        lender_ratios({1: 600})


def test_lender_ratios_does_not_mutate_input_or_definitions():
    inputs = {
        "loan_amount": 600,
        "collateral_value": 1000,
        "total_project_cost": 800,
        "cash_flow_available": 130,
        "debt_service": 100,
        "debt_to_repay": 700,
        "expected_sales_revenue": 1000,
    }
    original_inputs = deepcopy(inputs)
    original_definitions = deepcopy(RATIO_DEFINITIONS)

    first = lender_ratios(inputs)
    second = lender_ratios(inputs)

    assert first == second
    assert inputs == original_inputs
    assert RATIO_DEFINITIONS == original_definitions


def test_maturity_shortfall_and_surplus():
    assert maturity_shortfall(1000, 700) == {
        "shortfall": 300,
        "surplus": 0,
        "reason": None,
    }
    assert maturity_shortfall(700, 1000) == {
        "shortfall": 0,
        "surplus": 300,
        "reason": None,
    }
    assert maturity_shortfall(700, 700) == {
        "shortfall": 0,
        "surplus": 0,
        "reason": None,
    }


def test_maturity_shortfall_handles_missing_and_invalid_values():
    assert maturity_shortfall(None, 700) == {
        "shortfall": None,
        "surplus": None,
        "reason": "MISSING_INPUT",
    }
    assert maturity_shortfall(700, None)["reason"] == "MISSING_INPUT"
    with pytest.raises(TypeError):
        maturity_shortfall(True, 700)
    with pytest.raises(TypeError):
        maturity_shortfall(700, 1.5)
    with pytest.raises(ValueError):
        maturity_shortfall(-1, 700)


def test_results_contain_no_verdict_or_threshold_keys():
    result = {
        "ratio": ratio(600, 1000),
        "lender_ratios": lender_ratios({"loan_amount": 600}),
        "maturity_shortfall": maturity_shortfall(1000, 700),
    }
    forbidden = ("pass", "ok", "eligible", "breach", "limit", "threshold")

    def assert_safe_keys(value):
        if isinstance(value, dict):
            for key, nested in value.items():
                assert not any(token in key.lower() for token in forbidden)
                assert_safe_keys(nested)
        elif isinstance(value, list):
            for nested in value:
                assert_safe_keys(nested)

    assert_safe_keys(result)
