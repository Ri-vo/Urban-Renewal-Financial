"""Replay Package E against an access-controlled batch snapshot and pinned R6/R8 files."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from services.review_ui.atlas_catalog import _source_catalog, ROOT as R6
from services.review_ui.evidence_packets import R6_MANIFEST, R6_REVIEW
from services.review_ui.r8_membership import R8, REPORTS, PROJECTION, PROJECTION_SHA
from services.source_geo.batch_identification import load_and_identify, read_snapshot, save_snapshot
from services.source_geo.site_identity import CatalogScope


class Rows(list):
    def fetchone(self):
        return self[0] if self else None

    def fetchall(self):
        return self


class Replay:
    """Rebuild the batch's selected rows. The archived result supplies the PF payloads and prior links."""

    def __init__(self, baseline):
        self.edition, = baseline['catalog_editions']
        self.manifest, source, self.catalog = _source_catalog()
        if self.edition != f"molit:15160169:{source['sha256']}":
            raise ValueError('replay_catalog_edition_mismatch')
        self.tables, self.documents = defaultdict(Rows), {}
        for source_id, digest, path in [
            (*R6_MANIFEST, R6 / 'source_manifest.json'),
            (*R6_REVIEW, R6 / 'review_evidence.json'),
            *[('r8:membership:' + name, digest, R8 / name) for name, digest in REPORTS.items()],
            ('r8:membership:projection', PROJECTION_SHA, PROJECTION),
        ]:
            raw = path.read_bytes()
            if sha256(raw).hexdigest() != digest:
                raise ValueError(f'replay_document_digest_mismatch: {path.name}')
            self.documents[f'{source_id}:{digest}'] = (
                digest, {'text': raw.decode('utf8')}, 'observed', source_id, 'observed', source_id
            )
        for row in baseline['results']:
            edition, record, dataset, status = (row[key] for key in ('edition', 'record_id', 'dataset', 'source_status'))
            data = row['observation']
            if dataset.startswith('pf:'):
                if row['lookup_ref']:
                    raise ValueError('official_resolutions_require_original_database')
                self.tables['pf.observations'].append((edition, record, data, dataset, row['facility_id'], row['receipt_no']))
                for link in row['prior_links']:
                    self.tables['pf.site_links'].append((record, link['status'], link['site_id'], link['evidence']))
            elif dataset in ('kind:contractor_disclosures', 'opendart:parser-validation-summary'):
                self.tables['evidence.contract_disclosures'].append((edition, record, data['project_name'], status, dataset))
            elif dataset == 'r8:reference-boundary':
                self.tables['geo.spatial_references'].append((edition, record, status, data))
            elif dataset == 'r8:reference-membership':
                site, parcel = (row['provenance'][key] for key in ('site_key', 'parcel_edition'))
                pnu = record.rsplit(':', 1)[1]
                self.tables['geo.site_parcel_memberships'].append((edition, site, parcel, pnu, status, data))

    def execute(self, sql, parameters=()):
        if 'FROM catalog.redevelopment_projects' in sql:
            return Rows((self.edition, row['source_row'], row['raw']['시도'], row['raw']['시군구'],
                         row['raw']['구역명칭'], row['raw']) for row in self.catalog)
        if "r.record_key='document'" in sql:
            if 'ANY' in sql:
                return Rows((key, *self.documents[key]) for key in parameters[0])
            return Rows([self.documents[parameters[0]]])
        if 'FROM evidence.source_snapshots' in sql:
            sources = [(f"r6:source:{source['file']}", source['sha256']) for source in self.manifest
                       if source['file'] != 'molit.csv']
            sources.append(('molit:15160169', self.edition.rsplit(':', 1)[1]))
            return Rows((f'{source}:{digest}', source, digest) for source, digest in sources
                        if f'{source}:{digest}' in parameters[0])
        for table in self.tables:
            if f'FROM {table} ' in ' '.join(sql.split()):
                return self.tables[table]
        raise ValueError('unsupported_replay_query')


def metrics(rows):
    def groups(field, *, named_cases_only=False):
        values = defaultdict(set)
        for row in rows:
            if row[field] and (not named_cases_only or (row['provenance'] or {}).get('case')):
                values[row[field]].update(candidate['catalog_id'] for candidate in row['candidates'])
        return dict(total=len(values), any_candidate=sum(bool(ids) for ids in values.values()),
                    single_catalog=sum(len(ids) == 1 for ids in values.values()))

    return dict(total=len(rows), statuses=dict(Counter(row['status'] for row in rows)),
                distinct_catalog=len({item['catalog_id'] for row in rows for item in row['candidates']}),
                facilities=groups('facility_id'), case_ids=groups('case_id'),
                named_cases=groups('case_id', named_cases_only=True))


def residual_reason(row):
    """Exclusive profile of retained fields, not an assessment of unobserved source text."""
    if row['dataset'] == 'opendart:parser-validation-summary':
        return 'disclosure_summary'
    if row['source_status'] in ('blocked_fail_closed', 'mismatch_or_missing'):
        return 'source_guard'
    payload = row['observation'] or {}
    case = ((row['provenance'] or {}).get('case') or {}).get('name')
    label = ' '.join(value for value in (payload.get('source_site'), case, payload.get('borrower')) if value)
    if '둔촌주공' in label:
        return 'dunchon_no_r6_row_found'
    if re.search(r'소규모\s*재건축|가로주택정비사업조합', label):
        return 'small_scale_project'
    if '+' in label and '회사 단위' in label:
        return 'combined_company_and_asset'
    if re.search(
        r'역세권\s*개발|산업단지|지역\s*주택조합|시니어레지던스|상지카일룸|이천.*부발|백석시그니처|아산 동산리 A3',
        label,
    ):
        return 'different_catalog_scope_signal'
    if 'HOLDOUT' in (row['case_id'] or ''):
        return 'pooled_case'
    if payload.get('source_site') or case:
        return 'unresolved_project_description'
    if '사업조합' in label:
        return 'unresolved_association'
    if row['facility_id']:
        return 'facility_without_site_evidence'
    return 'no_independent_site_or_facility_signal'


def by_key(rows):
    return {(row['dataset'], row['edition'], row['record_id']): row for row in rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.baseline.resolve() == args.output.resolve():
        parser.error('use a separate output path')
    baseline = read_snapshot(args.baseline)
    db = Replay(baseline)
    result = load_and_identify(db, scope=CatalogScope((db.edition,)))
    before, after = (by_key(snapshot['results']) for snapshot in (baseline, json.loads(json.dumps(result))))
    if before.keys() != after.keys():
        raise ValueError('replay_observations_changed')
    for key, row in before.items():
        for field, value in row.items():
            if field not in ('candidates', 'status') and value != after[key][field]:
                raise ValueError(f'replay_lineage_changed: {field}')
    transitions = Counter((r['status'], after[key]['status']) for key, r in before.items())
    gained = Counter(
        row['candidates'][0]['method'] for key, row in after.items()
        if before[key]['status'] == 'missing' and len(row['candidates']) == 1
    )
    lost = Counter(
        item['method'] for key, row in before.items() for item in row['candidates']
        if item['catalog_id'] not in {c['catalog_id'] for c in after[key]['candidates']}
    )
    print(json.dumps({
        'before': metrics(before.values()), 'after': metrics(after.values()),
        'new_single_candidates_by_method': dict(gained), 'removed_edges_by_method': dict(lost),
        'residual_causes': dict(Counter(residual_reason(row) for row in after.values() if row['status'] == 'missing')),
        'transitions': [{'before': a, 'after': b, 'count': n} for (a, b), n in sorted(transitions.items())],
        'output_sha256': save_snapshot(result, args.output),
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
