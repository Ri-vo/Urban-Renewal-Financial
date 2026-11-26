"""사건 원장 검산. 관측값만 쓰고, 빠진 값은 채우지 않는다(not_measured).

검산 종류
- stated_vs_prior_year_end: 각주에 적힌 '전환된 브릿지 잔액'과 전기말 브릿지 잔액(같은 표)의 일치 여부
- stated_vs_last_pre_conversion: 같은 금액과 전환 직전 공시 기준일 브릿지 잔액의 일치 여부
- conversion_vs_bridge_maturity / conversion_vs_guarantee_start: 날짜 정합성(차이만 보고, 원인 추정 안 함)
- pf_minus_stated: 전환 후 첫 기준일 본PF 잔액 − 각주 전환액 (derived). 차액의 사용처는 원문에 없음 → unknown
- refinancing_conservation: 거래일 기준 인출액·상환 원금·이자가 원문에 없으면 not_measured
"""
from datetime import date

from cases import CASES


def _get(obs, case, facility, field, as_of=None):
    for o in obs:
        if o['case_id'] == case and o['facility_id'] == facility and o['field'] == field \
                and (as_of is None or o['as_of_date'] == as_of) and o['value'] is not None:
            return o
    return None


def _snapshots(obs, case, facility):
    rows = [o for o in obs if o['case_id'] == case and o['facility_id'] == facility
            and o['field'] == 'outstanding_amount' and o['value'] is not None]
    return sorted(rows, key=lambda o: o['as_of_date'])


def _d(text):
    return date.fromisoformat(text)


def conversion_checks(obs, case, bridge, pf):
    conv = _get(obs, case, pf, 'conversion_date')
    stated = _get(obs, case, pf, 'converted_amount_stated')
    if not conv or not stated:
        return {'case_id': case, 'status': 'not_measured', 'reason': 'conversion_date_or_amount_not_observed'}
    cdate = conv['value']
    bridge_snaps = _snapshots(obs, case, bridge)
    pre = [o for o in bridge_snaps if o['as_of_date'] < cdate]
    pf_snaps = [o for o in _snapshots(obs, case, pf) if o['as_of_date'] > cdate]
    prior_ye = next((o for o in bridge_snaps if o['as_of_date'] == f'{int(cdate[:4]) - 1}-12-31'), None)
    out = {'case_id': case, 'conversion_date': cdate, 'conversion_date_source': conv['source_location'],
           'stated_converted_amount': stated['value'], 'unit': stated['unit']}
    out['stated_vs_prior_year_end'] = (
        {'status': 'pass' if prior_ye['value'] == stated['value'] else 'fail', 'bridge_as_of': prior_ye['as_of_date'],
         'bridge_value': prior_ye['value']} if prior_ye else {'status': 'not_measured'})
    if pre:
        last = pre[-1]
        out['stated_vs_last_pre_conversion'] = {
            'status': 'pass' if last['value'] == stated['value'] else 'conflict',
            'bridge_as_of': last['as_of_date'], 'bridge_value': last['value'],
            'difference': last['value'] - stated['value']}
    else:
        out['stated_vs_last_pre_conversion'] = {'status': 'not_measured'}
    maturities = [o for o in obs if o['case_id'] == case and o['facility_id'] == bridge
                  and o['field'] == 'maturity_date' and o['value'] and o['as_of_date'] < cdate]
    if maturities:
        m = sorted(maturities, key=lambda o: o['as_of_date'])[-1]
        out['conversion_vs_bridge_maturity'] = {'bridge_maturity': m['value'], 'as_of': m['as_of_date'],
                                                'days_conversion_minus_maturity': (_d(cdate) - _d(m['value'])).days}
    g = _get(obs, case, pf, 'guarantee_start_date')
    if g:
        out['conversion_vs_guarantee_start'] = {'guarantee_start': g['value'],
                                                'days_guarantee_start_minus_conversion': (_d(g['value']) - _d(cdate)).days}
    if pf_snaps:
        first = pf_snaps[0]
        out['pf_minus_stated'] = {'evidence_status': 'derived', 'pf_as_of': first['as_of_date'],
                                  'pf_outstanding': first['value'], 'difference': first['value'] - stated['value'],
                                  'use_of_difference': 'unknown'}
    out['refinancing_conservation'] = {
        'status': 'not_measured',
        'reason': '거래일 기준 본PF 인출액, 브릿지 상환 원금·이자, 수수료가 원문에 없음. 기준일 스냅숏만 존재'}
    out['same_day_borrow_repay_assumed'] = False
    return out


def checks(obs):
    out = []
    for case in CASES:
        if case['verdict'] == 'supported':
            out.append(conversion_checks(obs, case['case_id'], case['bridge_facility'], case['pf_facility']))
    return out


def denominators():
    verdicts = [c['verdict'] for c in CASES if c['counts_as_candidate']]
    return {
        'candidates_assigned': len(verdicts),
        'supported_real_conversions': verdicts.count('supported'),
        'conditional': verdicts.count('conditional'),
        'not_supported': verdicts.count('not_supported'),
        'unavailable': verdicts.count('unavailable'),
        'target_real_conversions': 3,
        'target_met': verdicts.count('supported') >= 3,
        'synthetic_cases': 0,
        'refinancing_conservation_real_n': 0,
        'refinancing_conservation_error_rate': 'not_measured',
    }
