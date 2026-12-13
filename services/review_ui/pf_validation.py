"""Field-level PF evidence assessment; no model or project-validity assertion."""
from datetime import date
from decimal import Decimal, InvalidOperation

VERSION = 'pf-evidence-validation-2'
MONEY = {'commitment_amount', 'outstanding_amount', 'outstanding_prior', 'outstanding_opening',
         'guarantee_limit', 'guaranteed_amount', 'completion_guarantee_amount',
         'completion_guarantee_limit', 'executed_amount', 'early_redemption_amount',
         'early_redemption_opening', 'interest_paid', 'fees_paid', 'principal_repayment'}
INDEPENDENT = {'matches_independent_expected', 'matched_expected'}
SCALE = {'원': 1, 'KRW': 1, '천원': 1000, '백만원': 1000000, '억원': 100000000, 'KRW_thousand': 1000, 'KRW_million': 1000000}
PURPOSES = {'opening_debt': 'outstanding_amount', 'loan_limit': 'commitment_amount',
            'interest_payment': 'interest_paid', 'principal_payment': 'principal_repayment',
            'guarantee': 'guarantee_limit', 'interest_rate': 'interest_rate', 'maturity': 'loan_maturity'}
RETAINED_MATURITY_TRACKS = {'r10-b1', 'r10-b2', 'r10-c1', 'r10-c2'}


def retained_maturity(item):
    row = item.get('observation') or {}
    source = str(item.get('source_id') or '').split(':')
    return (row.get('field') == 'maturity_date' and row.get('unit') == 'date'
            and row.get('verification_status') in INDEPENDENT and bool(item.get('facility_id'))
            and len(source) >= 3 and source[0] == 'pf' and source[1] in RETAINED_MATURITY_TRACKS)


def _date(value):
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def replaces_facility(relation, facility_id, calculation_date, information_cutoff):
    """Only dated, executed refinancing closes the earlier facility for this use."""
    event = _date(relation.get('event_date'))
    publication = _date(relation.get('publication_date'))
    calculation = _date(calculation_date)
    cutoff = _date(information_cutoff)
    return bool(relation.get('kind') == 'executed_observed'
                and (relation.get('evidence') or {}).get('resolved') is True
                and relation.get('from_facility') == facility_id and relation.get('to_facility')
                and event and publication and calculation and cutoff
                and event <= calculation and publication <= cutoff)


def exposure_scope(item):
    """Group reviewed repeated measures, never sum the underlying, guarantee or security."""
    row = item.get('observation') or {}
    facility = item.get('facility_id')
    locations = row.get('duplicate_locations') or []
    reviewed = bool(facility and facility.startswith('reviewed:'))
    return {
        'reviewed_exposure_id': facility if reviewed else None,
        'measure_key': [facility, row.get('tranche'), row.get('field'), row.get('as_of_date')]
        if reviewed and row.get('as_of_date') else None,
        'duplicate_locations': locations,
        'relationships': item.get('relationships', []),
        'aggregation_allowed': False,
    }


def assess(item, *, purpose=None, as_of=None, require_site=False,
           information_cutoff=None, carry_forward=False, reference=False):
    """Assess only this observation, retaining source and parser state unchanged."""
    row = item.get('observation') or {}
    meta = item.get('metadata') or {}
    field, value = row.get('field'), row.get('value')
    reasons = []
    publication, observation = _date(meta.get('publication_date')), _date(row.get('as_of_date'))
    cutoff = _date(as_of) if as_of else None
    source = bool(meta.get('source_url') and item.get('snapshot_id') and row.get('source_location'))
    if not source:
        reasons.append('source_reference_incomplete')
    if value is None or row.get('verification_status') in ('blocked_fail_closed', 'mismatch_or_missing'):
        reasons.append('value_unavailable')
    if field in MONEY and value is not None:
        try:
            number = Decimal(str(value))
            if isinstance(value, bool) or not number.is_finite() or number < 0 or row.get('unit') != 'KRW':
                reasons.append('invalid_monetary_value_or_unit')
            original, unit = row.get('original_value'), row.get('original_unit')
            if not row.get('original_value_already_normalized'):
                if original is None or unit not in SCALE:
                    reasons.append('original_amount_or_unit_unknown')
                elif Decimal(str(original).replace(',', '')) * SCALE[unit] != number:
                    reasons.append('normalization_mismatch')
        except (InvalidOperation, ValueError, TypeError):
            reasons.append('invalid_monetary_value_or_unit')
    if field == 'interest_rate' and value is not None:
        try:
            rate = Decimal(str(value))
            if isinstance(value, bool) or not rate.is_finite() or rate < 0 or row.get('unit') != 'percent':
                reasons.append('invalid_rate_or_unit')
        except (InvalidOperation, ValueError, TypeError):
            reasons.append('invalid_rate_or_unit')
    maturity_field = field == 'loan_maturity' or retained_maturity(item)
    if maturity_field and value is not None and not _date(value):
        reasons.append('invalid_maturity_date')
    if not publication:
        reasons.append('publication_date_unknown')
    if not observation:
        reasons.append('observation_date_unknown')
    if publication and observation and observation > publication:
        reasons.append('observation_after_publication')
    if publication and publication > date.today():
        reasons.append('publication_in_future')
    if meta.get('revision_status') == 'amended_predecessor_unresolved' or item.get('superseded'):
        reasons.append('source_version_unresolved_or_superseded')
    if item.get('conflicting'):
        reasons.append('conflicting_values')
    if row.get('verification_status') not in INDEPENDENT:
        reasons.append('independent_validation_unavailable')
    evidence_reasons = list(reasons)
    if purpose and not cutoff:
        reasons.append('calculation_date_required')
    supported_parser = (row.get('verification_status') == 'parser_auto_unverified'
                        and row.get('parser_version') in {'r10-a-parse-3+production.1', 'r10-a-parse-3+production.2',
                                                          'r10-a-parse-3+production.3'})
    if purpose and (supported_parser or reference) and 'independent_validation_unavailable' in reasons:
        reasons.remove('independent_validation_unavailable')
    if purpose and information_cutoff is not None:
        available_by = _date(information_cutoff)
        if not available_by or available_by > date.today():
            reasons.append('invalid_information_cutoff')
        elif publication and publication > available_by:
            reasons.append('publication_after_information_cutoff')
    if purpose in ('opening_debt', 'loan_limit') and cutoff and observation != cutoff:
        if not (carry_forward and observation and observation < cutoff):
            reasons.append('calculation_date_mismatch')
    if purpose and PURPOSES.get(purpose) != field and not (purpose == 'maturity' and maturity_field):
        reasons.append('field_not_suitable_for_purpose')
    if purpose and row.get('evidence_status') not in ('observed',):
        reasons.append('event_not_observed')
    if require_site and not any(link.get('status') == 'verified' for link in item.get('site_links', [])):
        reasons.append('site_identity_unresolved')
    if (not reference and purpose in ('opening_debt', 'loan_limit', 'interest_payment', 'principal_payment')
            and not item.get('facility_id')):
        reasons.append('facility_identity_unresolved')
    if item.get('conflicting'):
        status = 'conflicting'
    elif not source:
        status = 'source_unknown'
    elif 'value_unavailable' in evidence_reasons:
        status = 'insufficient_evidence'
    elif evidence_reasons:
        status = 'partially_validated'
    else:
        status = 'validated'
    return {'rule_version': VERSION, 'evidence_status': status, 'reasons': reasons,
            'adoption_eligibility': ('not_assessed' if not purpose else
                                     'eligible' if not reasons else 'ineligible'),
            'evidence_reasons': evidence_reasons, 'purpose': purpose, 'model_validity': 'not_assessed',
            'event_classification': row.get('event_classification') or row.get('evidence_status'),
            'identity': {'borrower': row.get('borrower'), 'facility_id': item.get('facility_id'),
                         'tranche': row.get('tranche'), 'site_links': item.get('site_links', [])},
            'potential_duplicate_count': item.get('potential_duplicate_count', 0),
            'exposure_scope': exposure_scope(item)}
