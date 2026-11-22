"""Strict request boundary; the injected server owns all rule configuration."""

REQUEST_FIELDS = {"input", "rule_id", "expected_site_version", "expected_plan_version"}
INPUT_FIELDS = {"site_id", "parcel_ids", "jurisdiction_code", "redevelopment_type", "zoning",
                "plan_version", "site_version", "review_as_of", "areas", "evidence",
                "plan_chain_status", "exceptions_status", "source_conflict"}


def evaluate_request(body, service):
    """Return the unchanged domain envelope or raise a sanitized ValueError code.

    This function performs transport validation, not legal validation. An omitted
    expected version means no caller version guard; explicit null never does.
    Callers cannot configure rules, activate them, or submit a previous response.
    """
    if isinstance(body, dict) and set(body) == {'ratio_diagnostic'}:
        request = body['ratio_diagnostic']
        if not isinstance(request, dict) or set(request) != {'binding', 'evidence'}:
            raise ValueError('invalid_ratio_diagnostic')
        return service.evaluate_ratio_diagnostic(request['binding'], request['evidence'])
    if isinstance(body, dict) and set(body) == {"source_claim"}:
        request = body["source_claim"]
        if (not isinstance(request, dict) or set(request) != {"site_id", "snapshot", "claim"}
                or not all(isinstance(v, str) and 0 < len(v) <= 128 and v.strip() for v in request.values())
                or request["claim"] not in {"observation", "arithmetic", "conditional", "consistency"}):
            raise ValueError("invalid_source_claim")
        return service.evaluate_source_claim(**request)
    if not isinstance(body, dict) or not {"input", "rule_id"}.issubset(body):
        raise ValueError("invalid_screening_request")
    if set(body) - REQUEST_FIELDS:
        raise ValueError("unsupported_request_fields")
    if not isinstance(body["input"], dict):
        raise ValueError("invalid_screening_input")
    if set(body["input"]) - INPUT_FIELDS:
        raise ValueError("unsupported_input_fields")
    for field in ("site_version", "plan_version"):
        if field in body["input"]:
            value = body["input"][field]
            if not isinstance(value, str) or not value.strip():
                raise ValueError("invalid_input_version")
    if not isinstance(body["rule_id"], str) or not body["rule_id"].strip():
        raise ValueError("invalid_rule_id")
    kwargs = {}
    for field in ("expected_site_version", "expected_plan_version"):
        if field in body:
            value = body[field]
            if not isinstance(value, str) or not value.strip():
                raise ValueError("invalid_expected_version")
            kwargs[field] = value
    return service.evaluate(body["input"], body["rule_id"], **kwargs)
