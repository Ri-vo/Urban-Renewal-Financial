"""Korean presentation of allowlisted fields from a frozen X1 review."""
from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
from urllib.parse import urlsplit

from services.x1_consumer.comparison import MONTHLY, SUMMARY, summary_values
from services.x1_consumer.risk import first_shortfall
from services.x1_consumer.sessions import SessionError

SECTIONS = {
    'summary': '심사 요약', 'assumptions': '분석 가정', 'economics': '사업수지',
    'cashflow': '월별 현금흐름', 'comparison': '대안 비교',
    'risk': '위험 및 제약', 'sources': '출처 및 판본',
}
STATUS = {
    'observed': '관측 자료', 'derived': '자료에서 산출', 'assumed': '가정', 'unknown': '미확인',
    'declared_complete': '전체 범위로 입력됨', 'scenario_only': '가정 범위 내 분석',
    'calculated': '산정 완료', 'current': '현재 조건의 계산 결과', 'stale': '이전 결과 만료',
    'blocked_missing_inputs': '필수 입력 미확보', 'not_calculable': '산정 불가', 'not_comparable': '비교 불가',
    'eligible': '해당 근거 확인', 'limited': '지원 범위 제한', 'needs_expert': '전문가 검토 필요',
    'not_assessed': '미판정', 'not_tested': '미검증', 'unsupported': '미지원', 'blocked': '확인 필요',
    'recorded': '기록 자료', 'mock': '합성 자료', 'live': '실시간 조회 자료',
    'ready': '자료 확보', 'partial': '일부 자료 확보', 'missing_fields': '일부 항목 미확보',
    'unverified': '사용 권리 미확인', 'restricted': '사용 제한', 'denied': '사용 불허',
    'revoked': '사용 권한 철회', 'expired': '사용 권한 만료', 'public_domain': '공개 이용 허용',
    'export_allowed': '메타데이터 출력 허용', 'internal_only': '내부 이용 제한',
    'continue': '검토 계속', 'revise': '조건 수정', 'hold': '보류',
    'included': '포함', 'excluded': '별도', 'not_applicable': '해당 없음',
    'comparable': '비교 가능', 'general_sale': '일반분양',
    'total_gfa_m2': '건축연면적 기준', 'explicit': '별도 지정 면적 기준',
    'opening_balance_rate': '월초 차입잔액에 약정 금리 적용', 'explicit_schedule': '월별 명시 가정',
    'supported_benchmark': '지원 벤치마크(가정)', 'reference_only': '참고용(경고 확인 필요)',
    'direct_contract_evidence': '직접 계약 공시',
}
REASONS = {
    'partial_coverage': '부분 비용 범위에서는 사업이익을 산정할 수 없습니다.',
    'run_not_current': '현재 조건의 계산 결과가 필요합니다.',
    'missing_financial_inputs': '필수 금융 입력이 미확보 상태입니다.',
    'source_not_available': '비교 자료를 사용할 수 없습니다.',
    'invalid_run_binding': '계산 및 자료 판본을 확인할 수 없습니다.',
    'different_site': '동일 사업지의 계산 결과가 필요합니다.',
    'different_source_snapshot': '자료 판본이 서로 다릅니다.',
    'incompatible_definition_unit_or_horizon': '산정 범위·단위·분석 기간이 서로 다릅니다.',
    'incompatible_periods': '월별 분석 기간이 서로 다릅니다.',
    'invalid_or_incomplete_comparison_input': '비교의 필수 정보가 미확인 상태입니다.',
    'missing_or_invalid_numeric_value': '비교에 필요한 수치를 확인할 수 없습니다.',
    'comparison_snapshot_conflict': '선택한 비교의 계산 판본이 만료되었거나 일치하지 않습니다.',
    'comparison_unavailable': '선택한 대안 비교가 없습니다.',
    'comparison_rights_restricted': '대안의 출력 사용 권한을 확인할 수 없습니다.',
    'baseline_period_unknown': '기준안 사업기간 미확인으로 비교에서 제외했습니다.',
    'alternative_period_unknown': '대안 사업기간 미확인으로 비교에서 제외했습니다.',
    'incompatible_periods': '사업기간 불일치로 월별·기간 의존 비교에서 제외했습니다.',
    'incompatible_construction_cost_basis': '공사비 산정 기준 불일치로 비교에서 제외했습니다.',
    'incompatible_revenue_scope': '수입·비용 산정 범위 불일치로 비교에서 제외했습니다.',
    'incompatible_budget_scope': '수입·비용 산정 범위 불일치로 비교에서 제외했습니다.',
    'incompatible_financing_basis': '금융비용 산정 기준 불일치로 비교에서 제외했습니다.',
    'missing_or_invalid_numeric_value': '필수 값 미확인으로 증감을 산정하지 않았습니다.',
    'not_selected': '출력 설정에서 제외했습니다.',
    'catalogued_snapshot': '목록에 수록된 자료 판본입니다.',
    'official_crosswalk_unverified': '공식 사업과의 대응 관계를 확인해야 합니다.',
    'identity_source_not_current': '사업 식별에 필요한 최신 자료를 확보해야 합니다.',
    'identity_binding_mismatch': '사업지와 근거 판본이 일치하는지 확인해야 합니다.',
    'identity_evidence_incomplete': '공식 식별을 뒷받침하는 자료가 일부 누락되어 있습니다.',
    'official_boundary_unverified': '공식 구역과 해당 필지를 확인해야 합니다.',
    'version_unverified': '적용 인가 또는 변경 인가 판본을 확인해야 합니다.',
    'verified_selected_site': '선택한 사업지의 식별 근거를 확인했습니다.',
    'needs_expert': '법적 기준과 적용 여부에 대해 전문가 검토가 필요합니다.',
    'scenario_only': '입력 가정과 설정된 기간의 모형 결과입니다.',
}
MONEY = {
    'revenue': '일반분양 수입(R)', 'cost_before_finance': '직접공사비(C)', 'finance_cost': '금융비용(F)',
    'scoped_margin_before_finance': '금융비용 전 부분 수지(R−C)',
    'scoped_margin_after_finance': '금융비용 후 부분 수지(R−C−F)',
    'additional_funding_required': '범위 내 추가 조달 필요액',
    'remaining_funds': '범위 내 잔여 자금',
    'maximum_cash_deficit': '최대 월말 자금 부족액',
    'pre_financing_max_cash_shortfall': '금융 전 최대 누적 부족액',
    'closing_cash': '분석 종료 시 현금잔액',
    'interest_paid': '누적 지급 이자',
}
UNAVAILABLE_METRICS = {
    'revenue': '일반분양 수입(R)', 'cost_before_finance': '직접공사비(C)', 'finance_cost': '금융비용(F)',
    'scoped_margin_before_finance': '금융비용 전 부분 수지(R−C)',
    'scoped_margin_after_finance': '금융비용 후 부분 수지(R−C−F)',
    'construction_cost_coverage_ratio': '공사비 대비 수입 비율', 'project_cash_flow': '금융 전 월별 현금흐름',
    'periods': '금융 후 월별 원장', 'additional_funding_required': '범위 내 추가 조달 필요액',
    'remaining_funds': '범위 내 잔여 자금', 'maximum_cash_deficit': '최대 월말 자금 부족액',
    'pre_financing_max_cash_shortfall': '금융 전 최대 누적 부족액', 'closing_cash': '분석 종료 시 현금잔액',
}
UNAVAILABLE_REASONS = {
    'finance_cost_excluded': '금융비용을 검토 범위에서 제외했습니다.',
    'finance_cost_unknown': '금융비용이 아직 확인되지 않았습니다.',
    'finance_cost_range_only': '하한·상한의 조건부 결과를 각각 표시합니다.',
    'finance_monthly_cost_allocation_required': '월별 이자·수수료 일정이 필요합니다.',
    'finance_deficit_allocation_unavailable': '누적 자금 부족액이 0원이므로 부족액 연동 배분을 적용할 수 없습니다. 균등 배분 또는 직접 입력을 선택하세요.',
    'missing_required_inputs': '필수 입력이 확인되지 않아 산정하지 않았습니다.',
    'financing_cost_requires_debt_schedule': '월별 명시 이자·수수료 일정이 없어 금융비용을 산정하지 않았습니다.',
    'general_sale_payment_schedule_incomplete': '분양 수납 일정이 완성되지 않아 월별 현금흐름을 산정하지 않았습니다.',
    'nonpositive_construction_cost': '직접공사비가 0 이하이거나 확인되지 않아 비율을 산정하지 않았습니다.',
    'finance_cost_scope_unresolved': '직접공사비의 VAT 기준 또는 금융비 포함 여부가 확인되지 않아 산정하지 않았습니다.',
    'semantic_classification_required': '직접공사비의 VAT·금융비 포함 여부 선언이 없어 산정하지 않았습니다.',
}
MISSING_INPUTS = {
    'finance.cost_unknown': '금융비용 미확인',
    'finance.cost_excluded': '금융비용 범위 제외',
    'finance.cost_range': '하한·상한 가정',
    'finance.monthly_cost_allocation_required': '월별 명시 이자·수수료 일정',
    'finance.deficit_allocation_unavailable': '금융비용 배분 방식 (균등 배분 또는 직접 입력)',
    'finance.cost_assumption.total': '금융비용 총액 가정',
    'finance.cost_assumption.lower': '금융비용 하한 가정',
    'finance.cost_assumption.upper': '금융비용 상한 가정',
    'general_sale': '일반분양 단가·세대수 및 VAT 기준', 'general_sale.vat_basis': '일반분양 단가·세대수 및 VAT 기준',
    'construction': '직접공사비 단가·기준면적 또는 총액과 VAT 기준',
    'construction.vat_basis': '직접공사비 단가·기준면적 또는 총액과 VAT 기준',
    'construction_basis_area_m2': '직접공사비 단가·기준면적 또는 총액과 VAT 기준',
    'semantic_scope': '직접공사비 VAT 기준·금융비 포함 여부 선언',
    'scenario.periods': '사업 시뮬레이션 시작·종료 월', 'general_sale.weights': '분양 수납 시작월·분양대금 납부 비율',
    'construction.weights': '공사비 월별 지급 비율', 'opening_cash': '기초 현금 잔액',
    'scenario.opening_cash_krw': '기초 현금 잔액', 'finance.schedule': '월별 명시 이자·수수료 일정',
    'financing_cost_requires_debt_schedule': '월별 명시 이자·수수료 일정',
}
CASHFLOW = {
    'month': '기준 월', 'opening_cash': '월초 현금잔액', 'receipts': '수납액', 'payments': '지급액',
    'project_cf': '순사업 현금흐름', 'interest_paid': '지급 이자', 'fees_paid': '지급 금융수수료',
    'financing_cf': '순금융 현금흐름', 'closing_cash': '월말 현금잔액', 'cash_deficit': '월말 자금 부족액',
}
AREAS = {
    'legal_site_area_m2': '사업지 면적(입력 기준)', 'building_footprint_m2': '건축면적',
    'total_gfa_m2': '건축연면적', 'construction_basis_area_m2': '공사비 산정 적용 면적',
    'far_counted_gfa_m2': '용적률 산정 연면적(가정)', 'other_residential_far_m2': '기타 주거 용적률 산정 면적',
    'commercial_far_m2': '상가 용적률 산정 면적', 'above_grade_excluded_m2': '지상 용적률 제외 면적',
    'below_grade_gfa_m2': '지하 연면적', 'observed_total_gfa_m2': '자료상 건축연면적',
}
LINES = {
    'general_sale': '일반분양 수입', 'construction': '직접공사비',
}
INPUTS = {
    'construction_rate_krw_m2': '직접공사비 단가',
    'construction_total': '직접공사비 총액(가정)', 'opening_cash': '분석 시작 시 현금잔액',
    'annual_rate_bps': '연 대출 금리',
    'interest_mode': '이자 산정 방식', 'receipt_weights': '분양대금 수납 비중', 'payment_weights': '공사비 지급 비중',
}
AXES = {
    'catalog': ('후보 자료', '후보 목록의 해당 판본', '출처와 기준일 확인'),
    'official_identity': ('공식 사업 식별', '선택한 사업지의 공식 식별', '관할 및 공식 사업 식별 관계 확인'),
    'spatial': ('사업지 공간 범위', '공식 구역 및 필지 범위', '공식 구역 고시 및 필지 확인'),
    'administrative_edition': ('적용 인가판본', '적용 인가 또는 변경 인가', '인가판본과 사업 범위 확인'),
    'legal_applicability': ('법적 적용성', '실제 법규의 적용과 적합성', '전문가에게 적용 기준과 예외 확인'),
    'finance_input': ('금융 입력', '입력 가정과 설정 기간', '투자 검토에 필요한 원가·대출 조건 확인'),
    'scenario': ('가정 시나리오', '해당 계산 판본의 가정 결과', '가정의 적정성과 비교 가능성 확인'),
}
SUPPORT = {
    'refundable_liability_schedule': '환급성 예수금과 반환 일정',
    'finance_inclusive_cost_reconciliation': '금융비용을 포함한 사업비의 금융비용 조정',
    'distribution_eligibility': '자기자본 분배 가능성',
    'tranches_waterfall_covenants': '복수 대출, 배분 순서 및 금융 약정',
}
EVIDENCE_FIELDS = {
    'site_name': '후보 자료의 사업지 명칭', 'road_address': '후보 도로명주소', 'lot_address': '후보 지번주소',
    'legal_site_area_m2': '후보 자료의 사업지 면적', 'implementation_latest': '최근 사업시행인가일',
    'source_code': '후보 자료 식별', 'district': '행정구역', 'jurisdiction': '관할',
}
ALLOWED_RIGHTS = {'public_domain', 'export_allowed'}
DENIED_RIGHTS = {'restricted', 'denied', 'revoked', 'expired', 'internal_only'}
SOURCE_HOSTS = {'www.seoul.go.kr', 'www.guro.go.kr', 'www.junggu.seoul.kr', 'opengov.seoul.go.kr',
                'data.seoul.go.kr', 'www.law.go.kr', 'www.hf.go.kr', 'www.reb.or.kr'}
SECRET = re.compile(r'(?i)(?:https?://|\b(?:authorization|bearer|password|secret|token|api[-_ ]?key)\b|\b(?:sk|ghp|github_pat)[_-][a-z0-9])')
SAFE_PATH = re.compile(r'/[A-Za-z0-9./_-]*')


def label(value):
    return STATUS.get(value, '미확인')


def explanation(reason):
    return REASONS.get(reason, '해당 판본에서 확인할 수 없습니다.')


def unavailable_inputs(item):
    """Plain input names for a server-recorded unavailable metric; unknown keys are never echoed."""
    keys = item.get('missing_inputs') or []
    names = list(dict.fromkeys(
        MISSING_INPUTS.get(key) or ('월별 명시 이자·수수료 일정' if str(key).endswith(('.interest_paid', '.fees_paid'))
                                    else '확인되지 않은 입력')
        for key in keys))
    return ' / '.join(names)


def unavailable_note(item):
    reason = UNAVAILABLE_REASONS.get(item.get('reason'), '필수 입력이 확인되지 않아 산정하지 않았습니다.')
    inputs = unavailable_inputs(item)
    return f'{reason} 필요 입력: {inputs}' if inputs else reason


def safe_text(value):
    if not isinstance(value, str):
        return None
    if SECRET.search(value):
        return '보안 관련 문자열 생략'
    return re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', '', value)[:2000]


def note_parts(value, width):
    text = safe_text(value)
    if not text:
        return [None]
    lines = [part[i:i + width] for part in text.split('\n') for i in range(0, max(1, len(part)), width)]
    return ['\n'.join(lines[i:i + 10]) for i in range(0, len(lines), 10)]


def safe_url(value):
    if not isinstance(value, str) or '?' in value or '#' in value:
        return None
    try:
        url = urlsplit(value)
    except ValueError:
        return None
    if (url.scheme == 'https' and url.netloc in SOURCE_HOSTS and SAFE_PATH.fullmatch(url.path)
            and not SECRET.search(url.path) and len(url.path) < 160
            and not re.search(r'[A-Za-z0-9_-]{24,}', url.path)):
        return value
    return None


def day(value):
    if isinstance(value, str) and re.fullmatch(r'\d{4}-\d\d-\d\d', value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


def month(value):
    return day(value + '-01') if isinstance(value, str) else None


def retrieval_day(value):
    try:
        return datetime.fromisoformat(value).date()
    except (TypeError, ValueError):
        return None


def amount(value):
    return None if value is None else Decimal(value)


def occurrence(value):
    return '발생' if value is True else '해당 없음' if value is False else '미확인'


def table(title, headers, rows, *, formats=None):
    return dict(title=title, headers=headers, rows=list(rows), formats=formats or {})


def _rights(source, record, evidence):
    rights = [obj.get('usage_rights') for obj in (source, record, evidence)]
    blocked = next((right for right in rights if right in DENIED_RIGHTS), None)
    if blocked:
        return blocked
    if rights[-1] in ALLOWED_RIGHTS and all(right is None or right in ALLOWED_RIGHTS for right in rights):
        return rights[-1]
    return 'unverified'


def _evidence(source, record):
    rows = []
    for key, name in EVIDENCE_FIELDS.items():
        item = record['fields'].get(key)
        if not item:
            continue
        evidence = item['evidence']
        rights = _rights(source, record, evidence)
        permitted = rights in ALLOWED_RIGHTS
        rows.append((f'근거 {len(rows) + 1:02d}', '위험 및 제약', name,
                     safe_text(evidence.get('source_id')) if permitted else None,
                     label(evidence['status']) if permitted else '미확인',
                     day(evidence.get('reference_date')) if permitted else None,
                     retrieval_day(evidence.get('retrieved_at')) if permitted else None,
                     safe_text(evidence.get('source_version')) if permitted else None,
                     safe_text(evidence.get('document_locator')) if permitted else None,
                     safe_url(evidence.get('source_url')) if permitted else None, label(rights)))
    return rows


def _construction_observation(request, source, record):
    """Project retained originals separately; never infer missing legacy values.

    The existing evidence rights policy applies to the whole retained snapshot.
    Unknown rights and restricted observations never expose their values/notes.
    """
    observed = request.get('construction_observed_evidence')
    if not isinstance(observed, dict):
        return []
    rights = _rights(source, record, observed)
    headers = ['항목', '원천 보존값', '단위', '상태', '기준일', '출처', '비고']
    if rights not in ALLOWED_RIGHTS:
        rows = [('원천 공사비 관측 근거', None, None, '출력 제한', None, None, label(rights))]
    else:
        status, as_of, ref = label(observed.get('status')), day(observed.get('as_of')), safe_text(observed.get('source_ref'))
        snapshot = observed.get('input_snapshot')
        snapshot = snapshot if isinstance(snapshot, dict) else {}
        def numeric(value):
            if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
                return None
            try:
                number = Decimal(value)
                return number if number.is_finite() and number >= 0 else None
            except (InvalidOperation, ValueError):
                return None
        total = snapshot.get('construction_total')
        total = total if isinstance(total, dict) else {}
        scope = snapshot.get('finance_scope')
        scope = scope if isinstance(scope, dict) else {}
        finance = scope.get('includes_finance')
        rows = [
            ('원천 공사비 단가', numeric(snapshot.get('construction_rate_krw_m2')), '원/㎡', status, as_of, ref, '최초 보존 입력 · 현재 계산 가정과 별도'),
            ('원천 공사비 총액', numeric(total.get('value')), '원', label(total.get('status')), day(total.get('as_of')), safe_text(total.get('source_ref')), None),
            ('원천 공사비 면적 기준', label(snapshot.get('construction_basis')), '', label(snapshot.get('plan_evidence_status')), as_of, ref, '보존 당시 개발안 입력 · 실제 계약 면적 확인을 의미하지 않음'),
            ('원천 지정 기준면적', numeric(snapshot.get('construction_basis_area_m2')), '㎡', label(snapshot.get('plan_evidence_status')), as_of, ref, None),
            ('원천 관측 총연면적', numeric(snapshot.get('observed_total_gfa_m2')), '㎡', '관측 자료' if snapshot.get('observed_total_gfa_m2') is not None else '미확인', as_of, ref, None),
            ('원천 가정 총연면적', numeric(snapshot.get('assumed_total_gfa_m2')), '㎡', '가정' if snapshot.get('assumed_total_gfa_m2') is not None else '미확인', as_of, ref, None),
            ('원천 VAT 기준', label(observed.get('vat_basis')), '', status, as_of, ref, None),
            ('원천 금융비 포함 여부', '포함' if finance is True else '별도' if finance is False else '미확인', '', '보존 당시 의미 선언', as_of, safe_text(scope.get('evidence_ref')), None),
            ('원천 근거 설명', safe_text(observed.get('note')), '', status, as_of, ref, '기존 저장본에 없는 금액·면적은 현재 가정으로 소급 보충하지 않음'),
        ]
    return [table('원천 공사비 관측 근거 (계산 가정과 별도)', headers, rows)]


def _check_output_values(view, source, record):
    """Separate Run output rights from external evidence metadata projection."""
    if any(obj.get('output_rights') in DENIED_RIGHTS for obj in (view['result'], source, record)):
        raise SessionError('export_output_restricted', 403)
    request = view['request']
    # Explicitly restricted source data cannot be released as mixed or derived values.
    # Unverified redistributability of the evidence is handled by the evidence index.
    if any(obj.get('usage_rights') in DENIED_RIGHTS for obj in (source, record)) or any(
            item['evidence'].get('usage_rights') in DENIED_RIGHTS for item in record['fields'].values()):
        basis = request['budget']['base_evidence']
        streams = (item for key in ('revenues', 'costs') for item in request['budget'][key].values() if item)
        finance = request['finance']
        evidence = [*basis.values()]
        if finance.get('opening_cash'):
            evidence.append(finance['opening_cash'])
        if rate_meta := finance['loan'].get('annual_rate_bps'):
            evidence.append(rate_meta)
        for item in streams:
            evidence.extend((item['economic_total'], item['cash_total']))
        evidence.extend(item for row in (finance.get('schedule') or []) for key, item in row.items() if key != 'month' and item)
        if request['plan']['evidence_status'] != 'assumed' or any(
                item and item.get('status') != 'assumed' for item in evidence):
            raise SessionError('export_output_restricted', 403)


FINANCE_COST_MODES = {
    'unknown': '금융비용 미확인',
    'excluded': '금융비용 범위 제외',
    'total': '금융비용 기간 총액 가정',
    'range': '금융비용 하한·상한 가정',
}


def _loan_rows(finance):
    assumption = finance.get('cost_assumption') or {'mode': 'monthly'}
    if assumption['mode'] != 'monthly':
        yield ('계산 반영 입력', '금융비용 입력 방식', FINANCE_COST_MODES[assumption['mode']], '', '가정', None,
               '검토 기간 전체 지급 이자·금융 수수료 범위')
        for key, caption in (('total', '금융비용 총액'), ('lower', '금융비용 하한'), ('upper', '금융비용 상한')):
            if item := assumption.get(key):
                yield ('계산 반영 입력', caption, item['value'], '원', '가정', day(item['as_of']), safe_text(item['note']))
        return
    loan = finance['loan']
    mode = loan['interest_mode']
    if mode == 'explicit_schedule':
        yield ('계산 반영 입력', INPUTS['interest_mode'], label(mode), '', '가정', None, '월별 명시 입력 이자·수수료만 계산 반영')
    else:
        yield ('참고 정보 (계산 미반영)', INPUTS['interest_mode'], label(mode), '', '참고', None,
               '차입 일정 제거로 이자·차입 후 수지 미산정 (월별 명시 입력 전환 필요)')
    meta = loan.get('annual_rate_bps')
    if meta:
        value = meta['value']
        yield ('참고 정보 (계산 미반영)', INPUTS['annual_rate_bps'],
               Decimal(value) / 10000 if value is not None else None, '%',
               '참고' if meta['status'] != 'unknown' else '미확인', day(meta['as_of']),
               '참고용 저장값 (현재 모형 계산 미반영)')
    for field, title in (('facility_id', '참고 시설 식별자'), ('borrower_id', '참고 차주 식별자'),
                         ('purpose', '참고 조달 목적'), ('terms_note', '참고 약정 메모')):
        if isinstance(loan.get(field), str) and loan[field].strip():
            yield ('참고 정보 (계산 미반영)', title, safe_text(loan[field]), '', '참고', None,
                   '참고용 저장 메타데이터 (현재 모형 계산 미반영)')


def _housing(plan, scenario):
    # Missing housing is not a zero-sale assumption; independent costs still export.
    products = {row['type_id']: row for row in plan['products'] or []}
    if scenario['price_rows'] is None:
        return []
    totals = Counter()
    ids = set()
    rows = []
    for item in scenario['price_rows']:
        key = item['type_id']
        if key not in products or item['row_id'] in ids:
            raise SessionError('export_housing_mapping_invalid', 409)
        product = products[key]
        totals[key] += item['units']
        ids.add(item['row_id'])
        rows.append((safe_text(key), label(product['allocation']), item['units'],
                     *(amount(product.get(field)) for field in ('private_m2', 'common_m2', 'supply_m2', 'contract_m2')),
                     item['price_krw'], label(plan['evidence_status']), safe_text(item.get('floor'))))
    if any(totals[key] != product['units'] for key, product in products.items()):
        raise SessionError('export_housing_mapping_invalid', 409)
    return rows


def _assumptions(request, result, loan_rows):
    plan, scenario, finance, budget = (request[k] for k in ('plan', 'scenario', 'finance', 'budget'))
    scope = '부분 비용 범위' if budget['coverage'] == 'partial' else label(budget['coverage'])
    general = [
        ('사업비', '사업비 산정 범위', scope, '', '가정', None if plan['source_version'] == 'independent-manual-v1' else day(plan['reference_date']), '일반분양 수입·직접공사비·금융비용 범위'),
    ]
    general.extend(('사업비', '사업비 범위 설명', part, '', '가정', None, None)
                   for part in note_parts(budget['scope_note'], 20))
    for key in ('opening_cash',):
        meta = finance.get(key)
        general.append(('계산 반영 금융 입력', INPUTS[key], meta['value'] if meta else None, '원',
                        label(meta['status']) if meta else '미확인', day(meta['as_of']) if meta else None,
                        '분석 시작 월의 월초 잔액'))
    for row in loan_rows:
        general.append(row)
    quantity = (result.get('quantity') or {}).get('values') or {}
    explicit = request.get('p33_construction_total')
    cost = next((line for line in (result.get('lines') or []) if line['id'] == 'construction'), None)
    construction = [
        ('직접공사비 총액(가정)', None, None, explicit['value'], label(explicit['status']))
        if explicit else ('면적 × 단가', quantity.get('construction_basis_area_m2'),
                          amount(scenario.get('construction_rate_krw_m2')),
                          cost['economic_total'] if cost else None,
                          label(budget['base_evidence']['construction']['status']))
    ]
    general.append(('공사비', '공사비 산정 면적 기준', '총액 직접 입력' if explicit else label(plan['construction_basis']),
                    '', '가정', None if plan['source_version'] == 'independent-manual-v1' else day(plan['reference_date']), '선택한 직접공사비 산정 방식'))
    benchmark = request.get('construction_benchmark') or {}
    if isinstance(benchmark.get('cost'), dict):
        bc = benchmark['cost']
        general.append(('공사비 벤치마크', '벤치마크 판본·구분', f"{bc.get('benchmark_version', '')} · {bc.get('selected_key', '')}", '',
                        label(bc.get('classification', 'assumed')), day(bc.get('as_of')),
                        f"표본 n={bc.get('sample_n', '—')} · P25–P75 {bc.get('p25_krw_m2', '—')}–{bc.get('p75_krw_m2', '—')}원/㎡ · 기준 {bc.get('reference_month', '')} (KICT {bc.get('reference_index_value', '')}) · VAT {label(bc.get('vat_basis'))}"))
        for w in bc.get('warnings') or []:
            general.append(('공사비 벤치마크', '벤치마크 경고', str(w), '', label(bc.get('classification', 'assumed')), None, '추정 제한 및 주의사항'))
    if isinstance(benchmark.get('duration'), dict):
        bd = benchmark['duration']
        span = f"{bd['construction_start']}~{bd['construction_end']}" if bd.get('construction_start') and bd.get('construction_end') else '착공 월 미입력'
        general.append(('공사기간 벤치마크', '적용 공사기간·규칙', f"{bd.get('adopted_months', '—')}개월 ({span})", '개월',
                        label(bd.get('classification', 'assumed')), day(bd.get('as_of')),
                        f"판본 {bd.get('benchmark_version', '')} · {bd.get('rule_id', '')} ({bd.get('cell_key', '')}) · n={bd.get('sample_n', '—')} · P25–P75 {bd.get('p25_months', '—')}–{bd.get('p75_months', '—')}개월"))
        for w in bd.get('warnings') or []:
            general.append(('공사기간 벤치마크', '벤치마크 경고', str(w), '', label(bd.get('classification', 'assumed')), None, '추정 제한 및 주의사항'))
    monthly = []
    monthly_provenance = []
    budget_totals, budget_weights = [], []
    semantics = request.get('semantic_scope')
    kinds = semantics.get('revenue_kinds') if isinstance(semantics, dict) else None
    revenue_kinds = kinds if isinstance(kinds, dict) else {}
    for collection, side in (('revenues', 'revenue'), ('costs', 'cost')):
        for key, item in budget[collection].items():
            name = LINES[f'{side}.{key}']
            economic, cash = item['economic_total'], item['cash_total']
            definition = ('금융비용 별도' if side == 'cost' else
                          '반환 의무 없음으로 입력됨' if revenue_kinds.get(key) == 'nonrefundable' else
                          '반환 의무 미확인 · 해당 수입을 0원으로 가정')
            budget_totals.append((name, economic['value'], cash['value'], label(item['vat_basis']),
                                  label(economic['status']), day(economic['as_of']), label(cash['status']),
                                  day(cash['as_of']), definition))
            budget_weights.extend((month(period), name, amount(value))
                                  for period, value in zip(scenario['periods'], item['weights']))
    schedule_keys = ('interest_paid', 'fees_paid')
    monthly_cost_active = (finance.get('cost_assumption') or {}).get('mode', 'monthly') == 'monthly'
    schedule = (finance.get('schedule') or []) if monthly_cost_active else []
    schedule_by_month = {row['month']: row for row in schedule if isinstance(row, dict) and 'month' in row}
    periods = scenario.get('periods') or [row['month'] for row in schedule]
    receipt_weights = scenario.get('receipt_weights') or []
    payment_weights = scenario.get('payment_weights') or []
    for i, period_month in enumerate(periods):
        row = schedule_by_month.get(period_month, {})
        rw = receipt_weights[i] if i < len(receipt_weights) else None
        pw = payment_weights[i] if i < len(payment_weights) else None
        monthly.append((month(period_month), amount(rw), amount(pw),
                        *(row[key]['value'] if row.get(key) else None for key in schedule_keys)))
        for key in schedule_keys:
            item = row.get(key)
            monthly_provenance.append((month(period_month), CASHFLOW[key],
                                      label(item['status']) if item else '미확인' if monthly_cost_active else '미적용',
                                      day(item['as_of']) if item else None,
                                      '월별 입력 가정' if item else '월별 입력 필요' if monthly_cost_active else '선택한 입력 방식에서 월별 금융비용 미반영'))
    return [
        table('주요 입력', ['구분', '항목', '값', '단위', '상태', '기준일', '근거'], general, formats={'unit': 3}),
        table('주택형별 일반분양 단가', ['주택형', '공급 구분', '세대수', '전용면적(㎡)', '공용면적(㎡)', '공급면적(㎡)',
                                       '계약면적(㎡)', '분양 단가(원/세대)', '근거', '층 구분'], _housing(plan, scenario)),
        table('개발안 면적', ['항목', '면적', '단위', '근거 상태', '비고'], [
            (name, quantity.get(key), '㎡', label(plan['evidence_status']) if quantity.get(key) is not None else '미확인',
             '총액 방식에는 적용하지 않음' if explicit and key == 'construction_basis_area_m2' else
             '산정에 필요한 입력 미확인' if quantity.get(key) is None else '개발안의 산정 정의 적용')
            if not (explicit and key == 'construction_basis_area_m2') else
            (name, None, '㎡', '해당 없음', '총액 방식에는 적용하지 않음')
            for key, name in AREAS.items()
        ]),
        table('직접공사비', ['산정 방식', '적용 면적(㎡)', '단가(원/㎡)', '총액(원)', '근거'], construction),
        table('월별 금융 가정', ['월', INPUTS['receipt_weights'], INPUTS['payment_weights'], '이자(원)', '수수료(원)'], monthly,
              formats={'month': [0], 'percent': [1, 2]}),
        table('월별 가정의 근거', ['월', '항목', '상태', '기준일', '근거'], monthly_provenance, formats={'month': [0]}),
    ]


def _economics(result, metrics, scope, periods):
    rows, allocations, details = [], [], []
    for line in (result.get('lines') or []):
        key, meta = line['id'], line['provenance']
        if key not in LINES:
            continue
        side = '수입' if line['side'] == 'revenue' else '비용'
        evidence = meta.get('economic_total', meta)
        rows.append((side, LINES[key], line['economic_total'], line['cash_total'], label(meta.get('vat_basis')),
                     label(evidence.get('status')), day(evidence.get('as_of')), '계산에 반영된 입력',
                     '경제 인식액과 기간 내 현금액 구분'))
        if 'cash_total' in meta:
            cash = meta['cash_total']
            details.append((LINES[key], label(cash['status']), day(cash['as_of']), '월별 현금액 배분의 기준'))
        allocations.extend((month(period_month), side, LINES[key], value)
                           for period_month, value in zip(periods, line.get('allocations') or []))
    return [
        table('사업수지 지표 (원)', ['지표', '금액', '상태', '산정 범위'],
              [(name, value, state, scope if value is not None else note) for name, value, unit, state, note in metrics[:7]]),
        table('수입·비용 항목 (원)', ['구분', '항목', '산정 총액', '기간 내 현금액', '부가가치세', '근거 상태',
                                   '기준일', '출처', '비고'], rows),
        table('현금액 입력의 근거', ['항목', '상태', '기준일', '산정 근거'], details),
        table('월별 배분 내역 (원)', ['월', '수입·비용 구분', '항목', '배분액'], allocations, formats={'month': [0]}),
    ]


def _flow_value(row, key):
    return month(row[key]) if key == 'month' else row.get(key)


def _cashflow(result):
    rows = result.get('periods') or []
    if rows:
        totals = []
        for key in CASHFLOW:
            if key == 'month':
                value = '분석 기간 요약'
            elif key.startswith('opening_'):
                value = rows[0][key]
            elif key.startswith('closing_'):
                value = rows[-1][key]
            elif key == 'cash_deficit':
                value = max(row[key] for row in rows)
            else:
                value = sum(row[key] for row in rows)
            totals.append(value)
        return [
            table('기간 요약 · 흐름 합계 / 첫 월초·마지막 월말 / 최대 부족액 (원)',
                  list(CASHFLOW.values()), [totals]),
            table('전체 월별 현금흐름 (원)', list(CASHFLOW.values()),
                  [tuple(_flow_value(row, key) for key in CASHFLOW) for row in rows], formats={'month': [0]}),
        ]
    pre_rows = result.get('project_cash_flow') or []
    totals = [
        '분석 기간 요약 (금융 반영 전)' if key == 'month'
        else sum(row[key] for row in pre_rows) if key in ('receipts', 'payments', 'project_cf') and pre_rows
        else None
        for key in CASHFLOW
    ]
    return [
        table('기간 요약 · 금융 반영 전 사업현금흐름 (금융비용·기초현금 제외, 미산정 항목 공란)',
              list(CASHFLOW.values()), [totals]),
        table('금융 반영 전 월별 현금흐름 (원 · 금융비용·기초현금·월말부족 미산정)', list(CASHFLOW.values()),
              [tuple(_flow_value(row, key) if key in ('month', 'receipts', 'payments', 'project_cf') else None for key in CASHFLOW)
               for row in pre_rows], formats={'month': [0]}),
    ]


def _comparison_inputs(request):
    plan, scenario, finance, budget = (request[k] for k in ('plan', 'scenario', 'finance', 'budget'))
    fields = {}
    for key, unit in (('construction_rate_krw_m2', '원/㎡'),):
        fields[INPUTS[key], unit] = amount(scenario[key])
    explicit = request.get('p33_construction_total')
    fields[INPUTS['construction_total'], '원'] = explicit['value'] if explicit else None
    fields['공사비 산정 면적 기준', ''] = label(plan['construction_basis']) if not explicit else '총액 직접 입력'
    for key, name in AREAS.items():
        if key in plan['areas']:
            fields[name, '㎡'] = amount(plan['areas'][key])
    fields['공사비 산정 적용 면적(별도 지정)', '㎡'] = amount(plan.get('construction_basis_area_m2'))
    fields[INPUTS['opening_cash'], '원'] = finance['opening_cash']['value'] if finance.get('opening_cash') else None
    for _, name, value, unit, _, _, _ in _loan_rows(finance):
        tag = name if name.startswith('참고') else f'참고(계산 미반영) · {name}' if name == INPUTS['annual_rate_bps'] or (name == INPUTS['interest_mode'] and finance['loan']['interest_mode'] == 'opening_balance_rate') else name
        fields[tag, unit] = value
    for i, row in enumerate(scenario['price_rows'] or [], 1):
        key = safe_text(row['type_id'])
        fields[f'주택형별 일반분양 단가 · {key} · {i}', '원/세대'] = row['price_krw']
        fields[f'일반분양 세대수 · {key} · {i}', '세대'] = row['units']
    for product in plan['products'] or []:
        name = safe_text(product['type_id'])
        for key, area in (('private_m2', '전용면적'), ('common_m2', '공용면적'), ('supply_m2', '공급면적'),
                          ('other_common_m2', '기타 공용면적'), ('contract_m2', '계약면적')):
            fields[f'{area} · {name}', '㎡'] = amount(product.get(key))
    schedule = finance.get('schedule') or []
    schedule_by_month = {row['month']: row for row in schedule if isinstance(row, dict) and 'month' in row}
    periods = scenario.get('periods') or [row['month'] for row in schedule]
    receipt_weights = scenario.get('receipt_weights') or []
    payment_weights = scenario.get('payment_weights') or []
    for i, period_month in enumerate(periods):
        row = schedule_by_month.get(period_month, {})
        weights_map = {'receipt_weights': receipt_weights, 'payment_weights': payment_weights}
        for key in ('receipt_weights', 'payment_weights'):
            seq = weights_map[key]
            fields[f'{INPUTS[key]} · {period_month}', '%'] = amount(seq[i] if i < len(seq) else None)
        for key in CASHFLOW:
            if key not in row or key == 'month':
                continue
            fields[f'{CASHFLOW[key]} · {period_month}', '원'] = row[key]['value'] if row[key] else None
    for collection, prefix in (('revenues', 'revenue'), ('costs', 'cost')):
        for key, row in budget[collection].items():
            name = LINES[f'{prefix}.{key}']
            for field, title in (('economic_total', '경제 인식액'), ('cash_total', '기간 내 현금액')):
                fields[f'{name} · {title}', '원'] = row[field]['value']
            for period, value in zip(scenario['periods'], row['weights']):
                fields[f'{name} 배분 비중 · {period}', '%'] = amount(value)
    return fields


def _comparison(comparison, baseline, request):
    def values(metric, own=None):
        # A suppressed delta keeps each run's own value when the comparison provides it (#295).
        sides = tuple(metric[key] if metric[key] is not None or own is None else own[key]
                      for key in ('baseline', 'alternative'))
        return sides + (metric['delta'], '원', explanation(metric['reason']) if metric['reason'] else '비교 가능',)
    independent = comparison.get('independent_values')
    def own(key):
        return None if independent is None else {side: independent[side][key] for side in ('baseline', 'alternative')}
    a, b = _comparison_inputs(baseline['request']), _comparison_inputs(request)
    changed = [(key, a.get((key, unit)), b.get((key, unit)), unit, '가정 변경') for key, unit in
               dict.fromkeys([*a, *b]) if a.get((key, unit)) != b.get((key, unit))]
    if not changed and comparison['changed_input_paths']:
        changed.append(('근거·판본 등 비수치 변경', None, None, '', '비교 계산 판본과 분석 가정을 함께 확인하세요.'))
    return [
        table('기준 A / 대안 B 요약', ['지표', '기준 A', '대안 B', '차이 B−A', '단위', '상태·사유'],
              [(MONEY[key], *values(comparison['metrics'][key], own(key))) for key in SUMMARY]),
        table('월별 대안 비교', ['월', '지표', '기준 A', '대안 B', '차이 B−A', '단위', '상태·사유'],
              [(month(row['month']), CASHFLOW[key], *values(row['metrics'][key]))
               for row in comparison['periods'] for key in MONTHLY], formats={'month': [0]}),
        table('변경된 가정', ['항목', '기준 A', '대안 B', '단위', '변경 내용'], changed, formats={'unit': 3}),
    ]


def _risk(view, result):
    pre = result.get('pre_financing_summary') or {}
    pre_shortfall = pre.get('maximum_cash_shortfall', (result.get('scoped_metrics') or {}).get('pre_financing_max_cash_shortfall'))
    if result['status'] == 'calculated':
        risk_rows = [
            (MONEY['maximum_cash_deficit'], result['maximum_cash_deficit'], '원', occurrence(not result['no_modeled_cash_shortfall']),
             '모형에서 계산한 월말 부족액입니다. 실제 자금 조달 가능성이나 금융 충분성 판정이 아닙니다.'),
            (MONEY['pre_financing_max_cash_shortfall'], pre_shortfall, '원',
             occurrence(pre_shortfall > 0) if pre_shortfall is not None else '미확인',
             '기초 현금과 금융비용을 제외한 월별 누적 사업현금흐름 기준 부족액입니다.'),
        ]
    else:
        risk_rows = [
            (MONEY['maximum_cash_deficit'], None, '원', '산정 불가',
             '금융비용 또는 기초 현금 미확보로 산정하지 않았습니다. 실제 조달 가능성은 별도 검토가 필요합니다.'),
            (MONEY['pre_financing_max_cash_shortfall'], pre_shortfall, '원',
             occurrence(pre_shortfall > 0) if pre_shortfall is not None else '미확인',
             '기초 현금과 금융비용을 제외한 월별 누적 사업현금흐름 기준 부족액입니다.'),
        ]
    return [
        table('금융 위험', ['검토 항목', '지표값', '단위', '발생 여부', '해석'], risk_rows),
        table('근거와 법적 제약', ['검토 항목', '확인 상태', '근거', '분석 범위', '다음 확인 사항'], [
            (name, label(view['claim_boundary']['axes'][key]['state']),
             explanation(view['claim_boundary']['axes'][key]['reason']), scope, next_step)
            for key, (name, scope, next_step) in AXES.items()
        ]),
        table('모형 지원 범위', ['항목', '지원 상태', '제한 사유'], [
            (SUPPORT[key], '미지원', '현재 단일 시설 월별 가정 모형의 분석 범위 밖입니다.')
            for key in view['finance_safety']['unsupported'] if key in SUPPORT
        ] + [('실제 PF 및 법적 적용성', '미판정', '독립 검토 및 적용 승인 필요'),
             ('민감도·역산 결과', '해당 없음', '이 파일에는 선택한 계산과 호환 대안의 결과를 담았습니다.')]),
    ]


def project(view, export, comparison, baseline, comparison_reason, limitations):
    request, result, source = (view[k] for k in ('request', 'result', 'source'))
    plan, finance = request['plan'], request['finance']
    rows = result.get('periods') or []
    pre_rows = result.get('project_cash_flow') or []
    horizon = [r['month'] for r in rows] or [r['month'] for r in pre_rows] or request['scenario']['periods'] or []
    record = next(row for row in source['records'] if row['site_id'] == view['mapping']['site_id'])
    _check_output_values(view, source, record)
    if comparison:
        b_source = baseline['source']
        b_record = next(row for row in b_source['records'] if row['site_id'] == baseline['mapping']['site_id'])
        try:
            _check_output_values(baseline, b_source, b_record)
        except SessionError:
            comparison, comparison_reason = None, 'comparison_rights_restricted'
    selected = set(export['sections'])
    choices = {}
    for key in SECTIONS:
        if key not in selected:
            choices[key] = dict(included=False, reason='not_selected')
        else:
            choices[key] = dict(included=True, reason=comparison_reason if key == 'comparison' and not comparison else None)
    calculated = result['status'] == 'calculated'
    economics_scope = result['economics']['scope'] if calculated else request['budget']['coverage']
    scope = '부분 비용 범위' if economics_scope == 'partial' else label(economics_scope)
    if scope == '부분 비용 범위':
        limitations = [*limitations, '부분 비용 범위이므로 범위 내 손익만 비교할 수 있으며 사업이익은 산정하지 않았습니다.']
    if not calculated:
        limitations = [*limitations, '현재 입력으로 산정한 지표를 표시합니다. 금융비용 반영 월별 원장과 월말 부족액은 미산정이며, 미산정 금액은 공란으로 표시합니다.']
    benchmark = request.get('construction_benchmark') or {}
    for section in ('cost', 'duration'):
        for note in (benchmark.get(section) or {}).get('limitations') or []:
            if isinstance(note, str) and note not in limitations:
                limitations = [*limitations, note]
    date_ref = (month(horizon[0]) if horizon else None) if plan['source_version'] == 'independent-manual-v1' else day(plan['reference_date'])
    if date_ref is None:
        date_ref = day(plan['reference_date'])
    site_field = record['fields'].get('site_name')
    site = '사업지 미연결 · 가정 검토' if plan['site_id'] in ('synthetic', 'independent-manual', 'illustrative-scenario') else '선택 후보 · 공식 식별은 근거 상태 참조'
    if site_field and plan['site_id'] != 'synthetic' and _rights(source, record, site_field['evidence']) in ALLOWED_RIGHTS:
        site = safe_text(site_field['value']) or site
    scenario_name = '가정 금융 시나리오'
    if view['claim_boundary']['axes']['official_identity']['state'] == 'eligible':
        site = '공식 대응 근거가 있는 선택 후보' if site == '선택 후보 · 공식 식별은 근거 상태 참조' else site
    scoped_metrics = result.get('scoped_metrics') or {}
    summary = summary_values(view)
    financial = {**(result['economics'] if calculated else scoped_metrics), **summary}
    financial['interest_paid'] = (
        sum(row['interest_paid'] for row in rows)
        if rows and all(row.get('interest_paid') is not None for row in rows) else None
    )
    unavailable = result.get('unavailable_metrics') or {}
    metrics = [
        (caption, financial.get(key), '원',
         '산정 완료' if financial.get(key) is not None else '산정 불가',
         (explanation('partial_coverage') if calculated else
          unavailable_note(unavailable[key]) if key in unavailable else '금융 입력 또는 이자 일정 미확보')
         if financial.get(key) is None else scope)
        for key, caption in MONEY.items()
    ]
    shortage_month = first_shortfall(view) if calculated else None
    pre_summary = result.get('pre_financing_summary') or {}
    pre_shortfall_month = pre_summary.get('first_shortfall_month')
    summary_rows = [(name, Decimal(value) / 100_000_000 if value is not None else None,
                     '억원', status, note) for name, value, _, status, note in metrics]
    if calculated:
        summary_rows.extend([
            ('최초 월말 자금 부족 월', month(shortage_month), '월', '발생' if shortage_month else '해당 없음', '월말 현금잔액 기준'),
            ('모형상 월말 자금 부족 여부', occurrence(not result['no_modeled_cash_shortfall']), '', '산정 완료', '실제 자금 조달 가능성·금융 충분성 미판정'),
        ])
    else:
        summary_rows.extend([
            ('금융 전 최초 누적 부족 월', month(pre_shortfall_month), '월', '발생' if pre_shortfall_month else '해당 없음', '금융비용·기초현금 제외'),
            ('최초 월말 자금 부족 월', None, '월', '산정 불가', '금융 반영 후 월별 현금흐름 미산정'),
            ('모형상 월말 자금 부족 여부', '미확인', '', '산정 불가', '실제 자금 조달 가능성·금융 충분성 미판정'),
        ])
    decision = export['decision']
    coverage = [(SECTIONS[key], '포함' if item['included'] else '제외',
                 explanation(item['reason']) if item['reason'] else None) for key, item in choices.items()]
    loan_rows = list(_loan_rows(finance))
    finance_cost_mode = (result.get('finance_cost_assumption') or {}).get('mode')
    finance_scope = FINANCE_COST_MODES.get(finance_cost_mode,
        '월별 명시 일정 가정' if calculated else '금융비용 미확인 또는 월별 일정 미완료')
    scenarios = result.get('finance_cost_scenarios')
    sheets = {
        'summary': [
            table('검토 대상', ['항목', '내용'], [
                ('사업지', site), ('개발안', f'선택 개발안 · 판본 {plan["version"]}'),
                ('금융 시나리오', f'{scenario_name} · 판본 {request["scenario"]["version"]}'),
                ('분석 기준일', date_ref), ('분석 기간 시작', month(horizon[0]) if horizon else None),
                ('분석 기간 종료', month(horizon[-1]) if horizon else None), ('분석 개월 수', len(horizon) if horizon else None),
                *([] if horizon else [('분석 기간 상태', '미산정 · 시작·종료 월 입력 필요')]),
                ('자료 상태', f'{label(source["mode"])} · {label(source["state"])}'),
                ('자료 판본', safe_text(source['source_version'])),
                ('사업비 분석 범위', scope),
                ('금융 분석 범위', finance_scope),
                *([] if calculated else [('산정 상태', '부분 산정 결과 · 산정된 지표만 표시하고 미산정 지표는 공란(0으로 대체하지 않음)')]),
            ], formats={'month_rows': ['분석 기간 시작', '분석 기간 종료']}),
            table('핵심 검토 지표', ['검토 항목', '결과', '단위', '상태', '산정 범위·비고'], summary_rows,
                  formats={'unit': 2, 'month': [4]}),
            *([table('금융비용 범위 가정의 조건부 결과', ['가정', '금융비용 (원)', '금융비용 후 부분 수지 (원)'],
                     [(title, scenarios[key]['finance_cost'], scenarios[key].get('scoped_margin_after_finance'))
                      for key, title in (('lower', '비용 하한'), ('upper', '비용 상한'))])] if scenarios else []),
            *([table('미산정 지표와 필요 입력', ['지표', '상태', '사유 및 필요 입력'],
                     [(UNAVAILABLE_METRICS.get(key, '기타 지표'), '산정 불가', unavailable_note(item))
                      for key, item in unavailable.items()])] if unavailable else []),
            table('수동 검토 의견', ['검토 판단', '메모'], [
                ((label(decision['value']) if decision['value'] else '미선택') if i == 0 else '메모 계속', part)
                for i, part in enumerate(note_parts(decision['note'], 20))
            ] if decision else [('미선택', None)]),
            table('중요한 제한 사항', ['확인 내용'], [(item,) for item in limitations]),
            table('출력 범위', ['섹션', '포함 여부', '제외 또는 제한 사유'], coverage),
        ],
        'assumptions': _assumptions(request, result, loan_rows),
    }
    if 'economics' in selected:
        sheets['economics'] = _economics(result, metrics, scope, horizon)
    if 'cashflow' in selected:
        sheets['cashflow'] = _cashflow(result)
    if 'comparison' in selected:
        sheets['comparison'] = (_comparison(comparison, baseline, request) if comparison else [
            table('대안 비교 상태', ['상태', '사유'], [('비교 불가', explanation(comparison_reason))]),
        ])
    if 'risk' in selected:
        sheets['risk'] = _risk(view, result)
    evidence = _evidence(source, record)
    rate_meta = finance['loan'].get('annual_rate_bps')
    sheets['sources'] = [
        table('근거 색인', ['근거 ID', '대상 시트', '항목', '출처', '자료 상태', '기준일', '조회일', '판본',
                         '원문 위치', '링크', '권리'], evidence),
        *_construction_observation(request, source, record),
        table('핵심 금액의 원 단위 값', ['검토 항목', '금액(원)', '상태'], [(name, value, status)
              for name, value, _, status, _ in metrics]),
        table('출력 범위', ['섹션', '포함 여부', '제외 또는 제한 사유'], coverage),
        table('참고 입력 원본 단위 (계산 미반영)', ['항목', '단위', '입력값'], [
            (INPUTS['annual_rate_bps'], 'bp', rate_meta['value'] if rate_meta else None),
        ]),
    ]
    return dict(reference_date=date_ref.isoformat(), sections=choices, sheets=sheets, limitations=limitations,
                has_closing_cash_chart=bool(rows),
                comparison=dict(pair_id=comparison['pair_id'], baseline=export['comparison']['baseline']) if comparison else None,
                rights=dict(status='limited', evidence_rows=len(evidence),
                            permitted_rows=sum(row[-1] in ('공개 이용 허용', '메타데이터 출력 허용') for row in evidence)))
