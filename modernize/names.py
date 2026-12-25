"""Last step: Brenton's Greek-style names in their usual English form (Melchol -> Michal, Achaab -> Ahab).

The table is data/names.tsv. Each name is looked up in Brenton's own spelling and verse, then found in the
finished verse, whatever the rules made of it. Only the name itself is replaced, so line breaks, quotation
marks and footnotes can't move. Headings, footnotes and cross-references are not touched."""
import collections, difflib, os, re
from repair import split, where

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = collections.defaultdict(list)              # name -> [(correct name, where)], first match wins
with open(os.path.join(HERE, 'data', 'names.tsv'), encoding='utf-8') as f:
    for line in f:
        if line.strip() and line[0] != '#':
            name, new, spec = line.rstrip('\n').split('\t'); NAMES[name].append((new, spec))

# group 1: things to skip (notes, headings, markers); group 2: a word
WORD = re.compile(r"(\\(?:f|fe|x) .*?\\(?:f|fe|x)\*|\\(?:s|ms|mt|h|toc|r|qa|sr|id)\d? [^\n]*|\\\+?[a-z]+\d*\*?)"
                  r"|([^\W\d_]+(?:['\u2019-][^\W\d_]+)*)", re.S)
POSS = re.compile(r"['\u2019]s?$")
PHRASES = [(re.compile(r'\b(?:Gasion|Gesion|Gæsion)[ -]Gaber\b'), 'Ezion-geber')]


def closeness(x, y):
    return difflib.SequenceMatcher(None, x.lower(), y.lower()).ratio()


def fix_verse_names(orig, text, b, c, v):
    A = [m.group(2) for m in WORD.finditer(orig) if m.group(2)]
    if any(POSS.sub('', a) in NAMES for a in A):
        S = [m for m in WORD.finditer(text) if m.group(2)]; B = [m.group(2) for m in S]; ed = {}
        ops = difflib.SequenceMatcher(None, [a.lower() for a in A], [w.lower() for w in B], autojunk=False).get_opcodes()
        for op, i, j, x, y in ops:
            free = [q for q in range(x, y) if B[q][0].isupper()]
            for n in range(i, j):
                a = POSS.sub('', A[n])
                new = next((w for w, spec in NAMES.get(a, ()) if where(spec, b, c, v)), None)
                if not new or not A[n][0].isupper(): continue
                if op == 'equal' or j-i == y-x: q = x+n-i
                elif free: q = max(free, key=lambda q: max(closeness(a, B[q]), closeness(new, B[q])))
                else: continue
                if q in free: free.remove(q)
                if new == '-' or not B[q][0].isupper(): continue
                if '-' in B[q] and '-' not in a+new: continue            # Cades Barne is already Kadesh-barnea
                tail = POSS.search(B[q]); tail = tail.group() if tail else ''
                if len(tail) == 1 and not new.endswith('s'): tail += 's'  # Josias' -> Josiah's
                ed[q] = (new.upper() if len(B[q]) > 1 and B[q].isupper() else new)+tail
        for q in sorted(ed, reverse=True): text = text[:S[q].start()]+ed[q]+text[S[q].end():]
    for pat, rep in PHRASES: text = pat.sub(rep, text)
    return text


def name_book(original, text, b):
    """Returns (text, [(ref, before, after)]) with one entry per changed name."""
    O = collections.defaultdict(str)
    for c, v, t in split(original):
        if c: O[c, v] += re.sub(r'\\\+?w ([^|\\]*)(\|[^\\]*)?\\\+?w\*', r'\1', t)
    new, log = [], []
    for c, v, t in split(text):
        if c and v != '0' and (c, v) in O:
            u = fix_verse_names(O[c, v], t, b, c, v)
            if u != t:
                x = [m.group(2) for m in WORD.finditer(t) if m.group(2)]; y = [m.group(2) for m in WORD.finditer(u) if m.group(2)]
                for op, i, j, k, l in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
                    if op != 'equal': log.append((f'{b} {c}:{v}', ' '.join(x[i:j]), ' '.join(y[k:l])))
            t = u
        new.append(t)
    return ''.join(new), log
