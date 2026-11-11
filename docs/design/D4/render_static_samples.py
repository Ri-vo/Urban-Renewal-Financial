"""Optional print QA: pip install weasyprint==70.0 pymupdf pillow. Not Chrome."""
import json
from pathlib import Path
import subprocess
import tempfile
from PIL import Image, ImageDraw
import fitz
from weasyprint import HTML

HERE = Path(__file__).resolve().parent
subprocess.run(['node', str(HERE / 'build_static_samples.cjs')], check=True)
manifest = json.loads((HERE / 'samples/manifest.json').read_text())
rendered = {}
with tempfile.TemporaryDirectory() as tmp:
    for case in manifest['cases']:
        pdf = Path(tmp) / (case['name'] + '.pdf')
        HTML(filename=str(HERE / 'samples' / (case['name'] + '.html'))).write_pdf(pdf)
        doc = fitz.open(pdf)
        if len(doc) != 1:
            raise RuntimeError('Unexpected pagination: ' + case['name'])
        page = doc[0]
        blocks = page.get_text('blocks')
        bottom = min(page.rect.height, max((b[3] for b in blocks), default=0) + 25)
        pix = page.get_pixmap(matrix=fitz.Matrix(1.0, 1.0), clip=fitz.Rect(0, 0, page.rect.width, bottom))
        image = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
        rendered[case['name']] = image
        doc.close()

groups = {
    'final-atlas-widths.png': ['atlas-normal-1440', 'atlas-normal-768', 'atlas-normal-390', 'atlas-detail-390'],
    'final-screen-widths.png': ['screen-normal-1440', 'screen-normal-768', 'screen-normal-390'],
    'final-screen-states.png': ['screen-loading-390', 'screen-error-390', 'screen-empty-390', 'screen-stale-390', 'screen-unknown-390', 'screen-zero-390'],
}
for filename, names in groups.items():
    canvas = Image.new('RGB', (350 * len(names), 880), '#e2e8f0')
    draw = ImageDraw.Draw(canvas)
    draw.text((10, 10), 'STATIC PRINT QA - not browser / keyboard / screen-reader acceptance', fill='black')
    for index, name in enumerate(names):
        im = rendered[name].copy()
        im.thumbnail((330, 790))
        draw.text((350 * index + 10, 40), name, fill='black')
        canvas.paste(im, (350 * index + 10, 70))
    canvas.quantize(colors=96).save(HERE / 'samples' / filename, optimize=True)
print('Rendered 13 static states into 3 labelled QA boards')
