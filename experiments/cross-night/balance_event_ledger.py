"""Generic helper for reconciling a balance-event ledger.

This helper is synthetic-test-only and is NOT verified against actual
agreements or disclosures. It makes no legal, default, or underwriting
judgement. Its functions are pure, perform no I/O, and make no current-time
calls.
"""

from collections.abc import Iterable, Mapping


DEFAULT_KINDS = frozenset(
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

_MISSING = object()


def _require_integer(value, name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("{} must be an integer".format(name))


def reconcile_ledger(opening_balance, events, allowed_kinds=DEFAULT_KINDS, tolerance=0):
    """Replay synthetic balance events and report structural mismatches only."""
    _require_integer(opening_balance, "opening_balance")
    _require_integer(tolerance, "tolerance")
    if opening_balance < 0:
        raise ValueError("opening_balance must be non-negative")
    if tolerance < 0:
        raise ValueError("tolerance must be non-negative")

    if isinstance(allowed_kinds, (str, bytes)):
        raise TypeError("allowed_kinds must be a non-string iterable of strings")
    if not isinstance(allowed_kinds, Iterable):
        raise TypeError("allowed_kinds must be iterable")
    kinds = set()
    for kind in allowed_kinds:
        if not isinstance(kind, str):
            raise TypeError("allowed_kinds members must be strings")
        kinds.add(kind)
    if not kinds:
        raise ValueError("allowed_kinds must not be empty")

    if isinstance(events, (str, bytes)):
        raise TypeError("events must be a non-string iterable of mappings")
    try:
        event_iterator = iter(events)
    except TypeError:
        raise TypeError("events must be iterable") from None

    rows = []
    issues = []
    expected_balance = opening_balance
    unchecked_count = 0
    seen_sequences = set()
    previous_sequence = None

    for event in event_iterator:
        if not isinstance(event, Mapping):
            raise TypeError("each event must be a mapping")

        seq = event.get("seq", _MISSING)
        kind = event.get("kind", _MISSING)
        delta = event.get("delta", _MISSING)
        if seq is _MISSING or kind is _MISSING or delta is _MISSING:
            raise ValueError("each event must include seq, kind, and delta")

        _require_integer(seq, "seq")
        if not isinstance(kind, str):
            raise TypeError("kind must be a string")
        _require_integer(delta, "delta")

        observed_balance = event.get("observed_balance")
        if observed_balance is not None:
            _require_integer(observed_balance, "observed_balance")

        expected_balance += delta
        difference = (
            None
            if observed_balance is None
            else observed_balance - expected_balance
        )
        rows.append(
            {
                "seq": seq,
                "kind": kind,
                "delta": delta,
                "expected_balance": expected_balance,
                "observed_balance": observed_balance,
                "difference": difference,
            }
        )

        codes = []
        if kind not in kinds:
            codes.append("UNKNOWN_KIND")
        if seq in seen_sequences:
            codes.append("DUPLICATE_SEQ")
        if previous_sequence is not None and seq <= previous_sequence:
            codes.append("SEQ_NOT_INCREASING")
        if expected_balance < 0:
            codes.append("NEGATIVE_EXPECTED_BALANCE")
        if difference is not None and abs(difference) > tolerance:
            codes.append("OBSERVED_MISMATCH")
        if observed_balance is not None and observed_balance < 0:
            codes.append("NEGATIVE_OBSERVED_BALANCE")
        issues.extend({"seq": seq, "code": code} for code in codes)

        if observed_balance is None:
            unchecked_count += 1
        seen_sequences.add(seq)
        previous_sequence = seq

    return {
        "rows": rows,
        "closing_expected": expected_balance,
        "issues": issues,
        "unchecked_count": unchecked_count,
    }
