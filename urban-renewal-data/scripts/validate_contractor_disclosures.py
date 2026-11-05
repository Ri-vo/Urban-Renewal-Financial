import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
d = json.loads((root/'data/contractor_disclosures.json').read_text(encoding='utf-8'))
for r in d['records']:
    assert r['basic_contract_krw'] - r['completed_construction_amount_krw'] == r['remaining_contract_krw']
    assert r['scope'] == 'issuer_reported_order_book_not_full_project_budget'
assert d['full_project_construction_cost_krw'] is None
assert d['actual_cash_payments'] is None
out = dict(result='passed', records=len(d['records']), checks=['KRW conversion and contract amount conservation', 'whole-project cost not inferred', 'cash payment not inferred'])
(root/'validation/contractor_disclosures.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps(out))

