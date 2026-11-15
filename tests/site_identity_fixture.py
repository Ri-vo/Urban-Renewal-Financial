"""Fictional official-identity evidence for the offline B1 -> Review -> React test."""
from copy import deepcopy
from unittest.mock import patch

from services.data_adapter.service import DataService, digest


def synthetic_catalog():
    response = DataService().query('sites', mode='mock')
    seed = response['records'][0]
    response.update(mode='recorded', source_version='synthetic-identity-catalog-v1',
                    freshness={'retrieval': 'current', 'reference': 'current'},
                    limitations=['Synthetic contract test only; no real Site or approval.'])
    records = []
    for key in ('first', 'second', 'different', 'amendment', 'missing', 'stale', 'other-selection'):
        row = deepcopy(seed)
        row['site_id'] = f'synthetic-identity:{key}'
        row['fields']['site_name']['value'] = 'Synthetic Renewal Site'
        row['fields']['source_code']['value'] = key
        row['version'] = digest(row['fields'])
        if key != 'missing':
            row['verified_site_identity'] = dict(
                site_id=seed['site_id'] if key == 'other-selection' else row['site_id'],
                site_version=row['version'], source_version=response['source_version'],
                official_site_id='synthetic-official-B' if key == 'different' else 'synthetic-official-A',
                jurisdiction='synthetic-jurisdiction', business_scope='synthetic-full-project',
                administrative_edition='synthetic-edition-2' if key == 'amendment' else 'synthetic-edition-1',
                source_refs=[f'https://example.invalid/synthetic-notices/{key}#project-and-edition'],
            )
        records.append(row)
    response['records'] = records
    response.pop('snapshot_id')
    response['snapshot_id'] = digest(response)
    for row in records:
        if evidence := row.get('verified_site_identity'):
            evidence['source_snapshot'] = '0' * 64 if row['site_id'].endswith(':stale') else response['snapshot_id']
    return response


def use_synthetic_catalog():
    response = synthetic_catalog()
    query = DataService.query

    def with_fixture(service, source='sites', *, mode='mock', **options):
        if source == 'sites' and mode == 'recorded' and not options:
            return deepcopy(response)
        return query(service, source, mode=mode, **options)

    return patch.object(DataService, 'query', with_fixture)
