"""Prepare a private candidate text packet from an official L16/L17 PDF or HWP.

Reuse existing extractors; no download, OCR, table parser, DB write or approval.
The operator supplies and reviews document identity, edition, dates and source URL.
"""
import argparse
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path


def prepare(path, metadata):
    law = metadata['law_id']
    if law not in ('L16', 'L17'):
        raise ValueError('unsupported_municipal_document')
    raw = path.read_bytes()
    fmt = path.suffix.lower()
    if fmt == '.pdf':
        from io import BytesIO
        from pypdf import PdfReader
        texts = [page.extract_text() or '' for page in PdfReader(BytesIO(raw)).pages]
    elif fmt == '.hwp':
        # Existing HWP v5 extractor reads all body sections without executing macros.
        extractor = import_module('urban-renewal-data.scripts.extract_hwp_text')
        texts = extractor.extract(path).splitlines()
        if path.read_bytes() != raw:
            raise ValueError('source_changed_during_extraction')
    else:
        raise ValueError('unsupported_document_format')
    if not any(text.strip() for text in texts):
        raise ValueError('no_extractable_text_manual_review_required')
    return metadata | dict(contract_version='ax-legal-municipal-text-1',
        jurisdiction='서울특별시', document_type='plan' if law == 'L16' else 'seoul_notice',
        format=fmt[1:], raw_sha256=sha256(raw).hexdigest(),
        segments=[dict(index=i, text=text) for i, text in enumerate(texts, 1)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--metadata', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    packet = prepare(args.source, json.loads(args.metadata.read_bytes()))
    from services.review_ui.legal_retrieval import _municipal_rows
    # Structural check only: this does not approve an official edition or a packet.
    _municipal_rows(packet['law_id'], packet['version_id'], packet['effective_date'], packet, '0'*64)
    with args.output.open('x', encoding='utf8', newline='\n') as output:
        json.dump(packet, output, ensure_ascii=False, indent=2)
        output.write('\n')
    print('candidate packet only; verify source, edition, locators and rights before pinning')


if __name__ == '__main__':
    main()
