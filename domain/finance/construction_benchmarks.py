"""Deterministic R1-R3 construction cost and duration benchmark lookup for Finance.

Precedence:
  1. Verified/eligible project-specific direct contract evidence (always wins)
  2. Supported benchmark assumption (evidence.status = 'assumed', requires user confirmation)
  3. Reference-only benchmark (evidence.status = 'assumed', explicit warning + user confirmation)
  4. Insufficient data / unsupported scope / invalid input (fail-closed, value = None, status = 'unknown')
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import lru_cache
import json
from pathlib import Path
import re

DATA_DIR = Path(__file__).resolve().parent / 'data'
DEFAULT_RULES_PATH = DATA_DIR / 'consolidated_lookup_rules_v1.json'
BENCHMARK_VERSION = 'urf-r3-consolidated-lookup-rules-v1'
AS_OF_DATE = '2026-10-31'

SUPPORTED_RESIDENTIAL_TYPES = frozenset({
    'redevelopment',
    'reconstruction',
    'small_scale',
    'urban_env_residential',
})

UNSUPPORTED_SCOPE_TYPES = frozenset({
    'urban_env_non_residential',
    'urban_env_ambiguous',
    'residential_improvement',
    'non_residential',
    'unknown',
})

VERIFIED_RELATIONSHIPS = frozenset({'verified'})
CANDIDATE_RELATIONSHIPS = frozenset({'supported', 'candidate'})
RELATIONSHIP_RANK = {'verified': 3, 'supported': 2, 'candidate': 1}
CLASSIFICATION_RANK = {
    'direct_contract_evidence': 3,
    'supported_benchmark': 2,
    'reference_only': 1,
    'insufficient_data': 0,
}

PROVINCE_PREFIXES = (
    ('서울', 'seoul'),
    ('seoul', 'seoul'),
    ('경기', 'gyeonggi'),
    ('gyeonggi', 'gyeonggi'),
    ('인천', 'other_province'),
    ('부산', 'other_province'),
    ('대구', 'other_province'),
    ('대전', 'other_province'),
    ('광주', 'other_province'),
    ('울산', 'other_province'),
    ('세종', 'other_province'),
    ('강원', 'other_province'),
    ('충청', 'other_province'),
    ('충북', 'other_province'),
    ('충남', 'other_province'),
    ('전라', 'other_province'),
    ('전북', 'other_province'),
    ('전남', 'other_province'),
    ('경상', 'other_province'),
    ('경북', 'other_province'),
    ('경남', 'other_province'),
    ('제주', 'other_province'),
)

COST_LIMITATIONS = [
    '기준시점 2026-10(KICT 주거용 건설공사비지수 136.31, 2020=100 잠정) 기준 통계 벤치마크이며 개별 사업지 도급계약이 아닙니다.',
    '연면적 기준은 지하 포함 건축연면적(total_gfa_m2), 부가세는 별도(vat_basis=excluded) 기준입니다. 용적률 산정 연면적(far_counted_gfa_m2)으로 대체할 수 없습니다.',
    '2024–2026 신규 계약 기준이며 구계약 변경(amended_legacy)과 혼합할 수 없습니다.',
]

DURATION_LIMITATIONS = [
    '건축물대장 착공일~사용승인일 기준 물리적 공사기간(개월)이며, 이주·철거(관리처분→착공 중앙값 21.0개월) 및 준공 후 정산·이전고시 기간은 포함하지 않습니다.',
    '주 기준 코호트는 서울시 완료 아파트 2015–2026(n=1,044)이며, 최근 장기화 추세 확인을 위해 2020–2026(n=593) 민감도를 병행 제공합니다.',
]


@lru_cache(maxsize=1)
def load_rules(rules_path: Path | None = None) -> dict:
    path = rules_path or DEFAULT_RULES_PATH
    return json.loads(path.read_text(encoding='utf-8'))


def normalize_province(province: str | None) -> str:
    if not isinstance(province, str):
        return 'unknown'
    cleaned = province.strip().lower()
    if not cleaned:
        return 'unknown'
    for prefix, norm in PROVINCE_PREFIXES:
        if cleaned.startswith(prefix) or prefix in cleaned:
            return norm
    return 'other_province'


def map_cost_region(province: str | None) -> str:
    norm = normalize_province(province)
    if norm == 'unknown':
        return 'unknown'
    return 'seoul' if norm == 'seoul' else 'non_seoul'


def normalize_project_scope(project_type: str | None, *, households: int | None = None) -> str:
    """Normalize Korean/English project type into canonical fail-closed scope codes."""
    if not isinstance(project_type, str) or not project_type.strip():
        return 'unknown'
    raw = project_type.strip()
    lowered = raw.lower()
    if lowered in SUPPORTED_RESIDENTIAL_TYPES:
        if lowered == 'urban_env_residential' and (households is None or households < 30):
            return 'urban_env_ambiguous'
        return lowered
    if lowered in UNSUPPORTED_SCOPE_TYPES:
        return lowered

    compact = re.sub(r'\s+', '', raw)
    if '주거환경개선' in compact:
        return 'residential_improvement'
    if '비주거' in compact or '상업' in compact or '업무' in compact:
        return 'non_residential'
    if '도시정비' in compact or '도시환경' in compact:
        if households is not None and households >= 30:
            return 'urban_env_residential'
        return 'urban_env_ambiguous'
    if '소규모' in compact or '가로주택' in compact or '자율주택' in compact:
        return 'small_scale'
    if '재건축' in compact:
        return 'reconstruction'
    if '재개발' in compact:
        return 'redevelopment'
    return 'unknown'


def _parse_positive_decimal(value, field: str) -> tuple[Decimal | None, str | None]:
    if value is None or value == '':
        return None, None
    if isinstance(value, bool):
        return None, f'invalid_input:{field}'
    try:
        dec = Decimal(str(value))
    except InvalidOperation:
        return None, f'invalid_input:{field}'
    if not dec.is_finite() or dec <= 0:
        return None, f'invalid_input:{field}'
    return dec, None


def _parse_int_bound(value, field: str, *, minimum: int) -> tuple[int | None, str | None]:
    if value is None or value == '':
        return None, None
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f'invalid_input:{field}'
    if value < minimum:
        return None, f'invalid_input:{field}'
    return value, None


def _h_bucket4(h: int) -> str:
    if h < 100:
        return 'small_30_99'
    if h < 300:
        return 'mid_small_100_299'
    if h < 1000:
        return 'mid_large_300_999'
    return 'mega_1000_plus'


def _h_bucket5(h: int) -> str:
    if h < 100:
        return '30-99'
    if h < 300:
        return '100-299'
    if h < 500:
        return '300-499'
    if h < 1000:
        return '500-999'
    return '1000+'


def _g_bucket4(g: float) -> str:
    if g < 15000:
        return '<15k_m2'
    if g < 50000:
        return '15k-50k_m2'
    if g < 150000:
        return '50k-150k_m2'
    return '150k+_m2'


def _g_bucket5(g: float) -> str:
    if g < 15000:
        return '<15k_m2'
    if g < 50000:
        return '15k-50k_m2'
    if g < 100000:
        return '50k-100k_m2'
    if g < 200000:
        return '100k-200k_m2'
    return '200k+_m2'


def _a_bucket(a: int) -> str:
    if a <= 15:
        return '5-15F'
    if a <= 25:
        return '16-25F'
    if a <= 35:
        return '26-35F'
    return '36F+'


def _valid_iso_date(value: object) -> bool:
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _is_excluded_construction_record(row: dict) -> bool:
    """Return True when a contract/cost record is superseded, invalid, prior, or estimate-only."""
    if row.get('is_latest_valid') is False:
        return True
    if row.get('classification') in ('termination', 'prior'):
        return True
    if row.get('status') in ('estimate', 'invalid', 'superseded'):
        return True
    return False


def _pick_unambiguous_candidate(candidates: list[tuple[tuple, dict]], value_key: str) -> dict | None:
    """Select the highest-precedence candidate unless top-ranked entries disagree on value."""
    if not candidates:
        return None
    best_rank = max(rank for rank, _ in candidates)
    top = [item for rank, item in candidates if rank == best_rank]
    distinct_values = {item.get(value_key) for item in top}
    if len(distinct_values) > 1:
        return None
    return top[-1]


def assess_direct_contract_cost(
    direct_contract: dict | None,
    *,
    allow_candidate: bool = False,
    require_latest_flag: bool = True,
) -> dict | None:
    """Validate direct contract cost evidence; only verified contracts get direct-contract precedence."""
    if not isinstance(direct_contract, dict):
        return None
    if (
        direct_contract.get('classification') == 'direct_contract_evidence'
        and ('total_construction_cost_krw' in direct_contract or 'unit_rate_p50_krw_m2' in direct_contract)
    ):
        relationship = direct_contract.get('relationship')
        is_verified = direct_contract.get('verified') is True or relationship in VERIFIED_RELATIONSHIPS
        if not is_verified and not (allow_candidate and relationship in CANDIDATE_RELATIONSHIPS):
            return None
        return dict(direct_contract)
    if require_latest_flag:
        if direct_contract.get('is_latest_valid') is not True:
            return None
    elif direct_contract.get('is_latest_valid') is False:
        return None
    if direct_contract.get('classification') in ('termination', 'prior'):
        return None
    relationship = direct_contract.get('relationship')
    is_verified = direct_contract.get('verified') is True or relationship in VERIFIED_RELATIONSHIPS
    if not is_verified and not (allow_candidate and relationship in CANDIDATE_RELATIONSHIPS):
        return None
    if direct_contract.get('status') not in (None, 'disclosure_available', 'observed'):
        return None

    vat_basis = direct_contract.get('vat_basis')
    if vat_basis not in ('included', 'excluded'):
        return None

    whole = direct_contract.get('total_amount_krw')
    derived = direct_contract.get('derived_total_amount_krw')
    is_derived = (
        whole is None
        and derived is not None
        and direct_contract.get('participation_ratio') is not None
        and bool(direct_contract.get('contractor_share_evidence'))
    )
    if whole is None and not is_derived:
        return None
    if direct_contract.get('participation_pct') is not None and not is_derived:
        return None

    raw_amount = derived if is_derived else whole
    try:
        amount_dec = Decimal(str(raw_amount))
    except InvalidOperation:
        return None
    if not amount_dec.is_finite() or amount_dec <= 0 or amount_dec != amount_dec.to_integral_value():
        return None

    ref_date = direct_contract.get('reference_date') or direct_contract.get('contract_date')
    source_ref = direct_contract.get('source_url') or direct_contract.get('public_disclosure_url') or direct_contract.get('document_id')
    if not source_ref:
        return None

    source_classification = direct_contract.get('source_classification') or direct_contract.get('classification')
    return {
        'classification': 'direct_contract_evidence',
        'source_classification': source_classification,
        'evidence_status': 'assumed' if is_derived else 'observed',
        'requires_user_confirmation': True,
        'pricing_mode': 'initial_consortium_total' if is_derived else 'explicit_document_total',
        'total_construction_cost_krw': int(amount_dec),
        'unit_rate_p50_krw_m2': None,
        'vat_basis': vat_basis,
        'area_basis': 'disclosed_whole_contract',
        'relationship': relationship or 'verified',
        'document_id': direct_contract.get('document_id'),
        'source_ref': source_ref,
        'as_of': ref_date if _valid_iso_date(ref_date) else None,
        'warnings': ['consortium_share_derived_total'] if is_derived else [],
        'limitations': [
            '과거 도급계약 공시 총액이며 후속 변경계약 및 실제 준공 정산 공사비는 별도 확인이 필요합니다.',
        ],
        'fallback_trace': ['matched_verified_direct_contract_evidence'],
    }


def assess_direct_contract_duration(direct_contract: dict | None, *, allow_candidate: bool = False) -> dict | None:
    """Validate direct contract duration evidence; only verified contracts get direct-contract precedence."""
    if not isinstance(direct_contract, dict):
        return None
    if direct_contract.get('is_latest_valid') is not True:
        return None
    if direct_contract.get('classification') == 'termination':
        return None
    relationship = direct_contract.get('relationship')
    is_verified = direct_contract.get('verified') is True or relationship in VERIFIED_RELATIONSHIPS
    if not is_verified and not (allow_candidate and relationship in CANDIDATE_RELATIONSHIPS):
        return None

    months = direct_contract.get('duration_months') or direct_contract.get('construction_duration_months')
    if months is None or isinstance(months, bool) or not isinstance(months, (int, float)) or months <= 0:
        return None

    start_date = direct_contract.get('contract_start_date')
    end_date = direct_contract.get('contract_end_date')
    source_ref = direct_contract.get('source_url') or direct_contract.get('public_disclosure_url') or direct_contract.get('document_id')
    ref_date = direct_contract.get('reference_date') or direct_contract.get('contract_date')

    return {
        'classification': 'direct_contract_evidence',
        'evidence_status': 'observed',
        'requires_user_confirmation': True,
        'rule_id': 'direct_contract',
        'cell_key': 'contract_disclosed',
        'duration_semantics': 'contractual_construction_period_months',
        'base_months_p50': float(months),
        'base_months_rounded': round(float(months)),
        'contract_start_month': start_date[:7] if _valid_iso_date(start_date) else None,
        'contract_end_month': end_date[:7] if _valid_iso_date(end_date) else None,
        'relationship': relationship or 'verified',
        'document_id': direct_contract.get('document_id'),
        'source_ref': source_ref,
        'as_of': ref_date if _valid_iso_date(ref_date) else None,
        'warnings': [],
        'limitations': [
            '공시된 도급계약 약정 공사기간이며 실제 착공·사용승인 일정과 차이가 발생할 수 있습니다.',
        ],
        'fallback_trace': ['matched_verified_direct_contract_duration'],
    }


def select_direct_contracts_from_project(project: dict | None) -> tuple[dict | None, dict | None, list[dict]]:
    """Extract verified direct contracts (precedence) and unconfirmed candidates separately."""
    if not isinstance(project, dict) or project.get('identity_conflict'):
        return None, None, []

    cost_candidates: list[tuple[tuple, dict]] = []
    duration_candidates: list[tuple[tuple, dict]] = []
    unconfirmed_candidates: list[dict] = []

    for contract in (project.get('external_evidence') or {}).get('contracts') or []:
        row = contract.get('observation') or {}
        rel = contract.get('relationship')
        if rel not in RELATIONSHIP_RANK:
            continue
        if contract.get('status') not in ('disclosure_available', 'observed'):
            continue
        if row.get('is_latest_valid') is not True:
            continue
        if row.get('classification') not in ('initial', 'corrected', 'amendment'):
            continue

        ref_date = row.get('contract_date') if _valid_iso_date(row.get('contract_date')) else contract.get('publication_date')
        candidate = {
            'relationship': rel,
            'status': contract.get('status'),
            'is_latest_valid': row.get('is_latest_valid'),
            'classification': row.get('classification'),
            'total_amount_krw': row.get('total_amount_krw'),
            'derived_total_amount_krw': row.get('derived_total_amount_krw'),
            'participation_ratio': row.get('participation_ratio'),
            'contractor_share_evidence': row.get('contractor_share_evidence'),
            'vat_basis': row.get('vat_basis'),
            'reference_date': ref_date,
            'source_url': row.get('public_disclosure_url'),
            'document_id': contract.get('receipt_no') or contract.get('record_id'),
            'construction_duration_months': row.get('construction_duration_months'),
            'contract_start_date': row.get('contract_start_date'),
            'contract_end_date': row.get('contract_end_date'),
        }

        if rel in VERIFIED_RELATIONSHIPS:
            assessed_cost = assess_direct_contract_cost(candidate)
            if assessed_cost is not None:
                whole_rank = 1 if assessed_cost['pricing_mode'] == 'explicit_document_total' else 0
                cost_candidates.append(((RELATIONSHIP_RANK[rel], whole_rank, ref_date or ''), assessed_cost))

            assessed_dur = assess_direct_contract_duration(candidate)
            if assessed_dur is not None:
                duration_candidates.append(((RELATIONSHIP_RANK[rel], ref_date or ''), assessed_dur))
        else:
            cand_cost = assess_direct_contract_cost(candidate, allow_candidate=True)
            cand_dur = assess_direct_contract_duration(candidate, allow_candidate=True)
            if cand_cost is not None or cand_dur is not None:
                unconfirmed_candidates.append({
                    'relationship': rel,
                    'document_id': candidate['document_id'],
                    'cost': cand_cost,
                    'duration': cand_dur,
                })

    for obs in project.get('observations') or []:
        if not isinstance(obs, dict) or _is_excluded_construction_record(obs):
            continue
        if obs.get('field') not in UNIT_RATE_FIELDS:
            continue
        if obs.get('verification') not in ('reviewed', 'derived'):
            continue
        whole_contract = obs.get('classification') == 'disclosed_whole_contract' or (
            obs.get('kind') == 'derived' and obs.get('classification') == 'initial_consortium_total'
        )
        if not whole_contract or obs.get('participation_pct') is not None or obs.get('unit') != '원':
            continue
        candidate = {
            'verified': True,
            'relationship': 'verified',
            'is_latest_valid': obs.get('is_latest_valid'),
            'classification': obs.get('classification'),
            'total_amount_krw': obs.get('value'),
            'vat_basis': obs.get('vat_basis'),
            'reference_date': obs.get('reference_date'),
            'source_url': obs.get('source_url'),
            'document_id': obs.get('document_id'),
        }
        assessed_cost = assess_direct_contract_cost(candidate, require_latest_flag=False)
        if assessed_cost is not None:
            assessed_cost['edition'] = obs.get('edition') or obs.get('document_id')
            assessed_cost['field'] = obs.get('field')
            assessed_cost['kind'] = obs.get('kind')
            if obs.get('kind') == 'derived':
                assessed_cost['evidence_status'] = 'derived'
                if obs.get('classification') == 'initial_consortium_total':
                    assessed_cost['pricing_mode'] = 'initial_consortium_total'
            cost_candidates.append(((4, 1, obs.get('reference_date') or ''), assessed_cost))

    best_cost = _pick_unambiguous_candidate(cost_candidates, 'total_construction_cost_krw')
    best_duration = _pick_unambiguous_candidate(duration_candidates, 'base_months_rounded')
    return best_cost, best_duration, unconfirmed_candidates


PYEONG_TO_M2_RATE_FACTOR = Decimal('0.3025')
UNIT_RATE_FIELDS = frozenset({'construction_contract', 'construction_cost_amendment'})


def _format_rate_decimal(value: Decimal) -> str:
    text = format(value.quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP), 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def select_direct_unit_rate_from_project(project: dict | None) -> dict | None:
    """Extract an eligible direct unit-rate construction cost observation (KRW/pyeong or KRW/m2)."""
    if not isinstance(project, dict) or project.get('identity_conflict'):
        return None

    excluded_obs_keys: set[tuple[str, str, Decimal]] = set()
    active_finance_keys: set[tuple[str, str, Decimal]] = set()
    for obs in project.get('observations') or []:
        if not isinstance(obs, dict) or not _is_excluded_construction_record(obs):
            continue
        dec, err = _parse_positive_decimal(obs.get('value'), 'unit_rate')
        url = obs.get('source_url')
        unit = obs.get('unit')
        if not err and dec is not None and isinstance(url, str) and isinstance(unit, str):
            excluded_obs_keys.add((url, unit, dec))

    finance_candidates: list[tuple[tuple, dict]] = []
    for row in project.get('finance') or []:
        if not isinstance(row, dict) or _is_excluded_construction_record(row):
            continue
        if row.get('status') not in ('observed', 'derived'):
            continue
        field = row.get('field')
        if field not in UNIT_RATE_FIELDS:
            continue
        unit = row.get('unit')
        if unit not in ('원/평', '원/㎡'):
            continue
        raw_val = row.get('value')
        dec, err = _parse_positive_decimal(raw_val, 'unit_rate')
        ref_date = row.get('date')
        source_url = row.get('url')
        if err or dec is None or not _valid_iso_date(ref_date) or not isinstance(source_url, str) or not source_url.strip():
            continue
        if (source_url, unit, dec) in excluded_obs_keys:
            continue
        active_finance_keys.add((source_url, unit, dec))
        converted = _format_rate_decimal(dec * PYEONG_TO_M2_RATE_FACTOR if unit == '원/평' else dec)
        amendment_rank = 1 if field == 'construction_cost_amendment' else 0
        finance_candidates.append((
            (amendment_rank, ref_date),
            {
                'field': field,
                'converted_rate_krw_m2': converted,
                'original_value': str(raw_val).strip(),
                'original_unit': unit,
                'evidence_status': 'derived' if row.get('status') == 'derived' else 'observed',
                'vat_basis': 'unknown',
                'source_url': source_url,
                'reference_date': ref_date,
                'document_id': row.get('version') or ref_date,
                'edition': row.get('version') or ref_date,
                'label': row.get('label') or '공사비 단가',
                'kind': row.get('status'),
                'classification': row.get('classification'),
                'area_basis': row.get('area_basis') or 'unknown',
            },
        ))

    obs_candidates: list[tuple[tuple, dict]] = []
    for obs in project.get('observations') or []:
        if not isinstance(obs, dict) or _is_excluded_construction_record(obs):
            continue
        field = obs.get('field')
        if field not in UNIT_RATE_FIELDS:
            continue
        if obs.get('verification') not in ('reviewed', 'derived'):
            continue
        if obs.get('kind') not in ('initial_contract', 'contract_amendment', 'observed', 'derived'):
            continue
        unit = obs.get('unit')
        if unit not in ('원/평', '원/㎡'):
            continue
        raw_val = obs.get('value')
        dec, err = _parse_positive_decimal(raw_val, 'unit_rate')
        ref_date = obs.get('reference_date')
        source_url = obs.get('source_url')
        if err or dec is None or not _valid_iso_date(ref_date) or not isinstance(source_url, str) or not source_url.strip():
            continue
        converted = _format_rate_decimal(dec * PYEONG_TO_M2_RATE_FACTOR if unit == '원/평' else dec)
        vat_basis = obs.get('vat_basis') if obs.get('vat_basis') in ('included', 'excluded', 'not_applicable') else 'unknown'
        amendment_rank = 1 if (obs.get('kind') == 'contract_amendment' or obs.get('classification') == 'amendment' or field == 'construction_cost_amendment') else 0
        active_match_rank = 1 if (source_url, unit, dec) in active_finance_keys else 0
        obs_candidates.append((
            (active_match_rank, amendment_rank, ref_date),
            {
                'field': field,
                'converted_rate_krw_m2': converted,
                'original_value': str(raw_val).strip(),
                'original_unit': unit,
                'evidence_status': 'derived' if obs.get('kind') == 'derived' else 'observed',
                'vat_basis': vat_basis,
                'source_url': source_url,
                'reference_date': ref_date,
                'document_id': obs.get('document_id') or ref_date,
                'edition': obs.get('edition') or obs.get('document_id') or ref_date,
                'label': obs.get('label') or '공사비 단가',
                'kind': obs.get('kind'),
                'classification': obs.get('classification'),
                'area_basis': obs.get('area_basis') or 'unknown',
            },
        ))

    if obs_candidates:
        return _pick_unambiguous_candidate(obs_candidates, 'converted_rate_krw_m2')
    return _pick_unambiguous_candidate(finance_candidates, 'converted_rate_krw_m2')


def extract_direct_duration_observation(project: dict | None) -> dict | None:
    """Extract structured direct construction duration (months) without display-label heuristics."""
    if not isinstance(project, dict) or project.get('identity_conflict'):
        return None
    candidates: list[tuple[tuple[str, int], dict]] = []
    for source_list, verification_key, date_key, url_key in (
        (project.get('observations') or [], 'verification', 'reference_date', 'source_url'),
        (project.get('finance') or [], 'status', 'date', 'url'),
    ):
        for idx, row in enumerate(source_list):
            if not isinstance(row, dict) or row.get('field') != 'construction_period_months':
                continue
            if _is_excluded_construction_record(row):
                continue
            status = row.get(verification_key)
            if status not in ('reviewed', 'observed', 'derived'):
                continue
            if row.get('unit') not in ('개월', 'months'):
                continue
            raw_val = row.get('value')
            try:
                months_dec = Decimal(str(raw_val))
            except Exception:
                continue
            if not months_dec.is_finite() or months_dec <= 0 or months_dec != months_dec.to_integral_value():
                continue
            months = int(months_dec)
            if not 1 <= months <= 240:
                continue
            ref_date = row.get(date_key)
            source_url = row.get(url_key)
            if not isinstance(source_url, str) or not source_url.strip():
                continue
            candidates.append(((str(ref_date or ''), idx), {
                'classification': 'direct_contract_evidence',
                'evidence_status': 'derived' if status == 'derived' or row.get('kind') == 'derived' else 'observed',
                'requires_user_confirmation': False,
                'rule_id': 'direct_contract',
                'cell_key': 'contract_disclosed',
                'duration_semantics': 'contractual_construction_period_months',
                'base_months_p50': float(months),
                'base_months_rounded': months,
                'contract_start_month': None,
                'contract_end_month': None,
                'document_id': row.get('document_id') or row.get('version') or ref_date,
                'source_ref': source_url,
                'as_of': ref_date,
                'warnings': [],
                'limitations': [
                    '공시된 약정 공사기간이며 실제 착공·사용승인 일정과 차이가 발생할 수 있습니다.',
                ],
            }))
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def select_best_construction_cost_evidence(project: dict | None) -> tuple[str | None, dict | None, dict | None, list[dict]]:
    """Resolve conflicting contract totals and unit rates by contract scope, edition, and amendment precedence."""
    direct_cost, direct_duration, unconfirmed = select_direct_contracts_from_project(project)
    resolved_duration = direct_duration or extract_direct_duration_observation(project)
    unit_rate = select_direct_unit_rate_from_project(project)
    if direct_cost is None and unit_rate is None:
        return None, None, resolved_duration, unconfirmed
    if direct_cost is not None and unit_rate is None:
        return 'total', direct_cost, resolved_duration, unconfirmed
    if unit_rate is not None and direct_cost is None:
        return 'unit_rate', unit_rate, resolved_duration, unconfirmed

    # Both exist: resolve strictly by established amendment status or identical source filing.
    cost_date = str(direct_cost.get('as_of') or '')
    rate_date = str(unit_rate.get('reference_date') or '')
    rate_is_amendment = (
        unit_rate.get('classification') == 'amendment'
        or unit_rate.get('kind') == 'contract_amendment'
        or unit_rate.get('field') == 'construction_cost_amendment'
    )
    cost_is_amendment = (
        direct_cost.get('source_classification') == 'amendment'
        or direct_cost.get('kind') == 'contract_amendment'
        or direct_cost.get('field') == 'construction_cost_amendment'
    )
    if rate_is_amendment and not cost_is_amendment and _valid_iso_date(rate_date) and _valid_iso_date(cost_date) and rate_date > cost_date:
        return 'unit_rate', unit_rate, resolved_duration, unconfirmed
    if cost_is_amendment and not rate_is_amendment and _valid_iso_date(cost_date) and _valid_iso_date(rate_date) and cost_date > rate_date:
        return 'total', direct_cost, resolved_duration, unconfirmed
    same_filing = (
        bool(unit_rate.get('source_url'))
        and unit_rate.get('source_url') == direct_cost.get('source_ref')
        and bool(rate_date)
        and rate_date == cost_date
    )
    if same_filing:
        return 'total', direct_cost, resolved_duration, unconfirmed

    # Unresolved conflict between contract total and unit rate: retain as reference and fall back cleanly.
    conflict_entries = list(unconfirmed)
    conflict_entries.append({
        'relationship': 'conflicting_evidence',
        'reason': 'unresolved_total_unit_rate_conflict',
        'total_document_id': direct_cost.get('document_id'),
        'total_as_of': cost_date or None,
        'rate_document_id': unit_rate.get('document_id'),
        'rate_as_of': rate_date or None,
    })
    return None, None, resolved_duration, conflict_entries


def resolve_cost_assumption(
    *,
    province: str | None,
    project_type: str | None,
    households: int | None = None,
    total_gfa_m2: float | int | str | None = None,
    above_floors: int | None = None,
    below_floors: int | None = None,
    contract_regime: str = 'new_2024_2026',
    direct_contract: dict | None = None,
    rules: dict | None = None,
) -> dict:
    """Resolve construction cost assumption with direct-contract precedence and fail-closed scope gating."""
    if direct_contract is not None:
        if direct_contract.get('classification') == 'direct_contract_evidence':
            relationship = direct_contract.get('relationship')
            if relationship is None or relationship in VERIFIED_RELATIONSHIPS:
                return direct_contract
        else:
            assessed = assess_direct_contract_cost(direct_contract)
            if assessed is not None:
                return assessed

    rule_book = rules or load_rules()
    r = rule_book['cost_rules']

    gfa_dec, gfa_err = _parse_positive_decimal(total_gfa_m2, 'total_gfa_m2')
    h_val, h_err = _parse_int_bound(households, 'households', minimum=0)
    a_val, a_err = _parse_int_bound(above_floors, 'above_floors', minimum=1)
    u_val, u_err = _parse_int_bound(below_floors, 'below_floors', minimum=0)
    for err in (gfa_err, h_err, a_err, u_err):
        if err:
            return {
                'classification': 'insufficient_data',
                'evidence_status': 'unknown',
                'requires_user_confirmation': False,
                'benchmark_version': BENCHMARK_VERSION,
                'reason': err,
                'pricing_mode': None,
                'unit_rate_p50_krw_m2': None,
                'total_construction_cost_krw': None,
                'vat_basis': r['required_vat_basis'],
                'area_basis': r['required_area_basis'],
                'warnings': [f'Invalid physical input rejected without substitution: {err}'],
                'limitations': list(COST_LIMITATIONS),
                'fallback_trace': [f'blocked_invalid_input:{err}'],
            }

    scope = normalize_project_scope(project_type, households=h_val)
    if scope not in SUPPORTED_RESIDENTIAL_TYPES:
        return {
            'classification': 'insufficient_data',
            'evidence_status': 'unknown',
            'requires_user_confirmation': False,
            'benchmark_version': BENCHMARK_VERSION,
            'reason': f'unsupported_or_ambiguous_scope:{scope}',
            'normalized_scope': scope,
            'pricing_mode': None,
            'unit_rate_p50_krw_m2': None,
            'total_construction_cost_krw': None,
            'vat_basis': r['required_vat_basis'],
            'area_basis': r['required_area_basis'],
            'warnings': ['주거용 재개발·재건축 공사비 벤치마크는 비주거·주거환경개선·세대수 미확인 도시정비형 사업에 적용할 수 없습니다.'],
            'limitations': list(COST_LIMITATIONS),
            'fallback_trace': [f'blocked_scope:{scope}'],
        }

    region = map_cost_region(province)
    warnings: list[str] = []
    trace: list[str] = []

    if a_val is not None and a_val >= 35:
        warnings.append('high_rise_ge_35f_consider_p75_stress')
    if u_val is not None and u_val >= 5:
        warnings.append('deep_basement_ge_5f_consider_p75_stress')

    if contract_regime == 'amended_legacy_2024_2026':
        table = r['opt_in_amended_legacy_tiers']
        key = region if region in table else 'nationwide'
        selected = table[key]
        trace.append(f"matched_opt_in_legacy:{key}(n={selected['n']})")
        warnings.append('opt_in_amended_legacy_regime_not_for_new_contracts')
    elif contract_regime == 'new_2024_2026':
        table = r['primary_tiers']
        if region in ('seoul', 'non_seoul'):
            selected = table[region]
            trace.append(f"matched_tier1_region:{region}(n={selected['n']})")
            if region == 'non_seoul':
                warnings.append('limited_non_seoul_sample_n7_mostly_gyeonggi_incheon')
        else:
            selected = table['nationwide']
            trace.append(f"fallback_tier2_nationwide:region_unknown(n={selected['n']})")
            warnings.append('missing_region_nationwide_fallback')
    else:
        return {
            'classification': 'insufficient_data',
            'evidence_status': 'unknown',
            'requires_user_confirmation': False,
            'benchmark_version': BENCHMARK_VERSION,
            'reason': f'unsupported_contract_regime:{contract_regime}',
            'normalized_scope': scope,
            'pricing_mode': None,
            'unit_rate_p50_krw_m2': None,
            'total_construction_cost_krw': None,
            'vat_basis': r['required_vat_basis'],
            'area_basis': r['required_area_basis'],
            'warnings': ['지원하지 않는 계약 레짐입니다.'],
            'limitations': list(COST_LIMITATIONS),
            'fallback_trace': [f'blocked_regime:{contract_regime}'],
        }

    total_krw = None
    total_status = 'insufficient_data_missing_total_gfa_m2'
    if gfa_dec is not None:
        total_krw = int((gfa_dec * Decimal(str(selected['p50_krw_m2']))).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        total_status = 'computed_from_total_gfa_m2'
    else:
        warnings.append('total_gfa_m2_required_for_direct_construction_cost_krw')

    return {
        'classification': selected['support_level'],
        'evidence_status': 'assumed',
        'requires_user_confirmation': True,
        'benchmark_version': BENCHMARK_VERSION,
        'normalized_scope': scope,
        'pricing_mode': 'c1_total_gfa_times_benchmark_rate',
        'selected_tier': selected['tier'],
        'selected_key': selected['key'],
        'contract_regime': contract_regime,
        'as_of': AS_OF_DATE,
        'source_ref': f"{BENCHMARK_VERSION}:cost:{selected['key']}:{contract_regime}",
        'source_provenance': 'OpenDART 도급계약 공시 · 서울시 정보몽땅 · 건축인허가 통합 검증 표본 (R1/R3)',
        'reference_month': selected['reference_month'],
        'reference_index_series': selected['reference_index_series'],
        'reference_index_value': selected['reference_index_value'],
        'area_basis': selected['area_basis'],
        'vat_basis': selected['vat_basis'],
        'sample_n': selected['n'],
        'unit_rate_p10_krw_m2': selected['p10_krw_m2'],
        'unit_rate_p25_krw_m2': selected['p25_krw_m2'],
        'unit_rate_p50_krw_m2': selected['p50_krw_m2'],
        'unit_rate_p75_krw_m2': selected['p75_krw_m2'],
        'unit_rate_p90_krw_m2': selected['p90_krw_m2'],
        'p50_man_pyeong': selected.get('p50_man_pyeong'),
        'total_construction_cost_krw': total_krw,
        'total_cost_status': total_status,
        'warnings': warnings,
        'limitations': list(COST_LIMITATIONS),
        'fallback_trace': trace,
    }


def resolve_duration_assumption(
    *,
    province: str | None = None,
    project_type: str | None = None,
    households: int | None = None,
    total_gfa_m2: float | None = None,
    above_floors: int | None = None,
    below_floors: int | None = None,
    direct_contract: dict | None = None,
    rules: dict | None = None,
) -> dict:
    """Resolve physical construction duration (months) with direct-contract precedence and geographic support tags."""
    if direct_contract is not None:
        if direct_contract.get('classification') == 'direct_contract_evidence':
            return direct_contract
        assessed = assess_direct_contract_duration(direct_contract)
        if assessed is not None:
            return assessed

    rule_book = rules or load_rules()
    d = rule_book['duration_rules']

    gfa_dec, gfa_err = _parse_positive_decimal(total_gfa_m2, 'total_gfa_m2')
    h_val, h_err = _parse_int_bound(households, 'households', minimum=0)
    a_val, a_err = _parse_int_bound(above_floors, 'above_floors', minimum=1)
    u_val, u_err = _parse_int_bound(below_floors, 'below_floors', minimum=0)
    for err in (gfa_err, h_err, a_err, u_err):
        if err:
            return {
                'classification': 'insufficient_data',
                'evidence_status': 'unknown',
                'requires_user_confirmation': False,
                'benchmark_version': BENCHMARK_VERSION,
                'reason': err,
                'rule_id': None,
                'cell_key': None,
                'base_months_p50': None,
                'base_months_rounded': None,
                'warnings': [f'Invalid physical input rejected without substitution: {err}'],
                'limitations': list(DURATION_LIMITATIONS),
                'fallback_trace': [f'blocked_invalid_input:{err}'],
            }

    if project_type is not None:
        scope = normalize_project_scope(project_type, households=h_val)
        if scope not in SUPPORTED_RESIDENTIAL_TYPES:
            return {
                'classification': 'insufficient_data',
                'evidence_status': 'unknown',
                'requires_user_confirmation': False,
                'benchmark_version': BENCHMARK_VERSION,
                'reason': f'unsupported_or_ambiguous_scope:{scope}',
                'normalized_scope': scope,
                'rule_id': None,
                'cell_key': None,
                'base_months_p50': None,
                'base_months_rounded': None,
                'warnings': ['주거용 아파트 공사기간 벤치마크는 비주거·주거환경개선·세대수 미확인 도시정비형 사업에 적용할 수 없습니다.'],
                'limitations': list(DURATION_LIMITATIONS),
                'fallback_trace': [f'blocked_scope:{scope}'],
            }

    t15 = d['primary_tables_2015_2026']
    t20 = d['recent_sensitivity_tables_2020_2026']
    prov_norm = normalize_province(province)

    h = h_val if h_val is not None and h_val > 0 else None
    g = float(gfa_dec) if gfa_dec is not None else None
    a = a_val
    u = u_val
    u_tier = ('B3+' if u >= 3 else 'B0-B2') if u is not None else None

    if a is not None and a >= 36 and ((h is not None and h >= 100) or (g is not None and g >= 15000)):
        rule_id, cell_key = 'rule_0_highrise_override', '36F+'
        st15, st20 = t15[rule_id], t20[rule_id]
        specificity = 'high'
    elif h is not None and h >= 30 and u_tier is not None:
        rule_id, cell_key = 'rule_1_scale_x_underground', f'{_h_bucket4(h)} | {u_tier}'
        st15, st20 = t15[rule_id][cell_key], t20[rule_id][cell_key]
        specificity = 'high'
    elif g is not None and u_tier is not None:
        rule_id, cell_key = 'rule_2_gfa_x_underground', f'{_g_bucket4(g)} | {u_tier}'
        st15, st20 = t15[rule_id][cell_key], t20[rule_id][cell_key]
        specificity = 'high'
    elif h is not None and h >= 30:
        rule_id, cell_key = 'rule_3a_households_only', _h_bucket5(h)
        st15, st20 = t15[rule_id][cell_key], t20[rule_id][cell_key]
        specificity = 'medium'
    elif g is not None:
        rule_id, cell_key = 'rule_3b_gfa_only', _g_bucket5(g)
        st15, st20 = t15[rule_id][cell_key], t20[rule_id][cell_key]
        specificity = 'medium'
    elif a is not None and a >= 5:
        rule_id, cell_key = 'rule_4_above_ground_only', _a_bucket(a)
        st15, st20 = t15[rule_id][cell_key], t20[rule_id][cell_key]
        specificity = 'low_medium'
    else:
        rule_id, cell_key = 'rule_5_coarse_redevelopment_prior', 'seoul_2015_2026_ge300'
        st15, st20 = t15[rule_id], t20[rule_id]
        specificity = 'low'

    warnings: list[str] = []
    if specificity in ('low_medium', 'low'):
        classification = 'reference_only'
        warnings.append(f'low_specificity_fallback:{rule_id}')
    elif prov_norm == 'seoul':
        classification = 'supported_benchmark'
    elif prov_norm == 'gyeonggi':
        classification = 'supported_benchmark'
        warnings.append('gyeonggi_transfer_caveat_redevelopment_bias_minus_5m')
    else:
        classification = 'reference_only'
        warnings.append('outside_seoul_gyeonggi_unvalidated_region')

    if st20['n'] < 25:
        warnings.append(f"recent_2020_2026_cell_sparse_n{st20['n']}")

    return {
        'classification': classification,
        'evidence_status': 'assumed',
        'requires_user_confirmation': True,
        'benchmark_version': BENCHMARK_VERSION,
        'rule_id': rule_id,
        'cell_key': cell_key,
        'specificity': specificity,
        'as_of': AS_OF_DATE,
        'source_ref': f'{BENCHMARK_VERSION}:duration:{rule_id}:{cell_key}',
        'source_provenance': '서울시 공개 건축물대장(OA-22423, OA-22424) 완료 아파트 단지 코호트 (R2/R3)',
        'primary_cohort': d['primary_cohort'],
        'recent_sensitivity_cohort': d['recent_sensitivity_cohort'],
        'duration_semantics': d['duration_semantics'],
        'sample_n': st15['n'],
        'p10_months': st15['p10'],
        'p25_months': st15['p25'],
        'base_months_p50': st15['p50'],
        'base_months_rounded': round(st15['p50']),
        'p75_months': st15['p75'],
        'p90_months': st15['p90'],
        'recent_2020_2026_n': st20['n'],
        'recent_2020_2026_p50_months': st20['p50'],
        'recent_2020_2026_p75_months': st20['p75'],
        'warnings': warnings,
        'limitations': list(DURATION_LIMITATIONS),
        'fallback_trace': [f"matched_{rule_id}:{cell_key}(n={st15['n']})"],
    }


def resolve_combined_assumptions(**kwargs) -> dict:
    """Resolve both construction cost and duration assumptions and compute combined readiness."""
    rules = kwargs.pop('rules', None) or load_rules()
    cost = resolve_cost_assumption(
        province=kwargs.get('province'),
        project_type=kwargs.get('project_type'),
        households=kwargs.get('households'),
        total_gfa_m2=kwargs.get('total_gfa_m2'),
        above_floors=kwargs.get('above_floors'),
        below_floors=kwargs.get('below_floors'),
        contract_regime=kwargs.get('contract_regime', 'new_2024_2026'),
        direct_contract=kwargs.get('direct_cost_contract'),
        rules=rules,
    )
    duration = resolve_duration_assumption(
        province=kwargs.get('province'),
        project_type=kwargs.get('project_type'),
        households=kwargs.get('households'),
        total_gfa_m2=kwargs.get('total_gfa_m2'),
        above_floors=kwargs.get('above_floors'),
        below_floors=kwargs.get('below_floors'),
        direct_contract=kwargs.get('direct_duration_contract'),
        rules=rules,
    )
    combined_rank = min(CLASSIFICATION_RANK[cost['classification']], CLASSIFICATION_RANK[duration['classification']])
    inv = {v: k for k, v in CLASSIFICATION_RANK.items()}
    return {
        'benchmark_version': BENCHMARK_VERSION,
        'combined_classification': inv[combined_rank],
        'cost': cost,
        'duration': duration,
    }
