"""Take quotation marks and in-verse line breaks out of a book while the repair and grammar stages
run, and put them back afterwards.

Both stages compare each verse word for word with the original Brenton, which has neither, and
their patterns expect words separated by plain spaces. Each verse is flattened (quotes removed,
each line break turned into a space), the stages edit the flat text, and the marks are put back
by aligning the old flat text with the new one character by character.
"""
import difflib
import re

SPLIT = re.compile(r'(\\c \S+|\\v \S+)')
# a line break inside a verse: newline + paragraph/poetry marker, followed by more verse text
BREAK = re.compile(r'[ \t]*\n\\(?:q\d?|p|m|pi\d?|li\d?|nb|pmo|mi|pc)[ \t]+(?=[^\s\\]|\\(?!v\b|c\b|s\d?\b|ms))')
QUOTE = re.compile('[\u201c\u201d\u2018\u2019]')
NOTE = re.compile(r'\\(f|fe|x) .*?\\\1\*', re.S)
OPENERS = '\u201c\u2018'


def _flatten(body, breaks=True, quotes=True, notes=False):
    """(flat text, [(kind, position in flat, string)])."""
    marks, out, pos = [], [], 0
    i = 0
    while i < len(body):
        n = NOTE.match(body, i) if notes else None
        if n:                                      # a footnote leads the word after it, or trails the one before
            lead = (i == 0 or body[i - 1].isspace()) and n.end() < len(body) and not body[n.end()].isspace()
            free = (i == 0 or body[i - 1].isspace()) and n.end() < len(body) and body[n.end()].isspace()
            marks.append(('F' if free else 'O' if lead else 'C', pos, n.group(0)))
            i = n.end(); continue
        m = BREAK.match(body, i) if breaks else None
        if m:
            marks.append(('B', pos, m.group(0)))
            out.append(' '); pos += 1; i = m.end(); continue
        ch = body[i]
        if quotes and QUOTE.match(ch) and not (ch == '\u2019' and 0 < i < len(body) - 1
                                    and body[i - 1].isalpha() and body[i + 1].isalpha()):
            marks.append(('O' if ch in OPENERS else 'C', pos, ch))
            i += 1; continue
        out.append(ch); pos += 1; i += 1
    return ''.join(out), marks


TOKEN = re.compile(r'\s+|[^\s]+')


def _mapper(a, b):
    """m(k, before): where the boundary before old character k lands in the new text. Texts are
    aligned word by word; inside an edited stretch, marks that lead a word (openers, breaks) go
    to its start, closers to its end."""
    ta, tb = TOKEN.findall(a), TOKEN.findall(b)
    sa, sb = [0], [0]
    for t in ta:
        sa.append(sa[-1] + len(t))
    for t in tb:
        sb.append(sb[-1] + len(t))
    lo, hi, same = [0] * (len(ta) + 1), [0] * (len(ta) + 1), {}
    for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        for k in range(i1, i2 + 1):
            if t == 'equal':
                lo[k] = hi[k] = j1 + (k - i1)
                if k < i2:
                    same[k] = j1 + (k - i1)
            elif k == i1:
                lo[k], hi[k] = j1, (j1 if i1 < i2 else j2)
            elif k == i2:
                lo[k] = hi[k] = j2
            else:
                lo[k], hi[k] = j1, j2

    def m(k, before):
        ti = next((i for i in range(len(ta)) if sa[i] <= k < sa[i + 1]), len(ta))
        if ti < len(ta) and k > sa[ti]:                # inside a token
            if ti in same:
                return sb[same[ti]] + (k - sa[ti])
            return sb[hi[ti + 1]] if not before else sb[lo[ti]]
        return sb[lo[ti] if before else hi[ti]]
    return m


def _restore(flat_old, flat_new, marks, body_old):
    if not marks:
        return flat_new
    if flat_old == flat_new:
        return body_old
    m = _mapper(flat_old, flat_new)
    placed = []                                    # (new index, order, kind, string)
    for n, (kind, pos, s) in enumerate(marks):
        if kind in 'CF':
            j = m(pos, False)
            while 0 < j <= len(flat_new) and flat_new[j - 1] == ' ':
                j -= 1                             # a closer hugs the word before it
            if kind == 'F' and j < len(flat_new) and flat_new[j] == ' ':
                j += 1                             # a note with a space on each side keeps both (\v 22 \x ...\x* And)
        else:
            j = m(pos, True)
            if kind == 'O':
                while j < len(flat_new) and flat_new[j] == ' ':
                    j += 1                         # an opener hugs the word after it
        placed.append((j, n, kind, s))
    out, last = [], 0
    for j, _, kind, s in sorted(placed):
        j = max(j, last)
        if kind == 'B':
            out.append(flat_new[last:j])
            if j < len(flat_new) and flat_new[j] == ' ':
                j += 1                             # the space stood for this break
            out.append(s)
        else:
            out.append(flat_new[last:j]); out.append(s)
        last = j
    out.append(flat_new[last:])
    return ''.join(out)


def flatten_book(text, breaks=True, quotes=True, notes=False):
    """Returns (flat text, state for restore_book)."""
    parts = SPLIT.split(text)
    state, flat = [], []
    for p in parts:
        if SPLIT.fullmatch(p):
            flat.append(p); state.append(None); continue
        f, marks = _flatten(p, breaks, quotes, notes)
        flat.append(f); state.append((p, f, marks))
    return ''.join(flat), state


def restore_book(flat_new, state):
    parts = SPLIT.split(flat_new)
    if len(parts) != len(state):
        raise ValueError('verse structure changed while flattened')
    out = []
    for p, st in zip(parts, state):
        out.append(p if st is None else _restore(st[1], p, st[2], st[0]))
    return ''.join(out)
