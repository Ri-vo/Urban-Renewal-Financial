"""Bind actual B1 Site evidence to an explicit DEV1 scenario in one session."""
from copy import copy, deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation
import math

from domain.finance.dev1_model import LIMITATIONS, ContractError
from domain.finance.dev1_model import binding as model_binding, calculate_fresh as model_calculate_fresh
from domain.quantity.c1_engine import ContractError as QuantityContractError, calculate as c1_calculate
from services.data_adapter.consumer import atlas_screening_input
from services.data_adapter.service import digest

from .finance_input import convert_legacy_request, model_request, reason as semantic_reason, unsupported_totals
from .project_schedule import general_sale_weights

FINANCING_INPUT_ERRORS = frozenset({
    'unsupported_interest_mode',
})


def _expected_payment_pattern_bps(periods, construction_start, construction_end, pattern):
    if not periods or not isinstance(construction_start, str) or not isinstance(construction_end, str):
        return None
    if construction_start > construction_end or construction_start not in periods or construction_end not in periods:
        return None
    start_idx = periods.index(construction_start)
    end_idx = periods.index(construction_end)
    active = list(range(start_idx, end_idx + 1))
    k = len(active)
    try:
        sy, sm = map(int, construction_start.split('-'))
        ey, em = map(int, construction_end.split('-'))
    except ValueError:
        return None
    if k <= 0 or k != (ey - sy) * 12 + em - sm + 1 or periods[start_idx:end_idx + 1] != [
        f'{(sy * 12 + sm - 1 + j) // 12:04d}-{(sy * 12 + sm - 1 + j) % 12 + 1:02d}' for j in range(k)
    ]:
        return None
    active_bps = [0] * k
    if pattern == 'uniform':
        base = 10_000 // k
        rem = 10_000 - base * k
        offset = (k - rem) // 2
        for j in range(k):
            active_bps[j] = base + (1 if offset <= j < offset + rem else 0)
    elif pattern == 'mid_concentrated':
        if k == 1:
            active_bps[0] = 10_000
        elif k == 2:
            active_bps[0] = 5000
            active_bps[1] = 5000
        else:
            center = (k - 1) / 2
            half = (k + 1) / 2
            raw = [0.25 + 0.75 * (math.cos(((j - center) / half) * (math.pi / 2)) ** 2) for j in range(k)]
            sum_raw = sum(raw)
            exact = [(10_000 * v) / sum_raw for v in raw]
            floors = [math.floor(v) for v in exact]
            rem = 10_000 - sum(floors)
            order = sorted(range(k), key=lambda a: (-(exact[a] - floors[a]), abs(a - center), a))
            for idx in range(k):
                active_bps[idx] = floors[idx]
            for idx in range(rem):
                active_bps[order[idx]] += 1
    else:
        return None
    bps = [0] * len(periods)
    for j, period_idx in enumerate(active):
        bps[period_idx] = active_bps[j]
    return bps


def _validate_construction_benchmark(request):
    meta = request.get('construction_benchmark')
    if meta is None:
        return
    if not isinstance(meta, dict) or not isinstance(meta.get('benchmark_version'), str) or not meta['benchmark_version'].strip():
        raise ContractError('invalid_construction_benchmark_metadata')


def _validate_sale_price_benchmarks(request):
    meta = request.get('sale_price_benchmarks')
    if meta is None:
        return
    if (not isinstance(meta, dict) or not isinstance(meta.get('benchmark_version'), str)
            or not meta['benchmark_version'].strip() or not isinstance(meta.get('rows'), dict)):
        raise ContractError('invalid_sale_price_benchmark_metadata')


def binding(request):
    general_sale_weights(request)
    _validate_construction_benchmark(request)
    _validate_sale_price_benchmarks(request)
    token=model_binding(model_request(request), construction_total=request.get('p33_construction_total'))
    token['input_hash']=digest(request)
    return token


def calculate(request,expected):
    _validate_construction_benchmark(request)
    _validate_sale_price_benchmarks(request)
    raw=model_request(request)
    amount=request.get('p33_construction_total')
    weights = general_sale_weights(request)
    carried = False
    # Always preserve the raw validation/missing/binding behavior first.
    try:
        result=model_calculate_fresh(raw,construction_total=amount,general_sale_weights=weights)
        raw_token=result['binding']
    except ContractError as error:
        if str(error) not in FINANCING_INPUT_ERRORS:
            raise
        raw_token=model_binding(raw,construction_total=amount,general_sale_weights=weights)
        carried = hasattr(error, 'independent')
        # Finance terms are unusable, so every debt, cash and profit total stays absent (#296).
        # Only totals DEV1 computed without loan or schedule inputs are kept, and the
        # violated state keeps Risk/P33/P35 treating the run as a financing failure.
        result = dict(status='blocked_missing_inputs', reason=str(error), missing_inputs=[],
                      economics=None, periods=None, actual_project_verified=False,
                      product_contract_approved=False, currency='KRW', period_unit='month',
                      limitations=list(LIMITATIONS),
                      financing_constraints={'state': 'violated', 'violations': [str(error)]},
                      **deepcopy(getattr(error, 'independent', {})))
    token={**raw_token, 'input_hash': digest(request)}
    if weights is not None and result.get('status') == 'blocked_missing_inputs' and 'general_sale.weights' in result['missing_inputs']:
        result['reason'] = 'general_sale_payment_schedule_incomplete'
    result['binding']=token
    result['input_snapshot']=deepcopy(request)
    benchmark_meta = request.get('construction_benchmark')
    if isinstance(benchmark_meta, dict) and isinstance(result.get('limitations'), list):
        for section in ('cost', 'duration'):
            for note in (benchmark_meta.get(section) or {}).get('limitations') or []:
                if isinstance(note, str) and note not in result['limitations']:
                    result['limitations'].append(note)
    sale_bench_meta = request.get('sale_price_benchmarks')
    if isinstance(sale_bench_meta, dict) and isinstance(result.get('limitations'), list):
        has_market_assumed = any(
            isinstance(rec, dict) and rec.get('value_kind') == 'market_assumed'
            for rec in (sale_bench_meta.get('rows') or {}).values()
        )
        if has_market_assumed:
            sale_note = 'Market-based sale price benchmark assumptions are comparable references, not official project sale prices.'
            if sale_note not in result['limitations']:
                result['limitations'].append(sale_note)
    if expected!=token:
        result.update(status='stale',economics=None,periods=None,reason='binding_mismatch')
        for k in ('scoped_metrics','priced_sale_rows','project_cash_flow','pre_financing_summary','financing_cost_dependency','lines','quantity','closing_cash','maximum_cash_deficit','no_modeled_cash_shortfall'):
            result.pop(k,None)
        result.pop('finance_cost_scenarios', None)
        result.pop('finance_cost_assumption', None)
        return result
    code=semantic_reason(request)
    if not code:
        return result
    if result['status']=='calculated':
        # No contaminated current totals, line allocations or deltas escape X1.
        blocked=dict(binding=token,status='blocked_missing_inputs',reason=code,semantic_reason=code,
                     missing_inputs=['semantic_scope'],economics=None,periods=None,
                     actual_project_verified=False,product_contract_approved=False,
                     currency='KRW',period_unit='month',limitations=result['limitations'])
        if display:=display_only_metrics(request,result):
            blocked['display_only_metrics']=display
        return blocked
    # Semantic errors are a separate blocking cause from missing inputs and financing violations.
    result['semantic_reason']=code
    if carried:
        # A loan-terms error used to leave no totals at all; with a semantic error on top, keep it
        # that way so no comparison, Risk/P33 baseline or registration gate newly opens (#296).
        result.pop('scoped_metrics', None)
        result.pop('priced_sale_rows', None)
        result.pop('project_cash_flow', None)
        result.pop('pre_financing_summary', None)
        return result
    if unsupported := (unsupported_totals(request) if result.get('scoped_metrics') or result.get('finance_cost_scenarios') else set()):
        for key in unsupported:
            (result.get('scoped_metrics') or {}).pop(key, None)
            for scenario in (result.get('finance_cost_scenarios') or {}).values():
                scenario.pop(key, None)
        result.pop('project_cash_flow', None)
        result.pop('pre_financing_summary', None)
        unavailable = result.setdefault('unavailable_metrics', {})
        # 의미 선언 때문에 빼는 합계는 모두 사유와 함께 남긴다. 키 목록을 따로 두면 추가 조달 필요액·잔여 자금 같은
        # 합계가 이유 없이 사라진다(#371). 이미 다른 사유가 있는 지표는 setdefault가 덮지 않는다.
        for key in unsupported | {'project_cash_flow'}:
            unavailable.setdefault(key, {'reason': code, 'missing_inputs': ['semantic_scope']})
    return result

def display_only_metrics(request, result):
    """Totals of a calculated Run that its semantic error does not touch, for display only (#296).

    DEV1 never reads ``semantic_scope`` (``model_request`` drops it), so the side whose
    declaration is valid keeps the value a corrected declaration would give. The margin
    needs both sides and is always dropped. These values open no gate: they are not
    ``scoped_metrics``, ``lines`` or ``priced_sale_rows``, which every comparison, Risk,
    P33, P35, Management and claims gate reads.
    """
    excluded=unsupported_totals(request)
    if not excluded:
        return None
    values=dict(revenue=result['economics']['revenue'],cost_before_finance=result['economics']['cost_before_finance'],
                duration=len(result['periods']))
    return {key:value for key,value in values.items() if key not in excluded}


CONTRACT = 'x1-session-candidate-1'


def source_view(response):
    """Preserve failure/empty/fallback as separate visible states, never successful zero."""
    from services.data_adapter.service import VERSION, STATES
    if response.get('contract_version') != VERSION or response.get('state') not in STATES:
        raise ValueError('incompatible_B1_contract')
    atlas_screening_input(response)
    return deepcopy(dict(contract_version=CONTRACT, mode=response['mode'],
        state=response['state'], freshness=response['freshness'],
        snapshot_id=response['snapshot_id'], source_version=response['source_version'],
        sites=response['records'], fallback=response.get('fallback'),
        can_select=bool(response['records']) and response['state'] in ('ready','partial','missing_fields'),
        screening_state='needs_data', legal_status='needs_expert'))


MARKET_ASSUMPTION = 'user_assumption_with_market_observation'


def _price_adoptions(request):
    """행별 시장 가격 근거 매핑. 단수 키만 있는 이전 저장본은 한 행짜리 매핑으로 읽는다."""
    adoptions = request.get('p32_price_adoptions')
    if isinstance(adoptions, dict):
        return adoptions
    latest = request.get('p32_price_adoption')
    return {latest['row_id']: latest} if isinstance(latest, dict) and 'row_id' in latest else {}


def _market_assumption(adoptions):
    return any(record.get('method') == MARKET_ASSUMPTION for record in adoptions.values())


def _surviving_price_adoptions(before, after, adoptions):
    """그 행·그 행 주택형의 product·scenario_id가 모두 그대로인 행의 근거만 남긴다."""
    if not adoptions or after['scenario']['scenario_id'] != before['scenario']['scenario_id']:
        return {}

    def rows(request):
        return {row['row_id']: row for row in request['scenario']['price_rows'] or []
                if isinstance(row, dict) and 'row_id' in row}

    def products(request, type_id):
        return [item for item in request['plan'].get('products') or []
                if isinstance(item, dict) and item.get('type_id') == type_id]

    old_rows, new_rows = rows(before), rows(after)
    return {row_id: deepcopy(record) for row_id, record in adoptions.items()
            if row_id in old_rows and new_rows.get(row_id) == old_rows[row_id]
            and products(before, old_rows[row_id].get('type_id')) == products(after, old_rows[row_id].get('type_id'))}


RESTORE_UNVERIFIED_NOTE = '저장본 복원 · 근거 재검증 실패 · 미확인'


def _demote_pf(request, target):
    """재검증에 실패한 PF 근거: 값은 두고 출처를 떼어 미확인 가정으로 바꾼다."""
    if target != 'interest_rate':
        return
    finance = request['finance']
    value = {k: v for k, v in finance['loan']['annual_rate_bps'].items() if k != 'source_ref'}
    value.update(status='assumed', note=RESTORE_UNVERIFIED_NOTE)
    finance['loan']['annual_rate_bps'] = value


class Session:
    def __init__(self, response, request, mapping, *, trusted_pf=False):
        response, request, mapping = deepcopy((response, request, mapping))
        seam = atlas_screening_input(response)
        if len(seam['sites']) != 1:
            raise ValueError('select_exactly_one_site')
        site = seam['sites'][0]
        expected = dict(site_id=site['site_id'], site_version=site['version'],
                        snapshot_id=response['snapshot_id'], plan_site_id=request['plan']['site_id'])
        if set(mapping) != {*expected, 'basis'} or not mapping['basis'] or any(
                mapping[k] != v for k, v in expected.items()):
            raise ValueError('explicit_site_mapping_required')
        for value in (request['finance']['loan'].get('annual_rate_bps'),):
            if not trusted_pf and isinstance(value, dict) and str(value.get('source_ref', '')).startswith('pf:'):
                raise ValueError('invalid_pf_adoption_initialization')
        binding(request)
        self.response, self.request, self.mapping = response, request, mapping
        self.revision, self.sequence = 1, 0
        self.history, self.pending, self.current = [], None, None
        self.calculation_error = None
        # 저장본 복원 명령의 근거 재검증 판정(#317). 복원으로 만든 세션에만 붙는다.
        self.restore_verification = None

    def view(self):
        from .finance_safety import derive_calculation_status, finance_safety
        calc_state = (
            'error' if self.calculation_error
            else ('current' if self.current is not None
                  else ('calculating' if self.pending else 'stale'))
        )
        try:
            quantity_result = c1_calculate(self.request['plan'])
        except (QuantityContractError, KeyError, TypeError, ValueError):
            quantity_result = None
        value = deepcopy(dict(contract_version=CONTRACT, revision=self.revision, request_sequence=self.sequence, mode=self.response['mode'],
            source_state=self.response['state'], freshness=self.response['freshness'],
            snapshot_id=self.response['snapshot_id'], mapping=self.mapping,
            source=self.response, request=self.request, result=self.current,
            quantity_result=quantity_result, can_undo=bool(self.history),
            calculation_state=calc_state,
            calculation_error=self.calculation_error,
            screening_state='needs_data', legal_status='needs_expert'))
        value['calculation_status'] = derive_calculation_status(value)
        if self.restore_verification is not None:
            value['restore_verification'] = deepcopy(self.restore_verification)
        value['finance_safety'] = finance_safety(value)
        return value

    def _check(self, expected):
        if type(expected) is not int or expected != self.revision:
            raise ValueError('revision_conflict')

    def edit(self, expected_revision, replacement, *, market_bundle=None):
        self._check(expected_revision)
        candidate = self._edited(replacement, market_bundle=market_bundle)
        plan = candidate['plan']
        previous = self.request['plan']
        retained = previous['evidence_ids'] if plan.get('products') == previous.get('products') else []
        if isinstance(plan.get('evidence_ids'), list):
            plan['evidence_ids'] = [ref for ref in plan['evidence_ids']
                                    if not (isinstance(ref, str) and ref.startswith('housing-mix|'))
                                    or ref in retained]
        from services.review_ui.project_review import initialize_housing_mix
        initialized = initialize_housing_mix(self.response, candidate, bundle=market_bundle)
        if initialized is not candidate:
            from services.market_intelligence.sale_price_benchmark import populate_finance_sale_prices
            candidate, _ = populate_finance_sale_prices(self.response, initialized, bundle=market_bundle)
        self._record_edit(candidate, scenario_only=False)

    def _edited(self, replacement, *, trusted_pf=frozenset(), trusted_prices=None,
                trusted_benchmarks=None, market_bundle=None):
        """edit 규칙을 적용한 새 request. trusted_*는 restore가 서버에서 다시 확인한 근거만 넘긴다."""
        replacement = deepcopy(replacement)
        if any(replacement['plan'][k] != self.request['plan'][k] for k in ('site_id','plan_id')):
            raise ValueError('plan_identity_not_editable')
        plan, previous_plan = replacement['plan'], self.request['plan']
        evidence_ids = plan.get('evidence_ids')
        if isinstance(evidence_ids, list):
            options = self.response.get('project_review', {}).get('regional_evidence', {}).get('assumptions', {})
            regional_ids = {value['evidence_id']: key for key, value in options.items()}
            old_member = (previous_plan.get('allocations') or {}).get('member_including_reserved')
            new_member = (plan.get('allocations') or {}).get('member_including_reserved')
            member_refs = [ref for ref in evidence_ids if isinstance(ref, str)
                           and ref.startswith(('regional-existing-households:', 'regional-planned-member:'))]
            preview = None
            if (old_member is None and type(new_member) is int and member_refs
                    and plan.get('evidence_status') == 'assumed'):
                from services.review_ui.project_review import member_input_preview
                preview = member_input_preview(self.response, previous_plan)
            for ref in list(evidence_ids):
                if isinstance(ref, str) and ref.startswith(('regional-existing-households:', 'regional-planned-member:')):
                    retained = (ref in previous_plan['evidence_ids'] and type(old_member) is int
                                and type(new_member) is int and old_member == new_member)
                    verified = preview and preview['evidence_id'] == ref and preview['value'] == new_member
                    if plan.get('evidence_status') != 'assumed' or not (retained or verified):
                        evidence_ids.remove(ref)
                    continue
                if not isinstance(ref, str) or not ref.startswith('regional-assumption:'):
                    continue
                key = regional_ids.get(ref)
                if key is None or plan.get('evidence_status') != 'assumed':
                    raise ValueError('invalid_regional_assumption_selection')
                if key == 'total_units':
                    if ref not in previous_plan['evidence_ids']:
                        raise ValueError('invalid_regional_assumption_selection')
                    if plan.get(key) != options[key]['value']:
                        evidence_ids.remove(ref)
                elif str(plan['areas'].get(key)) != options[key]['value']:
                    raise ValueError('invalid_regional_assumption_selection')
        replacement['plan']['version'] = self.request['plan']['version'] + 1
        replacement['scenario']['plan_version'] = replacement['plan']['version']
        # PF evidence can only be introduced by the server-owned adoption command.
        value = replacement['finance']['loan'].get('annual_rate_bps')
        previous = self.request['finance']['loan'].get('annual_rate_bps')
        if 'interest_rate' not in trusted_pf and isinstance(value, dict) and str(value.get('source_ref', '')).startswith('pf:'):
            new_finance, old_finance = replacement['finance'], self.request['finance']
            from services.review_ui.pf_adoption import is_reference
            if (value != previous or new_finance['opening_balance_date'] != old_finance['opening_balance_date']
                    or (not is_reference(value) and any(new_finance['loan'].get(k) != old_finance['loan'].get(k)
                                                       for k in ('facility_id', 'borrower_id')))):
                raise ValueError('invalid_pf_adoption_edit')
        # 시장 가격 근거는 서버의 채택 명령만 만들 수 있다. 클라이언트가 보낸 근거 키는 모두 버린다.
        replacement.pop('p32_price_adoption', None)
        replacement.pop('p32_price_adoptions', None)
        previous_adoptions = _price_adoptions(self.request)
        kept = _surviving_price_adoptions(self.request, replacement, previous_adoptions)
        latest = self.request.get('p32_price_adoption')
        if trusted_prices:
            kept.update(deepcopy(trusted_prices['rows']))
            latest = trusted_prices['latest']
        if kept:
            replacement['p32_price_adoptions'] = kept
        if isinstance(latest, dict) and latest.get('row_id') in kept:
            replacement['p32_price_adoption'] = deepcopy(latest)
        if _market_assumption(previous_adoptions) and not _market_assumption(kept):
            general_sale = replacement['budget']['base_evidence']['general_sale']
            if general_sale.get('source_ref') == 'user-market-assumption':
                general_sale.update(source_ref='user-input-general-sale', note='사용자가 일반분양 가정을 수정했습니다.')
        # 공유 분양가 기준가 메타데이터는 서버만 소유한다. 클라이언트가 보낸 키는 버리고
        # 단일 공유 수명주기 함수로 생존·무효화·자동 채움·총 분양수입 출처를 일괄 정리한다.
        from services.market_intelligence.sale_price_benchmark import (
            populate_finance_sale_prices, surviving_sale_price_benchmarks,
            surviving_sale_price_references, sync_general_sale_evidence,
        )
        replacement.pop('sale_price_benchmarks', None)
        previous_sale_bench = self.request.get('sale_price_benchmarks')
        kept_sale_rows, invalidated_area_rows, auto_target_ids = surviving_sale_price_benchmarks(
            self.request, replacement)
        kept_sale_refs = surviving_sale_price_references(self.request, replacement) if trusted_benchmarks is None else {}
        if trusted_benchmarks:
            kept_sale_rows.update(deepcopy(trusted_benchmarks['rows']))
            auto_target_ids -= set(trusted_benchmarks['rows'])
            invalidated_area_rows -= set(trusted_benchmarks['rows'])
        # Explicit P32 adoption owns the row, not the automatic benchmark.
        for rid in kept:
            kept_sale_rows.pop(rid, None)
            kept_sale_refs.pop(rid, None)
        if kept_sale_rows or kept_sale_refs:
            meta_src = trusted_benchmarks if trusted_benchmarks else previous_sale_bench
            meta = {
                **{k: v for k, v in (meta_src or {}).items() if k not in ('rows', 'references')},
                'rows': kept_sale_rows,
            }
            if kept_sale_refs:
                meta['references'] = kept_sale_refs
            replacement['sale_price_benchmarks'] = meta
        for row in replacement['scenario'].get('price_rows') or []:
            if isinstance(row, dict) and row.get('row_id') in invalidated_area_rows:
                row['price_krw'] = None
        if auto_target_ids:
            replacement, _ = populate_finance_sale_prices(
                self.response, replacement, target_row_ids=auto_target_ids, bundle=market_bundle,
            )
        sync_general_sale_evidence(
            replacement, had_previous_benchmarks=bool((previous_sale_bench or {}).get('rows')),
        )
        # 공사비·공사기간 벤치마크 근거는 서버의 채택 명령만 만들 수 있다.
        # 시뮬레이션 지급 패턴 분류는 유효한 payment_weights와 함께 검증해 보존한다.
        candidate_benchmark = replacement.pop('construction_benchmark', None)
        previous_benchmark = self.request.get('construction_benchmark')
        kept_benchmark = {}
        if isinstance(previous_benchmark, dict):
            prev_cost = previous_benchmark.get('cost')
            if isinstance(prev_cost, dict):
                prev_construction_ev = self.request['budget']['base_evidence']['construction']
                new_construction_ev = replacement['budget']['base_evidence']['construction']
                area_confirmed_from_unassigned = (
                    self.request['plan'].get('construction_basis') == 'explicit'
                    and self.request['plan'].get('construction_basis_area_m2') is None
                    and replacement['plan'].get('construction_basis') == 'total_gfa_m2'
                    and replacement['plan'].get('construction_basis_area_m2') is None
                )
                basis_intact = (
                    area_confirmed_from_unassigned
                    or (
                        replacement['plan'].get('construction_basis') == self.request['plan'].get('construction_basis')
                        and replacement['plan'].get('construction_basis_area_m2') == self.request['plan'].get('construction_basis_area_m2')
                    )
                )
                cost_intact = (
                    replacement.get('p33_construction_total') is None
                    and replacement['scenario'].get('construction_rate_krw_m2') == self.request['scenario'].get('construction_rate_krw_m2')
                    and basis_intact
                    and new_construction_ev.get('vat_basis') == prev_cost.get('vat_basis')
                    and new_construction_ev.get('source_ref') == prev_construction_ev.get('source_ref')
                )
                if cost_intact:
                    kept_benchmark['cost'] = deepcopy(prev_cost)
                elif str(new_construction_ev.get('source_ref', '')).startswith('urf-r3-consolidated-lookup-rules-v1:'):
                    new_construction_ev.update(
                        status='assumed',
                        source_ref='user-input-construction',
                        as_of=date.today().isoformat(),
                        note='사용자가 공사비 또는 산정 기준을 수정해 기존 벤치마크 근거가 무효화되었습니다.',
                    )
            prev_dur = previous_benchmark.get('duration')
            if isinstance(prev_dur, dict):
                sched = replacement.get('project_schedule') or {}
                periods = replacement['scenario'].get('periods') or []
                prev_start = prev_dur.get('construction_start')
                prev_end = prev_dur.get('construction_end')
                new_start = sched.get('construction_start')
                new_end = sched.get('construction_end')
                adopted_months = prev_dur.get('adopted_months')
                dur_intact = False
                if prev_start is None and prev_end is None:
                    if new_start is None and new_end is None:
                        dur_intact = True
                    elif (isinstance(new_start, str) and isinstance(new_end, str)
                          and new_start in periods and new_end in periods
                          and adopted_months is not None):
                        span = (int(new_end[:4]) - int(new_start[:4])) * 12 + (int(new_end[5:7]) - int(new_start[5:7])) + 1
                        dur_intact = span == adopted_months
                elif (new_start == prev_start
                      and new_end == prev_end
                      and prev_start in periods
                      and prev_end in periods):
                    dur_intact = True
                if dur_intact:
                    kept_dur = deepcopy(prev_dur)
                    kept_dur['construction_start'] = new_start
                    kept_dur['construction_end'] = new_end
                    kept_benchmark['duration'] = kept_dur
        candidate_pa = candidate_benchmark.get('payment_assumption') if isinstance(candidate_benchmark, dict) else None
        prev_pa = previous_benchmark.get('payment_assumption') if isinstance(previous_benchmark, dict) else None
        pa_source = candidate_pa if isinstance(candidate_pa, dict) else (
            prev_pa if (
                isinstance(prev_pa, dict)
                and replacement['scenario'].get('payment_weights') == self.request['scenario'].get('payment_weights')
                and replacement['scenario'].get('periods') == self.request['scenario'].get('periods')
            ) else None
        )
        if isinstance(pa_source, dict):
            periods = replacement['scenario'].get('periods') or []
            p_weights = replacement['scenario'].get('payment_weights')
            sched = replacement.get('project_schedule') if isinstance(replacement.get('project_schedule'), dict) else {}
            cs = pa_source.get('construction_start')
            ce = pa_source.get('construction_end')
            pattern = pa_source.get('pattern')
            valid_weights = (
                isinstance(p_weights, list)
                and bool(periods)
                and len(p_weights) == len(periods)
                and all(isinstance(w, str) and w for w in p_weights)
            )
            expected_bps = (
                _expected_payment_pattern_bps(periods, cs, ce, pattern)
                if (valid_weights and pa_source.get('classification') == 'simulation_assumption'
                    and sched.get('construction_start') == cs and sched.get('construction_end') == ce)
                else None
            )
            if expected_bps is not None:
                try:
                    actual_bps = [Decimal(w) * Decimal('10000') for w in p_weights]
                except InvalidOperation:
                    actual_bps = None
                if actual_bps is not None and all(actual_bps[i] == Decimal(expected_bps[i]) for i in range(len(expected_bps))):
                    kept_benchmark['payment_assumption'] = {
                        'classification': 'simulation_assumption',
                        'pattern': pattern,
                        'construction_start': cs,
                        'construction_end': ce,
                        'total_bps': 10_000,
                    }
        if kept_benchmark:
            bench_ver = (
                (previous_benchmark.get('benchmark_version') if isinstance(previous_benchmark, dict) else None)
                or (candidate_benchmark.get('benchmark_version') if isinstance(candidate_benchmark, dict) else None)
                or 'simulation-assumption-v1'
            )
            replacement['construction_benchmark'] = {
                'benchmark_version': bench_ver,
                **kept_benchmark,
            }
        scope = replacement.get('semantic_scope')
        if isinstance(scope, dict) and isinstance(scope.get('cost_finance'), dict):
            from .finance_input import sync_construction_semantic_scope
            entry = scope['cost_finance'].get('construction')
            prev_periods = self.request['scenario'].get('periods') or []
            new_periods = replacement['scenario'].get('periods') or []
            prev_ev = self.request['budget']['base_evidence']['construction']
            new_ev = replacement['budget']['base_evidence']['construction']
            if isinstance(entry, dict) and (
                (entry.get('periods') == prev_periods and new_periods != prev_periods)
                or new_ev != prev_ev
                or replacement.get('p33_construction_total') != self.request.get('p33_construction_total')
                or replacement['scenario'].get('construction_rate_krw_m2') != self.request['scenario'].get('construction_rate_krw_m2')
            ):
                sync_construction_semantic_scope(replacement, preserve_includes_finance=True, create_if_missing=False)
        return replacement

    def restore(self, expected_revision, saved, *, verify, market_bundle=None):
        """저장본 복원(#317): edit와 같지만 저장된 PF·시장·공유 기준가 근거를 서버가 대상별로 다시 확인한다.

        확인된 근거만 그대로 남기고, 실패하거나 조회할 수 없는 근거는 값은 두되 출처를 떼어
        '미확인' 가정으로 바꾼다. 클라이언트가 보낸 근거를 그대로 믿는 경로는 없다.
        verify(view) -> {'pf': {target: reason|None}, 'prices': {row_id: reason|None}, 'benchmarks'?: {row_id: reason|None}}
        """
        self._check(expected_revision)
        if self.history:
            raise ValueError('restore_requires_new_session')
        candidate = convert_legacy_request(saved)
        if any(candidate['plan'][k] != self.request['plan'][k] for k in ('site_id', 'plan_id')):
            raise ValueError('plan_identity_not_editable')
        claimed_prices = _price_adoptions(candidate)
        claimed_latest = candidate.get('p32_price_adoption')
        claimed_bench_meta = candidate.get('sale_price_benchmarks')
        claimed_benchmarks = (deepcopy(claimed_bench_meta['rows'])
                              if isinstance(claimed_bench_meta, dict) and isinstance(claimed_bench_meta.get('rows'), dict)
                              else {})
        pf_reasons, price_reasons, bench_reasons = {}, {}, {}
        while True:
            # 실패한 대상을 강등한 뒤 남은 대상을 최종 입력 기준으로 다시 확인한다(다른 대상의 note가 판정에 쓰인다).
            judged = verify(self._trial_view(candidate))
            failed = {target: reason for target, reason in judged['pf'].items() if reason}
            pf_reasons.update(judged['pf'])
            price_reasons.update(judged['prices'])
            bench_reasons.update(judged.get('benchmarks') or {})
            if not failed:
                break
            for target in failed:
                _demote_pf(candidate, target)
        if candidate['scenario']['scenario_id'] != self.request['scenario']['scenario_id']:
            # edit와 같은 무효화 규칙: scenario_id가 바뀌면 행별 시장 근거는 남기지 않는다.
            price_reasons = {row_id: reason or 'market_scenario_changed' for row_id, reason in price_reasons.items()}
            bench_reasons = {row_id: reason or 'market_scenario_changed' for row_id, reason in bench_reasons.items()}
        verified_rows = {row_id: record for row_id, record in claimed_prices.items()
                         if price_reasons.get(row_id) is None and row_id in price_reasons}
        from services.market_intelligence.sale_price_benchmark import (
            BENCHMARK_VERSION, TRANSACTION_SOURCE_CLASSIFICATIONS, extract_project_region, product_private_m2,
        )
        restored_benchmarks = {}
        for row_id, record in claimed_benchmarks.items():
            reason = bench_reasons.setdefault(row_id, 'market_evidence_changed')
            if not isinstance(record, dict) or row_id in verified_rows:
                continue
            if reason is None:
                # verify_applied_benchmark checks the entire canonical server record.
                restored_benchmarks[row_id] = deepcopy(record)
            elif reason != 'market_scenario_changed':
                # Keep only a price-bound, explicitly unverified assumption. Never carry
                # unverified source dates, editions, distributions, or official claims.
                matches = [r for r in (candidate['scenario'].get('price_rows') or [])
                           if isinstance(r, dict) and r.get('row_id') == row_id]
                if len(matches) != 1:
                    continue
                row = matches[0]
                area = product_private_m2(candidate, row.get('type_id'))
                price = row.get('price_krw')
                if (record.get('row_id') != row_id or row.get('type_id') != record.get('type_id')
                        or area != record.get('private_m2') or type(price) is not int or price <= 0
                        or price != record.get('resolved_price_krw')):
                    continue
                restored_benchmarks[row_id] = dict(
                    row_id=row_id, type_id=row['type_id'], private_m2=area,
                    resolved_price_krw=price, source_classification='unverified_restored',
                    value_kind='market_assumed', eligibility_status='unverified_restored',
                    stale=True, source_edition=None, unavailability_reason=reason,
                )
                project = self.response.get('project_review') or {}
                if (project.get('catalog_id') and not project.get('identity_conflict')
                        and record.get('confirmation') == 'finance_expected_report'):
                    # Retain only the retry policy, not unverified market evidence.
                    restored_benchmarks[row_id]['confirmation'] = 'finance_expected_report'
        candidate.pop('p32_price_adoption', None)
        candidate.pop('p32_price_adoptions', None)
        candidate.pop('sale_price_benchmarks', None)
        general_sale = candidate['budget']['base_evidence']['general_sale']
        if (claimed_benchmarks.keys() - restored_benchmarks.keys() - verified_rows.keys()
                and str(general_sale.get('source_ref') or '').startswith(('sale-price-benchmark:', 'official-sale-notice:'))):
            general_sale.update(status='assumed', source_ref='user-input-general-sale',
                                as_of=None, note=RESTORE_UNVERIFIED_NOTE)
        if general_sale.get('source_ref') == 'user-market-assumption' and not _market_assumption(verified_rows):
            # edit 규칙과 같은 정리: 살아남은 시장 가정 채택이 없으면 그 표시도 거둔다.
            general_sale.update(source_ref='user-input-general-sale', note='사용자가 일반분양 가정을 수정했습니다.')
        trusted_pf = frozenset(target for target, reason in pf_reasons.items() if reason is None)
        latest = claimed_latest if (isinstance(claimed_latest, dict) and claimed_latest.get('row_id') in verified_rows
                                    and claimed_latest == verified_rows[claimed_latest['row_id']]) else None
        trusted_benchmarks = (
            dict(benchmark_version=BENCHMARK_VERSION, site_id=candidate['plan']['site_id'],
                 scenario_id=candidate['scenario']['scenario_id'], region=extract_project_region(self.response),
                 source_edition=next((r.get('source_edition') for r in restored_benchmarks.values()
                                      if r.get('source_classification') in TRANSACTION_SOURCE_CLASSIFICATIONS), None),
                 rows=restored_benchmarks)
            if restored_benchmarks else None
        )
        replacement = self._edited(
            candidate, trusted_pf=trusted_pf,
            trusted_prices=dict(rows=verified_rows, latest=latest) if verified_rows else None,
            trusted_benchmarks=trusted_benchmarks, market_bundle=market_bundle,
        )
        from services.review_ui.project_review import initialize_housing_mix
        initialized = initialize_housing_mix(self.response, replacement, bundle=market_bundle)
        if initialized is not replacement:
            from services.market_intelligence.sale_price_benchmark import populate_finance_sale_prices
            replacement, _ = populate_finance_sale_prices(self.response, initialized, bundle=market_bundle)
        self._record_edit(replacement, scenario_only=False)
        items = [dict(kind='pf', target=target, row_id=None, state='unverified' if reason else 'verified', reason=reason)
                 for target, reason in pf_reasons.items()]
        items += [dict(kind='market_price', target='price_row', row_id=row_id,
                       state='unverified' if price_reasons.get(row_id) else 'verified',
                       reason=price_reasons.get(row_id)) for row_id in claimed_prices]
        items += [dict(kind='market_price', target='price_row', row_id=row_id,
                       state='unverified' if bench_reasons.get(row_id) else 'verified',
                       reason=bench_reasons.get(row_id)) for row_id in claimed_benchmarks]
        self.restore_verification = dict(revision=self.revision, items=items)

    def _trial_view(self, request):
        """근거 판정용 view: 이 세션의 원천·연결에 저장 입력을 얹어 claim_boundary까지 다시 계산한다."""
        trial = copy(self)
        trial.request, trial.current, trial.pending, trial.calculation_error = request, None, None, None
        return trial.view()

    def adopt_pf(self, expected_revision, candidate):
        """Replace one finance input with a server-verified PF observation."""
        self._check(expected_revision)
        replacement = deepcopy(self.request)
        finance = replacement['finance']
        value = dict(value=candidate['value'], status=candidate.get('status', 'observed'), unit='bps_per_year',
                     source_ref=candidate['source_ref'], as_of=candidate['as_of'])
        if candidate.get('note'):
            value['note'] = candidate['note']
        if candidate.get('loan_binding'):
            finance['loan'].update(candidate['loan_binding'])
        if candidate['target'] == 'interest_rate':
            finance['loan']['annual_rate_bps'] = value
        else:
            raise ValueError('invalid_pf_target')
        replacement['scenario']['version'] += 1
        self._record_edit(replacement, scenario_only=True)

    def adopt_market_price(self, expected_revision, candidate):
        """Replace exactly one Scenario row with a server-verified market price."""
        self._check(expected_revision)
        replacement = deepcopy(self.request)
        row, = [row for row in replacement['scenario']['price_rows']
                if row['row_id'] == candidate['row_id']]
        row['price_krw'] = candidate['price_krw']
        replacement['scenario']['version'] += 1
        if candidate.get('method') == 'user_assumption_with_market_observation':
            evidence = replacement['budget']['base_evidence']['general_sale']
            evidence.update(status='assumed', source_ref='user-market-assumption', note='사용자가 시장 관측을 참고해 주택형별 일반분양 가격을 입력했습니다.')
        # 행별 근거: B행을 채택해도 A행의 출처는 지우지 않는다(#299).
        adoptions = deepcopy(_price_adoptions(self.request))
        adoptions[candidate['row_id']] = deepcopy(candidate)
        replacement['p32_price_adoptions'] = adoptions
        replacement['p32_price_adoption'] = deepcopy(candidate)
        meta = replacement.get('sale_price_benchmarks')
        if isinstance(meta, dict) and candidate['row_id'] in (meta.get('rows') or {}):
            meta['rows'].pop(candidate['row_id'])
            if not meta['rows']:
                replacement.pop('sale_price_benchmarks')
            from services.market_intelligence.sale_price_benchmark import sync_general_sale_evidence
            sync_general_sale_evidence(replacement, had_previous_benchmarks=True)
        self._record_edit(replacement, scenario_only=True)

    def adopt_construction_benchmark(self, expected_revision, replacement):
        """Apply a server-resolved R1-R3 cost or duration benchmark adoption."""
        self._check(expected_revision)
        replacement = deepcopy(replacement)
        if any(replacement['plan'][k] != self.request['plan'][k] for k in ('site_id', 'plan_id')):
            raise ValueError('plan_identity_not_editable')
        plan_changed = replacement['plan'] != self.request['plan']
        if plan_changed:
            replacement['plan']['version'] = self.request['plan']['version'] + 1
        else:
            replacement['plan']['version'] = self.request['plan']['version']
        replacement['scenario']['plan_version'] = replacement['plan']['version']
        replacement['scenario']['version'] = self.request['scenario']['version'] + 1
        self._record_edit(replacement, scenario_only=not plan_changed)

    def refresh_sale_price_benchmarks(self, expected_revision, replacement):
        """Apply server-resolved shared sale price benchmarks for missing or stale auto rows.

        Returns False without bumping scenario.version or invalidating calculation on no-op (C2).
        """
        self._check(expected_revision)
        replacement = deepcopy(replacement)
        if any(replacement['plan'][k] != self.request['plan'][k] for k in ('site_id', 'plan_id')):
            raise ValueError('plan_identity_not_editable')
        if replacement == self.request:
            return False
        replacement['plan']['version'] = self.request['plan']['version']
        replacement['scenario']['plan_version'] = replacement['plan']['version']
        replacement['scenario']['version'] = self.request['scenario']['version'] + 1
        self._record_edit(replacement, scenario_only=True)
        return True

    def _invalidate_calculation(self):
        self.revision += 1
        self.pending = self.current = None
        self.calculation_error = None

    def _record_edit(self, replacement, *, scenario_only):
        binding(replacement)
        self.history.append((deepcopy(self.request), scenario_only))
        self.request = replacement
        self._invalidate_calculation()

    def undo(self, expected_revision):
        self._check(expected_revision)
        if not self.history:
            raise ValueError('no_undo_history')
        previous, scenario_only = deepcopy(self.history[-1])
        if scenario_only:
            # A subsequent ordinary edit and Undo may have reissued the Plan version.
            previous['plan'] = deepcopy(self.request['plan'])
            previous['scenario']['plan_version'] = previous['plan']['version']
            previous['scenario']['version'] = self.request['scenario']['version'] + 1
        else:
            previous['plan']['version'] = self.request['plan']['version'] + 1
            previous['scenario']['plan_version'] = previous['plan']['version']
        binding(previous)
        self.history.pop()
        self.request = previous
        self._invalidate_calculation()
        return scenario_only

    def begin(self):
        if self.response['state'] not in ('ready','missing_fields','partial'):
            raise ValueError('source_state_requires_explicit_refresh_or_fallback_selection')
        self.sequence += 1
        ticket = deepcopy(dict(sequence=self.sequence, revision=self.revision,
            source_snapshot=self.response['snapshot_id'], mapping=self.mapping,
            request=self.request, expected=binding(self.request)))
        self.pending = digest(ticket)
        self.current = None
        self.calculation_error = None
        return ticket

    @staticmethod
    def execute(ticket):
        return dict(ticket_hash=digest(ticket), sequence=ticket['sequence'],
                    revision=ticket['revision'], source_snapshot=ticket['source_snapshot'],
                    result=calculate(ticket['request'], ticket['expected']))

    def accept(self, reply):
        if self.pending is None or reply.get('ticket_hash') != self.pending:
            return False
        if reply.get('result',{}).get('status')=='calculated' and semantic_reason(self.request):
            return False
        if (type(reply.get('sequence')) is not int or type(reply.get('revision')) is not int
                or reply.get('sequence') != self.sequence or reply.get('revision') != self.revision
                or reply.get('source_snapshot') != self.response['snapshot_id']
                or reply.get('result',{}).get('binding') != binding(self.request)):
            return False
        self.current = deepcopy(reply['result'])
        self.pending = None
        return True
