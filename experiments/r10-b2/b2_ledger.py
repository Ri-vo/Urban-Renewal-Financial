"""R10-B2 사건 원장과 검산. 관측값만 쓰고 빠진 값은 채우지 않는다(not_measured).

- principal_chain: 연속된 자금차입 공시에서 '직전 차입금액 − 이번 공시의 명시 상환액 = 이번 차입금액' (원금 보존, 실제 원문 사슬)
- lender_table_vs_notice: 정기보고서 차입처 표 합계(천원) = 그 기준일 직전 자금차입 공시 금액(원)
- flow_vs_notice / flow_roll: 변동표의 상환액·증감이 공시 상환액·전후 잔액과 맞는지
- derived_extensions: 스냅숏 만기 칸이 늦어진 곳(사건일 null)
- 이자·수수료 검산은 원문에 지급액이 없어 not_measured
"""
from b2_cases import CASES

TARGET_TYPES = ['extension', 'partial_repayment', 'refinancing_bridge_to_bridge', 'restructuring', 'conversion_failed']
UNIT_TO_KRW = {'KRW': 1, 'KRW_thousand': 1000, 'KRW_million': 10 ** 6}


def _obs(obs, case, facility, field, as_of=None, split=None):
    for o in obs:
        if (o['case_id'], o['facility_id'], o['field']) == (case, facility, field) and o['value'] is not None \
                and (as_of is None or o['as_of_date'] == as_of) and (split is None or o['split'] == split):
            return o
    return None


def _series(obs, case, facility, field):
    rows = [o for o in obs if (o['case_id'], o['facility_id'], o['field']) == (case, facility, field) and o['value'] is not None]
    return sorted(rows, key=lambda o: o['as_of_date'])


def krw(o):
    return int(o['value']) * UNIT_TO_KRW[o['unit']]


def principal_chain(obs, case='B2-05', facility='DI-BRIDGE'):
    amounts = _series(obs, case, facility, 'borrowing_amount')
    out = []
    for prev, cur in zip(amounts, amounts[1:]):
        rep = _obs(obs, case, facility, 'repayment_stated_amount', cur['as_of_date'])
        if rep is None:
            status = 'pass_no_repayment_stated' if krw(prev) == krw(cur) else 'not_measured_repayment_missing'
            out.append({'from_notice': prev['source_document_id'], 'to_notice': cur['source_document_id'],
                        'before_krw': krw(prev), 'repaid_krw': None, 'after_krw': krw(cur), 'status': status})
            continue
        diff = krw(prev) - krw(rep) - krw(cur)
        out.append({'from_notice': prev['source_document_id'], 'to_notice': cur['source_document_id'],
                    'before_krw': krw(prev), 'repaid_krw': krw(rep), 'after_krw': krw(cur),
                    'residual_krw': diff, 'status': 'pass' if diff == 0 else 'fail'})
    return out


def lender_table_vs_notice(obs, case='B2-05', facility='DI-BRIDGE'):
    notices = _series(obs, case, facility, 'borrowing_amount')
    out = []
    for t in _series(obs, case, facility, 'lender_table_sum'):
        prior = [n for n in notices if n['as_of_date'] <= t['as_of_date']]
        if not prior:
            out.append({'table_as_of': t['as_of_date'], 'status': 'not_measured'})
            continue
        n = prior[-1]
        out.append({'table_as_of': t['as_of_date'], 'table_doc': t['source_document_id'], 'split': t['split'],
                    'table_sum_krw': krw(t), 'notice_doc': n['source_document_id'], 'notice_krw': krw(n),
                    'status': 'pass' if krw(t) == krw(n) else 'fail'})
    return out


def flow_checks(obs):
    out = []
    flow = _obs(obs, 'B2-05', 'DI-BRIDGE', 'repayment_flow_amount')
    rep = _obs(obs, 'B2-05', 'DI-BRIDGE', 'repayment_stated_amount', '2026-05-07')
    if flow and rep:
        out.append({'check': 'DI 2026 3분기 변동표 상환액 = 2026-05-07 공시 상환액', 'flow_krw': krw(flow),
                    'notice_krw': krw(rep), 'status': 'pass' if krw(flow) == krw(rep) else 'fail'})
    snaps = {o['as_of_date']: o for o in _series(obs, 'B2-06', 'YJ5-BRIDGE', 'outstanding_amount')}
    for as_of, opening in (('2024-12-31', '2023-12-31'), ('2025-06-30', '2024-12-31')):
        ch = _obs(obs, 'B2-06', 'YJ5-BRIDGE', 'flow_change', as_of)
        if ch and as_of in snaps and opening in snaps:
            diff = snaps[opening]['value'] + ch['value'] - snaps[as_of]['value']
            out.append({'check': f'YJ5 {opening} 잔액 + 변동 = {as_of} 잔액', 'opening': snaps[opening]['value'],
                        'change': ch['value'], 'closing': snaps[as_of]['value'], 'unit': 'KRW_million',
                        'status': 'pass' if diff == 0 else 'fail', 'change_reason': 'unknown'})
    init = _obs(obs, 'B2-08', 'ESC-BRIDGE1', 'initial_amount')
    rep = _obs(obs, 'B2-08', 'ESC-BRIDGE1', 'repayment_stated_amount')
    after = _obs(obs, 'B2-08', 'ESC-BRIDGE1', 'borrowing_amount')
    if init and rep and after:
        diff = krw(init) - krw(rep) - krw(after)
        out.append({'check': 'ESC 최초 브릿지 − 2025-09-11 상환 = 변경 후 금액', 'before_krw': krw(init), 'repaid_krw': krw(rep),
                    'after_krw': krw(after), 'status': 'pass' if diff == 0 else 'fail'})
    return out


def derived_extensions(obs, case, facility):
    snaps = _series(obs, case, facility, 'maturity_date')
    out = []
    for prev, cur in zip(snaps, snaps[1:]):
        if cur['value'] > prev['value']:
            out.append({'case_id': case, 'facility_id': facility, 'type': 'extension', 'evidence_status': 'derived',
                        'event_date': None, 'window': [prev['as_of_date'], cur['as_of_date']],
                        'maturity_before': prev['value'], 'maturity_after': cur['value'],
                        'sources': [prev['source_document_id'], cur['source_document_id']]})
    return out


def refinancing(obs):
    old = _obs(obs, 'B2-08', 'ESC-BRIDGE1', 'repayment_date')
    new = _obs(obs, 'B2-08', 'ESC-BRIDGE2', 'drawdown_date')
    after = _obs(obs, 'B2-08', 'ESC-BRIDGE1', 'borrowing_amount')
    commit = _obs(obs, 'B2-08', 'ESC-BRIDGE2', 'commitment_amount')
    if not (old and new and after and commit):
        return {'status': 'not_measured'}
    return {'old_bridge_repaid_on': old['value'], 'new_bridge_drawn_on': new['value'],
            'same_day_stated_in_both_sources': old['value'] == new['value'],
            'old_principal_krw': krw(after), 'new_commitment_krw': krw(commit),
            'new_minus_old_krw': krw(commit) - krw(after), 'evidence_status': 'derived', 'use_of_difference': 'unknown',
            'counts_as_conversion': False}


def checks(obs):
    chain = principal_chain(obs)
    tables = lender_table_vs_notice(obs)
    flows = flow_checks(obs)
    measured = [c for c in chain if c['status'] in ('pass', 'fail')]
    return {
        'principal_chain_DI': chain,
        'lender_table_vs_notice_DI': tables,
        'flow_and_roll_checks': flows,
        'refinancing_ESC': refinancing(obs),
        'derived_extensions': derived_extensions(obs, 'B2-06', 'YJ5-BRIDGE'),
        'summary': {
            'principal_conservation_real_n': len(measured),
            'principal_conservation_pass': sum(c['status'] == 'pass' for c in measured),
            'table_vs_notice_n': sum(t['status'] in ('pass', 'fail') for t in tables),
            'table_vs_notice_pass': sum(t['status'] == 'pass' for t in tables),
            'flow_checks_n': len(flows), 'flow_checks_pass': sum(f['status'] == 'pass' for f in flows),
            'interest_fee_conservation': 'not_measured',
            'interest_fee_reason': '연장 수수료·이자 지급액이 원문에 없음(금리만 있음)',
        },
    }


def mb1_flag(bridge_maturity, pf_expected):
    """MB1 명시 조건: PF 예상일 > 브릿지 만기일일 때만 위험 검토. 한쪽 누락은 판단하지 않는다."""
    if not bridge_maturity or not pf_expected:
        return 'not_evaluable_missing_date'
    return 'review_risk' if pf_expected > bridge_maturity else 'no_flag'


def denominators():
    counted = [c for c in CASES if c['counts_as_case']]
    v = [c['verdict'] for c in counted]
    bridge_supported = [c for c in counted if c['verdict'] == 'supported' and 'not_bridge_loan' not in c['caveat_flags']]

    def sites_with(t, key='event_types_observed', bridge_only=False):
        return sorted(c['case_id'] for c in CASES if t in c[key] and c['verdict'] != 'unavailable'
                      and (not bridge_only or (c['loan_type'] == 'bridge' and c['counts_as_case'])))
    types = ['extension', 'partial_repayment', 'refinancing_bridge_to_bridge', 'restructuring', 'conversion_failed',
             'eod_observed', 'plan_change', 'delay_stated', 'conversion_planned']
    return {
        'criteria': 'b2_criteria.json(고정본)',
        'slots_in_denominator': len(counted),
        'slots_note': 'R10-B 후보 중 B2 배정 슬롯 B05·B06·B08~B15 10개. 태영건설(B2-TY)은 15개 슬롯 밖이라 분모 제외',
        'supported': v.count('supported'), 'conditional': v.count('conditional'),
        'not_supported': v.count('not_supported'), 'unavailable': v.count('unavailable'),
        'supported_bridge_only_conservative': len(bridge_supported),
        'sites_by_event_type_observed': {t: sites_with(t) for t in types},
        'sites_by_event_type_derived': {t: sites_with(t, 'event_types_derived') for t in types},
        'target_two_per_type_any_loan': {t: len(sites_with(t)) >= 2 for t in TARGET_TYPES},
        'target_two_per_type_bridge_cases_only': {t: len(sites_with(t, bridge_only=True)) >= 2 for t in TARGET_TYPES},
        'conversion_failed_real_n': 0,
        'conversion_failed_error_rate': 'not_measured',
        'synthetic_cases': 0,
    }


def event_ledger(obs):
    """사업지별 사건 시계열. observed 사건만 event_date를 둔다."""
    ev = []
    for o in _series(obs, 'B2-05', 'DI-BRIDGE', 'borrowing_amount'):
        start = _obs(obs, 'B2-05', 'DI-BRIDGE', 'borrowing_start_date', o['as_of_date'])
        mat = _obs(obs, 'B2-05', 'DI-BRIDGE', 'maturity_date', o['as_of_date'])
        rep = _obs(obs, 'B2-05', 'DI-BRIDGE', 'repayment_stated_amount', o['as_of_date'])
        first = o['as_of_date'] == '2021-05-28'
        kind = 'drawdown' if first else ('partial_repayment' if start is None else 'extension')
        ev.append({'case_id': 'B2-05', 'facility_id': 'DI-BRIDGE', 'type': kind, 'notice': o['source_document_id'],
                   'event_date': start['value'] if start else (rep['event_date'] if rep and rep['event_date'] else None),
                   'amount_after_krw': krw(o), 'repaid_krw': krw(rep) if rep else None,
                   'repayment_date': '2024-06-04' if (rep and o['as_of_date'] == '2024-06-04') else None,  # 20240604800238 L24 "2024.06.04. 15억원을 추가 상환"
                   'repayment_timing_text': None if not rep or o['as_of_date'] == '2024-06-04' else '만기도래에 따라 일부 상환 후 연장(문장, 별도 상환일 없음)',
                   'maturity_after': mat['value'] if mat else None, 'evidence_status': 'observed'})
    for f, t in (('repayment_stated_amount', 'partial_repayment'), ('repayment_date', 'refinancing_bridge_to_bridge_repaid'),
                 ('drawdown_date', 'refinancing_bridge_to_bridge_drawn'), ('planned_pf_drawdown_date', 'conversion_planned')):
        for o in [x for x in obs if x['case_id'] == 'B2-08' and x['field'] == f and x['value'] is not None]:
            ev.append({'case_id': 'B2-08', 'facility_id': o['facility_id'], 'type': t, 'notice': o['source_document_id'],
                       'event_date': None if t == 'conversion_planned' else (o['event_date'] or ('2025-09-11' if f == 'repayment_stated_amount' else None)),  # 20250911900381 L19 "변경일에 130억 원 상환", 효력발생일 2025-09-11
                       'planned_date': o['value'] if t == 'conversion_planned' else None,
                       'amount_krw': krw(o) if f == 'repayment_stated_amount' else None,
                       'evidence_status': 'observed' if t != 'conversion_planned' else 'observed_plan'})
    for o in [x for x in obs if x['case_id'] == 'B2-12' and x['value'] is not None]:
        ev.append({'case_id': 'B2-12', 'facility_id': o['facility_id'], 'type': 'restructuring:' + o['field'],
                   'notice': o['source_document_id'], 'as_of_date': o['as_of_date'], 'value': o['value'],
                   'evidence_status': 'observed'})
    ev.extend(derived_extensions(obs, 'B2-06', 'YJ5-BRIDGE'))
    return ev
