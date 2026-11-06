"""Inspect local source files without copying raw histories into the repository."""
import csv
import hashlib
import importlib.util
import io
import json
import zipfile
from collections import Counter
from pathlib import Path
from services.data_adapter._r3.processing.normalize import pnu

ROOT = Path(__file__).resolve().parents[2]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def history(path, target_pnus=()):
    path = Path(path)
    result = {'file_name': path.name, 'sha256': sha(path.read_bytes()),
              'source_url': 'https://www.data.go.kr/data/15045904/fileData.do',
              'provider_download_url': 'https://www.vworld.kr/dtmk/dtmk_ntads_s002.do?svcCde=NA&dsId=13',
              'exact_original_download_request': None,
              'download_request_reason': 'user_local_archive_has_no_acquisition_manifest',
              'snapshot_from_filename': '2026-11-04' if path.name == 'CH_D157_00_20261104.zip' else None,
              'scope': 'historical_changes_subset_not_current_complete_membership', 'members': []}
    with zipfile.ZipFile(path) as archive:
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            # Bounded inspection: never extract paths; refuse unexpected huge expansion.
            if entry.file_size > 100_000_000:
                raise ValueError('archive member exceeds inspection budget')
            raw = archive.read(entry)
            text = raw.decode('cp949', errors='strict')
            reader = csv.DictReader(io.StringIO(text, newline=''), strict=True)
            required = {'고유번호', '법정동코드', '대장구분코드', '토지이동사유코드', '토지이동일자', '데이터기준일자', '원천시도시군구코드'}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError('history schema drift')
            rows = list(reader)
            dates = [r['데이터기준일자'] for r in rows if r['데이터기준일자']]
            result['members'].append({'name': entry.filename, 'bytes': len(raw), 'sha256': sha(raw),
                'encoding': 'cp949', 'schema': reader.fieldnames, 'rows': len(rows),
                'malformed_rows': sum(None in r or None in r.values() for r in rows),
                'valid_pnu_syntax_rows': sum(pnu(r['고유번호']) is not None for r in rows),
                'blank_identifiers': sum(not r['고유번호'] for r in rows),
                'closed_register_identifiers': sum(len(r['고유번호']) == 19 and r['고유번호'][10] in '89' for r in rows),
                'register_code_distribution': dict(sorted(Counter(r['대장구분코드'] for r in rows).items())),
                'distinct_pnu': len({r['고유번호'] for r in rows}),
                'source_date_min': min(dates) if dates else None, 'source_date_max': max(dates) if dates else None,
                'source_date_distribution': dict(sorted(Counter(dates).items())),
                'jurisdiction_distribution': dict(sorted(Counter(r['원천시도시군구코드'] for r in rows).items())),
                'movement_reason_distribution': dict(sorted(Counter(r['토지이동사유코드'] for r in rows).items())),
                'closed_rows': sum(bool(r.get('토지이동말소일자')) for r in rows),
                'queried_sample_pnu_event_counts': {v: sum(r['고유번호'] == v for r in rows) for v in target_pnus},
                'split_merge_link_resolution': 'not_validated_free_text_is_not_complete_lineage'})
    return result


def catalog(path):
    spec = importlib.util.spec_from_file_location('r6_reuse', ROOT / 'experiments/r6-nationwide-catalog/validate.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    raw = Path(path).read_bytes()
    canonical = ROOT / 'experiments/r6-nationwide-catalog/raw/molit.csv'
    records, failures = module.parse(raw)
    return {'file_name': Path(path).name, 'sha256': sha(raw), 'bytes': len(raw),
            'source_url': 'https://www.data.go.kr/data/15160169/fileData.do',
            'as_of': '2026-05-18', 'encoding': 'cp949', 'rows': len(records), 'failures': failures,
            'identical_to_r6': sha(raw) == sha(canonical.read_bytes()), 'fresh_download_needed': False,
            'canonical_manifest': 'experiments/r6-nationwide-catalog/source_manifest.json',
            'parser_reused': 'R6 validate.parse (no copied implementation)'}
