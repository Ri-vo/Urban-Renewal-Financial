"""#299: 시장 가격 근거는 행별로 보존되고, 그 행의 입력이 바뀔 때만 제거된다.

기준 요청: 주택형 둘, 각각 가격 행 하나, 세대수는 product와 일치.
  row-A: S60 100세대 가격 10     row-B: S85 50세대 가격 12
"""
from copy import deepcopy

import pytest

from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.finance_input import model_request
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.session import binding

MARKET = 'user_assumption_with_market_observation'
GENERAL_SALE_MARKET = 'user-market-assumption'
GENERAL_SALE_USER = 'user-input-general-sale'


def candidate(row_id, price, method='approved', ref='approval-' ):
    value = dict(row_id=row_id, price_krw=price, method=method)
    if method == MARKET:
        value['observation'] = dict(id=f'obs-{row_id}', date='2026-10-20', price_krw=price)
    else:
        value['approval_ref'] = ref + row_id
    return value


def two_type_request(template):
    request = deepcopy(template.request)
    a = request['plan']['products'][0]
    b = dict(a, type_id='S85', units=50, private_m2='85', common_m2='40', supply_m2='125', contract_m2='125')
    request['plan']['products'] = [a, b]
    request['scenario']['price_rows'] = [
        dict(row_id='row-A', type_id='S60', units=100, price_krw=10),
        dict(row_id='row-B', type_id='S85', units=50, price_krw=12)]
    return request


@pytest.fixture
def template():
    return build_pipeline(calculate=False)


@pytest.fixture
def pipeline(template):
    return Pipeline(template.response, two_type_request(template), template.mapping, template.screening_service)


def edited(pipeline, change):
    request = deepcopy(pipeline.request)
    change(request)
    pipeline.edit(pipeline.revision, request)
    return pipeline.request


def sale_ref(pipeline):
    return pipeline.request['budget']['base_evidence']['general_sale']['source_ref']


def adopt_both(pipeline, a_method='approved', b_method=MARKET):
    pipeline.adopt_market_price(pipeline.revision, candidate('row-A', 1200, a_method))
    pipeline.adopt_market_price(pipeline.revision, candidate('row-B', 1350, b_method))
    return pipeline.request


def test_second_row_adoption_keeps_the_first_rows_provenance(pipeline):
    request = adopt_both(pipeline)
    assert set(request['p32_price_adoptions']) == {'row-A', 'row-B'}
    assert request['p32_price_adoptions']['row-A'] == candidate('row-A', 1200)
    assert request['p32_price_adoptions']['row-B'] == candidate('row-B', 1350, MARKET)
    assert request['p32_price_adoption'] == candidate('row-B', 1350, MARKET)
    assert [row['price_krw'] for row in request['scenario']['price_rows']] == [1200, 1350]


def test_editing_one_rows_price_drops_only_that_rows_provenance(pipeline):
    adopt_both(pipeline)
    assert sale_ref(pipeline) == GENERAL_SALE_MARKET
    request = edited(pipeline, lambda r: r['scenario']['price_rows'][1].update(price_krw=1400))
    # B(시장 가정)는 사라지고 A(승인)만 남는다. 시장 가정이 하나도 없으므로 출처를 되돌린다.
    assert set(request['p32_price_adoptions']) == {'row-A'}
    assert 'p32_price_adoption' not in request
    assert sale_ref(pipeline) == GENERAL_SALE_USER
    assert request['scenario']['price_rows'][0]['price_krw'] == 1200


def test_surviving_market_assumption_keeps_the_general_sale_reference(pipeline):
    adopt_both(pipeline)
    request = edited(pipeline, lambda r: r['scenario']['price_rows'][0].update(price_krw=1111))
    assert set(request['p32_price_adoptions']) == {'row-B'}
    assert request['p32_price_adoption']['row_id'] == 'row-B'
    assert sale_ref(pipeline) == GENERAL_SALE_MARKET
    request = edited(pipeline, lambda r: r['scenario']['price_rows'][1].update(price_krw=1222))
    assert 'p32_price_adoptions' not in request and 'p32_price_adoption' not in request
    assert sale_ref(pipeline) == GENERAL_SALE_USER


def test_two_market_rows_revert_the_reference_only_after_both_are_gone(pipeline):
    adopt_both(pipeline, a_method=MARKET)
    edited(pipeline, lambda r: r['scenario']['price_rows'][0].update(price_krw=1111))
    assert sale_ref(pipeline) == GENERAL_SALE_MARKET
    edited(pipeline, lambda r: r['scenario']['price_rows'][1].update(price_krw=1222))
    assert sale_ref(pipeline) == GENERAL_SALE_USER


def test_unrelated_edits_keep_every_row_and_other_type_edits_drop_only_that_type(pipeline):
    adopt_both(pipeline)
    # 예산 메모 변경은 가격 행·주택형 어느 쪽도 건드리지 않는다.
    request = edited(pipeline, lambda r: r['budget']['base_evidence']['general_sale'].update(note='메모'))
    assert set(request['p32_price_adoptions']) == {'row-A', 'row-B'}
    assert request['p32_price_adoption']['row_id'] == 'row-B'

    def widen_b(r):
        product = r['plan']['products'][1]
        product.update(private_m2='86', supply_m2='126', contract_m2='126')
    request = edited(pipeline, widen_b)
    # B의 주택형만 바뀌었다: A는 근거를 유지하고 B는 잃는다.
    assert set(request['p32_price_adoptions']) == {'row-A'}
    assert 'p32_price_adoption' not in request


def test_scenario_change_drops_all_provenance(pipeline):
    adopt_both(pipeline)
    request = edited(pipeline, lambda r: r['scenario'].update(scenario_id=r['scenario']['scenario_id'] + '-2'))
    assert 'p32_price_adoptions' not in request and 'p32_price_adoption' not in request


def test_undo_restores_the_previous_row_map(pipeline):
    adopt_both(pipeline)
    pipeline.undo(pipeline.revision)
    request = pipeline.request
    assert set(request['p32_price_adoptions']) == {'row-A'}
    assert request['p32_price_adoption'] == candidate('row-A', 1200)
    assert request['scenario']['price_rows'][1]['price_krw'] == 12


def test_forged_client_provenance_is_ignored(pipeline, template):
    forged = candidate('row-A', 10, MARKET)
    request = edited(pipeline, lambda r: r.update(p32_price_adoption=forged, p32_price_adoptions={'row-A': forged}))
    assert 'p32_price_adoption' not in request and 'p32_price_adoptions' not in request
    adopt_both(pipeline)
    request = edited(pipeline, lambda r: r.update(p32_price_adoptions={'row-B': forged}, p32_price_adoption=forged))
    # 위조 레코드가 아니라 서버가 가진 레코드가 남는다.
    assert request['p32_price_adoptions']['row-B'] == candidate('row-B', 1350, MARKET)
    assert request['p32_price_adoption'] == candidate('row-B', 1350, MARKET)


def test_legacy_single_record_survives_an_unrelated_edit(template):
    request = two_type_request(template)
    request['p32_price_adoption'] = candidate('row-A', 10)
    pipeline = Pipeline(template.response, request, template.mapping, template.screening_service)
    request = edited(pipeline, lambda r: r['scenario']['price_rows'][1].update(price_krw=13))
    assert request['p32_price_adoptions'] == {'row-A': candidate('row-A', 10)}
    assert request['p32_price_adoption'] == candidate('row-A', 10)
    request = edited(pipeline, lambda r: r['scenario']['price_rows'][0].update(price_krw=14))
    assert 'p32_price_adoptions' not in request and 'p32_price_adoption' not in request


def test_provenance_keys_never_reach_the_model_binding(pipeline):
    bare = deepcopy(pipeline.request)
    adopted = adopt_both(pipeline)
    assert 'p32_price_adoptions' in adopted
    assert model_request(adopted).keys() == model_request(bare).keys()
    assert 'p32_price_adoptions' not in model_request(adopted)
    # 두 가격만 다르므로 원래 값으로 되돌려 모델 입력을 같게 만든 뒤 비교한다.
    restored = deepcopy(adopted)
    restored['scenario']['price_rows'] = deepcopy(bare['scenario']['price_rows'])
    restored['scenario']['version'] = bare['scenario']['version']
    restored['budget'] = deepcopy(bare['budget'])
    with_keys, without = binding(restored), binding(bare)
    # input_hash는 근거 키를 포함한 요청 전체를 덮는 것이 원래 설계다. 모델 binding은 움직이면 안 된다.
    assert {k: v for k, v in with_keys.items() if k != 'input_hash'} == {k: v for k, v in without.items() if k != 'input_hash'}
