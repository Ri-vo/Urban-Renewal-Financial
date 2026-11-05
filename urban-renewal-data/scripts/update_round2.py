import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
p = root / 'data/gocheok4_dataset.json'
d = json.loads(p.read_text(encoding='utf-8'))
f = json.loads((root / 'data/financing_notice.json').read_text(encoding='utf-8'))
d['dataset_version'] = '0.2.0'
for s in d['sources']:
    if s['source_id'] == 'S04':
        s['url'] = f['source_url']
        s['access_status'] = 'official_notice_body_reverified'
        s['notes'] = '���� ����Ȩ ��ũ���� �������� ���� ��Ȯ��. ���� ���������� �ܾ��� ��Ȯ��. data/financing_notice.json ����'
d['financing_notice_file'] = 'financing_notice.json'
d['review_notes_file'] = '../notes/collection_round2.md'
p.write_text(json.dumps(d, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
assert f['facts'][0]['value'] == 6454 * 100000000
assert f['facts'][1]['value'] == 2200 * 100000000
assert f['facts'][2]['value'] == 1702 * 100000000
assert f['facts'][3]['value'] == 200 * 100000000
assert f['executed_loan_agreement_verified'] is False
assert all(v is None for v in f['unknown_terms'].values())
print('Round 2: 4 financing facts reconciled; executed terms remain unknown.')

