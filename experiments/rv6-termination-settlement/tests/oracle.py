"""Synthetic project/SPC cash-account reference, used only by RV6 tests."""

from collections import Counter
from datetime import date
from hashlib import sha256
import json


FINANCING_KINDS = {"draw", "principal"}
CASH_KIND = {
    "draw": 1, "principal": -1, "holding": -1, "interest": -1,
    "disposal": 1, "work": -1, "refund": -1, "recovery": 1,
    "cancellation": -1, "damage": -1, "guarantee_payment": -1,
}


def snapshot(scenario):
    payload = json.dumps(scenario, sort_keys=True, separators=(",", ":"))
    return {"id": sha256(payload.encode()).hexdigest(), "inputs": json.loads(payload)}


def settle(run, current_id):
    if run["id"] != current_id or snapshot(run["inputs"])["id"] != run["id"]:
        return {"status": "stale", "closing_cash": None}

    scenario = run["inputs"]
    events = scenario["events"]
    occurrences = Counter(event["obligation"] for event in events)
    duplicates = sorted(key for key, count in occurrences.items() if count > 1)
    if duplicates:
        return {"status": "blocked_duplicate", "duplicates": duplicates, "closing_cash": None}

    cash = scenario["opening_cash"]
    debt = dict(scenario["opening_debt"])
    status = "assumption-only"
    gap = 0 if cash is not None else None
    first_gap = None
    balances = []
    totals = Counter()
    unknown = ["opening_cash"] if cash is None else []
    current_events = [event for event in events if scenario["as_of"] <= event["date"] <= scenario["through"]]
    for event in sorted(current_events, key=lambda item: item["date"]):
        kind, amount = event["kind"], event["amount"]
        if amount is None:
            unknown.append(event["obligation"])
            cash = None
            if kind in FINANCING_KINDS:
                debt[event["facility"]] = None
        else:
            movement = amount * CASH_KIND[kind]
            totals[kind] += amount
            if kind in FINANCING_KINDS:
                facility = event["facility"]
                if debt[facility] is not None:
                    debt[facility] += movement
                    if debt[facility] < 0:
                        raise ValueError(f"principal exceeds outstanding debt: {facility}")
            if cash is not None:
                cash += movement
                if cash < 0:
                    first_gap = first_gap or event["date"]
                    gap = max(gap, -cash)
        balances.append({"date": event["date"], "cash": cash, "debt": dict(debt)})

    if unknown:
        status = "evidence-blocked"
    elif scenario["missing_coverage"]:
        status = "partial"
    return {
        "status": status,
        "closing_cash": cash if status == "assumption-only" else None,
        "first_shortfall": first_gap,
        "peak_shortfall": gap if status == "assumption-only" else None,
        "closing_debt": debt,
        "facility_limits": scenario.get("facility_limits", {}),
        "paid_before_as_of": sum(
            event["amount"] for event in events
            if event["date"] < scenario["as_of"] and CASH_KIND[event["kind"]] < 0
        ),
        "known_paid_or_received": dict(totals),
        "unknown": unknown,
        "missing_coverage": scenario["missing_coverage"],
        "account_path": balances,
        "financing_stage": scenario["financing_stage"],
        "construction_stage": scenario["construction_stage"],
    }


def run_scenario(scenario):
    run = snapshot(scenario)
    return settle(run, run["id"])


def construction_payable(records):
    earned = records["certified_earned"]
    paid = records["progress_paid"]
    offset = records["applied_offset"]
    advance = records["advance_paid"]
    damages = records["settled_damages"]
    unpaid = None if None in (earned, paid, offset) else earned - paid - offset
    return {
        "advance_paid": advance, "applied_offset": offset, "earned": earned,
        "progress_paid": paid, "damages": damages, "unpaid_work": unpaid,
        "unapplied_advance": None if None in (advance, offset) else advance - offset,
        "construction_cash_due": None if None in (unpaid, damages) else unpaid + damages,
    }


def investor_recovery(residual, priority, claim):
    if None in (residual, priority, claim):
        return None
    return min(claim, max(0, residual - sum(priority)))


def liability_view(account, exposure):
    paid = account["known_paid_or_received"]
    return {
        "buyer_refund": paid.get("refund", 0),
        "lender_outstanding": sum(account["closing_debt"].values()),
        "guarantee_contingent_limit": exposure["limit"],
        "guarantee_cash_paid": paid.get("guarantee_payment") if exposure["enforced"] else None,
        "combined_credit_exposure": None,
        "operating_work_paid": paid.get("work"),
        "operating_loss": None,
        "investor_recovery": None,
        "investor_loss": None,
    }


def hold_disposal(scenario):
    account = run_scenario(scenario)
    receipt = next(event for event in scenario["events"] if event["kind"] == "disposal")
    elapsed = date.fromisoformat(receipt["date"]) - date.fromisoformat(scenario["as_of"])
    amounts = account["known_paid_or_received"]
    return {
        "receipt_date": receipt["date"], "hold_days": elapsed.days,
        "holding_cost": amounts["holding"], "remaining_financing_cost": amounts["interest"],
        "principal_repaid": amounts["principal"], "closing_cash": account["closing_cash"],
        "first_shortfall": account["first_shortfall"], "delta_npv": None,
    }


def compare(runs):
    supported = all(result["status"] == "assumption-only" for result in runs.values())
    amounts = {name: result["closing_cash"] for name, result in runs.items()}
    return {
        "amounts": amounts,
        "coverage": {name: result["status"] for name, result in runs.items()},
        "delta": amounts["Stop Now"] - amounts["Continue"] if supported else None,
        "ranking": sorted(amounts, key=amounts.get, reverse=True) if supported else None,
    }
