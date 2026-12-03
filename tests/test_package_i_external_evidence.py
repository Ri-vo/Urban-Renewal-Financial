"""Review HTTP acceptance against a restored PF capture and retained research editions."""
import os
from copy import deepcopy
from urllib.parse import urlencode

import pytest

from services.review_ui.r8_membership import retained_approval_lineage
from services.source_geo.redevelopment_seed import CATALOG_EDITION
from tests.test_bf1_rebinding import call, command, pair, server, session_path


@pytest.fixture
def retained_runtime(monkeypatch):
    dsn = os.getenv('PACKAGE_I_POSTGRES_DSN')
    snapshot = os.getenv('PACKAGE_I_IDENTIFICATION_SNAPSHOT')
    if not dsn or not snapshot:
        pytest.skip('requires the isolated retained PF and Package E editions')
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', dsn)
    monkeypatch.setenv('URF_IDENTIFICATION_SNAPSHOT_FILE', snapshot)


def test_approval_lineage_requires_exact_catalog_edition_and_preserves_event_types():
    council, = retained_approval_lineage(CATALOG_EDITION + ':447')
    assert council['event_type'] == 'council_proposal_approval'
    assert council['official_project_id'] is None
    assert council['effective_date'] is None
    assert council['relationship'] == 'supported'
    assert retained_approval_lineage('molit:15160169:' + 'a' * 64 + ':447') == []
    lineage = retained_approval_lineage(CATALOG_EDITION + ':1443')
    amendment, = [item for item in lineage if item['event_type'] == 'management_plan_amendment']
    assert amendment['publication_date'] is None
    assert amendment['source_refs']


def test_project_and_independent_reference_http(server, retained_runtime):
    catalog = CATALOG_EDITION + ':805'
    path = '/api/pf/sites/' + catalog + '/candidates'
    before = call(server, path + '?limit=30')
    assert before['identification']['state'] == 'ready'
    assert before['scope'] == 'project'
    assert before['next_offset'] == 30
    after = call(server, path + '?limit=30&offset=30')
    assert {item['observation_id'] for item in before['items']}.isdisjoint(
        item['observation_id'] for item in after['items'])
    assert all(item['project_relationship']['status'] == 'candidate' for item in before['items'])
    assert not call(server, '/api/pf/sites/' + catalog)['items']
    assert len(call(server, path + '?limit=200')['items']) == 118
    missing = call(server, '/api/pf/sites/' + CATALOG_EDITION + ':447/candidates')
    assert missing['identification']['state'] == 'ready' and not missing['items']
    pf = call(server, '/api/pf/search?' + urlencode({'receipt': '20260407000982',
              'observed_from': '2024-12-31', 'observed_to': '2024-12-31'}))
    assert pf['scope'] == 'reference' and all('project_relationship' not in row for row in pf['items'])
    assert any(row['observation']['value'] == 7.2 for row in pf['items'])
    assert call(server, '/api/pf/disclosures/20260407000982')['versions']
    facility = call(server, '/api/pf/facilities/reviewed:BD-PF?limit=200')
    duplicates = [row for row in facility['items'] if row['potential_duplicate_count'] > 0]
    assert any(row['observation']['value'] == 136_070_000_000 for row in duplicates)
    assert all(not row['validation']['exposure_scope']['aggregation_allowed'] for row in facility['items'])
    conflicts = call(server, '/api/pf/search?receipt=20260323000749&field=interest_rate')['items']
    assert any(row['conflicting'] and row['observation']['value'] is None
               and row['observation']['conflicting_value'] is not None for row in conflicts)
    blocked = call(server, '/api/pf/search?receipt=20261113001082&field=completion_guarantee_amount')['items']
    assert any(row['observation']['verification_status'] == 'blocked_fail_closed'
               and row['observation']['value'] is None for row in blocked)


def test_construction_and_approval_http(server, retained_runtime):
    def project(ordinal):
        return call(server, '/api/review/project-source?catalog_id=' + CATALOG_EDITION + ':' + str(ordinal))['response']['project_review']

    gocheok, sindang, songdo = project(806), project(1185), project(1443)
    assert len(gocheok['external_evidence']['contracts']) == 3
    amendments = [row for row in gocheok['observations'] if row['field'] == 'construction_cost_amendment']
    assert amendments and all(row['vat_basis'] == 'unknown' for row in amendments)
    amounts = [row for row in sindang['observations'] if row['field'] == 'construction_contract']
    assert sorted(row['participation_pct'] for row in amounts if 'participation_pct' in row) == [49, 51]
    assert any(str(row['value']) == '616808000000' and row['vat_basis'] == 'excluded' for row in amounts)
    assert len(songdo['external_evidence']['approvals']) == 7
    contracts = call(server, '/api/review/contract-disclosures?' + urlencode({'mode': 'retained', 'party': '대우건설'}))
    assert contracts['scope'] == 'reference'
    backlog = [row for row in contracts['items'] if row['source_id'] == 'kind:contractor_disclosures']
    assert {row['observation']['basic_contract_krw'] for row in backlog} == {
        173_474_000_000, 173_653_000_000, 174_899_000_000,
    }
    assert all(row['observation']['vat_basis'] is None for row in backlog)


def test_actual_reference_adoption_risk_and_undo_http(server, retained_runtime):
    session = call(server, '/api/x1/sessions', {'case': 'synthetic'}, status=201)
    baseline = command(server, session, 'calculate')
    path = session_path(session)
    copied = deepcopy(baseline['view']['request']['finance'])
    rate = next(row for row in call(server, '/api/pf/search?receipt=20260407000982&field=interest_rate')['items']
                if row['observation']['value'] == 7.2)

    def preview(current, row, target, cutoff='2026-12-01', carry_forward=False):
        selection = dict(observation_id=row['observation_id'], target=target, mode='user_confirmed_reference',
                         revision=current['view']['revision'], event_version=current['event_version'],
                         information_cutoff=cutoff, carry_forward_confirmed=carry_forward)
        return selection, call(server, path + '/pf-evidence/preview', {'selection': selection})

    def apply(selection, response, operation_id):
        return call(server, path + '/pf-evidence/apply', dict(selection=selection, confirmed=True,
                    confirmation_token=response['confirmation_token'], operation_id=operation_id))

    assert 'publication_after_information_cutoff' in preview(baseline, rate, 'interest_rate', '2026-04-01')[1]['reasons']
    selection, candidate = preview(baseline, rate, 'interest_rate')
    assert candidate['candidate']['value'] == 720
    adopted = apply(selection, candidate, 'actual-rate')
    assert adopted['view']['result'] is None
    finance = adopted['view']['request']['finance']
    assert finance['loan']['annual_rate_bps']['status'] == 'assumed'
    copied['loan']['annual_rate_bps'] = finance['loan']['annual_rate_bps']
    assert finance == copied
    after = command(server, adopted, 'calculate')
    periods = after['view']['result']['periods']
    # 300 * 7.2% / 12 and 200 * 7.2% / 12, rounded to whole KRW.
    assert [period['interest_paid'] for period in periods] == [0, 2, 1]
    risk_baseline = call(server, path + '/risk/baseline')
    for variable, values in [('interest_rate', [720, 1200]), ('loan_limit', [500, 600])]:
        stress = call(server, path + '/risk/run', dict(
            baseline=risk_baseline, operation_id='actual-' + variable, variable=variable, values=values,
            goal={'metric': 'project_profit', 'target': 500},
        ))
        assert stress['points'][0]['metrics']['project_profit']['delta'] == 0
    original = command(server, call(server, '/api/x1/sessions', {'case': 'synthetic'}, status=201), 'calculate')
    comparison = pair(server, original, after)['comparison']
    assert comparison['state'] == 'comparable'
    facility = call(server, '/api/pf/facilities/reviewed:BD-PF?limit=200')['items']
    maturity = next(row for row in facility if row['observation']['field'] == 'maturity_date')
    assert 'different_pf_facility' in preview(after, maturity, 'maturity')[1]['reasons']
    prior = command(server, after, 'undo')
    assert prior['view']['result'] is None
    selection, candidate = preview(prior, maturity, 'maturity')
    assert candidate['candidate']['value'] == '2028-06'
    with_maturity = apply(selection, candidate, 'actual-maturity')
    limit = next(row for row in facility if row['observation']['field'] == 'commitment_amount')
    selection, candidate = preview(with_maturity, limit, 'loan_limit', carry_forward=True)
    assert candidate['candidate']['value'] == 150_000_000_000
    with_limit = apply(selection, candidate, 'actual-limit')
    assert with_limit['view']['request']['finance']['loan']['limit']['value'] == 150_000_000_000
    zero = next(row for row in facility if row['observation']['field'] == 'outstanding_amount'
                and row['observation']['value'] == 0 and row['validation']['evidence_status'] == 'validated')
    assert 'calculation_date_mismatch' in preview(with_limit, zero, 'opening_debt')[1]['reasons']
    selection, candidate = preview(with_limit, zero, 'opening_debt', carry_forward=True)
    assert candidate['candidate']['value'] == 0
    with_opening_debt = apply(selection, candidate, 'actual-opening-debt')
    assert command(server, with_opening_debt, 'calculate')['view']['result']['status'] == 'calculated'
