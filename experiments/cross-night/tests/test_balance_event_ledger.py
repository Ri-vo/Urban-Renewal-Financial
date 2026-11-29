import pytest

from balance_event_ledger import DEFAULT_KINDS, reconcile_ledger


def test_replays_ordered_events_and_matches_observed_balances():
    result = reconcile_ledger(
        1000,
        [
            {"seq": 1, "kind": "draw", "delta": 500, "observed_balance": 1500},
            {"seq": 2, "kind": "repay", "delta": -300, "observed_balance": 1200},
            {
                "seq": 3,
                "kind": "capitalized_interest",
                "delta": 20,
                "observed_balance": 1220,
            },
        ],
    )

    assert result == {
        "rows": [
            {
                "seq": 1,
                "kind": "draw",
                "delta": 500,
                "expected_balance": 1500,
                "observed_balance": 1500,
                "difference": 0,
            },
            {
                "seq": 2,
                "kind": "repay",
                "delta": -300,
                "expected_balance": 1200,
                "observed_balance": 1200,
                "difference": 0,
            },
            {
                "seq": 3,
                "kind": "capitalized_interest",
                "delta": 20,
                "expected_balance": 1220,
                "observed_balance": 1220,
                "difference": 0,
            },
        ],
        "closing_expected": 1220,
        "issues": [],
        "unchecked_count": 0,
    }


def test_mismatch_uses_tolerance_boundary():
    event = [{"seq": 1, "kind": "draw", "delta": 20, "observed_balance": 25}]

    outside_tolerance = reconcile_ledger(0, event)
    at_tolerance = reconcile_ledger(0, event, tolerance=5)

    assert outside_tolerance["rows"][0]["difference"] == 5
    assert outside_tolerance["issues"] == [{"seq": 1, "code": "OBSERVED_MISMATCH"}]
    assert at_tolerance["issues"] == []


def test_missing_observed_balance_is_unchecked():
    result = reconcile_ledger(100, [{"seq": 7, "kind": "adjustment", "delta": -10}])

    assert result["rows"] == [
        {
            "seq": 7,
            "kind": "adjustment",
            "delta": -10,
            "expected_balance": 90,
            "observed_balance": None,
            "difference": None,
        }
    ]
    assert result["unchecked_count"] == 1
    assert result["issues"] == []


def test_negative_observed_balance_is_reported_after_mismatch():
    result = reconcile_ledger(
        5,
        [{"seq": 1, "kind": "draw", "delta": 0, "observed_balance": -2}],
    )

    assert result["issues"] == [
        {"seq": 1, "code": "OBSERVED_MISMATCH"},
        {"seq": 1, "code": "NEGATIVE_OBSERVED_BALANCE"},
    ]


def test_negative_expected_balance_is_reported_without_resetting_from_observed():
    result = reconcile_ledger(
        30,
        [
            {"seq": 1, "kind": "repay", "delta": -50, "observed_balance": 40},
            {"seq": 2, "kind": "draw", "delta": 5, "observed_balance": 5},
        ],
    )

    assert [row["expected_balance"] for row in result["rows"]] == [-20, -15]
    assert result["closing_expected"] == -15
    assert result["issues"] == [
        {"seq": 1, "code": "NEGATIVE_EXPECTED_BALANCE"},
        {"seq": 1, "code": "OBSERVED_MISMATCH"},
        {"seq": 2, "code": "NEGATIVE_EXPECTED_BALANCE"},
        {"seq": 2, "code": "OBSERVED_MISMATCH"},
    ]


def test_duplicate_and_decreasing_sequences_are_reported():
    result = reconcile_ledger(
        10,
        [
            {"seq": 1, "kind": "draw", "delta": 0},
            {"seq": 1, "kind": "draw", "delta": 0},
            {"seq": 3, "kind": "draw", "delta": 0},
            {"seq": 2, "kind": "draw", "delta": 0},
        ],
    )

    assert result["issues"] == [
        {"seq": 1, "code": "DUPLICATE_SEQ"},
        {"seq": 1, "code": "SEQ_NOT_INCREASING"},
        {"seq": 2, "code": "SEQ_NOT_INCREASING"},
    ]


def test_unknown_kind_and_custom_allowed_kinds():
    events = [
        {"seq": 1, "kind": "mystery", "delta": 3},
        {"seq": 2, "kind": "mystery", "delta": -1},
    ]

    default_result = reconcile_ledger(10, events)
    custom_result = reconcile_ledger(10, events, allowed_kinds={"mystery"})

    assert DEFAULT_KINDS == frozenset(
        {
            "draw",
            "repay",
            "capitalized_interest",
            "refinance_in",
            "refinance_out",
            "extension",
            "adjustment",
        }
    )
    assert default_result["issues"] == [
        {"seq": 1, "code": "UNKNOWN_KIND"},
        {"seq": 2, "code": "UNKNOWN_KIND"},
    ]
    assert custom_result["issues"] == []
    assert custom_result["closing_expected"] == 12


def test_empty_events_preserve_opening_balance():
    result = reconcile_ledger(456, [])

    assert result == {
        "rows": [],
        "closing_expected": 456,
        "issues": [],
        "unchecked_count": 0,
    }


@pytest.mark.parametrize("allowed_kinds", ["draw", b"draw"])
def test_string_allowed_kinds_are_rejected(allowed_kinds):
    with pytest.raises(TypeError):
        reconcile_ledger(0, [], allowed_kinds=allowed_kinds)


def test_float_delta_is_rejected():
    with pytest.raises(TypeError):
        reconcile_ledger(0, [{"seq": 1, "kind": "draw", "delta": 1.0}])


def test_boolean_sequence_is_rejected():
    with pytest.raises(TypeError):
        reconcile_ledger(0, [{"seq": True, "kind": "draw", "delta": 1}])


def test_string_events_are_rejected():
    with pytest.raises(TypeError):
        reconcile_ledger(0, "abc")


def test_negative_opening_balance_is_rejected():
    with pytest.raises(ValueError):
        reconcile_ledger(-1, [])


def test_missing_delta_is_rejected():
    with pytest.raises(ValueError):
        reconcile_ledger(0, [{"seq": 1, "kind": "draw"}])


def test_empty_allowed_kinds_are_rejected():
    with pytest.raises(ValueError):
        reconcile_ledger(0, [], allowed_kinds=[])
