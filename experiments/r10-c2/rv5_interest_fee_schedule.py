# 출처: urban_wt experiments/cross-night/interest_fee_schedule.py (커밋 de73325, 브랜치 experiment/cross-night-auto). 읽기 전용 복사본, 내용 변경 없음.
# 합성 시험용으로 만든 정수 단리 계산기다. R10-C2에서는 원문 관측값(잔액·금리·일수)을 넣는 계산 도구로만 쓴다.
"""Generic integer-only simple-interest and upfront-deduction helper.

NOT verified against actual loan agreements or disclosures; synthetic use only.

Computes simple (non-compounding) period interest, a per-period interest
schedule and an upfront-deduction breakdown. It makes no legal or
underwriting judgement and never returns pass/fail, eligibility, default or
covenant flags. Unsupported or unknown values stay None. Standard library
only; no file, network, environment, clock or random access.
"""

from collections.abc import Mapping

__all__ = ["period_interest", "interest_schedule", "upfront_deductions"]

_ROUNDINGS = ("floor", "half_up")


def _check_int(value, name, minimum=0):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int")
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    return value


def _check_optional_int(value, name):
    if value is None:
        return None
    return _check_int(value, name)


def _check_rounding(rounding):
    if not isinstance(rounding, str):
        raise TypeError("rounding must be a str")
    if rounding not in _ROUNDINGS:
        raise ValueError("rounding must be one of 'floor' or 'half_up'")
    return rounding


def period_interest(principal, rate_bps, days, basis, rounding="floor"):
    """Return simple interest as an int.

    NOT verified against actual loan agreements or disclosures; synthetic use only.

    numerator = principal * rate_bps * days; denominator = 10000 * basis.
    "floor" -> numerator // denominator; "half_up" ->
    (2 * numerator + denominator) // (2 * denominator).
    """
    _check_int(principal, "principal")
    _check_int(rate_bps, "rate_bps")
    _check_int(days, "days")
    _check_int(basis, "basis", minimum=1)
    _check_rounding(rounding)
    numerator = principal * rate_bps * days
    denominator = 10000 * basis
    if rounding == "floor":
        return numerator // denominator
    return (2 * numerator + denominator) // (2 * denominator)


def interest_schedule(periods, rate_bps, basis, rounding="floor"):
    """Return a per-period simple-interest schedule as a plain dict.

    NOT verified against actual loan agreements or disclosures; synthetic use only.

    Each period mapping needs "id" (non-empty str), "principal" and "days"
    (int >= 0); optional "rate_bps" overrides the default (None = UNKNOWN).
    An unknown rate yields rate_bps None and interest None; never a guess.
    """
    if isinstance(periods, (str, bytes, bytearray)):
        raise TypeError("periods must be a non-string iterable")
    try:
        iterator = iter(periods)
    except TypeError:
        raise TypeError("periods must be a non-string iterable") from None
    default_rate = _check_optional_int(rate_bps, "rate_bps")
    _check_int(basis, "basis", minimum=1)
    _check_rounding(rounding)

    rows = []
    seen = set()
    for period in iterator:
        if not isinstance(period, Mapping):
            raise TypeError("each period must be a Mapping")
        for key in ("id", "principal", "days"):
            if key not in period:
                raise ValueError(f"period is missing key {key!r}")
        pid = period["id"]
        if not isinstance(pid, str):
            raise TypeError("id must be a str")
        if pid == "":
            raise ValueError("id must be non-empty")
        if pid in seen:
            raise ValueError(f"duplicate id {pid!r}")
        seen.add(pid)
        principal = _check_int(period["principal"], "principal")
        days = _check_int(period["days"], "days")
        if "rate_bps" in period:
            rate = _check_optional_int(period["rate_bps"], "rate_bps")
        else:
            rate = default_rate
        interest = None
        if rate is not None:
            interest = period_interest(principal, rate, days, basis, rounding)
        rows.append(
            {
                "id": pid,
                "principal": principal,
                "days": days,
                "rate_bps": rate,
                "interest": interest,
            }
        )

    known = sum(r["interest"] for r in rows if r["interest"] is not None)
    unknown_count = sum(1 for r in rows if r["interest"] is None)
    return {
        "rows": rows,
        "known_interest_total": known,
        "total_interest": known if unknown_count == 0 else None,
        "unknown_count": unknown_count,
        "basis": basis,
        "rounding": rounding,
    }


def upfront_deductions(principal, fee_bps=0, prepaid_interest=0, interest_reserve=0):
    """Return an upfront-deduction breakdown as a plain dict.

    NOT verified against actual loan agreements or disclosures; synthetic use only.

    fee = principal * fee_bps // 10000 (floor). None components are unknown.
    Issue codes ("UNKNOWN_COMPONENT", "DEDUCTIONS_EXCEED_PRINCIPAL") are
    structural notes only, not judgements.
    """
    _check_int(principal, "principal")
    _check_optional_int(fee_bps, "fee_bps")
    _check_optional_int(prepaid_interest, "prepaid_interest")
    _check_optional_int(interest_reserve, "interest_reserve")

    fee = None if fee_bps is None else principal * fee_bps // 10000
    total = None
    net = None
    issues = []
    if fee is None or prepaid_interest is None or interest_reserve is None:
        issues.append("UNKNOWN_COMPONENT")
    else:
        total = fee + prepaid_interest + interest_reserve
        if total > principal:
            issues.append("DEDUCTIONS_EXCEED_PRINCIPAL")
        else:
            net = principal - total
    return {
        "principal": principal,
        "fee": fee,
        "prepaid_interest": prepaid_interest,
        "interest_reserve": interest_reserve,
        "total_deducted": total,
        "net_disbursed": net,
        "issues": issues,
    }
