"""C2-C4: regressions at the existing producer-to-report boundary."""
from copy import deepcopy

from services.ax import comparables
from services.ax.review import report, select_report, standard_evidence


def snapshot(market, *, discovery=None, candidate=None):
    comparison = dict(market=market, construction_cost=dict(
        contract_history=dict(state='unavailable', reason='contract_history_retrieval_failed')))
    return dict(binding=dict(session_id='current'), sections=dict(
        profile=dict(rows=[]), comparisons=comparison, evidence=discovery or {},
        standard_evidence=standard_evidence(comparison),
        development=dict(current_plan=dict(products=[]),
                         current_schedule=dict(construction_start='2027-01'),
                         candidate=candidate or dict(status='not_requested')),
        legal={}, macro=dict(status='unavailable', reason='macro_producer_not_connected'),
        pf={}, economics=dict(status='unavailable', reason='eligible_current_run_required'),
        candidate_economics=dict(status='not_requested'), risk={},
        bilateral=dict(alternatives=[], contractor_scope='fixture',
                       association=dict(rows=[], status='unavailable', reason='fixture', limitation='fixture')),
        next_checks=[], limitations=[]))


def test_supply_failure_is_distinct_from_successful_empty_selection(monkeypatch):
    monkeypatch.setattr(comparables, 'get_sites', lambda: None)
    failed = comparables.supply_references('서울특별시 구로구', '2026-01-01', 100)
    assert failed['state'] == 'unavailable'
    assert failed['reason'] == 'reviewed_supply_snapshot_unavailable'
    assert failed.get('sample_count') is None
    monkeypatch.setattr(comparables, 'get_sites', lambda: {})
    empty = comparables.supply_references('서울특별시 구로구', '2026-01-01', 100)
    assert empty['state'] == 'insufficient_data'
    assert empty['sample_count'] == 0


def test_report_preserves_failures_and_only_shows_available_reference_rows():
    market = dict(state='partial', reason='market_retrieval_failed',
                  reviewed_supply=dict(state='unavailable', reason='reviewed_supply_snapshot_unavailable'),
                  area_comparison=dict(state='insufficient_data', market_state='unavailable',
                                       market_reason='market_retrieval_failed'))
    data = snapshot(market)
    result = report(data)
    tables = {table['id']: table for table in result['tables']}
    assert tables['market_transactions']['state'] == 'unavailable'
    assert tables['market_age_area']['reason'] == 'market_retrieval_failed'
    assert tables['market_supply']['reason'] == 'reviewed_supply_snapshot_unavailable'
    assert tables['contract_history']['reason'] == 'contract_history_retrieval_failed'
    assert tables['current_economics']['reason'] == 'eligible_current_run_required'
    assert not {'market_competition', 'market_resupply', 'market_discovery'} & tables.keys()
    assert all(set(section['table_ids']) <= tables.keys() for section in result['sections'])


def test_report_consumes_existing_candidate_and_market_references_without_adopting():
    source = dict(edition='fixture', notice_key='n1')
    market = dict(reviewed_supply=dict(
        state='insufficient_data', sample_count=0,
        competition=[dict(source=source, competition=[dict(rate=12)])],
        remaining_or_resupply=[dict(source=source, kind='resupply', units=5)]))
    assumption = dict(status='assumed', value='1234', evidence='development_scale')
    candidate = dict(status='partial', plan=dict(products=[]),
                     assumptions=dict(total_gfa=assumption),
                     schedule=dict(construction_start='2028-01'),
                     construction_duration=dict(base_months_p50=30), binding=dict(session_id='current'))
    discovery = dict(market=dict(state='available', candidates=[
        dict(name='fixture', relationship='unverified')]), binding=dict(session_snapshot='edition'))
    data = snapshot(market, discovery=discovery, candidate=candidate)
    before = deepcopy(data)
    result = report(data)
    tables = {table['id']: table for table in result['tables']}
    assert data == before
    assert len(result['sections']) == 8
    assert tables['market_competition']['rows'][0]['source'] == source
    assert tables['market_resupply']['rows'][0]['units'] == 5
    assert tables['market_discovery']['rows'][0]['relationship'] == 'unverified'
    assert tables['development_assumptions']['rows'][0]['assumption'] == assumption
    current, alternative = tables['development_schedule']['rows']
    assert current['schedule']['construction_start'] == '2027-01'
    assert alternative['schedule']['construction_start'] == '2028-01'
    assert alternative['scope'] == 'unadopted_preliminary_candidate'
    assert alternative['construction_duration'] == candidate['construction_duration']
    assert all(set(section['table_ids']) <= tables.keys() for section in result['sections'])



def test_macro_report_uses_preserved_reference_data_without_adoption():
    data = snapshot({})
    observation = dict(indicator_id='bok_base_rate', label='한국은행 기준금리',
                       status='reference_only', rate_percent='2.75', observation_date='2026-12-10',
                       revision=2, snapshot_id='ecos-2', unit='annual_percent')
    data['sections']['macro'] = dict(status='partial', reason='macro_indicators_incomplete',
        reference_date='2026-12-12', period_start='2025-12-12', applied_to_finance=False,
        observations=[observation], series=[dict(indicator_id='bok_base_rate',
            label=observation['label'], observations=[observation])])
    before = deepcopy(data)
    result = report(data)
    table = next(table for table in result['tables'] if table['id'] == 'macro_reference')
    assert table['rows'][0]['rate_percent'] == '2.75'
    assert table['rows'][0]['snapshot_id'] == 'ecos-2'
    assert table['reason'] == 'macro_indicators_incomplete'
    chart = next(chart for chart in result['charts'] if chart['id'] == 'macro_bok_base_rate')
    assert chart['points'][0]['y'] == 2.75
    assert chart['points'][0]['revision'] == 2
    assert data == before



def test_reader_facing_summary_preserves_typed_evidence_and_selection():
    data = snapshot({})
    data['sections']['profile']['rows'] = [
        dict(field='total_units', value=983, scope='current_session_plan', status='available')]
    data['sections']['economics'] = dict(status='partial', scope='detached_report_current_inputs',
        rows=[dict(metric='cost_before_finance', label='금융비 전 지원 공사비', unit='KRW',
                   value=392749198469, status='supported'),
              dict(metric='finance_cost', unit='KRW', value=None, status='unavailable',
                   reason='finance_cost_scope_unresolved', missing_inputs=['finance'])])
    data['sections']['next_checks'] = [
        dict(field='sale_price', priority='P3', state='unconfirmed', scope='current_session'),
        dict(field='construction.vat_basis', priority='P1', state='unconfirmed',
             affected_metrics=['cost_before_finance'], scope='current_session'),
        dict(field='construction.vat_basis', priority='P2', state='unconfirmed', scope='current_session'),
        dict(field='construction_duration', state='unsupported', scope='current_session')]
    before = deepcopy(data)
    result = report(data)
    tables = {table['id']: table for table in result['tables']}
    cost, gap = tables['current_economics']['rows']
    assert cost['value'] == 392749198469 and cost['unit'] == 'KRW'
    assert cost['label'] == cost['display_label'] == '공사비(금융비용 제외)'
    assert '도급계약금액' in cost['display_definition']
    assert gap['value'] is None and gap['reason'] == 'finance_cost_scope_unresolved'
    assert gap['display_missing_inputs'] == ['금융 조건']
    highlights = tables['review_highlights']['rows']
    assert [row['value'] for row in highlights] == [983, 392749198469]
    assert highlights[1]['scope'] == 'detached_report_current_inputs'
    checks = tables['priority_checks']['rows']
    assert [row['source_check_row'] for row in checks] == [2, 1]
    assert checks[0]['display_affected_metrics'] == ['공사비(금융비용 제외)']
    assert len(tables['next_checks']['rows']) == 4
    selected = select_report(result, section_ids=['economics'])
    assert 'review_highlights' not in {table['id'] for table in selected['tables']}
    assert data == before
