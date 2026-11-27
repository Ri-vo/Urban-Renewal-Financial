# 출처: urban_wt experiments/cross-night/repayment_waterfall.py (커밋 7bba1ba, 브랜치 experiment/cross-night-auto). 읽기 전용 복사본, 내용 변경 없음.
# 합성 시험 전용 도구다. 실제 약정 검증에 쓰지 않는다(R10-C1에서는 synthetic_scenarios에만 사용).
"""Generic repayment-waterfall helper (synthetic-test-only).

This is a generic helper. It is tested only with obviously synthetic numbers
and is NOT verified against actual loan agreements or disclosures. It makes no
legal or underwriting judgement and never returns pass/fail, eligibility or
default flags.

Pure functions only: no I/O, no network, no current-time calls. Inputs are
never mutated, and the same input always produces the same output.

Cash is allocated by caller-supplied priority levels: levels are paid
sequentially, and within a level cash is split pro rata by amount due using
integer arithmetic only (largest-remainder method, ties broken by listing
order within the level).
"""

from collections.abc import Mapping

__all__ = ["allocate_waterfall"]


def _check_amount(value, name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int")
    if value < 0:
        raise ValueError(f"{name} must be >= 0")


def _as_list(obj, name):
    if isinstance(obj, (str, bytes, bytearray)):
        raise TypeError(f"{name} must be a non-string iterable")
    try:
        return list(obj)
    except TypeError:
        raise TypeError(f"{name} must be an iterable") from None


def _split_level(cash, dues):
    """Return list of paid amounts for one level whose total due exceeds cash."""
    level_due = sum(dues)
    paid = [cash * d // level_due for d in dues]
    remainders = [cash * d % level_due for d in dues]
    leftover = cash - sum(paid)
    order = sorted(range(len(dues)), key=lambda i: (-remainders[i], i))
    for i in order[:leftover]:
        paid[i] += 1
    return paid


def allocate_waterfall(available, dues, priority):
    """Allocate ``available`` cash across tranches by priority levels.

    NOT verified against actual loan agreements or disclosures; synthetic use
    only. Returns a dict with ``allocations`` (in priority listing order, each
    ``{"id", "level", "due", "paid", "shortfall"}``), ``total_due``,
    ``total_paid`` and ``residual``.
    """
    _check_amount(available, "available")
    if not isinstance(dues, Mapping):
        raise TypeError("dues must be a Mapping")
    for key, value in dues.items():
        if not isinstance(key, str):
            raise TypeError("dues keys must be str")
        if key == "":
            raise ValueError("dues keys must be non-empty")
        _check_amount(value, f"due for {key!r}")

    levels = []
    for level in _as_list(priority, "priority"):
        members = _as_list(level, "level")
        if not members:
            raise ValueError("each level must be non-empty")
        for tid in members:
            if not isinstance(tid, str):
                raise TypeError("tranche ids in priority must be str")
        levels.append(members)

    seen = set()
    for members in levels:
        for tid in members:
            if tid in seen:
                raise ValueError(f"duplicate id in priority: {tid!r}")
            if tid not in dues:
                raise ValueError(f"unknown id in priority: {tid!r}")
            seen.add(tid)
    missing = [k for k in dues if k not in seen]
    if missing:
        raise ValueError(f"ids missing from priority: {missing!r}")

    cash = available
    allocations = []
    for idx, members in enumerate(levels):
        member_dues = [dues[t] for t in members]
        level_due = sum(member_dues)
        if cash >= level_due:
            paid = list(member_dues)
            cash -= level_due
        else:
            paid = _split_level(cash, member_dues)
            cash = 0
        for tid, due, p in zip(members, member_dues, paid):
            allocations.append(
                {"id": tid, "level": idx, "due": due, "paid": p,
                 "shortfall": due - p}
            )

    total_due = sum(a["due"] for a in allocations)
    total_paid = sum(a["paid"] for a in allocations)
    return {
        "allocations": allocations,
        "total_due": total_due,
        "total_paid": total_paid,
        "residual": available - total_paid,
    }
