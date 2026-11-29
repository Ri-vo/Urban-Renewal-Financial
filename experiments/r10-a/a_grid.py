"""공시 원문(XML/HTML) → (줄 목록, 표 격자). 결정적, 오프라인 시험 대상.

- 줄 목록은 R10-B1 `doc_text.to_lines` 와 **같다**(같은 파서를 상속하고 표 정보만 덧붙인다). 그래서 위치 표기
  `<파일>#L<줄>` 이 앞 작업 정답표와 그대로 맞는다(시험 `test_lines_identical_to_b1`).
- 표 격자: TE/TD/TH/TU 칸의 COLSPAN·ROWSPAN 을 펼쳐 직사각형 격자로 만든다. 병합된 자리에는 원래 칸의 글자를
  그대로 채우고 origin=False 로 표시한다. ENG 속성(금감원 XBRL 표준 라벨)을 칸마다 보존한다.
- 행마다 to_lines 줄 번호(비어 있는 행은 None)를 붙인다.
"""
import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r10-b1'))
import doc_text  # noqa: E402  (R10-B1 고정본)

CELL_TAGS = doc_text.CELL_TAGS


def _span(attrs, name):
    try:
        return max(1, int(attrs.get(name) or 1))
    except ValueError:
        return 1


class _GridLines(doc_text._Lines):
    def __init__(self):
        super().__init__()
        self.tables, self._stack, self._row_meta, self._cell_meta = [], [], None, None

    def handle_starttag(self, tag, attrs):
        low = tag.lower()
        if low == 'table':
            # 부모(_Lines)가 먼저 남은 글자를 줄로 내보내도록 super 를 먼저 부른다
            super().handle_starttag(tag, attrs)
            self._stack.append({'rows': [], 'start_line': len(self.lines) + 1, 'index': None})
            return
        super().handle_starttag(tag, attrs)
        if low in doc_text.ROW_TAGS and self.in_row:
            self._row_meta = []
        elif low in CELL_TAGS and self.in_row:
            a = {k.lower(): v for k, v in attrs}
            self._cell_meta = {'tag': low, 'colspan': _span(a, 'colspan'), 'rowspan': _span(a, 'rowspan'),
                               'eng': (a.get('eng') or '').strip()}

    def handle_endtag(self, tag):
        low = tag.lower()
        if low in CELL_TAGS and self.in_row:
            super().handle_endtag(tag)
            meta = self._cell_meta or {'tag': low, 'colspan': 1, 'rowspan': 1, 'eng': ''}
            meta['text'] = html.unescape(self.row[-1])
            if self._row_meta is not None:
                self._row_meta.append(meta)
            self._cell_meta = None
            return
        if low in doc_text.ROW_TAGS and self.in_row:
            has_text = any(self.row)
            super().handle_endtag(tag)
            line = len(self.lines) if has_text else None
            if self._stack and self._row_meta is not None:
                self._stack[-1]['rows'].append({'cells': self._row_meta, 'line': line})
            self._row_meta = None
            return
        super().handle_endtag(tag)
        if low == 'table' and self._stack:
            tab = self._stack.pop()
            tab['index'] = len(self.tables)
            tab['end_line'] = len(self.lines)
            tab['grid'], tab['row_lines'] = expand(tab['rows'])
            del tab['rows']
            self.tables.append(tab)


def expand(rows):
    """행 목록(칸 dict) → (격자[행][열] = {'text','eng','tag','origin','cell'}, 행별 줄 번호)."""
    occupied = {}
    width = 0
    for r, row in enumerate(rows):
        c = 0
        for k, cell in enumerate(row['cells']):
            while (r, c) in occupied:
                c += 1
            for dr in range(cell['rowspan']):
                for dc in range(cell['colspan']):
                    occupied[(r + dr, c + dc)] = (cell, dr == 0 and dc == 0, (r, k))
            c += cell['colspan']
            width = max(width, c)
    grid = []
    for r in range(len(rows)):
        cols = []
        for c in range(width):
            hit = occupied.get((r, c))
            if hit is None:
                cols.append(None)
            else:
                cell, origin, cid = hit
                cols.append({'text': cell['text'], 'eng': cell['eng'], 'tag': cell['tag'], 'origin': origin, 'cell': cid})
        grid.append(cols)
    return grid, [row['line'] for row in rows]


def parse(markup):
    """→ {'lines': [...], 'tables': [...]} . lines 는 doc_text.to_lines(markup) 와 같다."""
    p = _GridLines()
    p.feed(markup)
    p.close()
    p._flush_text()
    lines = [html.unescape(x) for x in p.lines]
    return {'lines': lines, 'tables': p.tables}


def cell_text(cell):
    return '' if cell is None else re.sub(r'\s+', ' ', cell['text']).strip()
