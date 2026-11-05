"""������ ���� �Է��� ���ݡ����� �ܾ� ���. ����/�ݸ�/���� �ڵ����� ����."""
from datetime import datetime

MODEL_VERSION = 'explicit_monthly_ledger_0.1'
FLOW_FIELDS = ('sale_receipts', 'member_other_receipts', 'project_payments',
               'equity_injection', 'debt_draw', 'principal_repayment',
               'interest_paid', 'fees_paid', 'equity_distribution')

def evaluate(scenario):
    missing = []
    def value(item, path):
        if not isinstance(item, dict) or item.get('value') is None or item.get('status') == 'unknown':
            missing.append(path)
            return None
        if item.get('status') not in ('observed', 'derived', 'assumed'):
            raise ValueError('invalid_evidence_status: ' + path)
        v = item['value']
        if type(v) is not int or v < 0:
            raise ValueError('expected_nonnegative_integer_krw: ' + path)
        if item['status'] in ('observed', 'derived') and not item.get('source_ref'):
            raise ValueError('missing_source_reference: ' + path)
        if item['status'] == 'assumed' and not item.get('note'):
            raise ValueError('missing_assumption_note: ' + path)
        return v
    if scenario.get('currency') != 'KRW' or scenario.get('period_unit') != 'month':
        raise ValueError('unsupported_currency_or_period')
    cash = value(scenario.get('opening_cash'), 'opening_cash')
    debt = value(scenario.get('opening_debt'), 'opening_debt')
    schedule = scenario.get('schedule')
    if not schedule:
        missing.append('schedule')
    parsed = []
    previous = None
    for row in schedule or []:
        month = row.get('month', '')
        dt = datetime.strptime(month, '%Y-%m')
        ordinal = dt.year*12+dt.month
        if previous is not None and ordinal != previous+1:
            raise ValueError('months_must_be_contiguous_and_unique')
        previous = ordinal
        parsed.append((month, {k:value(row.get(k), month+'.'+k) for k in FLOW_FIELDS}))
    common = dict(model_version=MODEL_VERSION, scenario_id=scenario.get('scenario_id'),
                  input_kind=scenario.get('input_kind'), currency='KRW',
                  calculation_scope='explicit_cash_schedules_only_no_profit_or_irr')
    if missing:
        return dict(**common, status='blocked_missing_inputs', missing_inputs=missing,
                    periods=None, closing_cash=None, closing_debt=None)
    periods = []
    for month, f in parsed:
        next_debt = debt+f['debt_draw']-f['principal_repayment']
        if next_debt < 0:
            raise ValueError('repayment_exceeds_available_debt: '+month)
        project_cf = f['sale_receipts']+f['member_other_receipts']-f['project_payments']
        funding_cf = (f['equity_injection']+f['debt_draw']-f['principal_repayment']
                      -f['interest_paid']-f['fees_paid']-f['equity_distribution'])
        next_cash = cash+project_cf+funding_cf
        periods.append(dict(month=month, opening_cash=cash, opening_debt=debt,
            **f, project_cf=project_cf, funding_cf=funding_cf, closing_cash=next_cash,
            closing_debt=next_debt, cash_shortfall=max(0,-next_cash)))
        cash, debt = next_cash, next_debt
    return dict(**common, status='calculated', missing_inputs=[], periods=periods,
                closing_cash=cash, closing_debt=debt,
                minimum_month_end_cash=min(p['closing_cash'] for p in periods),
                maximum_month_end_cash_shortfall=max(p['cash_shortfall'] for p in periods),
                total_project_cash_net=sum(p['project_cf'] for p in periods),
                total_interest_paid=sum(p['interest_paid'] for p in periods),
                limitations=['���� �ܾ׸� ���. ���� ���ݺ����� �̰���',
                    'Interest amounts supplied explicitly; no interest accrual or loan covenant model',
                    'Input completeness does not prove a full project budget or actual cashflow'])
