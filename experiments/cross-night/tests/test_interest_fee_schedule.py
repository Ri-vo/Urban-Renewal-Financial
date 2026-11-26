"""Tests for interest_fee_schedule (synthetic numbers only).

NOT verified against actual loan agreements or disclosures; synthetic use only.
"""

import copy

import pytest

from interest_fee_schedule import (
    interest_schedule,
    period_interest,
    upfront_deductions,
)


def test_period_interest_basic():
    assert period_interest(1_000_000, 1000, 365, 365) == 100000
    assert period_interest(1_000_000, 1000, 30, 360) == 8333


def test_period_interest_floor_vs_half_up():
    # 1_000_000 * 1000 bps * 1 day, basis 365:
    # numerator = 1_000_000_000; denominator = 10000 * 365 = 3_650_000
    # exact = 273.97... -> floor 273
    # half_up = (2_000_000_000 + 3_650_000) // 7_300_000 = 274
    assert period_interest(1_000_000, 1000, 1, 365, "floor") == 273
    assert period_interest(1_000_000, 1000, 1, 365, "half_up") == 274


def test_period_interest_zero_inputs():
    assert period_interest(0, 1000, 30, 365) == 0
    assert period_interest(1_000_000, 1000, 0, 365) == 0
    assert period_interest(1_000_000, 0, 30, 365) == 0


@pytest.mark.parametrize("bad", [True, 1.5, "10", None])
@pytest.mark.parametrize("which", ["principal", "days", "basis"])
def test_period_interest_type_errors(bad, which):
    args = {"principal": 1_000_000, "days": 30, "basis": 365}
    args[which] = bad
    with pytest.raises(TypeError):
        period_interest(args["principal"], 1000, args["days"], args["basis"])


def test_period_interest_rounding_and_value_errors():
    with pytest.raises(TypeError):
        period_interest(1_000_000, 1000, 30, 365, rounding=1)
    with pytest.raises(ValueError):
        period_interest(1_000_000, 1000, 30, 365, rounding="ceil")
    with pytest.raises(ValueError):
        period_interest(1_000_000, 1000, 30, 0)
    with pytest.raises(ValueError):
        period_interest(-1, 1000, 30, 365)
    with pytest.raises(ValueError):
        period_interest(1_000_000, -1, 30, 365)
    with pytest.raises(ValueError):
        period_interest(1_000_000, 1000, -1, 365)
    with pytest.raises(ValueError):
        period_interest(1_000_000, 1000, 30, -365)


def test_schedule_default_rate_and_order():
    periods = [
        {"id": "P2", "principal": 1_000_000, "days": 365},
        {"id": "P1", "principal": 2_000_000, "days": 365},
    ]
    result = interest_schedule(periods, 1000, 365)
    assert [r["id"] for r in result["rows"]] == ["P2", "P1"]
    assert [r["interest"] for r in result["rows"]] == [100000, 200000]
    assert result["known_interest_total"] == 300000
    assert result["total_interest"] == 300000
    assert result["unknown_count"] == 0
    assert result["basis"] == 365
    assert result["rounding"] == "floor"


def test_schedule_override_and_unknown_rate():
    periods = [
        {"id": "P1", "principal": 1_000_000, "days": 365},
        {"id": "P2", "principal": 1_000_000, "days": 365, "rate_bps": 500},
        {"id": "P3", "principal": 1_000_000, "days": 365, "rate_bps": None},
    ]
    result = interest_schedule(periods, 1000, 365)
    rows = result["rows"]
    assert rows[1]["rate_bps"] == 500
    assert rows[1]["interest"] == 50000
    assert rows[2]["rate_bps"] is None
    assert rows[2]["interest"] is None
    assert result["known_interest_total"] == 150000
    assert result["total_interest"] is None
    assert result["unknown_count"] == 1


def test_schedule_default_rate_none():
    periods = [
        {"id": "P1", "principal": 1_000_000, "days": 30},
        {"id": "P2", "principal": 1_000_000, "days": 30},
    ]
    result = interest_schedule(periods, None, 365)
    assert all(r["interest"] is None and r["rate_bps"] is None for r in result["rows"])
    assert result["known_interest_total"] == 0
    assert result["total_interest"] is None
    assert result["unknown_count"] == 2


def test_schedule_empty():
    result = interest_schedule([], 1000, 365)
    assert result["rows"] == []
    assert result["known_interest_total"] == 0
    assert result["total_interest"] == 0
    assert result["unknown_count"] == 0


def test_schedule_half_up_rounding_per_row():
    periods = [{"id": "P1", "principal": 1_000_000, "days": 1}]
    result = interest_schedule(periods, 1000, 365, "half_up")
    assert result["rows"][0]["interest"] == 274
    assert result["rounding"] == "half_up"


def test_schedule_type_errors():
    good = {"id": "P1", "principal": 1_000_000, "days": 30}
    for bad in ("abc", b"abc", bytearray(b"abc"), {"id": "P1"}, 5, None):
        with pytest.raises(TypeError):
            interest_schedule(bad, 1000, 365)
    with pytest.raises(TypeError):
        interest_schedule([good, 7], 1000, 365)
    with pytest.raises(TypeError):
        interest_schedule([dict(good, principal=True)], 1000, 365)


def test_schedule_value_errors():
    good = {"id": "P1", "principal": 1_000_000, "days": 30}
    with pytest.raises(ValueError):
        interest_schedule([{"id": "P1", "principal": 1_000_000}], 1000, 365)
    with pytest.raises(ValueError):
        interest_schedule([good, dict(good)], 1000, 365)
    with pytest.raises(ValueError):
        interest_schedule([dict(good, id="")], 1000, 365)
    with pytest.raises(ValueError):
        interest_schedule([dict(good, principal=-1)], 1000, 365)
    with pytest.raises(ValueError):
        interest_schedule([good], 1000, 0)
    with pytest.raises(ValueError):
        interest_schedule([good], 1000, 365, "ceil")


def test_upfront_deductions_normal():
    result = upfront_deductions(1_000_000, 100, 50_000, 30_000)
    assert result["fee"] == 10000
    assert result["total_deducted"] == 90000
    assert result["net_disbursed"] == 910000
    assert result["issues"] == []


def test_upfront_deductions_fee_floor():
    assert upfront_deductions(999, 100)["fee"] == 9


def test_upfront_deductions_exceed_principal():
    result = upfront_deductions(1_000, 0, 800, 300)
    assert result["total_deducted"] == 1100
    assert result["net_disbursed"] is None
    assert result["issues"] == ["DEDUCTIONS_EXCEED_PRINCIPAL"]
    equal = upfront_deductions(1_000, 0, 700, 300)
    assert equal["net_disbursed"] == 0
    assert equal["issues"] == []


@pytest.mark.parametrize(
    "kwargs",
    [
        {"fee_bps": None},
        {"prepaid_interest": None},
        {"interest_reserve": None},
    ],
)
def test_upfront_deductions_unknown_component(kwargs):
    result = upfront_deductions(1_000_000, **kwargs)
    assert result["total_deducted"] is None
    assert result["net_disbursed"] is None
    assert "UNKNOWN_COMPONENT" in result["issues"]


def test_upfront_deductions_validation():
    with pytest.raises(TypeError):
        upfront_deductions(True)
    with pytest.raises(TypeError):
        upfront_deductions(1_000, fee_bps=1.5)
    with pytest.raises(ValueError):
        upfront_deductions(-1)
    with pytest.raises(ValueError):
        upfront_deductions(1_000, prepaid_interest=-5)


def test_determinism_and_no_mutation():
    periods = [
        {"id": "P1", "principal": 1_000_000, "days": 30},
        {"id": "P2", "principal": 500_000, "days": 31, "rate_bps": None},
    ]
    original = copy.deepcopy(periods)
    first = interest_schedule(periods, 1000, 365)
    second = interest_schedule(periods, 1000, 365)
    assert first == second
    assert periods == original
    assert upfront_deductions(1_000_000, 100, 5, 6) == upfront_deductions(
        1_000_000, 100, 5, 6
    )


def test_no_verdict_keys():
    results = [
        interest_schedule(
            [{"id": "P1", "principal": 1_000_000, "days": 30}], 1000, 365
        ),
        upfront_deductions(1_000_000, 100, 50_000, 30_000),
    ]
    results.append(results[0]["rows"][0])
    for result in results:
        for key in result:
            lowered = key.lower()
            for word in ("pass", "ok", "eligible", "breach", "default"):
                assert word not in lowered
