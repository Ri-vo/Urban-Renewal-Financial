"""Provisional adapter based on C1 Notion definitions, not the adopted X1 contract."""
import hashlib
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from .cashflow_model import FLOW_FIELDS, evaluate

CONTRACT_VERSION='dev1_quantity_adapter_proposal_0.1'

def snapshot_hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,
                                    separators=(',',':'),allow_nan=False).encode()).hexdigest()

def evidence_value(item,path,issues):
    if not isinstance(item,dict) or item.get('value') is None or item.get('status')=='unknown':
        issues.append({'field':path,'reason':'unknown_input'})
        return None
    if item.get('status') not in {'observed','derived','assumed'}:
        raise ValueError('invalid_evidence_status:'+path)
    if item['status']=='assumed':
        if not item.get('note'):raise ValueError('missing_assumption_note:'+path)
    elif not item.get('source_ref'):
        raise ValueError('missing_source_ref:'+path)
    return item['value']

def number(item,path,issues,integer=False):
    value=evidence_value(item,path,issues)
    if value is None:return None
    if integer:
        if type(value) is not int or value<0:raise ValueError('invalid_nonnegative_integer:'+path)
        return Decimal(value)
    if not isinstance(value,str):raise ValueError('area_must_be_decimal_string:'+path)
    try:result=Decimal(value)
    except InvalidOperation:raise ValueError('invalid_decimal:'+path)
    if not result.is_finite() or result<0:raise ValueError('invalid_nonnegative_decimal:'+path)
    return result

def amount(value):
    return int(value.quantize(Decimal('1'),rounding=ROUND_HALF_UP))

def check_identity(snapshot,expected):
    for field in ['site_id','plan_id','plan_version']:
        if snapshot.get(field) is None:raise ValueError('missing_identity:'+field)
        if type(snapshot[field]) is not type(expected.get(field)) or snapshot[field]!=expected.get(field):
            return False
    return True

def adapt_quantities(snapshot,expected):
    if snapshot.get('contract_version')!=CONTRACT_VERSION:
        raise ValueError('unsupported_provisional_contract')
    if not check_identity(snapshot,expected):
        return {'status':'stale','reason':'site_plan_or_version_mismatch','financial_inputs':None}
    if snapshot.get('area_unit')!='m2' or snapshot.get('currency')!='KRW':
        raise ValueError('unsupported_units')
    if not snapshot.get('source_version') or not snapshot.get('model_version'):
        raise ValueError('missing_source_or_model_version')
    issues=[];lines=[];seen=set()
    products=snapshot.get('products')
    if not isinstance(products,list):raise ValueError('products_must_be_list')
    for product in products:
        pid=product.get('product_type_id')
        if not isinstance(pid,str) or not pid or pid in seen:raise ValueError('missing_or_duplicate_product')
        seen.add(pid)
        if product.get('source_version')!=snapshot['source_version']:
            raise ValueError('mixed_source_version:'+pid)
        basis=product.get('sale_price_basis')
        price=number(product.get('sale_unit_price_krw'),pid+'.sale_unit_price_krw',issues,True)
        if basis=='KRW_per_unit':
            quantity=number(product.get('sale_quantity'),pid+'.sale_quantity',issues,True)
        elif basis=='KRW_per_m2':
            quantity=number(product.get('sale_area_m2'),pid+'.sale_area_m2',issues)
            if not product.get('sale_area_definition'):raise ValueError('missing_sale_area_definition:'+pid)
        else:raise ValueError('unsupported_price_basis:'+pid)
        total=None if price is None or quantity is None else amount(price*quantity)
        lines.append({'product_type_id':pid,'price_basis':basis,'potential_revenue_krw':total})
    cost=snapshot.get('construction',{})
    if cost.get('source_version')!=snapshot['source_version']:
        raise ValueError('mixed_source_version:construction')
    if type(cost.get('vat_included')) is not bool:raise ValueError('construction_vat_basis_required')
    if cost.get('pricing_method')=='explicit_total':
        v=number(cost.get('total_cost_krw'),'construction.total_cost_krw',issues,True)
        construction=None if v is None else int(v)
    elif cost.get('pricing_method')=='explicit_area_times_rate':
        if not cost.get('construction_basis_definition'):
            raise ValueError('construction_area_basis_required')
        area=number(cost.get('construction_basis_area_m2'),'construction.basis_area',issues)
        rate=number(cost.get('unit_cost_krw_per_m2'),'construction.unit_rate',issues,True)
        construction=None if area is None or rate is None else amount(area*rate)
    else:raise ValueError('unsupported_construction_pricing_method')
    revenue=None if any(x['potential_revenue_krw'] is None for x in lines) else sum(x['potential_revenue_krw'] for x in lines)
    return {'contract_version':CONTRACT_VERSION,'status':'blocked_missing_inputs' if issues else 'calculated_partial_inputs',
        'site_id':snapshot['site_id'],'plan_id':snapshot['plan_id'],'plan_version':snapshot['plan_version'],
        'source_version':snapshot['source_version'],'input_snapshot_hash':snapshot_hash(snapshot),
        'issues':issues,'lines':lines,'financial_inputs':{'potential_sales_revenue_krw':revenue,
        'construction_cost_krw':construction,'construction_vat_included':cost['vat_included']},
        'scope':'quantity_based_potential_sales_and_construction_only_not_full_profit'}

def allocate(total,shares):
    if not shares:raise ValueError('missing_cash_schedule')
    try:weights=[Decimal(s) for s in shares]
    except (InvalidOperation,TypeError):raise ValueError('invalid_cash_schedule')
    if any(not w.is_finite() or w<0 for w in weights) or sum(weights)!=Decimal(1):
        raise ValueError('cash_schedule_must_sum_to_one')
    # Cumulative rounding keeps every amount nonnegative and total exactly conserved.
    result=[];accumulated=Decimal(0);previous=0
    for weight in weights:
        accumulated+=weight
        cumulative=amount(Decimal(total)*accumulated)
        result.append(cumulative-previous);previous=cumulative
    return result

def calculate_run(snapshot,scenario,expected):
    adapted=adapt_quantities(snapshot,expected)
    if adapted['status']=='stale':return {'status':'stale','adapter_result':adapted,'cashflow':None}
    if not check_identity(scenario,expected):
        return {'status':'stale','reason':'financial_scenario_identity_mismatch','cashflow':None}
    if not scenario.get('scenario_id') or not scenario.get('scenario_version'):
        raise ValueError('missing_scenario_version_or_id')
    if adapted['issues']:return {'status':'blocked_missing_inputs','adapter_result':adapted,'cashflow':None}
    schedule=scenario.get('timing')
    if not isinstance(schedule,list) or not schedule:raise ValueError('missing_cash_schedule')
    receipts=allocate(adapted['financial_inputs']['potential_sales_revenue_krw'],[x['sale_receipt_fraction'] for x in schedule])
    costs=allocate(adapted['financial_inputs']['construction_cost_krw'],[x['construction_payment_fraction'] for x in schedule])
    rows=[]
    for i,row in enumerate(schedule):
        # All financing/other flows must be supplied explicitly, including assumed zero.
        flows={key:row.get(key) for key in FLOW_FIELDS if key not in {'sale_receipts','project_payments'}}
        note='Assumed collection/payment fractions applied to quantity-based potential amounts; not observed cash.'
        flows.update(sale_receipts={'value':receipts[i],'status':'assumed','note':note},
                     project_payments={'value':costs[i],'status':'assumed','note':note})
        rows.append({'month':row['month'],**flows})
    cashflow=evaluate({'scenario_id':scenario['scenario_id'],'input_kind':'provisional_quantity_adapter_partial',
        'currency':'KRW','period_unit':'month','opening_cash':scenario.get('opening_cash'),
        'opening_debt':scenario.get('opening_debt'),'schedule':rows})
    return {'status':cashflow['status'],'contract_version':CONTRACT_VERSION,
        'site_id':snapshot['site_id'],'plan_id':snapshot['plan_id'],'plan_version':snapshot['plan_version'],
        'financial_scenario_id':scenario['scenario_id'],'scenario_version':scenario['scenario_version'],
        'source_version':snapshot['source_version'],'model_version':cashflow['model_version'],
        'input_snapshot_hash':snapshot_hash({'quantities':snapshot,'scenario':scenario}),
        'adapter_result':adapted,'cashflow':cashflow,
        'product_contract_approved':False,'actual_c1_code_integration_verified':False}
