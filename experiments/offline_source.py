"""Read supplied archive members without importing any acquisition code."""
import csv
import re
from pathlib import Path
from zipfile import ZipFile


DATA = Path(__file__).resolve().parents[1] / '_data'
XML_MEMBER = re.compile(r'([0-9]{14})(?:_[0-9]+)?\.xml')


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def read_source(folder, member):
    """Return decoded text and the container path; never search alternative caches."""
    xml = XML_MEMBER.fullmatch(member)
    if xml:
        path = folder / f'doc_{xml[1]}.zip'
        with ZipFile(path) as archive:
            try:
                body = archive.read(member)
            except KeyError as exc:
                raise FileNotFoundError(f'{path.name}:{member}') from exc
    elif Path(member).name == member and member.endswith(('.html', '.htm', '.txt')):
        path = folder / member
        body = path.read_bytes()
    else:
        raise ValueError(f'Unsupported source member: {member!r}')
    for encoding in ('utf-8-sig', 'cp949'):
        try:
            return body.decode(encoding), path
        except UnicodeDecodeError:
            continue
    raise ValueError(f'Unknown text encoding: {path.name}:{member}')
