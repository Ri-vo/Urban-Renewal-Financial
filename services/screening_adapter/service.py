"""Transport/lifecycle adapter around the pinned R2 engine, never a legal engine.

Rule selection is server-owned. The request contains input only. Synthetic
registries are an explicit test-only constructor option and cannot target real sites.
"""
from copy import deepcopy
from dataclasses import asdict, replace
import json
from pathlib import Path

from ._upstream import load_engine
from .ratio_evidence import RatioEvidence, arithmetic, compare_limit, quantity

_engine = load_engine()
evaluate, from_payload, digest = _engine.evaluate, _engine.from_payload, _engine.digest

CONTRACT_VERSION = "b2-screening-1"
UPSTREAM_COMMIT = "751d028c58c161b4c0880fe150ace6e8199fd3d8"


class UnsupportedScope(Exception):
    pass


class ScreeningService:
    def __init__(self, *, synthetic_rules=(), inactive_rules=(), source_evaluator=None):
        self._source_evaluator = source_evaluator
        cases = json.loads((Path(__file__).parent / "fixtures/gocheok4.json").read_text(encoding="utf-8"))
        self._rules = {(x["rule"]["site_id"], x["rule"]["rule_id"]): deepcopy(x["rule"]) for x in cases}
        for rule in synthetic_rules:
            if rule.get("activation") != "synthetic" or not rule.get("site_id", "").startswith("synthetic:"):
                raise ValueError("Only explicit synthetic test rules may be added; real rules remain inactive")
            key = (rule["site_id"], rule["rule_id"])
            if key in self._rules:
                raise ValueError("Duplicate server rule")
            self._rules[key] = deepcopy(rule)

        # Trusted server setup only, never accepted by the HTTP request schema.
        # Reuse the existing collection; this is not an activation/approval path.
        for rule in inactive_rules:
            if not isinstance(rule, dict):
                raise ValueError("Inactive candidate rule object required")
            try:
                candidate = _engine.RuleDefinition(**deepcopy(rule))
            except TypeError:
                raise ValueError("Invalid inactive candidate contract") from None
            if (candidate.activation != "unverified" or candidate.threshold_percent is not None
                    or candidate.reviewed_by is not None or candidate.reviewed_at is not None
                    or not isinstance(candidate.site_id, str) or not candidate.site_id.strip()
                    or candidate.site_id.startswith("synthetic:")
                    or candidate.rule_id not in _engine.NUMERATORS
                    or not isinstance(candidate.rule_version, str) or not candidate.rule_version.strip()):
                raise ValueError("Only unverified real candidates with null legal thresholds may be added")
            key = (candidate.site_id, candidate.rule_id)
            if key in self._rules:
                raise ValueError("Duplicate server rule")
            self._rules[key] = deepcopy(rule)

    @property
    def active_real_rule_count(self):
        return 0

    def evaluate_source_claim(self, site_id, snapshot, claim):
        """Opt-in trusted source evaluator; never returns a legal Screening result."""
        if self._source_evaluator is None:
            raise ValueError("source_claims_disabled")
        payload = self._source_evaluator(site_id, snapshot, claim)
        return {"contract_version": "b2-source-claim-1", "site_id": site_id,
                "snapshot": snapshot, "claim": claim, "source_result": payload,
                "legal_outcome": "needs_expert", "legal_threshold": None,
                "activation_enabled": False}

    def evaluate_ratio_diagnostic(self, binding, evidence):
        """Compare supplied historical observations; caller assertions are not verification."""
        if (not isinstance(binding, dict) or set(binding) != {'site_id', 'site_version', 'source_snapshot'}
                or any(not isinstance(v, str) or not v.strip() or len(v) > 128 for v in binding.values())
                or not isinstance(evidence, dict) or evidence.get('site_id') != binding['site_id']):
            raise ValueError('invalid_ratio_diagnostic')
        try:
            item = RatioEvidence(**evidence)
        except (TypeError, ValueError):
            raise ValueError('invalid_ratio_diagnostic') from None
        fields = asdict(item)
        bool_fields = {'source_verified', 'limit_source_verified', 'far_category_resolved'}
        numeric_fields = {'approved_value', 'legal_site_area', 'building_footprint', 'gross_floor_area',
                          'far_floor_area', 'plan_limit'}
        if any(type(fields[k]) is not bool for k in bool_fields):
            raise ValueError('invalid_ratio_diagnostic')
        if any(value is not None and (not isinstance(value, str) or len(value) > 2048)
               for key, value in fields.items() if key not in bool_fields):
            raise ValueError('invalid_ratio_diagnostic')
        if any(fields[k] is not None and quantity(fields[k]) is None for k in numeric_fields):
            raise ValueError('invalid_ratio_diagnostic')
        if item.metric not in ('BCR', 'FAR'):
            raise ValueError('invalid_ratio_diagnostic')
        observed = arithmetic(item)
        return {'contract_version': 'b2-ratio-diagnostic-1', 'binding': deepcopy(binding),
                'evidence': fields, 'evidence_status': 'caller_supplied_unverified',
                'arithmetic': {key: observed.get(key) for key in ('calculated_percent', 'arithmetic_status', 'reason')},
                'comparison': compare_limit(item), 'legal_status': 'needs_expert',
                'legal_threshold': None, 'active_real_rules': 0, 'legal_approval': False}

    def _construct(self, input_payload, rule_id):
        if not isinstance(input_payload, dict) or not isinstance(rule_id, str):
            raise ValueError("Input object and rule ID required")
        if not isinstance(input_payload.get("site_id"), str):
            raise ValueError("Site ID required")
        rule = self._rules.get((input_payload["site_id"], rule_id))
        if rule is None:
            raise UnsupportedScope("Unsupported site/rule scope")
        if (not isinstance(input_payload.get("parcel_ids"), (list, tuple))
                or not isinstance(input_payload.get("zoning"), (list, tuple))
                or not isinstance(input_payload.get("areas"), dict)
                or not isinstance(input_payload.get("evidence"), (list, tuple))):
            raise ValueError("Invalid input collection")
        rule, data = from_payload({"rule": deepcopy(rule), "input": deepcopy(input_payload)})
        for value in (data.site_id, data.plan_version, data.site_version, data.redevelopment_type,
                      data.review_as_of, data.plan_chain_status, data.exceptions_status):
            if not isinstance(value, str):
                raise ValueError("Text field has invalid type")
        if data.jurisdiction_code is not None and not isinstance(data.jurisdiction_code, str):
            raise ValueError("Invalid jurisdiction type")
        if type(data.source_conflict) is not bool:
            raise ValueError("Invalid conflict flag")
        for values in (data.parcel_ids, data.zoning):
            if not all(isinstance(x, str) and x for x in values):
                raise ValueError("Invalid scope list")
        for area in data.areas.values():
            if not all(isinstance(x, str) for x in (area.unit, area.evidence_id, area.legal_definition)):
                raise ValueError("Invalid area metadata")
            if area.value is not None and not isinstance(area.value, str):
                raise ValueError("Area values must be decimal strings or null")
        for evidence in data.evidence:
            if not all(isinstance(x, str) for x in asdict(evidence).values()):
                raise ValueError("Invalid evidence metadata")
        return rule, data

    def _envelope(self, result=None, *, state=None, errors=(), rule=None):
        payload = asdict(result) if result is not None else None
        binding = None if result is None else {key: payload[key] for key in
                    ("site_id", "site_version", "plan_version", "rule_id", "rule_version", "snapshot_digest")}
        outcome = "unknown" if result is None else result.outcome
        scope = {"upstream_commit": UPSTREAM_COMMIT, "active_real_rules": 0}
        if rule is not None:
            scope.update({key: getattr(rule, key) for key in ("jurisdiction_code", "notice_id", "effective_from",
                         "effective_to", "reviewed_until", "activation", "redevelopment_type")})
        return {"contract_version": CONTRACT_VERSION, "state": state or outcome,
                "outcome": outcome, "freshness": "unverified" if result is None else result.freshness,
                "result": payload, "binding": binding, "errors": list(errors),
                "rule_scope": scope,
                "hold": {"active": True, "reasons": ["R2_legal_evidence_pending", "V1_independent_validation_pending"],
                         "merge_allowed": False, "legal_approval": False}}

    def snapshot_binding(self, input_payload, rule_id):
        """Identify a server rule/input snapshot without evaluating its outcome.

        This is not an acceptance or validation of numeric/legal results. Callers
        must still evaluate and accept at their execution/commit boundaries.
        """
        try:
            rule, data = self._construct(input_payload, rule_id)
            return dict(site_id=data.site_id, site_version=data.site_version,
                        plan_version=data.plan_version, rule_id=rule.rule_id,
                        rule_version=rule.rule_version, snapshot_digest=digest(rule, data))
        except Exception:
            # Match the absent binding of unsupported/malformed evaluations.
            return None

    def evaluate(self, input_payload, rule_id, *, expected_site_version=None,
                 expected_plan_version=None, previous=None):
        """Evaluate one condition; previous enables exact-snapshot invalidation.

        Re-evaluation after a stale signal must be an explicit new request without
        previous. Errors never reuse a previous numeric result or threshold.
        """
        try:
            rule, data = self._construct(input_payload, rule_id)
            result = evaluate(rule, data, allow_synthetic=rule.activation == "synthetic")
            mismatch = ((expected_site_version is not None and data.site_version != expected_site_version)
                        or (expected_plan_version is not None and data.plan_version != expected_plan_version))
            if previous is not None:
                # Only compare the opaque digest; do not deserialize untrusted result fields.
                old = previous.get("binding") if isinstance(previous, dict) else None
                if not isinstance(old, dict) or old.get("snapshot_digest") != digest(rule, data):
                    mismatch = True
            if mismatch:
                result = replace(result, outcome="unknown", freshness="stale", observed_value=None,
                                 threshold=None, comparison=None, reasons=("request_snapshot_changed",),
                                 next_action="Recheck the changed input, evidence and rule snapshot; request a new evaluation.")
            return self._envelope(result, state="stale" if result.freshness == "stale" else None, rule=rule)
        except UnsupportedScope:
            return self._envelope(state="unknown", errors=("unsupported_scope",))
        except (KeyError, TypeError, ValueError, AttributeError, ArithmeticError, RecursionError):
            return self._envelope(state="error", errors=("invalid_screening_input",))
        except Exception:
            return self._envelope(state="error", errors=("screening_engine_error",))

    def accept(self, response, input_payload, rule_id):
        """Consumer guard for late results, including changes hidden by equal versions.

        This checks lifecycle binding for trusted service output, not authentication.
        Consumers must also enforce their own monotonic request/session sequence.
        """
        current = self.evaluate(input_payload, rule_id, previous=response)
        if current["state"] in ("error", "stale") or current["result"] is None:
            return current
        try:
            if (response["contract_version"] != CONTRACT_VERSION
                    or response["binding"] != current["binding"]
                    or response["result"]["snapshot_digest"] != current["binding"]["snapshot_digest"]):
                return self._envelope(state="error", errors=("invalid_response_binding",))
        except (KeyError, TypeError):
            return self._envelope(state="error", errors=("invalid_response_binding",))
        # Return a newly checked result; never trust caller-supplied numbers or outcome.
        return current
