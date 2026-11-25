"""Extract only site-scoped observations from the private acquisition directories."""
import argparse
import csv
import hashlib
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, parse_qs, urlsplit
from zipfile import ZipFile

from bs4 import BeautifulSoup
from lxml import etree
from pypdf import PdfReader
from acquire import HERE, ROOT, CLEAN
sys.path.insert(0, str(ROOT))
from services.data_adapter._r3.processing.normalize import parse_workbook
from services.review_ui.opendart import parse_disclosure


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse(raw, files, log):
    rows = {r['id']: r for r in log}
    def read(name):
        p = raw / (name + '.bin')
        if digest(p) != rows[name]['sha256']:
            raise ValueError('raw response differs from log: ' + name)
        return p
    result = {'version': 'p33-data-1', 'sites': {}}
    for site, number, district, label in [('gocheok4', '1081', '구로구', '고척4'),
                                            ('sindang10', '2065', '중구', '신당10')]:
        entries = []
        for seq, edition in [(1, '2026-03-31'), (2, '2026-06-30')]:
            name = f'oa_{seq}'
            records, _ = parse_workbook(BytesIO(read(name).read_bytes()), edition)
            row, = [r for r in records if r['source_code'] == number]
            if (row['district'], row['site_name'].replace(' ', '')) != (district, label):
                raise ValueError(f'identity mismatch: {site} {edition}')
            row.pop('raw_values')
            row['sha256'] = rows[name]['sha256']
            row['download'] = rows[name]['endpoint']
            row['acquired_utc'] = rows[name]['acquired_utc']
            row['workbook_records'] = len(records)
            entries.append(row)
        home = BeautifulSoup(read(site + '_cleanup').read_bytes(), 'html.parser')
        association = next(h.get_text(' ', strip=True) for h in home.find_all('h3')
                           if '재개발정비사업조합' in h.get_text(' ', strip=True))
        inventory = BeautifulSoup(read(site + '_public_docs').read_bytes(), 'html.parser')
        categories = []
        for tr in inventory.find_all('tr'):
            cells = tr.find_all('td', recursive=False)
            if len(cells) < 8:
                continue
            category = cells[1].get_text(' ', strip=True)
            if not re.search('인가|공사비|사업비|차입|감사|계약|총회|분담|결산|예산|자금|보상', category):
                continue
            link = cells[-1].find('a', href=True)
            listing = urljoin(CLEAN, link['href'].strip()) if link else None
            entry = {'group': cells[0].get_text(' ', strip=True), 'category': category, 'listing': listing}
            if listing and (query := parse_qs(urlsplit(listing).query)).get('othbcIemSn'):
                ident = site + '_category_' + query['othbcIemSn'][0]
                if ident in rows and rows[ident].get('http') == 200:
                    page = BeautifulSoup(read(ident).read_bytes(), 'html.parser')
                    entry['first_page_restricted_links'] = sum(
                        '열람권한이 없습니다' in a['href'] for a in page.find_all('a', href=True))
                    entry['listing_source'] = ident
            categories.append(entry)
        result['sites'][site] = dict(oa=entries, association=association,
                                    association_page=rows[site + '_cleanup'],
                                    disclosure_inventory=rows[site + '_public_docs'], categories=categories,
                                    parcel_population=None)
        juso = rows.get(site + '_juso')
        if juso and juso.get('count'):
            candidates = json.loads(read(site + '_juso').read_bytes())['results']['juso']
            exact = [x for x in candidates if x['jibunAddr'] == '서울특별시 중구 신당동 236-100'
                     and x['roadAddrPart1'] == '서울특별시 중구 다산로33라길 32-7']
            if len(exact) == 1:
                from services.data_adapter._r3.processing.normalize import make_pnu
                x = exact[0]
                pnu = make_pnu(x['admCd'], {'0': '1', '1': '2'}[x['mtYn']],
                               int(x['lnbrMnnm']), int(x['lnbrSlno']))
                result['sites'][site]['representative_address'] = dict(
                    lot=x['jibunAddr'], road=x['roadAddrPart1'], derived_pnu=pnu,
                    locator='results.juso exact lot and road match', source=juso,
                    coverage='representative address, not project parcels')
    manifest = {r['file']: r for r in json.loads((files / 'manifest.json').read_text(encoding='utf8')) if 'file' in r}
    for kind in ('notices', 'types'):
        path = files / (kind + '.csv')
        if digest(path) != manifest[path.name]['sha256']:
            raise ValueError('file download hash mismatch')
        with path.open(encoding='cp949', newline='') as stream:
            table = list(csv.DictReader(stream))
        filters = ('주택명', '공급위치', '사업주체명_시행사')
        result['apply_' + kind] = {
            'records': len(table), 'source': manifest[path.name],
            'initial': [{'csv_record': i, 'fields': {k:v for k,v in r.items() if kind == 'types' or
                         k in (*filters, '주택관리번호', '공고번호', '공급규모', '모집공고일', '입주예정월', '건설업체명_시공사')}}
                        for i, r in enumerate(table, 1) if r['주택관리번호'] == '2025000164'],
            'remaining_id_matches': sum(r['공고번호'] == '2025910101' for r in table),
            'sindang_candidate_records': [i for i, r in enumerate(table, 1) if kind == 'notices' and
                                          any('신당' in r[k] and ('10' in r[k] or '신당동' in r[k]) for k in filters)],
        }
    spec = importlib.util.spec_from_file_location('r5_validation', ROOT / 'experiments/r5-input-validation/validate.py')
    validator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validator)
    result['original_notice'] = validator.check_pdf(read('original_pdf'))
    result['original_notice']['retrieved_date'] = rows['original_pdf']['acquired_utc'][:10]
    pdf = PdfReader(read('remaining_pdf'))
    pages = [p.extract_text() for p in pdf.pages]
    supply_page = pdf.pages[2].extract_text(extraction_mode='layout')
    types = [(match[1], int(match[2])) for match in re.finditer(
        r'^\s*0[1-4]\s+(\d{3}\.\d{4}[A-Z])\s+\S+\s+\S+\s+(\d+)', supply_page, re.M)]
    if len(types) != 4 or sum(quantity for _, quantity in types) != 39:
        raise ValueError('remaining-unit table not reproduced')
    result['remaining_notice'] = dict(pages=len(pages), sha256=rows['remaining_pdf']['sha256'],
        original_id_pages=[i for i, p in enumerate(pages, 1) if '2025000164' in p],
        original_supply_reference_pages=[i for i,p in enumerate(pages,1) if '576' in p],
        announcement_id='2025910101', publication_date='2025-07-01', supply_type_rows=types,
        remaining_units=39, url=rows['remaining_pdf']['endpoint'])
    index = []
    for row in log:
        if row['id'].startswith(('dart_gs_', 'dart_daewoo_', 'dart_hyundai')):
            index.extend(json.loads(read(row['id']).read_bytes()).get('list', []))
    receipt, = [r for r in index if r['rcept_no'] == '20251223800423']
    result['sindang_disclosure'] = parse_disclosure(receipt, read('dart_document').read_bytes(),
                                                  retrieved_at=rows['dart_document']['acquired_utc'])
    result['dart_index'] = {'records': len(index), 'title_matches': [
        {k: r[k] for k in ('corp_code', 'report_nm', 'rcept_no', 'rcept_dt')}
        for r in index if re.search(r'고척|신당', r['report_nm'])]}
    result['dart_periodic_report_screen'] = []
    result['periodic_source_rows'] = []
    for row in log:
        if not row['id'].startswith('dart_report_') or row.get('format') != 'zip':
            continue
        with ZipFile(read(row['id'])) as archive:
            # Scan text, including table cells, without publishing raw corporate reports.
            for member in archive.infolist():
                if member.file_size > 32_000_000:
                    continue
                xml = archive.read(member)
                tree = etree.fromstring(xml, etree.XMLParser(recover=True, resolve_entities=False, no_network=True))
                compact = re.sub(r'\s+', '', ''.join(tree.itertext()))
                matches = {alias: compact.count(alias) for alias in (
                    '고척4', '고척제4', '고척푸르지오힐스테이트', '신당10', '신당제10',
                    '신당동236-100', '고척동148-1') if alias in compact}
                result['dart_periodic_report_screen'].append({
                    'source': row['id'], 'document_member': member.filename, 'aliases': matches})
                if row['id'] not in ('dart_report_20260316001192', 'dart_report_20261113001461'):
                    continue
                for tr in tree.iter('TR'):
                    if any(child is not tr for child in tr.iter('TR')):
                        continue
                    cells = [' '.join(''.join(c.itertext()).split()) for c in tr]
                    if not cells or not re.search(r'신당10|고척푸르지오힐스테이트', ''.join(cells).replace(' ', '')):
                        continue
                    result['periodic_source_rows'].append(dict(
                        receipt_no=row['id'].removeprefix('dart_report_'), sha256=row['sha256'],
                        acquired_utc=row['acquired_utc'], original_cells=cells,
                        locator=tree.getroottree().getpath(tr)))
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--raw', type=Path, required=True)
    p.add_argument('--files', type=Path, required=True)
    args = p.parse_args()
    log = json.loads((HERE / 'acquisition_log.json').read_text(encoding='utf8'))
    (HERE / 'site_crosswalk.json').write_text(json.dumps(parse(args.raw, args.files, log),
        ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf8')
