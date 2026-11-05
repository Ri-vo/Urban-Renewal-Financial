"""보관 원문의 해시 및 가격행·공시행을 기존 입력과 대조합니다."""
import hashlib
import json
import re
from pathlib import Path
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]

def main():
    raw = ROOT / 'raw/source_documents'
    log = json.loads((raw/'download_manifest.json').read_text(encoding='utf-8'))
    for r in log:
        if r.get('success'):
            assert hashlib.sha256((raw/r['filename']).read_bytes()).hexdigest() == r['sha256']
    data = json.loads((ROOT/'data/gocheok4_dataset.json').read_text(encoding='utf-8'))
    page = PdfReader(raw/'S01_gocheok_20250508_notice.pdf').pages[5].extract_text(extraction_mode='layout')
    extracted = []
    for line in page.splitlines():
        m = re.search(r'(\d+(?:-\d+)?층(?:\s*이상)?)\s+(\d+)\s+([\d,]+)\s+', line)
        if not m:
            continue
        amounts = [int(v.replace(',', '')) for v in re.findall(r'\d{1,3}(?:,\d{3})+', line[m.start(3):])]
        if len(amounts) != 12:
            raise ValueError('unexpected_price_columns')
        land, building, price, first, second, *rest = amounts
        assert land + building == price
        assert first == 10000000 and first + second == price//10
        assert rest[:6] == [price//10]*6 and rest[6] == price*3//10
        assert first + second + sum(rest) == price
        extracted.append({'units':int(m.group(2)), 'unit_price_krw':price})
    assert len(extracted) == len(data['prices']) == 33
    assert extracted == [{k:r[k] for k in ['units','unit_price_krw']} for r in data['prices']]
    total = sum(r['units']*r['unit_price_krw'] for r in extracted)
    assert total == 584993500000
    disclosures = json.loads((ROOT/'data/contractor_disclosures.json').read_text(encoding='utf-8'))
    for r in disclosures['records']:
        html = (raw/f"{r['source_id']}_daewoo_filing.html").read_text(encoding='utf-8')
        # 표의 각 행을 독립 검사. 전체 DOM을 메모리에 만들지 않음.
        matching = []
        for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>', html, flags=re.I|re.S):
            text = re.sub(r'<[^>]+>', ' ', tr)
            if '고척' in text and '힐스테이트' in text:
                matching.append(text)
        assert len(matching) >= 1
        expected = [r[k]//1000000 for k in ['basic_contract_krw','completed_construction_amount_krw','remaining_contract_krw']]
        assert any(all(f'{n:,}' in text for n in expected) for text in matching)
    result = dict(result='passed', price_rows=33, units=576, advertised_total_krw=total,
                  source_hashes_checked=True, payment_columns_checked=True, contractor_disclosure_rows=3,
                  limitations=['자동 추출은 입력 전사와의 일치 검증이며 법적·회계적 정확성 보증이 아님', '주택형 면적표 자동검증은 아직 미실행'])
    (ROOT/'validation/source_document_verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=True))

if __name__ == '__main__':
    main()
