"""Bounded authenticated ApplyHome capture. Store selected public fields and provenance."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

import requests

ROOT = Path(__file__).resolve().parents[2]
BASE = 'https://api.odcloud.kr/api'
DETAIL = 'ApplyhomeInfoDetailSvc/v1/'
COMPETITION = 'ApplyhomeInfoCmpetRtSvc/v1/'
GENERAL_COMPETITION = COMPETITION + 'getAPTLttotPblancCmpet'
SPECIAL_COMPETITION = COMPETITION + 'getAPTSpsplyReqstStus'
COMPETITION_KEY = 'REB_APPLYHOME_COMPETITION_API_KEY'
NOTICE = DETAIL + 'getAPTLttotPblancDetail'
REMAINING = DETAIL + 'getRemndrLttotPblancDetail'
MODEL = DETAIL + 'getAPTLttotPblancMdl'
REMAINING_MODEL = DETAIL + 'getRemndrLttotPblancMdl'
FIELDS = frozenset("""
HOUSE_MANAGE_NO PBLANC_NO MODEL_NO HOUSE_NM HSSPLY_ADRES BSNS_MBY_NM
HOUSE_SECD HOUSE_SECD_NM HOUSE_DTL_SECD_NM SUBSCRPT_AREA_CODE RCRIT_PBLANC_DE
TOT_SUPLY_HSHLDCO RCEPT_BGNDE RCEPT_ENDDE SPSPLY_RCEPT_BGNDE SPSPLY_RCEPT_ENDDE
SUBSCRPT_RCEPT_BGNDE SUBSCRPT_RCEPT_ENDDE PRZWNER_PRESNATN_DE CNTRCT_CNCLS_BGNDE
CNTRCT_CNCLS_ENDDE MVN_PREARNGE_YM SUPLY_HSHLDCO SPSPLY_HSHLDCO HOUSE_TY SUPLY_AR
LTTOT_TOP_AMOUNT RESIDE_SECD RESIDE_SENM SUBSCRPT_RANK_CODE REQ_CNT CMPET_RATE REMNDR_HSHLD_PBLANC_TYCD
MNYCH_HSHLDCO NWWDS_NMTW_HSHLDCO LFE_FRST_HSHLDCO YGMN_HSHLDCO OLD_PARNTS_SUPORT_HSHLDCO
NWBB_NWBBSHR_HSHLDCO INSTT_RECOMEND_HSHLDCO TRANSR_INSTT_ENFSN_HSHLDCO
CRSPAREA_MNYCH_CNT CTPRVN_MNYCH_CNT ETC_AREA_MNYCH_CNT CRSPAREA_NWWDS_NMTW_CNT
CTPRVN_NWWDS_NMTW_CNT ETC_AREA_NWWDS_NMTW_CNT CRSPAREA_LFE_FRST_CNT CTPRVN_LFE_FRST_CNT
ETC_AREA_LFE_FRST_CNT CRSPAREA_YGMN_CNT CTPRVN_YGMN_CNT ETC_AREA_YGMN_CNT CRSPAREA_OPS_CNT
CTPRVN_OPS_CNT ETC_AREA_OPS_CNT CRSPAREA_NWBB_NWBBSHR_CNT CTPRVN_NWBB_NWBBSHR_CNT
ETC_AREA_NWBB_NWBBSHR_CNT INSTT_RECOMEND_DCSN_CNT INSTT_RECOMEND_PREPAR_CNT
TRANSR_INSTT_ENFSN_CNT SUBSCRPT_RESULT_NM
""".split())
COUNTS = ('page', 'perPage', 'currentCount', 'matchCount', 'totalCount')


def decode_page(payload, page, size):
    if (not isinstance(payload, dict)
            or any(type(payload.get(key)) is not int or payload[key] < 0 for key in COUNTS)):
        raise ValueError('invalid_envelope')
    rows = payload.get('data')
    matched = payload['matchCount']
    expected = min(size, max(0, matched - (page - 1) * size))
    if (not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows)
            or payload['page'] != page or payload['perPage'] != size
            or payload['currentCount'] != len(rows) or len(rows) != expected
            or matched > payload['totalCount']):
        raise ValueError('inconsistent_page')
    return rows


def capture(session, key, endpoint, filters, size, max_pages, *, start_page=1):
    pages = []
    match_count = None
    for page in range(start_page, start_page + max_pages):
        record = {'requested_page': page, 'requested_size': size,
                  'retrieved_utc': datetime.now(timezone.utc).isoformat()}
        pages.append(record)
        started_at = time.monotonic()
        try:
            response = session.get(f'{BASE}/{endpoint}',
                                   params={**filters, 'page': page, 'perPage': size,
                                           'serviceKey': key},
                                   timeout=25, allow_redirects=False)
        except requests.RequestException as exc:
            record.update(status='unavailable', error=type(exc).__name__)
            break
        body = response.content
        record.update(http_status=response.status_code, bytes=len(body),
                      sha256=hashlib.sha256(body).hexdigest(),
                      seconds=round(time.monotonic() - started_at, 3))
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if response.status_code != 200:
            record['status'] = 'unavailable'
            if isinstance(payload, dict) and type(payload.get('code')) is int:
                record['provider_code'] = payload['code']
            break
        try:
            rows = decode_page(payload, page, size)
            if match_count is not None and match_count != payload['matchCount']:
                raise ValueError('match_count_changed')
        except ValueError as exc:
            record.update(status='unavailable', error=str(exc))
            break
        match_count = payload['matchCount']
        record.update({name: payload[name] for name in COUNTS})
        record.update(status='observed', fields=sorted({field for row in rows for field in row
                                     if re.fullmatch(r'[A-Z0-9_]{1,64}', field) and key not in field}),
                      rows=[{field: value for field, value in row.items()
                             if field in FIELDS and (value is None or type(value) in (int, float)
                                                     or isinstance(value, str) and key not in value)}
                            for row in rows])
        if page * size >= match_count:
            return {'endpoint': endpoint, 'filters': filters, 'complete': start_page == 1,
                    'pages': pages}
    return {'endpoint': endpoint, 'filters': filters, 'complete': False, 'pages': pages}


def eq(field, value):
    return {f'cond[{field}::EQ]': value}


def competition_cases():
    cases = {}
    for label, ident in [('gocheok', '2025000164'), ('choryang', '2026000566'),
                         ('absent', '0000000000')]:
        filters = eq('HOUSE_MANAGE_NO', ident) | eq('PBLANC_NO', ident)
        cases[label + '_general'] = (GENERAL_COMPETITION, filters, 20, 5)
        cases[label + '_special'] = (SPECIAL_COMPETITION, filters, 4, 5)
    filters = cases['gocheok_general'][1] | eq('RESIDE_SECD', '01')
    cases['gocheok_general_residence'] = (GENERAL_COMPETITION, filters, 20, 5)
    return cases


def supply_cases():
    recent = {'cond[RCRIT_PBLANC_DE::GTE]': '2025-11-28'}
    cases = {
        'apt_recent': (NOTICE, recent, 200, 10),
        'remaining_recent': (REMAINING, recent, 200, 10),
        'gocheok_notice': (NOTICE, eq('HOUSE_MANAGE_NO', '2025000164'), 10, 1),
        'gocheok_type': (MODEL, eq('PBLANC_NO', '2025000164'), 4, 3),
        'gocheok_remaining': (REMAINING, eq('PBLANC_NO', '2025910101'), 10, 1),
        'choryang_type': (MODEL, eq('HOUSE_MANAGE_NO', '2026000566') |
                          eq('PBLANC_NO', '2026000566'), 10, 1),
        'cheolsan_remaining': (REMAINING, eq('PBLANC_NO', '2026930031'), 10, 1),
        'cheolsan_remaining_type': (REMAINING_MODEL, eq('PBLANC_NO', '2026930031'), 10, 1),
        'name_like': (NOTICE, {'cond[HOUSE_NM::LIKE]': '초량'}, 20, 2),
        'address_like': (NOTICE, {'cond[HSSPLY_ADRES::LIKE]': '초량3동'}, 20, 2),
        'cheolsan_initial': (NOTICE, {'cond[HOUSE_NM::LIKE]': '브리에르'}, 20, 1),
        'prestier_initial': (NOTICE, {'cond[HOUSE_NM::LIKE]': '프레스티어'}, 20, 1),
        'absent_key': (NOTICE, eq('PBLANC_NO', '0000000000'), 10, 1),
    }
    for label, term in [('sindang', '신당'), ('yeouido', '여의도')]:
        cases[label + '_apt_search'] = (NOTICE, {'cond[HOUSE_NM::LIKE]': term}, 100, 2)
        cases[label + '_remaining_search'] = (REMAINING, {'cond[HOUSE_NM::LIKE]': term}, 100, 2)
    return cases


def capture_plan(scope, env_file):
    sys.path.insert(0, str(ROOT))
    from tools.r3_validation.config.env import load_credentials

    if scope == 'competition':
        name = COMPETITION_KEY
        configured = load_credentials(env_file, additional_service_keys=(name,))
        cases = competition_cases()
    else:
        name = 'DATA_GO_KR_SERVICE_KEY'
        configured = load_credentials(env_file)
        cases = supply_cases()
    if not configured[name]:
        raise ValueError(name + ' is missing')
    key = os.environ[name]
    if not re.fullmatch(r'[^\s]+', key):
        raise ValueError(name + ' has invalid whitespace')
    return key, cases


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scope', choices=('supply', 'competition'), default='supply')
    parser.add_argument('--env-file', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        key, cases = capture_plan(args.scope, args.env_file)
    except ValueError as exc:
        parser.error(str(exc))
    with args.output.open('x', encoding='utf-8') as output, requests.Session() as session:
        data = {name: capture(session, key, *case) for name, case in cases.items()}
        json.dump(data, output, ensure_ascii=False, indent=2)
        output.write('\n')


if __name__ == '__main__':
    main()
