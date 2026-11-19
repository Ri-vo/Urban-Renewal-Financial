"""Export review CSVs from one verified, immutable designated snapshot generation."""
import argparse
import csv
from hashlib import sha256
import io
from pathlib import Path
import tempfile

from . import designated_snapshot as snapshot

NULL = r'\N'


def cell(value):
    if value is None:
        return NULL
    if value.startswith('\\'):
        return '\\' + value
    return value


def derived(root, generation, allow_mock):
    folder = root / generation
    verified = snapshot.read_generation(folder, generation, allow_mock=allow_mock)
    outputs = {}
    entries = []
    for kind, name in snapshot.FILES.items():
        meta, _ = verified[kind]
        # Read the exact serialized strings (including optional fractional seconds).
        raw = (folder / name).read_bytes()
        snapshot.require(sha256(raw).hexdigest() == meta['sha256'], 'JSON changed during export')
        rows = snapshot.decode(raw)
        stream = io.StringIO(newline='')
        writer = csv.writer(stream, lineterminator='\r\n')
        columns = snapshot.api.TABLES[kind][2]
        writer.writerow(columns)
        for row in rows:
            writer.writerow(cell(row[c]) for c in columns)
        path = Path(name).with_suffix('.csv').name
        data = stream.getvalue().encode('utf8')
        outputs[path] = data
        entries.append(dict(path=path, source_json=name, source_sha256=meta['sha256'],
                            sha256=sha256(data).hexdigest(), byte_length=len(data),
                            record_count=len(rows), source_type=meta['source_type'],
                            outcome=meta['outcome'], reason=meta['reason'],
                            missing_fields=meta['missing_fields'], retrieved_at=meta['retrieved_at']))
    outputs['csv_manifest.json'] = snapshot.encode(dict(schema_version='1.0', snapshot_id=generation,
                                                        files=entries))
    return outputs


def verify_files(directory, outputs):
    snapshot.require(directory.is_dir() and not directory.is_symlink(), 'invalid export directory')
    for name, expected in outputs.items():
        path = directory / name
        snapshot.require(path.is_file() and not path.is_symlink() and path.read_bytes() == expected,
                         'CSV export mismatch: ' + name)


def run(root, destination, *, verify=False, generation=None, allow_mock=False):
    root, destination = Path(root).resolve(), Path(destination).resolve()
    snapshot.require(not destination.is_relative_to(root), 'export outside snapshot root')
    generation = snapshot.valid_id(generation) if generation is not None else snapshot.pointer(root, 'CURRENT')
    outputs = derived(root, generation, allow_mock)
    target = destination / generation
    if verify or target.exists():
        verify_files(target, outputs)
        return target
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination) as temp:
        stage = Path(temp) / 'csv'
        stage.mkdir()
        for name, data in outputs.items():
            snapshot.write(stage / name, data)
        verify_files(stage, outputs)
        snapshot.sync_dir(stage)
        try:
            stage.rename(target)
        except OSError:
            if not target.is_dir():
                raise
            verify_files(target, outputs)
        snapshot.sync_dir(destination)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('export', 'verify'))
    parser.add_argument('snapshot_root')
    parser.add_argument('output_root')
    parser.add_argument('--generation')
    args = parser.parse_args()
    print(run(args.snapshot_root, args.output_root, verify=args.action == 'verify',
              generation=args.generation))


if __name__ == '__main__':
    main()
