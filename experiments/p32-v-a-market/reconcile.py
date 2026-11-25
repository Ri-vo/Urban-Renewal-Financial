"""Record-level arithmetic cross-check using integer rational arithmetic, not Decimal."""
import csv
import json
from fractions import Fraction
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/r3-public-data-validation'))
from validation.review_market import items_from_body
from collect import REGIONS

def main(folder, output):
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf8'))
    chosen = []
    for case, district in REGIONS.items():
        files = [e for e in manifest if e['params']['LAWD_CD'] == district]
        for e in files[-6:]:
            for index, row in enumerate(items_from_body((folder / e['source']).read_bytes()), 1):
                if not (row.get('cdealType') or row.get('cdealDay')) and row.get('excluUseAr') and row.get('dealAmount'):
                    area = Fraction(row['excluUseAr'])
                    amount = int(row['dealAmount'].replace(',', '')) * 10000
                    price = Fraction(amount, 1) / area
                    chosen.append([case, e['source'], e['saved_sha256'], index, row['dealAmount'], row['excluUseAr'], amount,
                                   price.numerator, price.denominator])
                    break
    if len(chosen) != 30:
        raise ValueError('30 source records unavailable')
    with output.open('w', encoding='utf8', newline='') as f:
        w = csv.writer(f); w.writerow(['case', 'source_file', 'sha256', 'one_based_item', 'source_amount_10k_krw', 'source_exclusive_m2',
                                      'independent_amount_krw', 'krw_per_m2_numerator', 'krw_per_m2_denominator']); w.writerows(chosen)

if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
