"""Run generalized assumptions through Review HTTP and verify whole-won ledgers."""

from copy import deepcopy
from fractions import Fraction
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

from domain.finance.p33_underwriting import forward
from services.review_ui.server import create_server
from services.source_geo.redevelopment_seed import CATALOG_EDITION
from services.x1_consumer.finance_input import fixture_scope
from services.x1_consumer.p33 import model_for


@pytest.fixture
def http(monkeypatch):
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    with create_server('127.0.0.1', 0, management_memory=True) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def call(path, body=None, status=200):
            req = Request(f'http://127.0.0.1:{server.server_port}' + path,
                          None if body is None else json.dumps(body).encode(),
                          {'Content-Type': 'application/json'})
            try:
                response = urlopen(req, timeout=10)
            except HTTPError as error:
                response = error
            with response:
                payload = json.load(response)
                assert response.status == status, payload
                return payload

        try:
            yield call
        finally:
            server.shutdown()
            thread.join()


def initialize(http, catalog):
    if not catalog:
        return http('/api/x1/sessions', {'case': 'manual'}, status=201)
    catalog_id = CATALOG_EDITION + ':495'
    source = http('/api/review/project-source?' + urlencode({'catalog_id': catalog_id}))['response']
    assert source['project_review']['status'] == 'catalog_only'
    assert source['project_review']['official_project_id'] is None
    return http('/api/review/sessions', dict(
        source_case='recorded', catalog_id=catalog_id, source_snapshot=source['snapshot_id'],
        site_id=source['records'][0]['site_id'], use_fallback=False, confirm_assumptions=True), status=201)


def command(http, session, operation, *, status=200, **extra):
    return http(f"/api/x1/sessions/{session['session_id']}/commands", dict(
        operation=operation, operation_id=f"{operation}-{session['event_version']}",
        revision=session['view']['revision'], **extra), status=status)


def attach(http, session, template):
    mapping = dict(template['screening_mapping'], plan_version=session['view']['request']['plan']['version'])
    return command(http, session, 'attach_screening', input=template['screening_input'],
                   rule_id=template['rule_id'], mapping=mapping)


def assumptions(request, periods, units, *, sale_price=101):
    r = deepcopy(request)
    def weights(*values):
        return [str(values[i]) if i < len(values) else '0' for i in range(len(periods))]

    def evidence(value, unit='KRW'):
        return dict(value=value, unit=unit, status='assumed', as_of='2026-12-01', note='Package H test assumption')

    def product(key, count, exclusive, common):
        return dict(type_id=key, permit_type_id=key, units=count, allocation='general_sale',
                    private_m2=str(exclusive), common_m2=str(common), other_common_m2='0',
                    supply_m2=str(exclusive + common), contract_m2=str(exclusive + common))

    r['plan'].update(evidence_status='assumed', area_partition='synthetic_assumed',
                     construction_basis='total_gfa_m2', total_units=units + 10,
                     products=[product('A', units, 40, 10), product('B', 3, 50, 20)],
                     allocations=dict(general_sale=units + 3, member_including_reserved=5, rental=2))
    r['plan']['areas'].update(legal_site_area_m2='300', building_footprint_m2='60',
                              other_residential_far_m2='40', commercial_far_m2='10',
                              above_grade_excluded_m2='20', below_grade_gfa_m2='30')
    r['scenario'].update(
        periods=periods, opening_cash_krw=100, construction_rate_krw_m2='2',
        commercial_price_krw_m2='3', receipt_weights=weights(0, 0, 1),
        payment_weights=weights('0.5', 0, '0.5'),
        price_rows=[dict(row_id=key, type_id=key, floor='test', units=n, price_krw=price)
                    for key, n, price in [('A', units, sale_price), ('B', 3, 17)]])
    budget = r['budget']
    budget['coverage'] = 'declared_complete'
    budget['base_evidence'] = {k: dict(status='assumed', note='Package H rate and area assumptions',
                                      source_ref='package-h-test',
                                      as_of='2026-12-01', vat_basis='not_applicable')
                               for k in budget['base_evidence']}
    for side in ('revenues', 'costs'):
        for key, account in budget[side].items():
            economic, cash, index = {'member': (40, 10, 1), 'rental': (20, 20, 3),
                                     'land_rights': (50, 50, 0)}.get(key, (0, 0, 0))
            account.update(economic_total=evidence(economic), cash_total=evidence(cash),
                           weights=['1' if i == index else '0' for i in range(len(periods))])
    r['finance'].update(opening_cash=evidence(100), opening_debt=evidence(0),
                        opening_balance_date=periods[0] + '-01')
    r['finance']['loan'].update(facility_id='user-assumption', borrower_id='hypothetical',
                                purpose='test construction', limit=evidence(300), terms_note='User assumption',
                                annual_rate_bps=evidence(1200, 'bps_per_year'),
                                available_from=periods[0], maturity=periods[3])
    r['finance']['schedule'] = [
        dict(month=month, equity_injection=evidence(0), debt_draw=evidence(300 if i == 0 else 0),
             principal_repayment=evidence(300 if i == 3 else 0), fees_paid=evidence(0),
             equity_distribution=evidence(0), interest_paid=None)
        for i, month in enumerate(periods)]
    r['semantic_scope'] = fixture_scope(r)
    r['project_schedule'] = dict(
        construction_start=periods[0], construction_end=periods[2], sale_start=periods[1],
        payments=[dict(kind=kind, month=periods[index], bps=bps) for kind, index, bps in
                  [('deposit', 1, 3333), ('installment', 3, 3333), ('balance', 4, 3334)]])
    return r


def reconcile(result, periods, units, sale_price=101):
    assert result['status'] == 'calculated', result.get('missing_inputs')
    sale = units * sale_price + 3 * 17
    gfa = units * 50 + 3 * 70 + 40 + 10 + 20 + 30
    cost = gfa * 2
    first_collection = int(sale * Fraction(3333, 10000) + Fraction(1, 2))
    first_two_collections = int(sale * Fraction(6666, 10000) + Fraction(1, 2))
    receipts = [0, first_collection + 10, 30, first_two_collections - first_collection + 20,
                sale - first_two_collections]
    lines = {line['id']: line for line in result['lines']}
    assert result['quantity']['values']['general_sale_units'] == str(units + 3)
    assert result['quantity']['values']['construction_basis_area_m2'] == str(gfa)
    assert lines['general_sale']['economic_total'] == sum(lines['general_sale']['allocations']) == sale
    assert lines['general_sale']['provenance']['payment_basis'] == 'user_monthly_installment_assumption'
    assert lines['commercial']['allocations'][2] == 30
    assert lines['construction']['economic_total'] == cost
    assert result['economics']['project_profit'] == sale + 90 - cost - 50 - 9
    balance, debt, peak, shortfall = 100, 0, 0, 0
    for i, (month, actual) in enumerate(zip(periods, result['periods'], strict=True)):
        receipt = receipts[i] if i < len(receipts) else 0
        spend = {0: cost // 2 + 50, 2: cost // 2}.get(i, 0)
        draw, repayment = (300 if i == 0 else 0), (300 if i == 3 else 0)
        interest = debt // 100
        balance += receipt - spend + draw - repayment - interest
        peak = max(peak, debt + draw)
        debt += draw - repayment
        shortfall = max(shortfall, -balance)
        assert (actual['month'], actual['receipts'], actual['payments'], actual['project_cf'],
                actual['debt_draw'], actual['principal_repayment'], actual['interest_paid'],
                actual['closing_cash'], actual['closing_debt']) == (
                    month, receipt, spend, receipt - spend, draw, repayment, interest, balance, debt)
    assert peak == 300 and result['closing_debt'] == 0
    assert result['maximum_cash_deficit'] == shortfall
    assert result['closing_cash'] == 100 + sale + 60 - cost - 50 - 9


@pytest.mark.parametrize('catalog,units,months', [(True, 2, 8), (False, 4, 9)])
def test_simulate_from_catalog_and_manual_http(http, catalog, units, months):
    session = initialize(http, catalog)
    template = session['view']
    assert template['request']['scenario']['price_rows'] is None
    blocked = command(http, session, 'calculate')
    assert blocked['view']['result']['status'] == 'blocked_missing_inputs'
    periods = [f'2031-{i:02d}' for i in range(1, months + 1)]
    r = assumptions(template['request'], periods, units)
    edited = command(http, blocked, 'edit', request=r)
    assert edited['view']['result'] is None
    calculated = command(http, attach(http, edited, template), 'calculate')
    view = calculated['view']
    assert not view['actual_project_verified'] and view['legal_status'] == 'needs_expert'
    assert not view['claim_boundary'].get('verified_site_identity')
    reconcile(view['result'], periods, units)
    assert forward(model_for(view))['periods'] == view['result']['periods']

    path = f"/api/x1/sessions/{calculated['session_id']}"
    risk = http(path + '/risk/baseline')
    sensitivity = http(path + '/risk/run', dict(baseline=risk, operation_id='h-risk',
                       variable='interest_rate', values=[1200, 2400],
                       goal={'metric': 'project_profit', 'target': 0}))
    assert [p['metrics']['project_profit']['delta'] for p in sensitivity['points']] == [0, -9]
    stress = http(path + '/fixed-stress', dict(baseline=risk, operation_id='h-stress', terms=dict(
        version='fixed-stress-1', streams=['general_sale', 'commercial'],
        sales_start=dict(general_sale=periods[1], commercial=periods[2]),
        other_revenues_unaffected=True, financing_fixed=True)))['result']
    assert stress['state'] == 'calculated'
    assert stress['delta']['direct_construction'] == str((units * 50 + 310) // 5)
    assert stress['streams']['stress']['general_sale']['allocations'][4:] == (
        stress['streams']['baseline']['general_sale']['allocations'][1:-3])

    alternative = initialize(http, catalog)
    revised = deepcopy(r)
    revised['scenario']['price_rows'][0]['price_krw'] += 9
    revised['project_schedule']['payments'][1]['month'] = periods[2]
    alternative = command(http, alternative, 'edit', request=revised)
    alternative = command(http, attach(http, alternative, template), 'calculate')
    comparison = http('/api/x1/compare', dict(baseline_session_id=calculated['session_id'],
                      baseline_event_version=calculated['event_version'], alternative_session_id=alternative['session_id'],
                      alternative_event_version=alternative['event_version']))['comparison']
    assert comparison['state'] == 'comparable'
    assert comparison['metrics']['project_profit']['delta'] == units * 9
    assert comparison['periods'][2]['metrics']['receipts']['delta'] > 0
    undone = command(http, alternative, 'undo')
    assert undone['view']['request'].get('project_schedule') is None
    assert undone['view']['result'] is None
    assert http(path)['view']['result'] == view['result']
    if catalog:
        request = view['request']
        token = view['result']['binding']
        project = http('/api/management/projects', dict(
            proposal_id='package-h-catalog', site={'id': token['site_id']},
            plan_ref=token['plan_id'], scenario_ref=token['scenario_id'],
            source_snapshot=dict(snapshot_id=view['snapshot_id'], source_version=view['source']['source_version']),
            provenance={'source': 'package-h-simulation'}, management_start_date=periods[0] + '-01',
            baseline=dict(finance_input=request, decision='hold', note='Review assumed funding'),
            decision_reference=dict(decision='hold', note='Review assumed funding', session_id=calculated['session_id'],
                                    event_version=calculated['event_version'], input_hash=token['input_hash'])), status=201)
        decision = http(f"/api/management/projects/{project['id']}/registration-decision")
        assert decision['status'] == 'captured'
        assert decision['snapshot']['input_hash'] == token['input_hash']
        assert project['registration']['baseline']['finance_input']['project_schedule'] == request['project_schedule']


def test_schedule_validation_and_incomplete_simulation_http(http):
    session = initialize(http, False)
    template = session['view']
    r = assumptions(template['request'], [f'2033-{i:02d}' for i in range(1, 6)], 2)
    for error, mutate in [
        ('payment_total_exceeded', lambda t: t['payments'][0].update(bps=5000)),
        ('payment_outside_sales_period', lambda t: t.update(sale_start='2033-03')),
        ('payment_outside_sales_period', lambda t: t['payments'][-1].update(month='2033-06')),
        ('payment_order', lambda t: t['payments'][1].update(month='2033-05') or t['payments'][-1].update(month='2033-04')),
        ('duplicate_payment', lambda t: t['payments'].insert(1, dict(t['payments'][0]))),
    ]:
        invalid = deepcopy(r)
        mutate(invalid['project_schedule'])
        assert command(http, session, 'edit', status=422, request=invalid)['error'] == 'project_schedule_' + error
    pending = deepcopy(r)
    pending['project_schedule']['payments'][-1]['bps'] = None
    edited = command(http, session, 'edit', request=pending)
    incomplete = command(http, attach(http, edited, template), 'calculate')['view']['result']
    assert incomplete['reason'] == 'general_sale_payment_schedule_incomplete'
    assert incomplete['economics'] is incomplete['periods'] is None
    assert next(line for line in incomplete['lines'] if line['id'] == 'general_sale')['economic_total'] == 253

    for key in ('price', 'cost', 'loan'):
        unresolved = deepcopy(r)
        if key == 'price':
            unresolved['scenario']['price_rows'][0]['price_krw'] = None
        elif key == 'cost':
            unresolved['scenario']['construction_rate_krw_m2'] = None
        else:
            unresolved['finance']['loan']['limit']['value'] = 299
        edited = command(http, initialize(http, False), 'edit', request=unresolved)
        result = command(http, attach(http, edited, template), 'calculate')['view']['result']
        assert result['status'] == 'blocked_missing_inputs'
        assert result['economics'] is result['periods'] is None
        if key == 'loan':
            assert result['reason'] == 'loan_limit_exceeded'


def test_spatial_and_market_assumptions_feed_current_finance_run(http, monkeypatch):
    """Replace source retrieval only. Exercise the application routes and adoption binding."""
    from services.market_intelligence import geographic

    pnu = '1111010100100010000'
    summary = dict(parcel_area_m2=280, parcel_count=1, missing_pnus=[], coverage='partial')
    queries = []

    def parcel_source(query):
        queries.append(query)
        return summary

    observation = dict(id='11110:203001:1:1', price_krw=809, exclusive_m2='42', date='2030-01-11')
    market = dict(analysis=dict(sample_version='a' * 64, observations=[observation],
                                period=['2030-01-01', '2030-01-31']),
                  filters={}, context={'pnus': [pnu]}, districts=['11110'], parcel_editions={},
                  sources={'transactions': {'edition_id': geographic.SOURCES['transactions']}})
    monkeypatch.setattr('services.review_ui.spatial_summary.summary', parcel_source)
    monkeypatch.setattr('services.market_intelligence.geographic.query', lambda *args, **kw: deepcopy(market))
    monkeypatch.setattr('services.market_intelligence.geographic_adoption.query', lambda *args, **kw: deepcopy(market))

    session = initialize(http, True)
    template = session['view']
    assert template['request']['plan']['areas']['legal_site_area_m2'] is None
    monkeypatch.setattr('services.review_ui.source_geo_postgres.database_mode', lambda: True)
    spatial = http('/api/atlas/spatial-summary', {'pnus': [pnu]})
    query = 'pnus=' + pnu
    packet = http('/api/p32/geographic-market?' + query)
    assert queries == ['pnu=' + pnu]
    assert packet['analysis']['observations'][0] == observation
    assert http(f"/api/x1/sessions/{session['session_id']}")['view']['request'] == template['request']

    periods = [f'2031-{i:02d}' for i in range(1, 9)]
    r = assumptions(template['request'], periods, 3)
    r['plan']['areas']['legal_site_area_m2'] = str(spatial['parcel_area_m2'])
    r['scenario']['price_rows'][0]['price_krw'] = None
    edited = command(http, session, 'edit', request=r)
    edited = attach(http, edited, template)
    path = f"/api/x1/sessions/{session['session_id']}"
    intent = dict(market_query=query, observation_id=observation['id'],
                  sample_version=packet['analysis']['sample_version'], row_id='A', price_krw=141,
                  scenario_id=r['scenario']['scenario_id'], revision=edited['view']['revision'],
                  event_version=edited['event_version'])
    preview = http(path + '/market-price/preview', intent)
    assert preview['candidate']['observation']['price_krw'] == 809
    assert preview['candidate']['price_krw'] == 141
    assert http(path)['view']['request']['scenario']['price_rows'][0]['price_krw'] is None
    adopted = http(path + '/market-price/apply', dict(intent, confirmed=True, operation_id='h-market',
                   confirmation_token=preview['confirmation_token']))
    current = command(http, adopted, 'calculate')
    reconcile(current['view']['result'], periods, 3, sale_price=141)
    request = current['view']['request']
    assert request['p32_price_adoption']['observation'] == observation
    assert request['project_schedule'] == r['project_schedule']
    assert request['plan']['areas']['legal_site_area_m2'] == '280'
    undone = command(http, current, 'undo')
    assert undone['view']['result'] is None
    assert undone['view']['request']['scenario']['price_rows'][0]['price_krw'] is None
    assert undone['view']['request']['project_schedule'] == r['project_schedule']
