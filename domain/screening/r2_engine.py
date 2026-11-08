"""R2 experimental contract v1. No permit or whole-site legal decision.

Application reviews must come from a trusted, separately reviewed registry, never
from untrusted client input. No real-site rule is activated in this experiment.
"""
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
from fractions import Fraction
import hashlib
import json
import re
from typing import Literal
from urllib.parse import urlparse

Outcome = Literal["precheck_pass", "precheck_fail", "conditional", "needs_expert", "unknown", "not_applicable"]
DISCLAIMER = "해당 정량조건의 사전검토이며 인허가·법적 적합성·투자·PF 승인을 보증하지 않습니다."
ENGINE_VERSION = "r2-1.0"
REQUIRED_REVIEWS = {"national_law", "ordinance", "plan_chain", "area_definition", "exceptions", "transitional_provisions"}
NUMERATORS = {"SC-03": "building_footprint_m2", "SC-04": "far_counted_gfa_m2"}


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    source_uri: str
    locator: str
    sha256: str
    reference_date: str
    retrieved_at: str
    state: str  # observed / derived / assumed / unknown
    site_id: str
    plan_version: str


@dataclass(frozen=True)
class Area:
    value: str | None
    unit: str
    evidence_id: str
    legal_definition: str


@dataclass(frozen=True)
class RuleDefinition:
    rule_id: str
    rule_version: str
    jurisdiction_code: str
    redevelopment_type: str
    site_id: str
    parcel_ids: tuple[str, ...]
    zoning: tuple[str, ...]
    plan_version: str
    notice_id: str
    effective_from: str
    effective_to: str | None  # exclusive; None only within reviewed_until
    reviewed_until: str  # inclusive knowledge horizon, not a freshness prediction
    threshold_percent: str | None
    numerator: str
    denominator: str
    legal_definition: str
    legal_evidence_ids: tuple[str, ...]
    review_evidence: tuple[tuple[str, str], ...]
    reviewed_by: str | None
    reviewed_at: str | None
    activation: str = "unverified"  # unverified / reviewed / synthetic


@dataclass(frozen=True)
class ScreeningInput:
    site_id: str
    parcel_ids: tuple[str, ...]
    jurisdiction_code: str | None
    redevelopment_type: str
    zoning: tuple[str, ...]
    plan_version: str
    site_version: str
    review_as_of: str
    areas: dict[str, Area]
    evidence: tuple[Evidence, ...]
    plan_chain_status: str = "unknown"  # complete / unknown / changed
    exceptions_status: str = "unknown"  # none_confirmed / unresolved / approved / conditional
    source_conflict: bool = False


@dataclass(frozen=True)
class ScreeningResult:
    contract_version: str
    engine_version: str
    site_id: str
    parcel_ids: tuple[str, ...]
    site_version: str
    plan_version: str
    rule_id: str
    rule_version: str
    jurisdiction_code: str | None
    review_as_of: str
    checked_at: str
    outcome: Outcome
    freshness: str
    reasons: tuple[str, ...]
    input_evidence_ids: tuple[str, ...]
    legal_evidence_ids: tuple[str, ...]
    source_trace: tuple[dict, ...]
    observed_value: str | None
    threshold: str | None
    unit: str
    comparison: str | None
    snapshot_digest: str
    next_action: str
    disclaimer: str = DISCLAIMER


def digest(rule, data):
    payload = {"engine": ENGINE_VERSION, "rule": asdict(rule), "input": asdict(data)}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def iso_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("ISO date required")
    return date.fromisoformat(value)


def number(value):
    # Decimal strings only: reject floats, bool, exponent, NaN and locale separators.
    if not isinstance(value, str) or len(value) > 60 or not re.fullmatch(r"\d+(?:\.\d+)?", value):
        raise ValueError("non-negative decimal string required")
    result = Decimal(value)
    if not result.is_finite():
        raise ValueError("finite number required")
    return result


def evaluate(rule: RuleDefinition, data: ScreeningInput, *, allow_synthetic=False) -> ScreeningResult:
    """Compare ONE reviewed density condition. Fail closed at every evidence gate.

    Result freshness is separate from legal outcome. Stale results are unknown,
    with no reusable observed value or threshold. No aggregate legal-pass exists.
    """
    reasons = []
    stale = False
    expert = False
    conditional = False
    evidence = {e.evidence_id: e for e in data.evidence}
    input_ids = tuple(sorted({a.evidence_id for a in data.areas.values()}))
    needed = set(input_ids) | set(rule.legal_evidence_ids) | {e for _, e in rule.review_evidence}

    def block(reason, *, is_stale=False, is_expert=False):
        nonlocal stale, expert
        reasons.append(reason)
        stale |= is_stale
        expert |= is_expert

    if rule.rule_id not in NUMERATORS:
        block("unsupported_rule", is_expert=True)
    elif rule.numerator != NUMERATORS[rule.rule_id] or rule.denominator != "legal_site_area_m2":
        block("invalid_area_mapping")
    if rule.activation != "reviewed" and not (allow_synthetic and rule.activation == "synthetic" and data.site_id.startswith("synthetic:")):
        block("rule_not_activated")
    if not all((rule.rule_version, rule.notice_id, rule.plan_version, rule.legal_definition, rule.reviewed_by, rule.reviewed_at, data.site_version)):
        block("incomplete_review_metadata")
    if not data.site_id or not data.parcel_ids or len(set(data.parcel_ids)) != len(data.parcel_ids):
        block("missing_or_duplicate_parcels")
    if data.site_id != rule.site_id or set(data.parcel_ids) != set(rule.parcel_ids):
        block("site_scope_mismatch")
    if not data.jurisdiction_code or data.jurisdiction_code != rule.jurisdiction_code:
        block("jurisdiction_unknown_or_mismatch")
    if data.redevelopment_type != rule.redevelopment_type:
        block("project_type_mismatch")
    if data.plan_version != rule.plan_version:
        block("plan_version_changed", is_stale=True)
    if not data.zoning or len(data.zoning) != 1 or tuple(data.zoning) != rule.zoning:
        block("mixed_or_unverified_zoning", is_expert=True)
    if data.source_conflict:
        block("source_conflict", is_expert=True)
    if data.plan_chain_status != "complete":
        block("plan_chain_unverified", is_stale=data.plan_chain_status == "changed")
    if data.exceptions_status == "conditional":
        block("outstanding_conditions", is_expert=True)
        conditional = True
    elif data.exceptions_status != "none_confirmed":
        # Approved special cases require a separately scoped rule/review; unsupported here.
        block("special_provision_review_required", is_expert=True)
    reviews = dict(rule.review_evidence)
    if set(reviews) != REQUIRED_REVIEWS or len(reviews) != len(rule.review_evidence) or not rule.legal_evidence_ids:
        block("incomplete_application_review")
    if len(evidence) != len(data.evidence):
        block("duplicate_evidence_id")
    try:
        as_of = iso_date(data.review_as_of)
        start = iso_date(rule.effective_from)
        end = iso_date(rule.effective_to) if rule.effective_to else None
        horizon = iso_date(rule.reviewed_until)
        reviewed = iso_date(rule.reviewed_at)
        if end is not None and end <= start or horizon < start or reviewed < start or reviewed > horizon:
            block("invalid_effective_interval")
        if as_of < start:
            block("rule_not_effective_at_review_date")
        if end is not None and as_of >= end or as_of > horizon:
            block("law_or_review_expired", is_stale=True)
    except (TypeError, ValueError):
        block("invalid_date")
    for eid in sorted(needed):
        e = evidence.get(eid)
        if e is None:
            block("missing_evidence:" + eid)
            continue
        uri = urlparse(e.source_uri)
        if uri.scheme != "https" or not uri.netloc or not e.locator or not re.fullmatch(r"[a-f0-9]{64}", e.sha256):
            block("incomplete_source_trace:" + eid)
        if e.state not in ("observed", "derived"):
            block("unverified_input_state:" + eid)
        if e.site_id != data.site_id or e.plan_version != data.plan_version:
            block("evidence_scope_mismatch:" + eid)
        try:
            ref = iso_date(e.reference_date)
            retrieved = datetime.fromisoformat(e.retrieved_at.replace("Z", "+00:00"))
            if retrieved.tzinfo is None or ref > iso_date(data.review_as_of) or ref > retrieved.date():
                block("evidence_date_mismatch:" + eid)
        except (TypeError, ValueError):
            block("invalid_evidence_date:" + eid)
    values = []
    for key in (rule.numerator, rule.denominator):
        area = data.areas.get(key)
        if area is None:
            block("missing_area:" + key)
            continue
        if area.unit != "m2" or area.legal_definition != rule.legal_definition:
            block("area_unit_or_definition_mismatch:" + key)
        try:
            values.append(number(area.value))
        except (ValueError, InvalidOperation):
            block("invalid_area:" + key)
    try:
        threshold = number(rule.threshold_percent)
        if threshold <= 0:
            block("invalid_threshold")
    except (ValueError, InvalidOperation):
        threshold = None
        block("missing_or_invalid_threshold")
    if len(values) == 2 and values[1] <= 0:
        block("nonpositive_legal_site_area")
    if rule.rule_id == "SC-03" and len(values) == 2 and values[0] > values[1]:
        block("footprint_exceeds_site_area")
    observed = limit = comparison = None
    if reasons:
        outcome = "unknown" if stale or not expert else "conditional" if conditional else "needs_expert"
        next_action = "원문·법정 면적·계획 변경·특례를 확인하고 적용 검토 후 재평가하세요."
    else:
        numerator, denominator = values
        # Exact rational comparison; display precision cannot turn excess into pass.
        within = Fraction(numerator) * 100 <= Fraction(threshold) * Fraction(denominator)
        with localcontext() as ctx:
            ctx.prec = 40
            observed = str(numerator / denominator * 100)
        limit = str(threshold)
        comparison = "<=" if within else ">"
        outcome = "precheck_pass" if within else "precheck_fail"
        next_action = "다른 규제 및 전문 검토를 계속하세요. 해당 조건만의 수치 비교입니다."
    return ScreeningResult(
        "r2-contract-1", ENGINE_VERSION, data.site_id, data.parcel_ids, data.site_version,
        data.plan_version, rule.rule_id, rule.rule_version, data.jurisdiction_code,
        data.review_as_of, datetime.now(timezone.utc).isoformat(), outcome,
        "stale" if stale else "unverified" if reasons else "current_snapshot", tuple(sorted(set(reasons))), input_ids,
        rule.legal_evidence_ids, tuple(asdict(evidence[e]) for e in sorted(needed) if e in evidence),
        observed, limit, "%", comparison, digest(rule, data), next_action,
    )


def invalidate(previous: ScreeningResult, rule: RuleDefinition, data: ScreeningInput) -> ScreeningResult:
    """Compare every input/evidence/rule field; even equal version labels cannot hide change."""
    if previous.snapshot_digest == digest(rule, data):
        return previous
    return replace(previous, outcome="unknown", freshness="stale", observed_value=None,
                   threshold=None, comparison=None, reasons=("snapshot_changed",),
                   next_action="변경된 입력·법규·계획을 재검토하고 새 결과를 산출하세요.")


def from_payload(payload):
    """Strict constructor adapter; missing/extra fields are contract errors, not defaults."""
    r, d = dict(payload["rule"]), dict(payload["input"])
    for key in ("parcel_ids", "zoning", "legal_evidence_ids"):
        r[key] = tuple(r[key])
    r["review_evidence"] = tuple(tuple(x) for x in r["review_evidence"])
    for key in ("parcel_ids", "zoning"):
        d[key] = tuple(d[key])
    d["areas"] = {k: Area(**v) for k, v in d["areas"].items()}
    d["evidence"] = tuple(Evidence(**e) for e in d["evidence"])
    return RuleDefinition(**r), ScreeningInput(**d)
