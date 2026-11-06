"""Observe existing validation boundaries and semantic gaps without fixing DEV1."""
import copy
import json
from pathlib import Path
from validate import ROOT, binding, calculate, dump


def observe():
    seed={c:json.loads((ROOT/'fixtures'/f'{c}.json').read_text(encoding='utf-8')) for c in ['S1','S2']}
    rows=[]

    def check(name, case, mutate, expectation, stale=False):
        request=copy.deepcopy(seed[case]);dispatch=binding(request)
        mutate(request)
        try:
            result=calculate(request,dispatch if stale else binding(request))
            actual=result['status']
            detail={k:result.get(k) for k in ['status','reason','missing_inputs','economics','closing_cash','closing_debt','maximum_cash_deficit','terminal_debt_unpaid'] if k in result}
            if actual in ['stale','blocked_missing_inputs']:
                assert result['economics'] is None and result['periods'] is None
        except ValueError as exc:
            actual='contract_error';detail={'error':str(exc)}
        assert actual==expectation,(name,actual,expectation)
        rows.append(dict(case=name,classification='semantic_gap' if name.startswith('gap_') else 'verified_boundary',
                         expected_status=expectation,observed=detail))

    def unknown_rate(r):
        r['finance']['loan']['annual_rate_bps'].update(value=None,status='unknown')
    def unknown_fee(r):
        r['finance']['schedule'][0]['fees_paid'].update(value=None,status='unknown')
    check('unknown_rate','S1',unknown_rate,'blocked_missing_inputs')
    check('unknown_fees','S1',unknown_fee,'blocked_missing_inputs')
    check('stale_input','S1',lambda r:r['finance']['schedule'][0]['fees_paid'].update(value=2_000_001),'stale',True)
    check('wrong_money_unit','S1',lambda r:r['finance']['opening_debt'].update(unit='million_KRW'),'contract_error')
    check('draw_exceeds_limit','S1',lambda r:r['finance']['loan']['limit'].update(value=199_999_999),'contract_error')
    check('draw_before_available','S1',lambda r:r['finance']['loan'].update(available_from='2026-12'),'contract_error')
    check('repayment_exceeds_principal','S1',lambda r:r['finance']['schedule'][3]['principal_repayment'].update(value=150_000_001),'contract_error')
    check('nonrevolving_capacity_reuse','S1',lambda r:r['finance']['schedule'][3]['debt_draw'].update(value=1),'contract_error')
    check('unsupported_tranches','S1',lambda r:r['finance']['loan'].update(tranches=[{'rank':'senior'}]),'contract_error')
    check('unsupported_rights_ratio','S1',lambda r:r['budget']['revenues']['member'].update(rights_ratio='1.02'),'contract_error')
    check('unsupported_covenants','S2',lambda r:r['finance']['loan'].update(covenants={'dscr_min':1.2}),'contract_error')
    check('unsupported_waterfall','S2',lambda r:r['finance'].update(waterfall=['senior','equity']),'contract_error')
    # Existing contract cannot interpret free-text semantic misclassification.
    check('gap_refundable_deposit_in_income','S1',lambda r:r['budget']['revenues']['rental'].update(
        basis_note='REFUNDABLE DEPOSIT, incorrectly classified as revenue; deliberately unsafe negative fixture.'),'calculated')
    def duplicate_fee(r):
        r['budget']['costs']['other']['economic_total']['value']=2_000_000
        r['budget']['costs']['other']['cash_total']['value']=2_000_000
        r['budget']['costs']['other']['basis_note']='Same 2m finance fee already in finance.schedule; deliberately duplicated.'
    check('gap_semantic_double_count','S1',duplicate_fee,'calculated')
    check('gap_distribution_while_underfunded','S2',lambda r:r['finance']['schedule'][3]['equity_distribution'].update(value=1_000_000),'calculated')
    return dict(production_modified=False,boundary_cases=sum(r['classification']=='verified_boundary' for r in rows),
                semantic_gaps=sum(r['classification']=='semantic_gap' for r in rows),cases=rows,
                meaning='Rejections apply to typed/known validation conditions only. Semantic gaps are observed, not fixed or approved for product use.')


if __name__=='__main__':
    dump(ROOT/'reports/failure_boundaries.json',observe())
