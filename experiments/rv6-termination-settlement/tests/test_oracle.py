"""Hand-calculated RV6 fixtures and reproducible input/expected/actual report."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

from oracle import (
    compare, construction_payable, hold_disposal, investor_recovery,
    liability_view, run_scenario, settle, snapshot,
)


REPORT = Path(__file__).resolve().parents[1] / "reports" / "synthetic_oracle.json"


def event(date, kind, amount, obligation, **fields):
    return dict(date=date, kind=kind, amount=amount, obligation=obligation, **fields)


def scenario(name, cash, events, *, debt=None, financing="undrawn", construction="prestart", missing=()):
    return {
        "name": name, "account": "synthetic-project-SPC", "as_of": "2026-01-01",
        "through": "2026-04-30", "opening_cash": cash, "opening_debt": debt or {},
        "financing_stage": financing, "construction_stage": construction,
        "events": events, "missing_coverage": list(missing),
    }


def select(result, *keys):
    return {key: result[key] for key in keys}


def stale_comparison(data):
    run = snapshot(data["old"])
    stale = settle(run, snapshot(data["edited"])["id"])
    blocked = run_scenario(data["unknown"])
    return {
        "stale_status": stale["status"], "stale_cash": stale["closing_cash"],
        "unknown_status": blocked["status"], "unknown_cash": blocked["closing_cash"],
        "unknown_inputs": blocked["unknown"],
        "comparison_delta": compare({"Continue": blocked, "Stop Now": stale})["delta"],
    }


def snapshot_edits(data):
    base = snapshot(data["original"])
    saved = deepcopy(base)
    timing = deepcopy(data["original"])
    timing["events"][0]["date"] = data["new_date"]
    data["original"]["events"][0]["amount"] = data["new_price"]
    price_run, timing_run = snapshot(data["original"]), snapshot(timing)
    return {
        "unique_snapshots": len({base["id"], price_run["id"], timing_run["id"]}),
        "original_preserved": saved == base,
        "original_cash": settle(base, base["id"])["closing_cash"],
        "new_price_cash": settle(price_run, price_run["id"])["closing_cash"],
        "new_timing_receipt": settle(timing_run, timing_run["id"])["account_path"][0]["date"],
        "old_run_at_new_price": settle(base, price_run["id"])["status"],
        "old_run_at_new_date": settle(base, timing_run["id"])["status"],
    }


CONTINUE = scenario("Continue", 100, [event("2026-02-01", "work", 40, "work-feb")])
DISPOSAL = scenario("Hold & Sell", 20, [event("2026-04-20", "disposal", 80, "sale")])

# Expectations are literal amounts and states calculated by hand before running the oracle.
CASES = {
    "T01": (
        scenario("Stop Now", 10, [event("2026-03-01", "disposal", 90, "sale"),
                                  event("2026-01-15", "work", 60, "work")]),
        "10 - 60 = -50 in January; -50 + 90 = 40 in March.",
        {"closing_cash": 40, "first_shortfall": "2026-01-15", "peak_shortfall": 50,
         "account_path": [{"date": "2026-01-15", "cash": -50, "debt": {}},
                          {"date": "2026-03-01", "cash": 40, "debt": {}}]},
        lambda data: select(run_scenario(data), "closing_cash", "first_shortfall", "peak_shortfall", "account_path"),
    ),
    "T02": (
        scenario("Continue", 20, [event("2026-01-10", "draw", 100, "pf-draw", facility="PF"),
                                  event("2026-01-11", "principal", 80, "bridge-pay", facility="bridge")],
                 debt={"bridge": 80, "PF": 0}, financing="bridge_drawn", construction="prestart"),
        "PF draw lifts cash to 120 and gross debt to 180 while both facilities coexist. "
        "Bridge principal then takes cash to 40 and debt to 100. Neither event is operating cost.",
        {"closing_cash": 40, "closing_debt": {"PF": 100, "bridge": 0},
         "known_paid_or_received": {"draw": 100, "principal": 80},
         "account_path": [{"date": "2026-01-10", "cash": 120, "debt": {"bridge": 80, "PF": 100}},
                          {"date": "2026-01-11", "cash": 40, "debt": {"bridge": 0, "PF": 100}}],
         "financing_stage": "bridge_drawn", "construction_stage": "prestart"},
        lambda data: select(run_scenario(data), "closing_cash", "closing_debt", "known_paid_or_received",
                            "account_path", "financing_stage", "construction_stage"),
    ),
    "T03": (
        {**scenario("Stop Now", 30, [event("2026-02-01", "cancellation", None, "pf-cancel")],
                    debt={"PF": 0}, financing="undrawn", construction="in_progress"),
         "facility_limits": {"PF": 100}},
        "A limit of 100 with no draw leaves zero outstanding. The fee is unknown, so final cash is unavailable.",
        {"closing_debt": {"PF": 0}, "facility_limits": {"PF": 100}, "closing_cash": None, "status": "evidence-blocked",
         "unknown": ["pf-cancel"], "known_paid_or_received": {},
         "financing_stage": "undrawn", "construction_stage": "in_progress"},
        lambda data: select(run_scenario(data), "closing_debt", "facility_limits", "closing_cash", "status", "unknown",
                            "known_paid_or_received", "financing_stage", "construction_stage"),
    ),
    "T04": (
        {"advance_paid": 30, "applied_offset": 20, "certified_earned": 100,
         "progress_paid": 55, "settled_damages": 12},
        "100 - 55 - 20 = 25 unpaid work. Add 12 damages for 37 due. Unapplied advance is 10.",
        {"advance_paid": 30, "applied_offset": 20, "earned": 100, "progress_paid": 55,
         "unpaid_work": 25, "unapplied_advance": 10, "damages": 12, "construction_cash_due": 37},
        construction_payable,
    ),
    "T05": (
        {"physical_progress_percent": 60, "contract_budget": 200, "advance_paid": 30,
         "applied_offset": None, "certified_earned": None, "progress_paid": None, "settled_damages": None},
        "A physical progress observation and budget supply neither certified earned value nor payment history.",
        {"unpaid_work": None, "construction_cash_due": None, "earned": None, "progress_paid": None},
        lambda data: select(construction_payable(data), "unpaid_work", "construction_cash_due", "earned", "progress_paid"),
    ),
    "T06": (
        {"scenario": scenario("Stop Now", 100, [event("2026-02-01", "refund", 30, "buyer"),
                                                event("2026-02-02", "work", 10, "work")], debt={"PF": 40}),
         "guarantee": {"limit": 70, "enforced": False}},
        "Cash of 100 pays 30 refund and 10 work, leaving 60. The guarantee limit is contingent. "
        "Project and investor loss bases are unavailable.",
        {"closing_cash": 60, "buyer_refund": 30, "operating_work_paid": 10, "operating_loss": None,
         "guarantee_contingent_limit": 70, "guarantee_cash_paid": None, "investor_loss": None},
        lambda data: liability_case(data, "buyer_refund", "operating_work_paid", "operating_loss",
                                    "guarantee_contingent_limit", "guarantee_cash_paid", "investor_loss"),
    ),
    "T07": (
        scenario("Stop Now", 40, [event("2025-12-01", "work", 50, "historical-work"),
                                  event("2026-02-01", "damage", 15, "new-closeout"),
                                  event("2026-03-01", "recovery", 12, "asset-recovery")]),
        "Prior 50 is already reflected in opening cash. Future cash is 40 - 15 + 12 = 37.",
        {"closing_cash": 37, "paid_before_as_of": 50, "known_paid_or_received": {"damage": 15, "recovery": 12}},
        lambda data: select(run_scenario(data), "closing_cash", "paid_before_as_of", "known_paid_or_received"),
    ),
    "T08": (
        {"old": DISPOSAL, "edited": {**DISPOSAL, "opening_cash": 30},
         "unknown": scenario("Continue", None, [event("2026-02-01", "work", 40, "work")])},
        "Changed snapshot invalidates the old result for the new inputs. Unknown opening cash blocks the other result.",
        {"stale_status": "stale", "stale_cash": None, "unknown_status": "evidence-blocked",
         "unknown_cash": None, "unknown_inputs": ["opening_cash"], "comparison_delta": None},
        stale_comparison,
    ),
    "T09": (
        scenario("Hold & Sell", 10, [event("2026-01-31", "holding", 8, "hold-jan"),
                                     event("2026-02-28", "holding", 8, "hold-feb"),
                                     event("2026-03-10", "interest", 4, "remaining-interest"),
                                     event("2026-03-31", "disposal", 80, "sale"),
                                     event("2026-04-01", "principal", 20, "payoff", facility="PF")], debt={"PF": 20}),
        "89 days from January 1 to March 31. Holding is 16 and interest 4. Cash 10 - 16 - 4 + 80 - 20 = 50.",
        {"receipt_date": "2026-03-31", "hold_days": 89, "holding_cost": 16, "remaining_financing_cost": 4,
         "principal_repaid": 20, "closing_cash": 50, "first_shortfall": "2026-02-28", "delta_npv": None},
        hold_disposal,
    ),
    "T10": (
        {"unconfirmed": {"scenario": scenario("Stop Now", 70, [], debt={"PF": 60}),
                         "guarantee": {"limit": 50, "enforced": False}},
         "enforced": {"scenario": scenario("Stop Now", 70, [event("2026-02-01", "guarantee_payment", 15, "guarantee-call")],
                                           debt={"PF": 60}),
                      "guarantee": {"limit": 50, "enforced": True}}},
        "Unconfirmed guarantee produces no cash entry. A confirmed, separately payable 15 reduces cash to 55. "
        "Without evidence of lender credit or recourse, keep lender debt at 60 and suppress aggregate exposure.",
        {"unconfirmed": {"closing_cash": 70, "lender_outstanding": 60, "guarantee_contingent_limit": 50,
                         "guarantee_cash_paid": None, "combined_credit_exposure": None},
         "enforced": {"closing_cash": 55, "lender_outstanding": 60, "guarantee_contingent_limit": 50,
                      "guarantee_cash_paid": 15, "combined_credit_exposure": None}},
        lambda data: {name: liability_case(item, "lender_outstanding", "guarantee_contingent_limit",
                                           "guarantee_cash_paid", "combined_credit_exposure")
                      for name, item in data.items()},
    ),
    "T11": (
        {"original": DISPOSAL, "new_price": 85, "new_date": "2026-04-22"},
        "Base, price-only edit and date-only edit are three snapshots. Original cash stays 20 + 80 = 100.",
        {"unique_snapshots": 3, "original_preserved": True, "original_cash": 100, "new_price_cash": 105,
         "new_timing_receipt": "2026-04-22", "old_run_at_new_price": "stale", "old_run_at_new_date": "stale"},
        snapshot_edits,
    ),
    "T12": (
        scenario("Stop Now", 70, [event("2026-02-01", "damage", 15, "contract-a", payment_id="p1"),
                                  event("2026-02-02", "work", 15, "contract-a", payment_id="p2")]),
        "A single obligation is entered under two payment IDs and categories. Stop before posting either entry.",
        {"status": "blocked_duplicate", "duplicates": ["contract-a"], "closing_cash": None},
        run_scenario,
    ),
    "T13": (
        {"cash_after_disposal": 40, "investor_claim": 20, "unknown_priority": None, "verified_senior_claims": [30]},
        "Missing priority blocks recovery even with positive cash. A verified senior 30 leaves 10 against a claim of 20.",
        {"without_priority": None, "with_priority": 10},
        lambda data: {
            "without_priority": investor_recovery(data["cash_after_disposal"], data["unknown_priority"], data["investor_claim"]),
            "with_priority": investor_recovery(data["cash_after_disposal"], data["verified_senior_claims"], data["investor_claim"]),
        },
    ),
    "T14": (
        [CONTINUE, scenario("Stop Now", 100, [event("2026-02-01", "damage", 10, "known")], missing=["refund"]),
         {**DISPOSAL, "events": [event("2026-04-20", "disposal", None, "sale")]}],
        "Continue has scoped cash of 60. Stop Now lacks refund coverage and Hold & Sell lacks a receipt amount. "
        "Each retains its own evidence state and there is no common outcome comparison.",
        {"amounts": {"Continue": 60, "Stop Now": None, "Hold & Sell": None},
         "coverage": {"Continue": "assumption-only", "Stop Now": "partial", "Hold & Sell": "evidence-blocked"},
         "delta": None, "ranking": None},
        lambda data: compare({item["name"]: run_scenario(item) for item in data}),
    ),
}


def liability_case(data, *keys):
    account = run_scenario(data["scenario"])
    return {"closing_cash": account["closing_cash"], **select(liability_view(account, data["guarantee"]), *keys)}


def differences(expected, actual):
    if isinstance(expected, dict) and isinstance(actual, dict) and expected.keys() == actual.keys():
        return {key: differences(value, actual[key]) for key, value in expected.items()}
    if isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        return [differences(left, right) for left, right in zip(expected, actual)]
    if type(expected) is int and type(actual) is int:
        return actual - expected
    if type(expected) is type(actual) and actual == expected:
        return "equal"
    return {"expected": expected, "actual": actual}


def report():
    results = {}
    for code, (inputs, derivation, expected, evaluate) in CASES.items():
        actual = evaluate(deepcopy(inputs))
        delta = differences(expected, actual)
        results[code] = dict(input=inputs, derivation=derivation, expected=expected, actual=actual,
                             difference=delta, verdict="PASS" if delta == differences(expected, expected) else "FAIL")
    return {
        "input_basis": "Synthetic integer KRW, no DEV1 imports or calls",
        "actual_basis": "Observed output of test-only arithmetic and evidence gates",
        "verified_actual_termination_cases": 0,
        "cases": results,
    }


class OracleTests(unittest.TestCase):
    def test_hand_calculated_expectations(self):
        for code, case in report()["cases"].items():
            with self.subTest(case=code):
                self.assertEqual(case["verdict"], "PASS", case["difference"])

    def test_saved_report_matches_replay(self):
        self.assertEqual(json.loads(REPORT.read_text(encoding="utf-8")), report())


if __name__ == "__main__":
    if sys.argv[1:] == ["--write-report"]:
        REPORT.parent.mkdir(exist_ok=True)
        REPORT.write_text(json.dumps(report(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        unittest.main()
