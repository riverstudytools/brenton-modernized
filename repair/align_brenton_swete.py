#!/usr/bin/env python3
"""Word-align the original Brenton English with Swete's Greek.

  pip install eflomal
  python3 align_brenton_swete.py SOURCES_DIR OUT.tsv

One row per English word: ref, position of the word in the verse (1-based, footnotes
excluded), the word, the linked Swete word_id(s), surface, lemma, Strong's, and link:
  both = both alignment directions agree    one = only one direction found it
  none = no Greek word (often an English helper word, or \\add text)
"""
import collections, csv, glob, math, os, re, sys, unicodedata, eflomal
SRC, OUT = sys.argv[1], sys.argv[2]
BK = dict(x.split(':') for x in '''Psa:PSA Gen:GEN Eze:EZK Jer:JER Isa:ISA Num:NUM Exo:EXO Deu:DEU Lev:LEV Sir:SIR Jdg:JDG Jos:JOS
Job:JOB Pro:PRO Jdt:JDT Neh:NEH Wis:WIS Est:ESG Tob:TOB Ezr:EZR Zec:ZEC Ecc:ECC Hos:HOS Amo:AMO Bar:BAR Lam:LAM Mic:MIC Rut:RUT
Sol:SNG Joe:JOL Mal:MAL Epj:LJE Zep:ZEP Hab:HAB Jon:JON Hag:HAG Nah:NAM Oba:OBA Dat:DAN Sut:SUS Bet:BEL'''.split())
#   Dat/Sut/Bet: Theodotion's Daniel, the version Brenton translated (not Dan/Sus/Bel, the Old Greek)
IRR = {}
for row in '''smite smote smitten smiting|slay slew slain|speak spake spoke spoken|say said saith|go went gone|come came|give gave given|take took taken
make made|bring brought|keep kept|know knew known|see saw seen|hear heard|do did done doth|have hath had hast|bear bare bore born|beget begat begotten
beseech besought|swear sware sworn|eat ate eaten|brother brethren|child children|man men|thy thine|rend rent|hold held|stand stood|send sent|find found
leave left|fall fell fallen|flee fled|sit sat|weep wept|seek sought|dwell dwelt|build built|bid bade bidden|forsake forsook forsaken|arise arose arisen
rise rose risen|foot feet|shew shewed shewn show'''.replace('\n','|').split('|'):
    h, *t = row.split(); IRR.update({w: h for w in t})
FIX = {'πιοέω':'ποιέω'}
def lemma(r):
    l = unicodedata.normalize('NFC', r['lemma'] or r['surface'].lower()).rstrip('?')
    return re.sub(r'\+\+| ', '_', FIX.get(l, l))
def stem(w):
    w = re.sub(r"'s?$", '', w.lower().replace('’', "'"))
    if w in IRR: return IRR[w]
    for a, b in (('ieth','y'),('ies','y'),('ied','y'),('eth',''),('edst',''),('ing',''),('ed',''),('es',''),('s','')):
        if w.endswith(a) and len(w)-len(a) >= 3 and not w.endswith('ss') and w not in ('thing','king','always','this','thus','speed','heed','seed','need'):
            w = w[:-len(a)]+b; break
    if len(w) > 4 and w[-1] == w[-2] and w[-1] not in 'lsz': w = w[:-1]
    return w[:-1] if w.endswith('e') and len(w) > 4 else w

G = collections.defaultdict(list)
for r in csv.DictReader(open(os.path.join(SRC, 'swete_parsed.tsv'), encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
    m = re.match(r'^(.+)\.(\d+):(\d+)$', r['ref'] or '')
    if m:
        b = BK.get(m[1]) or (m[1].upper() if m[1][0].isdigit() else None)
        if b: G[b, m[2], m[3]].append(r)
def english():
    """{(book, chapter): [(verse, words)]} in file order, notes and tags removed."""
    C = collections.OrderedDict()
    for f in sorted(glob.glob(os.path.join(SRC, 'eng-Brenton_usfm', '*.usfm'))):
        b = re.search(r'\d+-([A-Z0-9]{3})', f)[1]; c = v = None; V = collections.OrderedDict()
        for p in re.split(r'(\\c \S+|\\v \S+)', open(f, encoding='utf-8-sig').read()):
            if p.startswith('\\c '): c, v = p[3:], None
            elif p.startswith('\\v '): v = p[3:]
            elif c and v: V[c, v] = V.get((c, v), '')+p
        for (c, v), t in V.items():
            t = re.sub(r'\\f .*?\\f\*|\\x .*?\\x\*', '', t, flags=re.S); t = re.sub(r'\\\+?[a-z]+\d*\*?', ' ', t)
            e = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)*", t)
            if e: C.setdefault((b, c), []).append((v, e))
    return C

def eflo(units, samplers=3):
    with open('/tmp/_s','w') as s, open('/tmp/_t','w') as t:
        for e, g in units: s.write(' '.join(stem(x[2]) for x in e)+'\n'); t.write(' '.join(lemma(x) for x in g)+'\n')
    with open('/tmp/_s') as s, open('/tmp/_t') as t:
        eflomal.Aligner(model=3, n_samplers=samplers).align(s, t, links_filename_fwd='/tmp/_f', links_filename_rev='/tmp/_r')
    P = lambda f: [{tuple(map(int, l.split('-'))) for l in x.split()} for x in open(f)]
    return P('/tmp/_f'), P('/tmp/_r')

C = english(); GC = collections.defaultdict(list)
for (b, c, v), g in G.items(): GC[b, c].append((v, g))
def greek(b, c): return GC.get((b, c)) or (GC.get(('NEH', str(int(c)-10))) if b == 'EZR' and int(c) > 10 else None) or []
def unit(b, c, v, e): return [(f'{b} {c}:{v}', i+1, x) for i, x in enumerate(e)]

# pass 1: trust the verse numbers, learn which words go together
U = []
for (b, c), vs in C.items():
    g = dict(greek(b, c)); U += [(unit(b, c, v, e), g[v]) for v, e in vs if v in g]
F, B = eflo(U); T = collections.defaultdict(collections.Counter); N = collections.Counter()
for (e, g), a, z in zip(U, F, B):
    for i, j in a & z: T[lemma(g[j])][stem(e[i][2])] += 1
    for x in {lemma(y) for y in g}: N[x] += 1
idf = {x: max(0, math.log(len(U)/n/8)) for x, n in N.items()}      # ignore very common Greek words
pair = {x: {w for w, k in t.items() if k >= max(1, .04*sum(t.values()))} for x, t in T.items()}

# pass 2: in each chapter pair verses by content (1-1, 1-2, 2-1, 1-0, 0-1), then align words again
def sim(es, gl):
    tot = hit = 0
    for x in gl:
        w = idf.get(x, 3); tot += w
        if pair.get(x) and pair[x] & es: hit += w
    return hit/(tot+3)
U2, moved, alone = [], [], collections.Counter()
for (b, c), vs in C.items():
    g = greek(b, c); es = [{stem(w) for w in e} for _, e in vs]; gl = [[lemma(x) for x in y] for _, y in g]
    if not g: alone[b] += len(vs); continue
    I, J = len(vs), len(g); best = {(0, 0): (0, None)}
    for i in range(I+1):
        for j in range(J+1):
            for di, dj in ((1,1),(1,2),(2,1),(1,0),(0,1)):
                p = best.get((i-di, j-dj)) if i >= di and j >= dj else None
                if not p: continue
                k = 0
                if di and dj:
                    q = sim(set().union(*es[i-di:i]), sum(gl[j-dj:j], [])); n_ = sum(map(len, gl[j-dj:j]))**.5
                    same = (di, dj) == (1, 1) and vs[i-1][0] == g[j-1][0]
                    k = (q-.12+(.10 if same else 0)-(.12 if di+dj > 2 else 0))*n_
                if (i, j) not in best or p[0]+k > best[i, j][0]: best[i, j] = (p[0]+k, (di, dj))
    i, j = I, J
    while i or j:
        di, dj = best[i, j][1]
        if di and dj:
            e = sum((unit(b, c, v, w) for v, w in vs[i-di:i]), []); y = sum((h for _, h in g[j-dj:j]), [])
            U2.append((e, y))
            a, z = [v for v, _ in vs[i-di:i]], [v for v, _ in g[j-dj:j]]
            if a != z: moved.append(f'{b} {c}: Brenton {"+".join(a)} = Swete {"+".join(z)}')
        elif di: alone[b] += 1
        i -= di; j -= dj
print(sum(len({x[0] for x in e}) for e, _ in U2), 'Brenton verses paired;', len(moved), 'needed renumbering or merging;', sum(alone.values()), 'have no Greek match:', dict(alone.most_common(12)))
open(OUT+'.verses.txt', 'w').write('\n'.join(moved)+'\n')
F, B = eflo(U2, 5)
n = collections.Counter(); order = {(b, c): k for k, (b, c) in enumerate(C)}
with open(OUT, 'w', encoding='utf-8', newline='') as h:
    w = csv.writer(h, delimiter='\t', lineterminator='\n'); w.writerow('ref pos english link word_ids greek lemma strongs verse_check'.split()); out = []
    for (e, g), a, b in zip(U2, F, B):
        both = a & b; ok = .7 < len(e)/len(g) < 2.6
        for i, (ref, pos, x) in enumerate(e):
            j, k = sorted(q for p, q in both if p == i), 'both'
            if not j: j, k = sorted(q for p, q in a | b if p == i)[:1], 'one'
            if not j: k = 'none'
            n[k] += 1; gs = [g[y] for y in j]; bk, cv = ref.split(); 
            out.append((order[bk, cv.split(':')[0]], [ref, pos, x, k, ' '.join(y['word_id'] for y in gs), ' '.join(y['surface'] for y in gs),
                        ' '.join(lemma(y) for y in gs), ' '.join(y['strongs'] for y in gs), '' if ok else 'length mismatch']))
    vk = lambda r: (r[0], int(re.match(r'\d*', r[1][0].split(':')[1])[0] or 0), r[1][0], r[1][1])
    w.writerows(r for _, r in sorted(out, key=vk))
print({k: f'{v} ({v/sum(n.values()):.0%})' for k, v in n.items()})
