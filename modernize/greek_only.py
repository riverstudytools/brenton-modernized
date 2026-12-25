"""Mark the passages that have no Hebrew behind them (last stage, after names.py).

Each passage in data/greek_only.tsv gets a pair of USFM milestones, \\zgreek-s\\* and \\zgreek-e\\*, just inside its
first and last verse. \\z... markers are USFM's own space for private use, so other programs skip them. Nothing
else in the text changes. River Bible stores the marked words with words.no_hebrew = 1.
"""
import os
import re

START, END = '\\zgreek-s\\*', '\\zgreek-e\\*'
NOTE = r'\\(?:f|fe|x)\s(?:(?!\\(?:f|fe|x)\*).)*\\(?:f|fe|x)\*'
GAP = r'(?:\s|' + NOTE + r'|\\(?!v |c )\+?[a-z]+\d*\*?)*'      # what may stand between two words
PIECE = re.compile(r'\\([cv])\s+(\S+)[ \t]*')
# line markers, headings and blank space after the last word of a verse belong to what follows
TAIL = re.compile(r'(?:\s|\\(?:s|ms|r|d|sp|qa)\d?(?=\s)[^\n]*|\\(?:p|m|pi|mi|nb|b|q|qm|qr|qc|li|pc|pmo|pm)\d?(?=\s|$))*$')
_TABLE = None


def table():
    global _TABLE
    if _TABLE is None:
        _TABLE = {}
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'greek_only.tsv'), encoding='utf-8') as f:
            for line in f:
                if line.strip() and not line.startswith('#'):
                    book, a, b, first, last, note = line.rstrip('\n').split('\t')
                    _TABLE.setdefault(book, []).append((a, b, first, last))
    return _TABLE


def verse_spans(text):
    """{'3:13a': (start, end)} of each verse's own text; 'c:0' is what stands between \\c and the first \\v."""
    marks, spans, chapter = list(PIECE.finditer(text)), {}, None
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        if m[1] == 'c':
            chapter = m[2]
        ref, start = f"{chapter}:{0 if m[1] == 'c' else m[2]}", m.end()
        if m[1] == 'c':
            lead = re.compile(r'(?:\s|\\[a-z]+\d? )*').match(text, start, end)
            start = lead.end()
        spans[ref] = (start, max(start, start + TAIL.search(text[start:end]).start()))
    return spans


def words_pattern(phrase):
    return re.compile(GAP.join(re.escape(w) for w in re.findall(r'\[|[^\s\[]+', phrase)), re.S)


def mark_book(text, book):
    edits = []
    spans = verse_spans(text) if book in table() else {}
    for a, b, first, last in table().get(book, []):
        if a not in spans or b not in spans:
            raise ValueError(f'greek_only.tsv: {book} {a}-{b} is not in the text')
        start, end = spans[a][0], spans[b][1]
        if first:
            m = words_pattern(first).search(text, start, end)
            n = m and words_pattern(last).search(text, m.start(), end)
            if not n:
                raise ValueError(f'greek_only.tsv: {book} {a}: words not found: {last if m else first}')
            opener = re.search(r'\\\+?(?:add|nd|sc|it|bd|wj|qt) $', text[:m.start()])
            start = opener.start() if opener else m.start()
            end = re.compile(r'(?:\\\+?[a-z]+\*|' + NOTE + ')*', re.S).match(text, n.end()).end()
        edits += [(start, START), (end, END)]
    for at, mark in sorted(edits, reverse=True):
        text = text[:at] + mark + text[at:]
    return text
