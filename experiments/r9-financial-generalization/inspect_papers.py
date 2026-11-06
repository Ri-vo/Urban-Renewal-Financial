"""Local-only full-text extraction for the four originals; not empirical data."""
import json
from pathlib import Path
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent


def main():
    summary = []
    for f in sorted((ROOT / 'local').glob('*.pdf')):
        pdf = PdfReader(f)
        folder = ROOT / 'local' / f.stem
        folder.mkdir(exist_ok=True)
        for i, page in enumerate(pdf.pages, 1):
            (folder / f'p{i:03}.txt').write_text(page.extract_text(), encoding='utf-8')
        summary.append({'file': f.name, 'pages': len(pdf.pages)})
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
