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
    lines=['# 고척4구역 첫 현금흐름 시나리오','',
      '**일반분양대금과 VAT 제외 공사비만 반영한 조건부 시험 모형이다. 전체 사업의 자금부족액·이익·IRR이 아니다.**','',
      '## 확인값과 적용 가정','',
      '- 일반분양 576세대의 최초 공고 공급가격 합계와 중도금 예정월을 사용한다. 전 세대 계약 유지·전액 수납은 가정이다.',
      '- 공사비 3,175.69억원(VAT 별도)은 2025년 9월 지침서 기재액이다. 전액을 2025년 5월~2028년 7월 39개월에 균등 지급한다고 가정한다.',
      '- 계약 2025년 6월, 2차 계약금 7월, 잔금 2028년 8월을 가정한다. 실제 계약일·입주일은 확인되지 않았다.',
      '- 시작 현금·부채는 모두 0원인 가상 시작점이다. 실제 2025년 9월 기표액 1,702억원은 초기 부채에 넣지 않았다.',
      '- PF 금리는 연 5%, 수수료는 0원으로 가정한다. 2025년 5월부터 공고 한도 2,200억원을 사용할 수 있고 상환 후 재인출할 수 있다고 가정한다. 실제 약정조건이 아니며, 리파이낸싱 공고의 대출 시작일보다 앞선 가상 조달을 포함한다.',
      '- 이자는 월초 부채 × 연이율 ÷ 12, 월말 인출·상환으로 계산한다. 월말 잔여현금으로 부채를 즉시 상환한다.',
      '- 세금·VAT·기타 사업비, 조합원·임대·상가 수입, 이주비 대출, 수분양자 이자대납·회수는 제외했다. 빈 항목을 실제 0원으로 확인한 것이 아니다.',
      '- 총사업비 약 6,454억원은 과거 계획 총액으로 참고만 한다. 공사비에 더하거나 차액을 확정 비용으로 사용하지 않았다.','',
      '## 비교 결과','',
      '단위: 억원. 금리 상승은 5%→7%, 비용 증가는 공사비만 10%, 지연은 모든 수납월을 3개월 이동한다.','',
      '| 조건 | 누적 이자 | 최대 차입잔액 | 최대 차입월 | 한도 사용 후 미충당 부족액 |','|---|---:|---:|---|---:|']
    for s in summaries:
        lines.append(f"| {s['label']} | {s['total_interest_krw']/1e8:,.3f} | {s['peak_debt_krw']/1e8:,.3f} | {s['first_peak_debt_month']} | {s['unfunded_month_end_shortfall_krw']/1e8:,.3f} |")
    lines+=['','미충당 부족액이 0이어도 조합 전체 자금이 충분하다는 뜻은 아니다. 제외된 현금흐름과 월중 지급순서에 따라 실제 자금수요는 달라진다.',
      '종료 현금은 이 제한된 범위의 잔여현금으로 JSON에만 기록했다. 사업이익이나 배당가능금액으로 해석하지 않는다.','',
      '## 다음 입력 보완','',
      '전체 사업 모형으로 확대하려면 같은 기준일의 사업비 세부내역, 기지급 공사비, 현금·대출잔액, 실제 수납내역, PF 약정조건을 연결해야 한다.',
      '가정 수정은 `scenarios/gocheok4_sensitivity_assumptions.json`, 재계산은 `python scripts/build_gocheok_scenarios.py`로 한다.']
    (ROOT/'notes/first_cashflow_scenarios.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True))

if __name__=='__main__':main()
