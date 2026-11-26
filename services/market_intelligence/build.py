"""Assemble independent market indicators from operator-reviewed local files."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from services.x1_consumer.claims import IDENTITY_VALUES

from .analysis import evidence_version
from .housing_review import sale_comparisons
from .official import exact_json, official_evidence
from .snapshot import SCHEMA_VERSION, write_snapshot
from .supply import active_supply_events, supply_balance


def read_json(path):
    return json.loads(path.read_text(encoding='utf8')) if path else {}


def read_captures(paths):
    captures = {}
    for index, path in enumerate(paths):
        for label, capture in read_json(path).items():
            key = label if label not in captures else f'{index}:{label}'
            captures[key] = capture
    return captures


def occupancy_file(path, edition):
    if not path:
        return None
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != edition['sha256']:
        raise ValueError('occupancy snapshot does not match reviewed edition')
    return list(csv.DictReader(raw.decode('utf-8-sig').splitlines()))


def build(bindings, supply, competition, market, occupancy_rows, unsold, *, observations=None):
    output = {}
    for label, site in bindings['sites'].items():
        if not site.get('site_ref') or not site.get('urls'):
            raise ValueError('site bindings require reviewed identity sources')
        indicators = official_evidence(site, supply, competition, occupancy_rows, bindings['occupancy_source'])
        lineage = site.get('document_lineage')
        if lineage:
            active = active_supply_events(lineage)
            indicators['supply']['document_lineage'] = {
                'source': site['document_provider'], 'editions': lineage,
                'active_editions': active, 'new_supply_units': supply_balance(lineage),
                'state': 'conflicting' if active is None else 'observed',
            }
            if not site.get('notice_keys'):
                indicators['supply']['state'] = indicators['supply']['document_lineage']['state']
        indicators['resale_market'] = market.get(label) or {'state': 'unavailable', 'windows': []}
        if area_evidence := site.get('target_area_evidence'):
            indicators['resale_market'] = {
                **indicators['resale_market'], 'target_exclusive_area_evidence': area_evidence,
            }
        resale = indicators['resale_market']
        if housing := resale.get('exploratory_housing_prices'):
            indicators['resale_market'] = {
                **resale, 'exploratory_housing_prices': {**housing, 'official_sale_comparison':
                    sale_comparisons(housing, indicators['supply'], site.get('issuer_sale_notice'))},
            }
        area_key = site.get('unsold_region')
        indicators['regional_unsold'] = {
            **(unsold.get(area_key) or {'state': 'unavailable'}),
            'spatial_scope': 'regional_inventory',
        }
        output[label] = {
            'site': {'key': label, 'official_ref': site['site_ref'],
                     'names': site['names'], 'documented_addresses': site['addresses'],
                     'sources': site['urls']},
            'indicators': indicators,
            'finance': {'automatic_application': False, 'status': 'evidence_only'},
        }
        entry = output[label]
        reviewed = site.get('verified_product_identity')
        if reviewed is not None:
            if (set(reviewed) != set(IDENTITY_VALUES)
                    or any(not isinstance(value, str) or not value.strip() for value in reviewed.values())
                    or reviewed['official_site_id'] != entry['site']['official_ref'][-1]):
                raise ValueError('invalid reviewed product identity')
            entry['verified_product_identity'] = reviewed
        if observations and label in observations:
            entry['_observations'] = observations[label]
        entry['_evidence_version'] = evidence_version(json.loads(json.dumps(entry, default=exact_json)))
    return {'schema_version': SCHEMA_VERSION, 'sites': output}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bindings', type=Path, required=True)
    parser.add_argument('--supply', type=Path, action='append', default=[])
    parser.add_argument('--competition', type=Path, action='append', default=[])
    parser.add_argument('--market', type=Path)
    parser.add_argument('--occupancy', type=Path)
    parser.add_argument('--unsold', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    bindings = read_json(args.bindings)
    market = read_json(args.market)
    payload = build(bindings, read_captures(args.supply), read_captures(args.competition),
                    market.get('sites', {}),
                    occupancy_file(args.occupancy, bindings['occupancy_source']),
                    read_json(args.unsold), observations=market.get('normalized_observations'))
    write_snapshot(args.output, json.loads(json.dumps(payload, default=exact_json)))


if __name__ == '__main__':
    main()
