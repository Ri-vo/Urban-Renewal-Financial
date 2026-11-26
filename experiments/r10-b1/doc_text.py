"""DART 공시 원문(XML/HTML)을 줄 단위 텍스트로 바꾼다. 표의 한 행은 ' | '로 이은 한 줄이 된다.

결정적 함수라 오프라인 시험 대상이다. 원문 위치(locator)는 '<파일명>#L<줄번호>' 로 표기한다.
"""
import html
import re
from html.parser import HTMLParser

ROW_TAGS = {'tr'}
CELL_TAGS = {'td', 'th', 'te', 'tu'}  # DART dsd XML은 TE/TU 셀 태그를 쓴다
BREAK_TAGS = {'p', 'br', 'title', 'table', 'div', 'section-1', 'section-2', 'section-3', 'li', 'h1', 'h2', 'h3'}


class _Lines(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines, self.buf, self.row, self.cell, self.in_row = [], [], [], [], False

    def _flush_text(self):
        text = re.sub(r'\s+', ' ', ''.join(self.buf)).strip()
        self.buf = []
        if text:
            self.lines.append(text)

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in ROW_TAGS:
            self._flush_text()
            self.in_row, self.row = True, []
        elif tag in CELL_TAGS and self.in_row:
            self.cell = []
        elif tag in BREAK_TAGS and not self.in_row:
            self._flush_text()

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in CELL_TAGS and self.in_row:
            self.row.append(re.sub(r'\s+', ' ', ''.join(self.cell)).strip())
            self.cell = []
        elif tag in ROW_TAGS and self.in_row:
            if any(self.row):
                self.lines.append(' | '.join(self.row))
            self.in_row, self.row = False, []
        elif tag in BREAK_TAGS and not self.in_row:
            self._flush_text()

    def handle_data(self, data):
        if self.in_row:
            self.cell.append(data)
        else:
            self.buf.append(data)


def to_lines(markup):
    parser = _Lines()
    parser.feed(markup)
    parser.close()
    parser._flush_text()
    return [html.unescape(line) for line in parser.lines]


def find(lines, pattern, context=0):
    """pattern(정규식)이 맞는 줄 번호(1부터)와 앞뒤 context 줄을 돌려준다."""
    rx = re.compile(pattern)
    hits = []
    for i, line in enumerate(lines):
        if rx.search(line):
            lo, hi = max(0, i - context), min(len(lines), i + context + 1)
            hits.append((i + 1, lines[lo:hi]))
    return hits
