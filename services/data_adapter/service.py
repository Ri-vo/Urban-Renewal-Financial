"""B1 v1 data boundary. Reference samples never enrich a project Site implicitly."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path

from ._r3.acquisition.http import capture, classify
from ._r3.processing.normalize import clean, normalize_buildings, pnu

VERSION = 'b1-data-v1'
R3_COMMIT = '0897c9b2bb1abd2836e262c708df1869ca38680d'
ROOT = Path(__file__).parent / '_r3'
SOURCES = ('sites', 'buildings', 'parcels', 'zones', 'land_use', 'market')
STATES = frozenset(('ready', 'empty', 'partial', 'auth_error', 'timeout',
                    'malformed_response', 'missing_fields', 'stale',
                    'version_changed', 'source_failure', 'disabled', 'unsupported'))


def read_json(path):
    return json.loads(path.read_text(encoding='utf8'))


def utc(value):
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('timezone required')
    return result.astimezone(timezone.utc)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False).encode('utf8')).hexdigest()


def field(value, source, *, status='observed', unit=None, scope=None,
          as_of=None, transform='b1-v1: identity', record_id=None):
    """One DataEvidence per value; null always has unknown epistemic status."""
    evidence = {'status': 'unknown' if value is None else status,
                'source_id': source.get('source'), 'source_url': source.get('endpoint'),
                'reference_date': as_of, 'retrieved_at': source.get('retrieved_at'),
                'spatial_scope': scope or source.get('scope'), 'unit': unit,
                'transformation_version': transform, 'source_version': source.get('source_version', 'r3-recording@' + R3_COMMIT),
                'source_record_id': record_id,
                'response_sha256': source.get('response_sha256'),
                'saved_sha256': source.get('saved_sha256'),
                'limitations': ['source observation; legal accuracy and operating terms unverified']}
    return {'value': value, 'evidence': evidence}


def state_from(entry):
    code = str(entry.get('service_code') or '')
    if entry.get('http_status') in (401, 403) or code in (
            '20', '30', 'SERVICE_KEY_IS_NULL', 'SERVICE_KEY_IS_NOT_REGISTERED_ERROR',
            'INCORRECT_KEY', 'INVALID_KEY', 'PARAM_REQUIRED'):
        return 'auth_error'
    if code in ('05', 'SERVICETIMEOUT_ERROR') or entry.get('error_type') == 'Timeout':
        return 'timeout'
    return {'success': 'ready', 'empty': 'empty', 'invalid_schema': 'malformed_response',
            'transport_error': 'source_failure', 'http_error': 'source_failure',
            'service_error': 'source_failure'}.get(entry.get('outcome'), 'malformed_response')


def rest_items(body):
    """R3 probe_building's response extraction, shared across recorded/live paths."""
    try:
        payload = json.loads(body)
    except ValueError:
        return [{e.tag.split('}')[-1]: e.text or '' for e in item}
                for item in ET.fromstring(body).iter('item')]
    items = payload.get('response', payload)['body'].get('items') or {}
    items = items.get('item', []) if isinstance(items, dict) else items
    return [items] if isinstance(items, dict) else items


def feature_items(body, payload=None):
    if payload is None:
        payload = json.loads(body)
    if payload.get('type') == 'FeatureCollection':
        return payload['features']
    response = payload['response']
    if response.get('status') == 'NOT_FOUND':
        return []
    return response['result']['featureCollection']['features']


def normalize(source, body, entry, assumed=False, payload=None):
    """Normalize through R3; retain duplicate diagnostics and every reference feature."""
    status = 'assumed' if assumed else 'observed'
    if source == 'buildings':
        records = normalize_buildings(rest_items(body), entry)
        output = []
        seen = set()
        duplicates = []
        missing = False
        for i, r in enumerate(records):
            pk = r['building_pk']
            if pk is not None and pk in seen:
                duplicates.append(pk)
                continue
            if pk is not None:
                seen.add(pk)
            missing |= any(r[k] is None for k in ('building_pk', 'pnu', 'site_area_m2'))
            values = {k: v for k, v in r.items() if k in (
                'building_pk', 'address', 'road_address', 'main_use', 'building_name',
                'pnu', 'geometry', 'site_area_m2', 'building_area_m2', 'gross_floor_area_m2',
                'source_record_created_date')}
            output.append({k: field(v, entry, status=('assumed' if assumed else
                           'derived' if k == 'pnu' else status),
                           unit='m2' if k.endswith('_m2') else None,
                           transform=r['transform'], record_id=pk or f'row:{i}')
                           for k, v in values.items()})
        return output, duplicates, missing
    output, seen, duplicates, missing = [], set(), [], False
    for i, feature in enumerate(feature_items(body, payload)):
        props = feature['properties']
        key = feature.get('id') or (props.get('pnu') if source == 'parcels' else None)
        if key is not None and key in seen:
            duplicates.append(key)
            continue
        if key is not None:
            seen.add(key)
        # Do not collapse polygons by rule name or discard overlapping features.
        values = {'feature_id': key, 'geometry': feature.get('geometry'),
                  'pnu': pnu(props.get('pnu')) if source == 'parcels' else None,
                  'crs': 'EPSG:4326'}
        missing |= values['geometry'] is None or (source == 'parcels' and values['pnu'] is None)
        out = {k: field(v, entry, status=status, record_id=key or f'row:{i}')
               for k, v in values.items()}
        # Provider attributes retain their original names; jiga is not a site land price.
        out['properties'] = {k: field(clean(v), entry, status=status,
                                    record_id=key or f'row:{i}') for k, v in props.items()}
        output.append(out)
    return output, duplicates, missing


class DataService:
    """Synchronous JSON service. Network is opt-in; no persistent key-bearing cache."""

    def __init__(self, *, now=None, max_age_days=30, reference_max_age_days=180,
                 enable_live=False, fallback=False, capture_fn=capture):
        self.now = utc(now) if now else datetime.now(timezone.utc)
        if max_age_days < 0 or reference_max_age_days < 0:
            raise ValueError('age thresholds must be nonnegative')
        self.max_age = timedelta(days=max_age_days)
        self.reference_max_age = timedelta(days=reference_max_age_days)
        self.enable_live, self.fallback, self.capture_fn = enable_live, fallback, capture_fn

    def _freshness(self, retrieved, as_of=None):
        retrieval = 'unknown' if not retrieved else (
            'stale' if self.now - utc(retrieved) > self.max_age else 'current')
        reference = 'unknown' if not as_of else (
            'stale' if self.now.date() - datetime.fromisoformat(as_of).date()
            > self.reference_max_age else 'current')
        return {'retrieval': retrieval, 'reference': reference}

    def _result(self, source, mode, state, records=None, **extra):
        return {'source': source, 'mode': mode, 'state': state,
                'records': records if records is not None else None,
                'duplicates': [], 'freshness': {'retrieval': 'unknown', 'reference': 'unknown'},
                'limitations': ['reference only; site membership, legal rules and prices unverified'],
                **extra}

    def _observations(self, source, body, entry, mode):
        state = state_from(entry)
        if state not in ('ready', 'empty'):
            return self._result(source, mode, state, service_code=entry.get('service_code'))
        total = entry.get('total_count')
        count = entry.get('record_count')
        if total is not None and (type(total) is not int or total < 0 or
                                  (count is not None and count > total) or
                                  (state == 'empty' and total != 0)):
            return self._result(source, mode, 'malformed_response', issues=['inconsistent_record_count'])
        try:
            payload = None
            if source != 'buildings':
                payload = json.loads(body)
                collection = (payload if payload.get('type') == 'FeatureCollection' else
                              payload.get('response', {}).get('result', {}).get('featureCollection', {}))
                declared = (collection.get('crs') or {}).get('properties', {}).get('name')
                if declared and declared not in ('EPSG:4326', 'urn:ogc:def:crs:EPSG::4326',
                                                 'urn:ogc:def:crs:OGC:1.3:CRS84'):
                    return self._result(source, mode, 'version_changed', issues=['unexpected_crs'])
            records, duplicates, missing = normalize(source, body, entry, mode == 'mock', payload)
        except (KeyError, ValueError, TypeError, AttributeError, ET.ParseError):
            return self._result(source, mode, 'malformed_response')
        freshness = self._freshness(entry.get('retrieved_at'))
        issues = []
        if missing:
            issues.append('missing_fields')
        if duplicates:
            issues.append('duplicate_records')
        if mode != 'mock' and freshness['retrieval'] == 'stale':
            issues.append('stale')
        # Keep legitimate empty distinct even when stale; freshness is orthogonal.
        state = ('empty' if not records else 'stale' if 'stale' in issues else
                 'missing_fields' if missing else 'partial' if duplicates else 'ready')
        return self._result(source, mode, state, records, duplicates=duplicates,
                            freshness=freshness, issues=issues,
                            retrieved_count=len(records), total_count=entry.get('total_count'))

    def _sites(self, mode, sample=None):
        if mode == 'mock':
            entry = {'source': 'b1-synthetic', 'endpoint': None,
                     'retrieved_at': '2026-11-05T00:00:00+00:00', 'scope': 'synthetic_project',
                     'source_version': 'b1-synthetic-v1'}
            row = {'source_code': 'demo-1', 'site_name': 'Synthetic Site',
                   'lot_address': None, 'housing_total': 0, 'reference_date': None}
        else:
            if sample is None:
                sample = read_json(ROOT / 'data/processed/atlas_contract_sample.json')
            if sample.get('contract_version') != 'r3-v1':
                return self._result('sites', mode, 'version_changed')
            row = sample['site']
            entry = {'source': 'OA-22856', 'endpoint': row['source_url'],
                     'retrieved_at': row['retrieved_at'], 'scope': 'project_statistics_row',
                     'response_sha256': row['source_sha256']}
        fields = {k: field(v, entry, status='assumed' if mode == 'mock' else 'observed',
                          as_of=row['reference_date'], record_id=row['source_code'],
                          unit='households' if k.startswith('housing_') or k == 'existing_households'
                          else None, transform='r3-v1')
                  for k, v in row.items() if k not in (
                      'raw_values', 'source_url', 'source_sha256', 'retrieved_at',
                      'transform_version', 'reference_date', 'source_id', 'sheet', 'source_row')}
        # Statistics CODE is internal identity only, never parcel identity.
        for k in ('parcel_ids', 'geometry', 'legal_site_area_m2', 'land_price_krw_m2',
                  'development_revenue_krw', 'authoritative_rule'):
            fields[k] = field(None, entry, scope=entry['scope'])
        freshness = self._freshness(entry['retrieved_at'], row['reference_date'])
        state = 'stale' if mode != 'mock' and 'stale' in freshness.values() else 'ready'
        site = {'site_id': ('mock:' if mode == 'mock' else 'seoul:OA-22856:') + row['source_code'],
                'version': digest(fields), 'fields': fields}
        return self._result('sites', mode, state, [site], freshness=freshness)

    def _recorded(self, source):
        if source == 'sites' and os.environ.get('URF_SOURCE_GEO_MODE', 'postgres') != 'file':
            from services.review_ui.source_geo_postgres import database_mode
            from services.review_ui.atlas_parcels import InventoryUnavailable
            try:
                if database_mode():
                    from services.review_ui.legal_packets import database_documents
                    name = 'services/data_adapter/_r3/data/processed/atlas_contract_sample.json'
                    return self._sites('recorded', database_documents([name])[name])
            except InventoryUnavailable:
                return self._result(source, 'recorded', 'source_failure', issues=['database_evidence_unavailable'])
        if source in ('zones', 'land_use') and os.environ.get('URF_SOURCE_GEO_MODE', 'postgres') != 'file':
            from services.review_ui.source_geo_postgres import database_mode
            from services.review_ui.atlas_parcels import InventoryUnavailable
            try:
                if database_mode():
                    from services.review_ui.evidence_packets import recorded_planning_capture
                    entry, body = recorded_planning_capture(source)
                    entry = {**entry, 'scope': 'bounded_reference_lookup'}
                    classified = {**entry, **classify(entry['http_status'], body, entry['kind'])}
                    return self._observations(source, body, classified, 'recorded')
            except InventoryUnavailable:
                return self._result(source, 'recorded', 'source_failure', issues=['database_evidence_unavailable'])
        if source == 'buildings' and os.environ.get('URF_SOURCE_GEO_MODE', 'postgres') != 'file':
            from services.review_ui.source_geo_postgres import database_mode
            from services.review_ui.atlas_parcels import InventoryUnavailable
            try:
                if database_mode():
                    from services.review_ui.evidence_packets import recorded_building_capture
                    entry, body = recorded_building_capture()
                    entry = {**entry, 'scope': 'legal_dong_first_page'}
                    classified = {**entry, **classify(entry['http_status'], body, entry['kind'])}
                    return self._observations(source, body, classified, 'recorded')
            except InventoryUnavailable:
                return self._result(source, 'recorded', 'source_failure', issues=['database_evidence_unavailable'])
        # Treat fixtures as a release, not mutable cache content. Never accept edits
        # to the manifests or processed Site without a reviewed release update.
        integrity = read_json(Path(__file__).parent / 'r3_imports.json')
        checked = {}
        for name, expected in integrity['runtime_sha256'].items():
            body = (ROOT / name).read_bytes()
            if hashlib.sha256(body).hexdigest() != expected:
                return self._result(source, 'recorded', 'version_changed')
            checked[name] = body
        def checked_json(name):
            if name in checked:
                return json.loads(checked[name].decode('utf8'))
            return read_json(ROOT / name)

        if source == 'sites':
            return self._sites('recorded', checked_json('data/processed/atlas_contract_sample.json'))
        stage = 'quoted' if source in ('buildings', 'market') else 'localhost'
        entries = checked_json(f'reports/{stage}-20261105/raw_manifest.json')
        names = {'buildings': 'building-gocheok-dong', 'market': 'market',
                 'parcels': 'parcel-', 'zones': 'zone', 'land_use': 'land-use'}
        selected = [e for e in entries if (e['source'].startswith('parcel-') if source == 'parcels'
                    else e['source'] == names[source]) and e['kind'] in ('features', 'rest')]
        if not selected:
            return self._result(source, 'recorded', 'source_failure')
        results = []
        for e in selected:
            path = ROOT / e['sample_path']
            body = path.read_bytes()
            if hashlib.sha256(body).hexdigest() != e['saved_sha256']:
                return self._result(source, 'recorded', 'version_changed')
            # Retain source-specific scope; none is official site membership.
            e = {**e, 'scope': 'legal_dong_first_page' if source == 'buildings' else
                 'district_month' if source == 'market' else 'bounded_reference_lookup'}
            classified = {**e, **classify(e['http_status'], body, e['kind'])}
            results.append(self._observations(source, body, classified, 'recorded'))
        if len(results) == 1:
            return results[0]
        records = [r for part in results for r in (part['records'] or [])]
        failures = [p for p in results if p['records'] is None]
        freshness = results[0]['freshness']
        return self._result(source, 'recorded', 'partial' if failures else
                            'stale' if freshness['retrieval'] == 'stale' else 'ready', records,
                            lookups=results, freshness=freshness,
                            total_count=(sum(p['total_count'] for p in results)
                                         if all(isinstance(p.get('total_count'), int) for p in results)
                                         else None))

    def _live(self, source, query):
        if not self.enable_live:
            return self._result(source, 'live', 'disabled')
        # Only bounded operations already demonstrated by R3 are implemented.
        if source not in ('buildings', 'parcels'):
            return self._result(source, 'live', 'unsupported')
        if source == 'buildings':
            if query not in ({}, {'sigunguCd': '11530', 'bjdongCd': '10600'}):
                return self._result(source, 'live', 'unsupported')
            endpoint = 'https://apis.data.go.kr/1613000/BldRgstHubService/getBrTitleInfo'
            from urllib.parse import unquote
            key = unquote(os.environ.get('DATA_GO_KR_SERVICE_KEY', ''))
            params = {'sigunguCd': '11530', 'bjdongCd': '10600', 'numOfRows': '10',
                      'pageNo': '1', 'serviceKey': key}
            kind, scope = 'rest', 'legal_dong_first_page'
        else:
            parcel_id = pnu(query.get('pnu'))
            if parcel_id is None or set(query) != {'pnu'}:
                return self._result(source, 'live', 'missing_fields')
            key = os.environ.get('VWORLD_API_KEY', '')
            domain = os.environ.get('VWORLD_DOMAIN', '')
            if not domain:
                return self._result(source, 'live', 'disabled')
            from xml.sax.saxutils import escape
            filter_xml = ('<ogc:Filter xmlns:ogc="http://www.opengis.net/ogc">'
                          '<ogc:PropertyIsEqualTo><ogc:PropertyName>pnu</ogc:PropertyName>'
                          '<ogc:Literal>' + escape(parcel_id) + '</ogc:Literal>'
                          '</ogc:PropertyIsEqualTo></ogc:Filter>')
            endpoint = 'https://api.vworld.kr/req/wfs'
            params = {'service': 'WFS', 'request': 'GetFeature', 'version': '1.1.0',
                      'typeName': 'lp_pa_cbnd_bubun', 'outputFormat': 'application/json',
                      'srsName': 'EPSG:4326', 'maxFeatures': '10', 'filter': filter_xml,
                      'key': key, 'domain': domain}
            kind, scope = 'features', 'caller_supplied_pnu_lookup_not_site_boundary'
        if not key:
            return self._result(source, 'live', 'auth_error')
        # R3 writes sanitized bodies. Service deletes its private temporary capture;
        # keys, params and exception messages never enter the service response.
        with tempfile.TemporaryDirectory(prefix='b1-') as tmp:
            target = Path(tmp) / 'response.txt'
            entry = self.capture_fn(source, endpoint, params, kind, target, (key,))
            entry['scope'] = scope
            entry['source_version'] = 'BldRgstHubService-unversioned' if source == 'buildings' else 'WFS-1.1.0'
            body = target.read_bytes() if target.exists() else b''
            result = self._observations(source, body, entry, 'live')
            if source == 'parcels' and result['records']:
                if any(r['pnu']['value'] not in (None, parcel_id) for r in result['records']):
                    return self._result(source, 'live', 'source_failure', issues=['query_scope_mismatch'])
            return result

    def query(self, source='sites', *, mode='mock', query=None, expected_source_version=None):
        if source not in SOURCES or mode not in ('mock', 'recorded', 'live'):
            raise ValueError('unsupported source or mode')
        query = query or {}
        if mode != 'live' and query:
            raise ValueError('snapshot modes use fixed scope; queries are live only')
        source_version = ('b1-synthetic-v1' if mode == 'mock' else
                          {'buildings': 'BldRgstHubService-unversioned',
                           'parcels': 'WFS-1.1.0'}.get(source, 'unsupported-operation')
                          if mode == 'live' else 'r3-recording@' + R3_COMMIT)
        if expected_source_version is not None and expected_source_version != source_version:
            result = self._result(source, mode, 'version_changed')
        elif mode == 'recorded':
            try:
                result = self._recorded(source)
            except OSError:
                result = self._result(source, mode, 'source_failure')
            except (KeyError, ValueError, TypeError):
                result = self._result(source, mode, 'version_changed')
        elif mode == 'live':
            try:
                result = self._live(source, query)
            except OSError:
                result = self._result(source, 'live', 'source_failure', issues=['capture_storage_failure'])
            if self.fallback and result['records'] is None:
                try:
                    recorded = self._recorded(source)
                except OSError:
                    recorded = self._result(source, 'recorded', 'source_failure')
                except (ValueError, KeyError, TypeError):
                    recorded = self._result(source, 'recorded', 'version_changed')
                # Never broaden a requested PNU to the entire reference snapshot.
                if source == 'parcels':
                    if recorded['records'] is not None:
                        recorded['records'] = [r for r in recorded['records']
                                               if r['pnu']['value'] == query.get('pnu')]
                        if not recorded['records']:
                            recorded.update(state='missing_fields', records=None,
                                            issues=['no_cached_match; source result unknown'])
                    recorded.pop('lookups', None)
                    recorded.pop('total_count', None)
                result['fallback'] = recorded
        elif source == 'sites':
            result = self._sites('mock')
        else:
            result = self._result(source, 'mock', 'unsupported')
        result = copy.deepcopy(result)
        result['contract_version'] = VERSION
        result['source_version'] = source_version
        result['snapshot_id'] = digest(result)
        return result
