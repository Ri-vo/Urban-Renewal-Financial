"""Source-configured, offline regional field normalization; no product or DB writes."""
from __future__ import annotations
import csv
import fnmatch
import hashlib
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from domain.korean_identifiers import canonical_text

VERSION = 'regional-normalization-v1'
MISSING = {'', '-', '미정', '미상', '해당없음', '없음', 'n/a', 'null'}
FIELDS = ('area_m2', 'bcr_percent', 'far_percent', 'households')


def serial(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def digest_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def numeric(value: Any, spec: dict, number_format: str | None = None) -> dict:
    if spec.get('kind') not in {'number', 'integer', 'percent_excel'}:
        raise ValueError('unsupported numeric kind')
    raw = serial(value)
    result = {'value': None, 'raw': raw, 'status': 'missing', 'unit': spec.get('unit'),
              'semantic': spec.get('semantic'), 'unit_basis': spec.get('unit_basis', 'configured_source_header_or_format'), 'compatibility': spec.get('compatibility', 'unverified_for_product'),
              'source_column': spec.get('column'), 'source_number_format': number_format}
    if value is None or (isinstance(value, str) and value.strip().casefold() in MISSING):
        return result
    if isinstance(value, bool):
        result['status'] = 'ambiguous'; return result
    text = str(value).strip().replace(',', '')
    if not re.fullmatch(r'[+-]?\d+(?:\.\d+)?\s*%?', text):
        result['status'] = 'ambiguous'; return result
    explicit_percent = text.endswith('%')
    try:
        n = Decimal(text.rstrip('%').strip())
    except InvalidOperation:
        result['status'] = 'ambiguous'; return result
    if not n.is_finite() or n < 0:
        result['status'] = 'ambiguous'; return result
    if spec['kind'] == 'percent_excel' and not explicit_percent:
        if isinstance(value, (int, float)) and number_format and '%' in number_format:
            n *= 100
        else:
            result['status'] = 'ambiguous'; result['reason'] = 'percent_unit_not_explicit'; return result
    if spec['kind'] == 'integer' and n != n.to_integral_value():
        result['status'] = 'ambiguous'; result['reason'] = 'fractional_count'; return result
    result['value'] = format(n, 'f')
    result['status'] = 'explicit_zero' if n == 0 else 'observed'
    if result['status'] == 'explicit_zero':
        result['reason'] = 'source_reports_zero_meaning_not_independently_verified'
    return result


def unavailable() -> dict:
    return {'value': None, 'raw': None, 'status': 'not_provided', 'unit': None,
            'semantic': None, 'compatibility': 'unsupported', 'source_column': None,
            'source_number_format': None}


class SourceReader:
    """Configured structured files; retains original mapped cells and formats."""
    def __init__(self, root: Path, specs: dict, provenance: dict | None = None):
        self.root, self.specs = root, specs
        self.provenance = provenance or {}
        self.cache: dict[str, Any] = {}
        self.hashes: dict[str, str] = {}

    def spec(self, source: str) -> dict:
        matches = [name for name in self.specs if fnmatch.fnmatchcase(source, name)]
        if len(matches) != 1:
            raise ValueError(f'unsupported or ambiguous source {source}')
        return self.specs[matches[0]]

    def path(self, source: str, spec: dict) -> Path:
        if spec['format'] == 'json' and 'path_prefix' in spec:
            if Path(source).name != source:
                raise ValueError('invalid source filename')
            return self.root / spec['path_prefix'] / source
        return self.root / spec['path']

    def read(self, source: str, locator: str, expected_hash: str) -> tuple[dict, dict, str]:
        spec = self.spec(source); path = self.path(source, spec)
        if source not in self.hashes:
            self.hashes[source] = digest_file(path)
        if self.hashes[source] != expected_hash:
            raise ValueError(f'source digest mismatch: {source}')
        if source not in self.cache:
            if spec['format'] == 'xlsx':
                book = load_workbook(path, read_only=True, data_only=True)
                if spec['sheet'] not in book.sheetnames: raise ValueError(f'missing worksheet: {source}')
                sheet = book[spec['sheet']]
                self.cache[source] = {str(i): {str(j): {'value': serial(c.value), 'format': c.number_format}
                    for j, c in enumerate(row, 1)}
                    for i, row in enumerate(sheet.iter_rows(max_col=spec['columns']), 1)}
                book.close()
            elif spec['format'] == 'csv':
                with path.open(encoding=spec['encoding'], newline='') as stream:
                    reader = csv.DictReader(stream)
                    self.cache[source] = {str(i): {str(k).strip(): {'value': serial(v), 'format': None}
                        for k, v in row.items() if k is not None}
                        for i, row in enumerate(reader, 2) if any(str(v or '').strip() for v in row.values())}
            elif spec['format'] == 'json':
                pairs = list(iter_structured(path, spec))
                self.cache[source] = dict(pairs)
                if len(self.cache[source]) != len(pairs): raise ValueError(f'duplicate source record ID: {source}')
            else: raise ValueError('unsupported format')
        row_key = locator.rsplit(':', 1)[-1] if spec['format'] == 'xlsx' else locator
        try: raw = self.cache[source][row_key]
        except KeyError: raise ValueError(f'missing source row {source}:{locator}') from None
        return spec, raw, str(path.relative_to(self.root)).replace('\\', '/')


def normalize_fields(raw: dict, mappings: dict) -> dict:
    """Normalize configured cells independently of any catalog or location ledger."""
    vals = {key: unavailable() for key in FIELDS}
    for field, mapping in mappings.items():
        if field not in vals: raise ValueError(f'unknown field: {field}')
        key = str(mapping['column'])
        if key not in raw:
            vals[field] = {**unavailable(), 'status': 'schema_missing', 'source_column': mapping['column'],
                           'unit': mapping.get('unit'), 'semantic': mapping.get('semantic')}
        else:
            cell = raw[key]
            vals[field] = numeric(cell.get('value'), mapping, cell.get('format'))
    return vals


def iter_structured(path: Path, spec: dict):
    """Yield source rows from configurable CSV, XLSX or JSON without a catalog join.

    XLSX columns are one-based. JSON may be an object or a nested array selected
    by ``records_path``. Values and Excel cell formats remain available to mappings.
    """
    kind = spec['format']
    if kind == 'csv':
        with path.open(encoding=spec.get('encoding', 'utf-8-sig'), newline='') as stream:
            for index, row in enumerate(csv.DictReader(stream), 2):
                if any(str(v or '').strip() for v in row.values()):
                    yield str(index), {str(k).strip(): {'value': serial(v), 'format': None}
                                       for k, v in row.items() if k is not None}
    elif kind == 'xlsx':
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            sheet = book[spec['sheet']]
            for index, row in enumerate(sheet.iter_rows(min_row=spec.get('min_row', 1),
                    max_col=spec['columns']), spec.get('min_row', 1)):
                yield str(index), {str(i): {'value': serial(cell.value), 'format': cell.number_format}
                                   for i, cell in enumerate(row, 1)}
        finally:
            book.close()
    elif kind == 'json':
        with path.open(encoding=spec.get('encoding', 'utf8')) as stream: items = json.load(stream)
        for key in spec.get('records_path', []): items = items[key]
        if isinstance(items, dict): items = [items]
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise ValueError('JSON records must be objects')
        for index, item in enumerate(items):
            key = str(item.get(spec.get('record_id', ''), index))
            yield key, {str(k): {'value': serial(v), 'format': None} for k, v in item.items()}
    else:
        raise ValueError('unsupported structured format')


def normalize_mapped_row(raw: dict, mapping: dict, provenance: dict) -> dict:
    """Normalize a new structured row using mappings, without frozen catalog IDs.

    No source-specific identity matching, location recovery or product adoption occurs.
    """
    values = {}
    for name, column in mapping.get('text_fields', {}).items():
        item = raw.get(str(column), {})
        value = item.get('value')
        values[name] = {'value': canonical_text(str(value)) if value is not None else None,
                        'raw': value, 'source_column': column}
    return {'normalization_version': VERSION, 'source': provenance,
            'text_fields': values, 'fields': normalize_fields(raw, mapping.get('fields', {})),
            'raw_source': raw, 'identity_verification': 'unverified'}


def normalize_record(entry: dict, reader: SourceReader) -> dict:
    base = entry['baseline']; source = base['source']; locator = base['locator']
    parts = base['id'].split(':', 3)
    if len(parts) != 4 or parts[0] != 'regional' or parts[1] != source:
        raise ValueError('invalid frozen identity')
    spec, raw, source_path = reader.read(source, locator, parts[2])
    mapped = normalize_mapped_row(raw, spec, {})
    vals = mapped['fields']
    source_text = mapped['text_fields']
    if source_text.get('project_name', {}).get('value') != canonical_text(base.get('name')):
        raise ValueError(f'source project name drift: {source}:{locator}')
    position = base.get('location') or (entry.get('new_recovery') or {}).get('location')
    position_evidence = {'status': 'confirmed_representative' if position else 'unresolved',
                         'location': position,
                         'recovery_evidence': entry.get('new_recovery'),
                         'baseline_location_status': base.get('location_status'),
                         'research_record_ref': 'experiments/regional-catalog-trials/residual-recovery/outputs/population-ledger.json',
                         'method': ((entry.get('new_recovery') or {}).get('method') or base.get('location_status')),
                         'limitations': ['representative parcel only; project boundary and site membership unverified']}
    source_id = base.get('official_id') or None
    source_url = spec.get('source_url') or spec['source_url_template'].format(source_id=source_id)
    return {'normalization_version': VERSION, 'record_id': base['id'],
            'identity': {'project_name': canonical_text(base.get('name')),
                'province': base['region'], 'district': base['district'], 'source_project_id': source_id,
                'source_id_scope': 'source_specific_not_verified_unique' if source_id else 'not_provided',
                'identity_verification': 'unverified'},
            'source': {'source_name': source, 'source_path': source_path, 'source_record': locator,
                       'source_sha256': parts[2], 'source_url': source_url,
                       'reference_date': spec.get('reference_date'),
                       'reference_date_precision': spec.get('reference_date_precision', 'day'),
                       'edition': f"{source}:{parts[2]}",
                       'retrieved_at': reader.provenance.get(source, {}).get('retrieved_at'),
                       'acquisition_or_local_mtime_utc': reader.provenance.get(source, {}).get('acquisition_or_local_mtime_utc'),
                       'provenance_manifest': reader.provenance.get(source, {}).get('manifest'),
                       'original_response_sha256': (raw.get('sha256_response') or {}).get('value')},
            'address': {'raw': base.get('address'), 'normalized_lot': base.get('normalized_lot'),
                        'secondary': (base.get('extra') or {}).get('leadBunji'),
                        'location': position_evidence},
            'development': {'type_raw': base.get('kind'), 'stage_raw': base.get('stage'),
                            'stage_semantic': 'derived_latest_recorded_milestone_not_official_current_stage'
                            if source == 'gangwon.xlsx' else 'source_reported',
                            'stage_evidence': 'original_workbook_AT' if source == 'daegu.xlsx' else None},
            'fields': vals, 'source_text_fields': source_text, 'raw_source': raw,
            'usage': {'automatic_finance_input': False, 'legal_verdict': 'needs_expert',
                      'note': 'source observations require identity, scope, date and user review'}}
