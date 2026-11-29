"""Read official announced price bands from the two retained issuer notices."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

from pypdf import PdfReader

INPUTS = {
    'daeyeon3': ('daeyeon-target.pdf', (7, 8, 9), '2023-06-30', 'initial',
                 'General-sale launch, floor and line dependent; extension, options and transfer taxes excluded.'),
    'lh_daejeon_daedong_2_1bl': ('lh-target.pdf', (2, 3), '2026-11-18', 'remaining_corrected',
                  '687 corrected public-sale residual units; basic housing price by floor; extension and taxes separate.'),
}


def table_prices(text, daeyeon):
    price, units = defaultdict(list), defaultdict(int)
    model = None
    for line in text.splitlines():
        match = re.match(r'^(\d{3}\.\d{4}[A-Z])\b', line)
        if match:
            model = match[1]
        floor = re.search(r'(?:\d+~)?\d+층(?:~\d+층| 이상)?\s+(\d+\s+)?(?=[\d,]+,)', line)
        amounts = [int(x.replace(',', '')) for x in re.findall(r'\b\d{1,3}(?:,\d{3})+\b', line)]
        if daeyeon and floor and len(amounts) >= 12 and model:
            total = amounts[-10]
            if sum(amounts[:-10]) != total or sum(amounts[-9:]) != total or not floor[1]:
                raise ValueError(f'unbalanced price row: {model}')
            price[model].append(total)
            units[model] += int(floor[1])
        elif not daeyeon and re.match(r'^\d+층.*기본형', line) and model:
            if len(amounts) != 4 or amounts[0] != sum(amounts[1:]):
                raise ValueError(f'unbalanced price row: {model}')
            price[model].append(amounts[0])
    return price, units


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_dir', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    reviews = json.loads(Path(__file__).with_name('site_validation.json').read_text(encoding='utf8'))
    result = {}
    for site, (filename, pages, published, kind, conditions) in INPUTS.items():
        basis = reviews[site]['target_areas']
        path = args.source_dir / filename
        if hashlib.sha256(path.read_bytes()).hexdigest() != basis['sha256']:
            raise ValueError(f'notice digest mismatch: {site}')
        doc = PdfReader(path)
        text = '\n'.join(doc.pages[page - 1].extract_text() for page in pages)
        daeyeon = site == 'daeyeon3'
        price, units = table_prices(text, daeyeon)
        if price.keys() != basis['models'].keys() or daeyeon and sum(units.values()) != 2382:
            raise ValueError(f'incomplete official price rows: {site}, {dict(units)}')
        result[site] = {
            'notice_id': basis['edition'], 'publication_date': published, 'supply_kind': kind,
            'supply_conditions': conditions, 'provenance': {'url': basis['source_url'],
                'sha256': basis['sha256'], 'pdf_pages': pages},
            'models': {key: {'exclusive_m2': basis['models'][key], 'min_krw': min(values),
                             'max_krw': max(values), 'price_row_count': len(values),
                             'offered_units': units[key] if daeyeon else None}
                       for key, values in price.items()},
        }
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n',
                           encoding='utf8', newline='\n')


if __name__ == '__main__':
    main()
