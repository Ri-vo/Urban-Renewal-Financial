"""Opt-in PostgreSQL evidence repository for the B1 service."""
import argparse
from datetime import date, datetime, timezone
from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path
import xml.etree.ElementTree as ET

import requests

HERE = Path(__file__).parent
LAW = 'https://www.law.go.kr/DRF/lawService.do'
PF = 'https://api.odcloud.kr/api/ApplyhomeInfoDetailSvc/v1/getAPTLttotPblancDetail'
# Only these columns can be written. Keys precede updateable fields.
TABLES = {
    'law': ('designated_law_article', 3, ('document_id', 'version_id', 'article',
            'effective_date', 'body_xml', 'source_url', 'retrieved_at', 'data_status')),
    'pf': ('designated_sale_notice', 2, ('house_manage_no', 'pblanc_no', 'house_name',
           'supply_address', 'announcement_date', 'source_url', 'retrieved_at', 'data_status')),
}


def law_rows(raw, spec, observed):
    api = import_module('experiments.r8-legal-api.legal_api')
    if not spec['articles'] or len(set(spec['articles'])) != len(spec['articles']):
        raise ValueError('distinct designated articles required')
    target = spec['target']
    if target not in ('law', 'eflaw', 'ordin'):
        raise ValueError('unsupported law source')
    options = {'MST': spec['version_id']}
    if target == 'eflaw':
        options['efYd'] = spec['effective_date'].replace('-', '')
    result = api.parse_response(raw, 200, target, 'body')
    record = dict(target=target, operation='body', provider='A', endpoint=LAW,
                  params=options, response_sha256=sha256(raw).hexdigest(),
                  retrieved_at=observed, outcome=result['outcome'])
    source = api.normalize(raw, record, spec['jurisdiction'])
    if (source['verification_status'] != 'source_normalized'
            or source['document_id'] != spec['document_id']
            or source['effective_date'] != spec['effective_date']):
        raise ValueError('law identity or effective date mismatch')
    version_tags = ('자치법규일련번호', '법령일련번호')
    basic = ET.fromstring(raw)
    for tag in version_tags:
        version = basic.findtext('.//' + tag)
        if version and version.strip() != options['MST']:
            raise ValueError('law version mismatch')
    rows = []
    for article in spec['articles']:
        matches = [p for p in source['provisions'] if p['reference'] == article
                   and not p['branch'] and p['kind'] not in ('전문', 'N')]
        if len(matches) != 1:
            raise ValueError('missing or ambiguous article')
        rows.append((source['document_id'], options['MST'], article,
                     date.fromisoformat(source['effective_date']), matches[0]['text_xml'],
                     LAW, observed, 'observed'))
    return rows


def pf_row(payload, spec, observed):
    items = payload['data']
    if len(items) != 1 or payload['matchCount'] != 1:
        raise ValueError('expected exactly one designated notice')
    item = items[0]
    ids = tuple(str(item[k]) for k in ('HOUSE_MANAGE_NO', 'PBLANC_NO'))
    if ids != (spec['house_manage_no'], spec['pblanc_no']):
        raise ValueError('notice identity mismatch')
    name, address = item.get('HOUSE_NM'), item.get('HSSPLY_ADRES')
    if any(v is not None and not isinstance(v, str) for v in (name, address)):
        raise ValueError('invalid notice text')
    day = item.get('RCRIT_PBLANC_DE')
    return (*ids, name, address, date.fromisoformat(day) if day else None, PF, observed, 'observed')


def fetch_response(kind, spec):
    observed = datetime.now(timezone.utc)
    if kind == 'law':
        api = import_module('experiments.r8-legal-api.legal_api')
        opts = {'MST': spec['version_id']}
        if spec['target'] == 'eflaw':
            opts['efYd'] = spec['effective_date'].replace('-', '')
        url, params = api.request_spec('A', spec['target'], 'body', (os.getenv('LAW_OC') or os.environ['law_open_api']), **opts)
    else:
        url = PF
        params = {'serviceKey': (os.getenv('DATA_GO_SERVICE_KEY') or os.environ['data_go_api']), 'page': 1, 'perPage': 2,
                  'cond[HOUSE_MANAGE_NO::EQ]': spec['house_manage_no'],
                  'cond[PBLANC_NO::EQ]': spec['pblanc_no']}
    try:
        response = requests.get(url, params=params, timeout=30, allow_redirects=False)
    except requests.RequestException:
        raise RuntimeError('source transport failed') from None
    if response.status_code != 200:
        raise RuntimeError(f'source returned HTTP {response.status_code}')
    return response, observed


def collect(kind, spec):
    response, observed = fetch_response(kind, spec)
    if kind == 'law':
        return law_rows(response.content, spec, observed)
    return [pf_row(response.json(), spec, observed)]


def save(conn, kind, rows):
    table, n, cols = TABLES[kind]
    updates = ', '.join(f'{c}=excluded.{c}' for c in cols[n:])
    sql = (f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
           f"ON CONFLICT ({', '.join(cols[:n])}) DO UPDATE SET {updates} "
           f"WHERE {table}.retrieved_at <= excluded.retrieved_at")
    with conn.cursor() as cursor:
        cursor.executemany(sql, rows)


def lookup(conn, kind, keys):
    table, n, cols = TABLES[kind]
    if len(keys) != n:
        raise ValueError('incorrect number of lookup keys')
    where = ' AND '.join(f'{c}=%s' for c in cols[:n])
    row = conn.execute(f"SELECT {', '.join(cols)} FROM {table} WHERE {where}", keys).fetchone()
    return dict(zip(cols, row)) if row else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('migrate')
    ingest = commands.add_parser('ingest')
    ingest.add_argument('--targets', type=Path, default=HERE / 'designated_targets.json')
    read = commands.add_parser('read')
    read.add_argument('kind', choices=TABLES)
    read.add_argument('keys', nargs='+')
    args = parser.parse_args()
    batches = []
    if args.command == 'ingest':
        targets = json.loads(args.targets.read_text(encoding='utf8'))
        for kind in TABLES:
            for spec in targets[kind]:
                batches.append((kind, collect(kind, spec)))
        if not batches:
            parser.exit(2, 'No designated records configured.\n')
    import psycopg
    with psycopg.connect(os.environ['DATABASE_URL']) as conn:
        if args.command == 'migrate':
            conn.execute((HERE / 'sql/001_designated_sources.sql').read_text())
        elif args.command == 'read':
            from .service import DataService
            print(json.dumps(DataService().designated_record(conn, args.kind, args.keys),
                             default=lambda v: v.isoformat(), ensure_ascii=False))
        else:
            for kind, rows in batches:
                save(conn, kind, rows)


if __name__ == '__main__':
    main()
