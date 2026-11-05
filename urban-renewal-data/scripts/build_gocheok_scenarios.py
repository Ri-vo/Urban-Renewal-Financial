"""Build explicitly assumed, partial project cashflow scenarios from source amounts."""
import hashlib
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from cashflow_model import FLOW_FIELDS, evaluate

ROOT=Path(__file__).resolve().parents[1]

def month_index(month):
    year,number=map(int,month.split('-'))
    if not 1<=number<=12:raise ValueError('invalid_month')
    return year*12+number-1

def month_text(index):
    return f'{index//12:04d}-{index%12+1:02d}'

def shifted(month,delay):
    return month_text(month_index(month)+delay)

def months(start,end):
    return [month_text(i) for i in range(month_index(start),month_index(end)+1)]

def rounded(value):
    return int(value.quantize(Decimal('1'),rounding=ROUND_HALF_UP))

def split_exact(total,count):
    base,remainder=divmod(total,count)
    return [base+(i<remainder) for i in range(count)]

def envelope(value,note):
    return {'value':value,'status':'assumed','note':note}

def build(a,case,dataset,guidelines):
    rules=dataset['payment_rules']
    sale_total=sum(p['unit_price_krw']*p['units'] for p in dataset['prices'])
    units=sum(p['units'] for p in dataset['prices'])
    cost_total=rounded(Decimal(guidelines['construction_cost']['value_krw'])*Decimal(case['construction_cost_multiplier']))
    facility=guidelines['reported_project_pf']['facility_krw']
    rate=Decimal(a['annual_project_financing_rate_assumed'])+Decimal(case['rate_addition'])
    fee=Decimal(a['financing_fee_assumed_fraction'])
    if fee!=0:raise ValueError('nonzero_fees_need_an_explicit_fee_timing_model')
    if rate<0:raise ValueError('negative_rate')
    receipts={}
    def receive(month,value):
        month=shifted(month,case['all_receipts_delay_months'])
        if month_index(month)>month_index(a['end_month']) or month_index(month)<month_index(a['start_month']):
            raise ValueError('receipt_outside_horizon')
        receipts[month]=receipts.get(month,0)+value
    first=rules['deposit_first']['amount_per_unit_krw']*units
    receive(a['contract_month_assumed'],first)
    receive(a['second_deposit_month_assumed'],rounded(Decimal(sale_total)*Decimal(rules['deposit_second']['rate_of_unit_price']))-first)
    for installment in rules['installments']:
        receive(installment['scheduled_date'][:7],rounded(Decimal(sale_total)*Decimal(installment['rate_of_unit_price'])))
    receive(a['balance_month_assumed'],rounded(Decimal(sale_total)*Decimal(rules['balance']['rate_of_unit_price'])))
    if sum(receipts.values())!=sale_total:raise ValueError('receipt_reconciliation')
    cost_months=months(a['construction_start_assumed'],a['construction_end_assumed'])
    payments=dict(zip(cost_months,split_exact(cost_total,len(cost_months))))
    cash,debt=a['opening_cash_assumed_krw'],a['opening_debt_assumed_krw']
    schedule=[]
    for month in months(a['start_month'],a['end_month']):
        interest=rounded(Decimal(debt)*rate/12)
        receipt,payment=receipts.get(month,0),payments.get(month,0)
        before_funding=cash+receipt-payment-interest
        draw=min(max(0,-before_funding),max(0,facility-debt))
        repayment=min(debt,max(0,before_funding))
        cash=before_funding+draw-repayment
        debt+=draw-repayment
        flows=dict.fromkeys(FLOW_FIELDS,0)
        flows.update(sale_receipts=receipt,project_payments=payment,debt_draw=draw,
                     principal_repayment=repayment,interest_paid=interest)
        schedule.append({'month':month,**{k:envelope(v,
            'Conditional scenario: initial advertised sales and tender construction amount; dates, omitted flows, funding and interest rules are assumptions in gocheok4_sensitivity_assumptions.json') for k,v in flows.items()}})
    scenario={'scenario_id':'gocheok4_partial_'+case['id'],'input_kind':'explicit_assumptions_not_actual',
        'currency':'KRW','period_unit':'month',
        'opening_cash':envelope(a['opening_cash_assumed_krw'],'Counterfactual opening cash, actual unknown'),
        'opening_debt':envelope(a['opening_debt_assumed_krw'],'Counterfactual opening debt, actual unknown'),
        'schedule':schedule,'scope':a['scope'],'assumptions':a,'case':case,
        'source_amounts':{'advertised_general_sale_total_krw':sale_total,
           'tender_construction_cost_vat_excluded_krw':guidelines['construction_cost']['value_krw'],
           'advertised_facility_limit_krw':facility},
        'applied_annual_rate':str(rate),'applied_construction_budget_krw':cost_total}
    result=evaluate(scenario)
    peak=max(result['periods'],key=lambda p:p['closing_debt'])
    summary={'case_id':case['id'],'label':case['label'],'annual_rate':str(rate),
        'construction_cost_krw':cost_total,'sale_receipts_krw':sale_total,
        'total_interest_krw':result['total_interest_paid'],'peak_debt_krw':peak['closing_debt'],
        'first_peak_debt_month':peak['month'],
        'unfunded_month_end_shortfall_krw':result['maximum_month_end_cash_shortfall'],
        'closing_debt_krw':result['closing_debt'],'closing_cash_in_partial_scope_krw':result['closing_cash']}
    if sum(p['project_payments'] for p in result['periods'])!=cost_total:raise ValueError('cost_reconciliation')
    if result['closing_cash']!=a['opening_cash_assumed_krw']+sale_total-cost_total-result['total_interest_paid']+result['closing_debt']-a['opening_debt_assumed_krw']:
        raise ValueError('cash_reconciliation')
    return scenario,result,summary

def main():
    read=lambda p:json.loads((ROOT/p).read_text(encoding='utf-8'))
    assumption_path='scenarios/gocheok4_sensitivity_assumptions.json'
    a=read(assumption_path);dataset=read('data/gocheok4_dataset.json');g=read('data/refinancing_guidelines_202509.json')
    out=ROOT/'derived/scenarios';out.mkdir(parents=True,exist_ok=True)
    summaries=[]
    for case in a['cases']:
        scenario,result,summary=build(a,case,dataset,g)
        for name,value in [(case['id']+'_input',scenario),(case['id']+'_result',result)]:
            (out/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        summaries.append(summary)
    sources=[assumption_path,'data/gocheok4_dataset.json','data/refinancing_guidelines_202509.json']
    report={'scope':a['scope'],'actual_project_cashflow':False,'cases':summaries,
        'input_sha256':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in sources},
        'omitted_flows':a['omitted_flows']}
    (out/'comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    lines=['# ��ô4���� ù �����帧 �ó�����','',
      '**�Ϲݺо��ݰ� VAT ���� ����� �ݿ��� ���Ǻ� ���� �����̴�. ��ü ����� �ڱݺ����ס����͡�IRR�� �ƴϴ�.**','',
      '## Ȯ�ΰ��� ���� ����','',
      '- �Ϲݺо� 576������ ���� ���� ���ް��� �հ�� �ߵ��� �������� ����Ѵ�. �� ���� ��� ���������� ������ �����̴�.',
      '- ����� 3,175.69���(VAT ����)�� 2025�� 9�� ��ħ�� ������̴�. ������ 2025�� 5��~2028�� 7�� 39������ �յ� �����Ѵٰ� �����Ѵ�.',
      '- ��� 2025�� 6��, 2�� ���� 7��, �ܱ� 2028�� 8���� �����Ѵ�. ���� ����ϡ��������� Ȯ�ε��� �ʾҴ�.',
      '- ���� ���ݡ���ä�� ��� 0���� ���� �������̴�. ���� 2025�� 9�� ��ǥ�� 1,702����� �ʱ� ��ä�� ���� �ʾҴ�.',
      '- PF �ݸ��� �� 5%, ������� 0������ �����Ѵ�. 2025�� 5������ ���� �ѵ� 2,200����� ����� �� �ְ� ��ȯ �� �������� �� �ִٰ� �����Ѵ�. ���� ���������� �ƴϸ�, �����̳��� ������ ���� �����Ϻ��� �ռ� ���� ������ �����Ѵ�.',
      '- ���ڴ� ���� ��ä �� ������ �� 12, ���� ���⡤��ȯ���� ����Ѵ�. ���� �ܿ��������� ��ä�� ��� ��ȯ�Ѵ�.',
      '- ���ݡ�VAT����Ÿ �����, ���տ����Ӵ롤�� ����, ���ֺ� ����, ���о��� ���ڴ볳��ȸ���� �����ߴ�. �� �׸��� ���� 0������ Ȯ���� ���� �ƴϴ�.',
      '- �ѻ���� �� 6,454����� ���� ��ȹ �Ѿ����� ������ �Ѵ�. ����� ���ϰų� ������ Ȯ�� ������� ������� �ʾҴ�.','',
      '## �� ���','',
      '����: ���. �ݸ� ����� 5%��7%, ��� ������ ����� 10%, ������ ��� �������� 3���� �̵��Ѵ�.','',
      '| ���� | ���� ���� | �ִ� �����ܾ� | �ִ� ���Կ� | �ѵ� ��� �� ����� ������ |','|---|---:|---:|---|---:|']
    for s in summaries:
        lines.append(f"| {s['label']} | {s['total_interest_krw']/1e8:,.3f} | {s['peak_debt_krw']/1e8:,.3f} | {s['first_peak_debt_month']} | {s['unfunded_month_end_shortfall_krw']/1e8:,.3f} |")
    lines+=['','����� �������� 0�̾ ���� ��ü �ڱ��� ����ϴٴ� ���� �ƴϴ�. ���ܵ� �����帧�� ���� ���޼����� ���� ���� �ڱݼ���� �޶�����.',
      '���� ������ �� ���ѵ� ������ �ܿ��������� JSON���� ����ߴ�. ��������̳� ��簡�ɱݾ����� �ؼ����� �ʴ´�.','',
      '## ���� �Է� ����','',
      '��ü ��� �������� Ȯ���Ϸ��� ���� �������� ����� ���γ���, ������ �����, ���ݡ������ܾ�, ���� ��������, PF ���������� �����ؾ� �Ѵ�.',
      '���� ������ `scenarios/gocheok4_sensitivity_assumptions.json`, ������ `python scripts/build_gocheok_scenarios.py`�� �Ѵ�.']
    (ROOT/'notes/first_cashflow_scenarios.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True))

if __name__=='__main__':main()
