#!/usr/bin/env python3
"""Word-align a Brenton English text with Swete's Greek.

  pip install eflomal
  python3 align_brenton_swete.py SOURCES_DIR OUT.tsv [--text USFM_DIR] [--interlinear FILE]

SOURCES_DIR holds swete_parsed.tsv and eng-Brenton_usfm (River Bible's import/sources). --text aligns another
English text with the same verse numbers instead, such as output/eng-BrentonM_usfm.

OUT.tsv: one row per English word: ref, position of the word in the verse (1-based, footnotes
excluded), the word, the linked Swete word_id(s), surface, lemma, Strong's, and link:
  both = both alignment directions agree    one = only one direction found it
  none = no Greek word (often an English helper word, or \\add text)

--interlinear writes the file River Bible imports: one line per verse, the ref, a tab, then the verse's words in
English order, each with the word_id of its Greek word. Every Greek word of a paired verse is there:
  king=52     linked          king=52?    a weaker guess (one direction only, or filled in from learned pairs)
  shall=60?   a helper word that goes with the Greek word of the word after it
  shepherd=9+ a second piece of a Greek word whose main piece is elsewhere in the verse
  -=53        a Greek word with nothing in the English, placed beside its neighbour
  thing       no Greek word
The aligner samples at random, so two runs differ slightly; the committed file is the reference.
"""
import argparse, collections, csv, glob, math, os, re, sys, unicodedata, eflomal
ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('out'); ap.add_argument('--text'); ap.add_argument('--interlinear')
args = ap.parse_args(); SRC, OUT = args.src, args.out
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
    for f in sorted(glob.glob(os.path.join(args.text or os.path.join(SRC, 'eng-Brenton_usfm'), '*.usfm'))):
        b = re.match(r'(?:\d+-)?([A-Z0-9]{3})', os.path.basename(f))[1]; c = v = None; V = collections.OrderedDict()
        for p in re.split(r'(\\c \S+|\\v \S+)', open(f, encoding='utf-8-sig').read()):
            if p.startswith('\\c '): c, v = p[3:], None
            elif p.startswith('\\v '): v = p[3:]
            elif c and v: V[c, v] = V.get((c, v), '')+p
        for (c, v), t in V.items():
            t = re.sub(r'\\f .*?\\f\*|\\x .*?\\x\*|\\(?:s\d?|ms\d?|r|qa) [^\n]*', '', t, flags=re.S); t = re.sub(r'\\z[a-z-]+\\\*|\\\+?[a-z]+\d*\*?', ' ', t)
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
U2, moved, alone, looseE, looseG = [], [], collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
for (b, c), vs in C.items():
    g = greek(b, c); es = [{stem(w) for w in e} for _, e in vs]; gl = [[lemma(x) for x in y] for _, y in g]
    if not g: looseE[b] += [(c, v, e, x) for (v, e), x in zip(vs, es)]; continue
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
        elif di: looseE[b].append((c, *vs[i-1], es[i-1]))
        else: looseG[b].append((c, *g[j-1], gl[j-1]))
        i -= di; j -= dj
# Verses left over: Swete puts some in another chapter (Joel, Esther, Proverbs), so look through the whole book.
have = set(C); left = collections.Counter()
for b, es in looseE.items():
    gs = looseG[b]+[(c2, v, y, [lemma(x) for x in y]) for (b2, c2), vv in GC.items() if b2 == b and (b, c2) not in have for v, y in vv]
    cand = sorted(((sim(x, gl), i, j) for i, (_, _, _, x) in enumerate(es) for j, (_, _, _, gl) in enumerate(gs)), reverse=True); ui, uj = set(), set()
    for q, i, j in cand:
        if q < .3: break
        if i in ui or j in uj: continue
        ui.add(i); uj.add(j); c, v, e, _ = es[i]; c2, v2, y, _ = gs[j]
        U2.append((unit(b, c, v, e), y)); moved.append(f'{b} {c}:{v} = Swete {c2}:{v2}')
    alone[b] += len(es)-len(ui)
    left[b] += sum(len(y) for j, (_, _, y, _) in enumerate(gs) if j not in uj)
print(sum(len({x[0] for x in e}) for e, _ in U2), 'Brenton verses paired;', len(moved), 'needed renumbering or merging;', sum(alone.values()), 'have no Greek match:', dict(alone.most_common(12)))
print('Swete words in verses Brenton lacks:', sum(left.values()), dict(left.most_common(8)))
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

# ---- the interlinear file ----
HELP_V = set("shall will should would may might can could must have has had do does did am is are was were be been being to let he she it they we you i who that".split())
HELP_N = set("a an the of to for by with in from on at".split())
FUNC = HELP_V | HELP_N | set("and but or nor so as his her its their our your my him them me us this these those there which whom if not".split())
def place(e, g, a, b, learned):
    """[(english index or None, greek index or None, mark)] in reading order for one verse pair."""
    link, weak = {}, set(); both = a & b; words = [x[2].lower() for x in e]; near = len(g)/max(1, len(e))
    prob = lambda i, j: learned[lemma(g[j])].get(stem(e[i][2]), 0)
    for i in range(len(e)):
        js = [j for p, j in both if p == i]
        if js: link[i] = max(js, key=lambda j: (prob(i, j), -abs(j-i*near)))
    used = set(link.values())
    # one-directional links: not a helper word tied to a Greek word that already has its English
    for i in range(len(e)):
        if i in link: continue
        js = [j for p, j in a | b if p == i and (j not in used or words[i] not in FUNC)]
        if js: link[i] = max(js, key=lambda j: (j not in used, prob(i, j))); weak.add(i)
    used = set(link.values())
    # Greek and English words still free: pair them when they usually go together
    free = sorted(((prob(i, j)-abs(i*near-j)/60, i, j) for j in range(len(g)) if j not in used for i in range(len(e))
                   if (i not in link or i in weak and list(link.values()).count(link[i]) > 1) and prob(i, j) >= .04), reverse=True)
    took = set()
    for q, i, j in free:
        if q <= 0 or i in took or j in used: continue
        if i in link and list(link.values()).count(link[i]) < 2: continue
        link[i] = j; weak.add(i); took.add(i); used.add(j)
    main = dict(link)
    # helper words go with the word after them: "he will bring" -> one Greek verb, "of David" -> one Greek name
    for i in range(len(e)-2, -1, -1):
        if i in link or i+1 not in link or e[i][0] != e[i+1][0]: continue
        pos = g[link[i+1]]['pos'][:1]
        if words[i] in (HELP_V if pos == 'V' else HELP_N): link[i] = link[i+1]; weak.add(i)
    # one run of each Greek word is its main piece; other runs are marked +
    runs = collections.defaultdict(list)
    for i in sorted(link):
        r = runs[link[i]]
        if r and r[-1][-1] == i-1: r[-1].append(i)
        else: r.append([i])
    extra = set()
    for j, r in runs.items():
        if len(r) > 1:
            best = max(r, key=lambda x: max(((i in main and i not in weak), words[i] not in FUNC, prob(i, j)) for i in x))
            extra |= {i for x in r if x is not best for i in x}
    first = {j: min(i for x in r for i in x if i not in extra) for j, r in runs.items()}
    last = {j: max(i for x in r for i in x if i not in extra) for j, r in runs.items()}
    # Greek words with no English: an article goes in front of the next word, anything else after the one before
    before, after, held = collections.defaultdict(list), collections.defaultdict(list), []
    for j in range(len(g)):
        if j in first: continue
        nx = next((k for k in range(j+1, len(g)) if k in first), None); pv = next((k for k in range(j-1, -1, -1) if k in first), None)
        if nx is not None and (lemma(g[j]) == 'ὁ' or pv is None): before[first[nx]].append(j)
        elif pv is not None: after[last[pv]].append(j)
        else: held.append(j)
    out = [(None, j, '') for j in held]
    for i in range(len(e)):
        out += [(None, j, '') for j in before[i]]
        out.append((i, link.get(i), ('?' if i in weak else '')+('+' if i in extra else '')))
        out += [(None, j, '') for j in after[i]]
    return out

if args.interlinear:
    seen = collections.defaultdict(collections.Counter)
    for (e, g), a, b in zip(U2, F, B):
        for i, j in a & b: seen[lemma(g[j])][stem(e[i][2])] += 1
    learned = {x: {w: k/sum(t.values()) for w, k in t.items() if k > 1} for x, t in seen.items()}; learned = collections.defaultdict(dict, learned)
    lines = {}; n = collections.Counter()
    for (e, g), a, b in zip(U2, F, B):
        rows = place(e, g, a, b, learned); ref = e[0][0]; n['greek'] += len(g); n['english'] += len(e)
        assert {j for _, j, _ in rows if j is not None} == set(range(len(g)))
        for i, j, mark in rows:
            if i is not None: ref = e[i][0]
            word = '-' if i is None else e[i][2]
            lines.setdefault(ref, []).append(word if j is None else f"{word}={g[j]['word_id']}{mark}")
            n['dot' if i is None else 'no greek' if j is None else 'weak' if mark[:1] == '?' else 'strong'] += 1
    for (b, c), vs in C.items():                       # verses with no Greek at all
        for v, e in vs: lines.setdefault(f'{b} {c}:{v}', e)
    with open(args.interlinear, 'w', encoding='utf-8') as h:
        for (b, c), vs in C.items():
            for v, e in vs: r = f'{b} {c}:{v}'; h.write(r+'\t'+' '.join(lines[r])+'\n')
    print('interlinear:', dict(n))
