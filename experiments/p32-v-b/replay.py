"""Offline replay over an authenticated capture and the pinned public occupancy file."""
import argparse
import csv
from datetime import date
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from supply import (active_supply_events, anchor_lot, candidate_rows, month, normalize_model,
                    normalize_notice, occupancy_match,
                    provider_key, row_diagnostics, supply_balance)

OCCUPANCY_COVERAGE = ('2026-07', '2028-06')


def verified_occupancy(path):
    manifest = json.loads((Path(__file__).with_name('manifest.json')).read_text(encoding='utf-8'))
    expected = next(entry['sha256'] for entry in manifest if entry['source'] == 'occupancy')
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError('expected 2026-06-30 occupancy snapshot')
    with path.open(encoding='utf-8-sig', newline='') as source:
        return list(csv.DictReader(source))


def checked(actual, expected, label):
    if actual != expected:
        raise ValueError(f'{label}: expected {expected!r}, observed {actual!r}')


def replay(data, occupancy, reference):
    response_summary = {}
    collected = {}
    for name, capture in data.items():
        pages = capture['pages']
        rows = [row for page in pages for row in page.get('rows', [])]
        is_model = capture['endpoint'].endswith('Mdl')
        summary = {**capture, 'pages': [{k: v for k, v in p.items() if k != 'rows'} for p in pages]}
        if capture['complete']:
            checked(len(rows), pages[0]['matchCount'], name + ' collected count')
            summary.update(row_diagnostics(rows, models=is_model))
            if summary['missing_keys'] or summary['duplicate_key_groups']:
                raise ValueError(name + ' has missing or duplicate keys')
            if name in ('apt_recent', 'remaining_recent'):
                dates = [date.fromisoformat(row['RCRIT_PBLANC_DE']).isoformat() for row in rows]
                lower = capture['filters']['cond[RCRIT_PBLANC_DE::GTE]']
                if min(dates) < lower:
                    raise ValueError(name + ' date filter returned an out-of-range row')
                summary['notice_date_range'] = [min(dates), max(dates)]
                summary['missing'] = {
                    field: sum(row.get(field) in (None, '') for row in rows)
                    for field in ('HOUSE_NM', 'HSSPLY_ADRES', 'BSNS_MBY_NM', 'MVN_PREARNGE_YM',
                                  'TOT_SUPLY_HSHLDCO', 'RCEPT_BGNDE', 'SUBSCRPT_RCEPT_BGNDE',
                                  'CNTRCT_CNCLS_BGNDE')
                }
            collected[name] = rows
        response_summary[name] = summary

    key_fields = ['HOUSE_MANAGE_NO', 'PBLANC_NO']
    for label, field, value in [('gocheok_notice', key_fields[0], '2025000164'),
                                ('gocheok_type', key_fields[1], '2025000164'),
                                ('gocheok_remaining', key_fields[1], '2025910101'),
                                ('choryang_type', key_fields[0], '2026000566'),
                                ('cheolsan_remaining', key_fields[1], '2026930031')]:
        checked({row[field] for row in collected[label]}, {value}, label)
    for label, field, token in [('name_like', 'HOUSE_NM', '초량'),
                                ('address_like', 'HSSPLY_ADRES', '초량3동')]:
        checked(bool(collected[label]) and all(token in row[field] for row in collected[label]),
                True, label)
    checked(collected['absent_key'], [], 'successful empty response')

    notice_rows = {}
    for name in ('apt_recent', 'remaining_recent', 'gocheok_notice', 'gocheok_remaining',
                 'cheolsan_initial', 'prestier_initial', 'sindang_apt_search',
                 'sindang_remaining_search', 'yeouido_apt_search', 'yeouido_remaining_search'):
        for row in collected[name]:
            key = provider_key(row)
            if key in notice_rows:
                checked(row, notice_rows[key], name + ' repeated observation')
            notice_rows[key] = row
    for row in collected['cheolsan_remaining']:
        checked(row, notice_rows[provider_key(row)], 'Cheolsan repeat')
    sites = {}
    notice_pairs = {'tp': 0, 'fn': 0, 'fp_on_reviewed_positive_sites': 0}
    for label, site in reference['sites'].items():
        scope = dict(names=site['names'], addresses=site['addresses'])
        strong, partial = candidate_rows(notice_rows.values(), **scope, name_field='HOUSE_NM',
                                         address_field='HSSPLY_ADRES')
        expected = {tuple(key) for key in site.get('notice_keys', [])}
        predicted = {provider_key(row) for row in strong}
        if expected:
            notice_pairs['tp'] += len(expected & predicted)
            notice_pairs['fn'] += len(expected - predicted)
            notice_pairs['fp_on_reviewed_positive_sites'] += len(predicted - expected)
        state, options = occupancy_match(occupancy, **scope, expected_month=site['move_month'],
                                         coverage=OCCUPANCY_COVERAGE)
        checked(state, site['occupancy_state'], label + ' occupancy state')
        if 'occupancy_expected' in site:
            row, = options
            checked([row['아파트명'], anchor_lot(row['주소']), month(row['입주예정월'])],
                    site['occupancy_expected'], label + ' occupancy reference')
        sites[label] = {'strong_notice_candidates': strong, 'partial_notice_candidates': partial,
                        'occupancy_state': state, 'occupancy_rows': options}
    checked(notice_pairs, {'tp': 3, 'fn': 0, 'fp_on_reviewed_positive_sites': 0}, 'labeled pairs')
    distractors = [row for row in notice_rows.values() if '여의도 더로드캐슬' in row['HOUSE_NM']]
    checked(bool(distractors) and all('신길동' in row['HSSPLY_ADRES'] for row in distractors),
            True, 'known false friend addresses')
    yeouido_options = sites['yeouido_sibeom']['strong_notice_candidates']
    checked(any(row in yeouido_options for row in distractors), False, 'false friend matched')

    normalized_models = {}
    for label, key, models in [('gocheok4', '2025000164', 'gocheok_type'),
                                ('choryang3', '2026000566', 'choryang_type')]:
        fixture = reference['sites'][label]
        checked(notice_rows[(key, key)]['TOT_SUPLY_HSHLDCO'], fixture['public_sale_units'], label)
        normalized = [normalize_model(row) for row in collected[models]]
        normalized_models[label] = normalized
        checked(sum(row['general_units'] + row['special_units'] for row in normalized),
                fixture['public_sale_units'], label + ' sum of model rows')
        checked(sum(row['general_units'] for row in normalized), fixture['general_units'], label)
        checked(sum(row['special_units'] for row in normalized), fixture['special_units'], label)
        if 'models' in fixture:
            observed = {raw['HOUSE_TY']: [model['general_units'], model['special_units'],
                                        model['general_units'] + model['special_units'],
                                        str(model['supply_m2'])]
                        for raw, model in zip(collected[models], normalized)}
            checked(observed, fixture['models'], label + ' models')

    resupply_types = [normalize_model(row) for row in collected['cheolsan_remaining_type']]
    resupply_notice = notice_rows[('2026930031', '2026930031')]
    checked({model['key'][:2] for model in resupply_types}, {provider_key(resupply_notice)},
            'Cheolsan resupply model join')
    checked(sum(row['general_units'] + row['special_units'] for row in resupply_types),
            resupply_notice['TOT_SUPLY_HSHLDCO'], 'Cheolsan resupply model sum')
    normalized_models['cheolsan_resupply'] = resupply_types

    initial = notice_rows[('2025000164', '2025000164')]
    remaining = notice_rows[('2025910101', '2025910101')]
    checked(remaining['TOT_SUPLY_HSHLDCO'], reference['sites']['gocheok4']['remaining_units'],
            'Gocheok remaining API vs PDF')
    gocheok = supply_balance([
        {'id': '2025000164', 'kind': 'initial', 'units': initial['TOT_SUPLY_HSHLDCO']},
        {'id': '2025910101', 'kind': 'remaining', 'units': remaining['TOT_SUPLY_HSHLDCO']},
    ])
    checked(gocheok, reference['sites']['gocheok4']['public_sale_units'], 'Gocheok net new supply')
    lh = reference['lh_daejeon_daedong_2_1bl']
    before, after = lh['editions']
    checked(supply_balance(lh['editions']), None, 'LH remaining-only lineage')
    lh_active = active_supply_events(lh['editions'])
    checked(lh_active, {after['id']: ('remaining', 687)}, 'LH remaining-round replacement')
    cheolsan_initial = notice_rows[('2023000540', '2023000540')]
    cheolsan_followup = notice_rows[('2026930031', '2026930031')]
    return {
        'applyhome': response_summary, 'sites': sites, 'labeled_notice_pairs': notice_pairs,
        'models': normalized_models,
        'negative_yeouido_distractors': [provider_key(row) for row in distractors],
        'occupancy': {'coverage': OCCUPANCY_COVERAGE, 'rows': len(occupancy),
                      'unknown_months': sum(month(row['입주예정월']) is None for row in occupancy)},
        'temporal': {
            'gocheok_initial_supply': gocheok,
            'lh_active_editions': lh_active,
            'lh_remaining_units': [before['units'], after['units']],
            'lh_contract_start': [before['contract_start'], after['contract_start']],
            'cheolsan_initial': normalize_notice(cheolsan_initial, follow_up=False),
            'cheolsan_resupply': normalize_notice(cheolsan_followup, follow_up=True),
            'gocheok_remaining': normalize_notice(remaining, follow_up=True),
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('api_capture', type=Path)
    parser.add_argument('occupancy_csv', type=Path)
    args = parser.parse_args()
    data = json.loads(args.api_capture.read_text(encoding='utf-8'))
    reference = json.loads(Path(__file__).with_name('reference_cases.json').read_text(encoding='utf-8'))
    print(json.dumps(replay(data, verified_occupancy(args.occupancy_csv), reference),
                     ensure_ascii=False, indent=2, default=str))


if __name__ == '__main__':
    main()
