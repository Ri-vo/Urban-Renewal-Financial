"""Bounded authenticated ApplyHome capture. Store selected public fields and provenance."""
import argparse
import json
import os
import re
import requests
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
ROOT = Path(__file__).resolve().parents[2]
from services.market_intelligence.applyhome import (
    APPLYHOME_KEY,
    GENERAL_COMPETITION,
    SPECIAL_COMPETITION,
    NOTICE,
    REMAINING,
    MODEL,
    REMAINING_MODEL,
    capture,
    decode_page,
    eq,
)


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


COMPETITION_KEY = 'REB_APPLYHOME_COMPETITION_API_KEY'


def capture_plan(scope, env_file):
    sys.path.insert(0, str(ROOT))
    from tools.r3_validation.config.env import load_credentials

    configured = load_credentials(env_file, additional_service_keys=(APPLYHOME_KEY, COMPETITION_KEY))
    legacy_name = COMPETITION_KEY if scope == 'competition' else 'DATA_GO_KR_SERVICE_KEY'
    name = legacy_name if scope != 'market-models' and configured[legacy_name] else APPLYHOME_KEY
    if not configured[name]:
        raise ValueError(name + ' is missing')
    key = os.environ[name]
    if not re.fullmatch(r'[^\s]+', key):
        raise ValueError(name + ' has invalid whitespace')
    if scope == 'competition':
        cases = competition_cases()
    elif scope == 'supply':
        cases = supply_cases()
    else:
        cases = market_model_cases()
    return key, cases


def market_model_cases():
    return {
        'p32_market_models_' + ident: (route, eq('HOUSE_MANAGE_NO', ident)
                                       | eq('PBLANC_NO', ident), 20, 5)
        for ident, route in [('2023000540', MODEL), ('2024000502', MODEL),
                             ('2025910101', REMAINING_MODEL)]
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scope', choices=('supply', 'competition', 'market-models'), default='supply')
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
