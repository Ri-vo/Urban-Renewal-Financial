"""Tests for repayment_waterfall using obviously synthetic numbers only."""

import copy

import pytest

from repayment_waterfall import allocate_waterfall


def _paid(result):
    return {a["id"]: a["paid"] for a in result["allocations"]}


def test_sequential_then_pro_rata():
    r = allocate_waterfall(1000, {"A": 600, "B": 300, "C": 300}, [["A"], ["B", "C"]])
    assert _paid(r) == {"A": 600, "B": 200, "C": 200}
    assert [a["shortfall"] for a in r["allocations"]] == [0, 100, 100]
    assert [a["level"] for a in r["allocations"]] == [0, 1, 1]
    assert r["total_due"] == 1200
    assert r["total_paid"] == 1000
    assert r["residual"] == 0


def test_tie_broken_by_listing_order():
    r = allocate_waterfall(10, {"X": 7, "Y": 7, "Z": 7}, [["X", "Y", "Z"]])
    assert _paid(r) == {"X": 4, "Y": 3, "Z": 3}
    assert r["residual"] == 0


def test_largest_remainder_order():
    r = allocate_waterfall(5, {"A": 1, "B": 2, "C": 4}, [["A", "B", "C"]])
    assert _paid(r) == {"A": 1, "B": 1, "C": 3}


def test_surplus_cash_becomes_residual():
    r = allocate_waterfall(10, {"P": 1, "Q": 2}, [["P", "Q"]])
    assert _paid(r) == {"P": 1, "Q": 2}
    assert r["residual"] == 7
    assert r["total_paid"] == 3


def test_zero_available():
    r = allocate_waterfall(0, {"A": 5, "B": 4}, [["A"], ["B"]])
    assert _paid(r) == {"A": 0, "B": 0}
    assert r["residual"] == 0
    assert [a["shortfall"] for a in r["allocations"]] == [5, 4]


def test_zero_due_member():
    r = allocate_waterfall(4, {"A": 0, "B": 6}, [["A", "B"]])
    assert _paid(r) == {"A": 0, "B": 4}
    assert [a["shortfall"] for a in r["allocations"]] == [0, 2]


def test_later_level_gets_nothing_after_short_level():
    r = allocate_waterfall(5, {"A": 10, "B": 3}, [["A"], ["B"]])
    assert _paid(r) == {"A": 5, "B": 0}
    assert r["residual"] == 0


def test_listing_order_preserved():
    r = allocate_waterfall(100, {"A": 1, "B": 2, "C": 3}, [["C"], ["A", "B"]])
    assert [a["id"] for a in r["allocations"]] == ["C", "A", "B"]


@pytest.mark.parametrize("bad", [True, 1.5, "10", None])
def test_available_type_errors(bad):
    with pytest.raises(TypeError):
        allocate_waterfall(bad, {"A": 1}, [["A"]])


def test_due_type_errors():
    with pytest.raises(TypeError):
        allocate_waterfall(10, {"A": True}, [["A"]])
    with pytest.raises(TypeError):
        allocate_waterfall(10, {"A": 1.0}, [["A"]])


def test_priority_and_level_type_errors():
    with pytest.raises(TypeError):
        allocate_waterfall(10, {"A": 1, "B": 1}, "AB")
    with pytest.raises(TypeError):
        allocate_waterfall(10, {"A": 1}, [b"A"])
    with pytest.raises(TypeError):
        allocate_waterfall(10, {"A": 1}, [5])


def test_dues_not_mapping():
    with pytest.raises(TypeError):
        allocate_waterfall(10, [("A", 1)], [["A"]])


def test_negative_amounts():
    with pytest.raises(ValueError):
        allocate_waterfall(-1, {"A": 1}, [["A"]])
    with pytest.raises(ValueError):
        allocate_waterfall(10, {"A": -1}, [["A"]])


def test_id_set_mismatches():
    with pytest.raises(ValueError):
        allocate_waterfall(10, {"A": 1, "B": 1}, [["A"]])  # missing
    with pytest.raises(ValueError):
        allocate_waterfall(10, {"A": 1}, [["A"], ["A"]])  # duplicate
    with pytest.raises(ValueError):
        allocate_waterfall(10, {"A": 1}, [["A", "A"]])  # duplicate in level
    with pytest.raises(ValueError):
        allocate_waterfall(10, {"A": 1}, [["A", "Q"]])  # unknown


def test_empty_level_and_empty_key():
    with pytest.raises(ValueError):
        allocate_waterfall(10, {"A": 1}, [["A"], []])
    with pytest.raises(ValueError):
        allocate_waterfall(10, {"": 1}, [[""]])


def test_inputs_not_mutated_and_deterministic():
    dues = {"A": 600, "B": 300, "C": 300}
    priority = [["A"], ["B", "C"]]
    dues_copy = copy.deepcopy(dues)
    priority_copy = copy.deepcopy(priority)
    r1 = allocate_waterfall(1000, dues, priority)
    r2 = allocate_waterfall(1000, dues, priority)
    assert dues == dues_copy
    assert priority == priority_copy
    assert r1 == r2
