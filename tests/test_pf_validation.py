from copy import deepcopy
from services.review_ui.pf_validation import assess


def observation():
    return {'snapshot_id': 'snapshot', 'facility_id': 'facility', 'metadata': {
        'source_url': 'https://example.test/report', 'publication_date': '2026-05-15'},
        'duplicate_check': 'resolved', 'observation': {'field': 'outstanding_amount', 'value': 40000000000, 'unit': 'KRW',
            'original_value': 40000, 'original_unit': '백만원', 'source_location': 'file#L1',
            'as_of_date': '2026-03-31', 'verification_status': 'matched_expected',
            'evidence_status': 'observed'}, 'site_links': []}


def test_observation_assessment_is_field_and_purpose_specific():
    item = observation()
    assert assess(item, purpose='opening_debt', as_of='2026-05-15')['adoption_eligibility'] == 'ineligible'
    assert 'site_identity_unresolved' in assess(item, purpose='opening_debt', require_site=True)['reasons']
    assert 'field_not_suitable_for_purpose' in assess(item, purpose='loan_limit')['reasons']
    assert item == observation()


def test_conflicts_dates_parser_and_units_are_not_silently_promoted():
    item = observation()
    item['conflicting'] = True
    assert assess(item)['evidence_status'] == 'conflicting'
    item = observation()
    item['observation']['verification_status'] = 'parser_auto_unverified'
    assert 'independent_validation_unavailable' in assess(item)['reasons']
    assert 'calculation_date_mismatch' in assess(item, purpose='opening_debt', as_of='2026-04-01')['reasons']
    item['observation']['value'] += 1
    assert 'normalization_mismatch' in assess(item)['reasons']
    assert assess(item)['model_validity'] == 'not_assessed'
