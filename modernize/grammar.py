#!/usr/bin/env python3
"""Stage 3 of the modernizer: grammar and spelling only, no vocabulary.

"know not" -> "do not know", "did eat" -> "ate", "is come" -> "has come", "them that" -> "those who",
"wherein" -> "in which", "if it be" -> "if it is", "let not X" -> "do not let X".
Uses data/verbs.json (base -> past, third person) and data/thereof.json (from the Swete alignment).
Footnotes, tags, headings and quotation marks are never changed. PATCH holds single-verse fixes."""
import collections, difflib, json, os, re
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
VERBS = json.load(open(os.path.join(HERE, 'verbs.json'))); THEREOF = json.load(open(os.path.join(HERE, 'thereof.json')))
PAST, THIRD = {}, {}
for b, (p, t, allp) in VERBS.items():
    THIRD.setdefault(t, b)
    for x in set(allp) | {p}:
        if x != b: PAST.setdefault(x, b)
PAST.update({'spoke':'speak','bore':'bear','slew':'slay','saw':'see','found':'find','felt':'feel','fell':'fall','left':'leave','lay':'lie','laid':'lay',
             'ground':'grind','wound':'wind','hearkened':'hearken','built':'build','dwelt':'dwell','rent':'rend','smote':'smite'})
for x in ('had','did','was','were','could','should','would','might','must','ought','upset','being'): PAST.pop(x, None)
SUBJ = 'it he she there they you we I'.split()
STOP = r'[.;:?!]'
PERSON = set("""men man sons son children women woman daughters daughter wife wives fathers father mother brothers brother priests priest servants servant kings
king prophets prophet elders captains captain strangers stranger enemies angels angel soldiers inhabitants virgins virgin maids heathen gentiles friends youths
young heirs heir judges rulers scribes scribe officers shepherds persons people adversaries nobles princes prince ruler sinners builders workmen""".split())
WHO_V = set("""is was were are has had have shall dwell dwells dwelt inhabit hate hates trust trusts fear fears seek seeks go goes went come comes came know knows hear hears call
love loves keep keeps rise walk walks walked died dies saw sees made makes makes sent sends gives serves lives escapes escaped takes smites sacrifices boasts opens offered passed passes
touches does understood feared afflicted afflict rejoice formed wrongs reproved lay fell help found heard hated belonged sat sit stood stand stands eats eat drink drinks calls ate did
bears bore brings brought took speaks spoke slew slays kills killed pursued pursue fled flee flees sleeps sleep mourn weep labours labour works worked reigned ruled rules
says said teaches taught oppresses oppress oppressed helps helped heals healed redeems redeemed delivers delivered turns turned swears swore steals curses blesses cursed blessed""".split())
NOUNISH = set("punishments nations words tabernacles sacrifices rests works hands sins ways thoughts dreams loads fruits fasts stones waters laws".split())
UNITS = dict(zip('one two three four five six seven eight nine'.split(), 'first second third fourth fifth sixth seventh eighth ninth'.split()))
TENS = 'twenty thirty forty fifty sixty seventy eighty ninety'.split(); ORD = {t[:-1]+'ieth': t for t in TENS}
NOT_DO = set("evil work wrong good harm homage reverence service judgment sin love mischief wonders sacrifice wine all more much great judgement justice right as so well thus haste".split())
FIXDO = {'sacrifice','sin','love','haste'}          # these are verbs after "did"
def cap(src, s): return s[0].upper()+s[1:] if src[0].isupper() else s

COMMA_OK = {'1ES8:93','DEU28:48','JDT4:6','ISA30:5'}
def nominatives(orig, mod):
    """Offsets of every "you" in `mod` that stands for a subject (ye / thou) in the original."""
    T = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*|[^\w\s]")
    A = [m.group() for m in T.finditer(orig)]; S = [(m.group(), m.start()) for m in T.finditer(mod)]; B = [x for x, _ in S]; out = set()
    for op, i, j, x, y in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        if op != 'replace': continue
        a = [w.lower() for w in A[i:j] if w.lower() in ('ye','thou','thee','you')]; q = [k for k in range(x, y) if B[k].lower() == 'you']
        if len(a) == len(q): out |= {S[k][1] for w, k in zip(a, q) if w in ('ye','thou')}
    return out

def seg_before(t, i): return re.split(STOP, t[:i])[-1]
def seg_after(t, i):
    m = re.search(STOP, t[i:]); return (t[i:i+m.start()], m.group()) if m else (t[i:], '')
def clause_start(t, i):
    b = t[:i].rstrip(' “‘'); return not b or b[-1] in ',.;:?!—(' or bool(re.search(r'[\ue000-\uf8ff]$', b))
# --- present subjunctive -> indicative: "if he command" -> "if he commands"
# "lest he die", "that he keep", "may he live" and "if he were" stay: contemporary English (and the ESV) keeps those.
# Only subjects that can't be misread are done by rule. Other nouns ("if a tree fall") and the verbs that follow in the
# same condition ("if a man smites another and he die") are listed verse by verse in data/subjunctives.tsv.
_G = r"[ \ue000-\uf8ff]+"          # a space, with any masked markers around it
SUBJ_RX = re.compile(r"\b((?:if|though|although|unless|except|whether|until|till|before) (?:then |therefore )?(?:he|she|it|one|anyone|God|the Lord|(?:a|any|the) (?:man|woman|soul)) "
                     r"(?:also |even |indeed |still |ever |again |only )?)([a-z]+)\b".replace(' ', _G), re.I)
# past tenses (or nouns) that look like a present: "until he found", "till one evening"
NOT_SUBJ = set('fell found saw lay left felt bore wound ground rent bound brake put cut set cast let shed hurt read burst spread rid beset cost shut thrust hit man'.split())
IRREG = {'be':'is','have':'has','do':'does'}
def subjunctive(m):
    v = m[2]
    if v not in IRREG and (v not in VERBS or v in NOT_SUBJ or VERBS[v][0] == v): return None
    return m[1]+(IRREG.get(v) or VERBS[v][1])
SUBJ_LIST = collections.defaultdict(list)
for l in open(os.path.join(HERE, 'subjunctives.tsv'), encoding='utf-8'):
    if l.strip() and l[0] != '#': r, x, y = l.rstrip('\n').split('\t'); SUBJ_LIST[r].append((x, y))
GAP = r'(?:\s|\\f .*?\\f\*|\\x .*?\\x\*|\\\+?[a-z]+\d*\*?|[“”‘’])+'
def listed(u, x, y):
    """Change the words of `x` in `u` to those of `y`, leaving the markers between them alone. None if not found."""
    X, Y = x.split(), y.split(); m = re.search(r'\b'+('('+GAP+')').join(map(re.escape, X))+r'\b', u, re.S)
    if not m: return None
    gaps = list(m.groups())+['']; out = ''
    for op, i, j, a, b in difflib.SequenceMatcher(None, X, Y, autojunk=False).get_opcodes():
        if op == 'equal': out += ''.join(X[k]+gaps[k] for k in range(i, j))
        elif op == 'insert': out += ('' if out[-1:].isspace() else ' ')+' '.join(Y[a:b])+(' ' if i < len(X) else '')
        else: out += ' '.join(Y[a:b])+gaps[j-1]
    return u[:m.start()]+out+u[m.end():]
MODAL = re.compile(r'\b(shall|will|should|would|may|might|can|could|must|to|lest|if|that|let|did|do|does)\b', re.I)

def rules(t, orig, ref, why):
    def sub(name, rx, f, s, fl=0):
        def g(m):
            r = f(m)
            if r is None or r == m.group(): return m.group()
            why.append((name, m.group(), r, s[max(0, m.start()-30):m.end()+25])); return r
        return re.sub(rx, g, s, flags=fl)
    # --- commands and questions with "ye / thou"
    nom = nominatives(orig, t)
    def you(m):
        v = m[2].lower(); i = m.start(2); neg = m[1] or ''
        if v in ('fare','light') or re.match(r',? and (your|all)\b', t[m.end():]): return None      # "go you and your house"
        if m.end()-3 not in nom: return None
        tail, end = seg_after(t, m.end())
        if v in ('be',) and end != '?' and (clause_start(t, m.start()) or neg or re.search(r'\b(and|but|then|therefore|O)\s*$', t[:m.start()])): return m.group()[:-4]
        if v not in VERBS and v not in PAST: return None
        if end == '?':
            if v in VERBS and re.search(r'(^|[.;:?!,“]|\b(what|why|how|where|when|whom|wherefore|and|or))\s*$', t[:m.start()], re.I): return neg+cap(m[2], 'do you ')+v
            if v in PAST and v not in VERBS: return neg+cap(m[2], 'did you ')+PAST[v]
            return None
        if v in VERBS and (clause_start(t, m.start()) or re.search(r'\b(and|but|then|therefore|now|or)\s*$', t[:m.start()], re.I)): return m.group()[:-4]
    t = sub('command: drop "you"', r'\b((?:[Nn]either |[Nn]or )?)([A-Za-z]+) you\b', you, t)
    nom = nominatives(orig, t)
    def doyou(m):
        if m.start(3) not in nom or seg_after(t, m.end())[1] == '?': return None
        if not (clause_start(t, m.start()) or re.search(r'\b(and|but|so|then|therefore|now)\s*$', t[:m.start()], re.I)): return None
        w = m[5].lower(); adv = (m[4] or '').strip()
        if w in ('not','no') or ref in ('EZK20:30','EZK20:31','DEU9:5') or adv == 'therefore' and w == 'also': return None
        if adv == 'also': return cap(m[2], 'you also ')+w
        if w in ('too','all','yourselves','even'): return cap(m[2], 'you ')+w
        if w in VERBS or w in ('be','by','earnestly','thoroughly','accordingly','first'): return cap(m[2], (adv+' ' if adv else '')+w)
        return m[2]+' '+(adv+' ' if adv else '')+m[5]
    t = sub('command: drop "do you"', r'(?<!either )(?<!nor )\b(([Dd]o)) (you) ((?:also |now |therefore )?)(\w+)', doyou, t)
    # --- "did eat" -> "ate"
    def did(m):
        v = m[2].lower()
        if v not in VERBS or (v in NOT_DO and v not in FIXDO): return None
        if v == 'sin' and False: return None
        r = (m[1] or '')+VERBS[v][0]
        return r
    marks = []
    def did2(m):
        x = did(m) if ref not in ('WIS17:9',) else None
        if x: marks.append(m.end()+len(x)-len(m.group())+sum(d for _, d in shift)); shift.append((0, len(x)-len(m.group())))
        return x
    shift = []
    t = sub('did + verb', r'\bdid ((?:also |indeed |even |ever |then )?)([a-z]+)\b(?! not\b)', did2, t)
    for e in reversed(marks):                          # "did fast, and weep" -> "fasted, and wept"
        tail, _ = seg_after(t, e)
        def pair(m):
            v = m[2]
            if v in VERBS and VERBS[v][0] != v and v not in NOT_DO | {'people','land','name','water','fire','judge','rule','plague','head','hand','house','cattle','seed','fruit','wall','gate','man','oil','salt','flour','silver','iron','reason','praise','honour','shame','pity','trouble','sound','place','petition','flesh'} and ref != '3MA2:10':
                why.append(('did + verb, and verb', m[2], VERBS[v][0], tail[max(0, m.start()-40):m.end()+20])); return m[1]+VERBS[v][0]
        new = re.sub(r'(,? (?:and|or|but) )([a-z]+)\b(?! (?:shall|will|was|were|had|did)\b)', lambda m: pair(m) or m.group(), tail)
        t = t[:e]+new+t[e+len(tail):]
    def does(m):
        v = m[2].lower(); return (m[1] or '')+VERBS[v][1] if v in VERBS and v not in NOT_DO else None
    t = sub('does + verb', r'\bdoes ((?:rather |also |indeed )?)([a-z]+)\b', does, t)
    t = sub('do + verb', r'\b(you|I|we|they|who) do ((?:also )?)([a-z]+)\b', lambda m: f'{m[1]} {m[2]}{m[3]}' if m[3] in VERBS and m[3] not in NOT_DO|{'sin'} and m.start(1) >= 0 and seg_after(t, m.end())[1] != '?' else None, t)
    # --- "let not", "be not"
    t = sub('let not', r'\b([Nn]either|[Nn]or) let\b', lambda m: 'And do not let' if m[1][0] == 'N' else 'and do not let', t)
    t = sub('let not', r'\b([Ll])et not\b', lambda m: cap(m[1], 'do not let'), t)
    def benot(m):
        if not (clause_start(t, m.start()) or re.search(r'\b(and|but|therefore|then)\s*$', t[:m.start()])): return None
        if re.search(r'\b(if|that|lest|though|whether|shall|will|should|may|unless)\b[^.;:?!]*$', seg_before(t, m.start()), re.I): return None
        return cap(m[1], 'do not be')
    t = sub('be not', r'\b([Bb]e) not\b', benot, t)
    # --- verb + not
    nom = nominatives(orig, t)
    t = sub('command: drop "you"', r"\b([a-z]+) not (you)\b", lambda m: m[1]+' not' if m.start(2) in nom and m[1] in VERBS and seg_after(t, m.end())[1] != '?' else None, t, re.I)
    def vnot(m):
        w = m[1].lower(); obj = m[2] or ''; s = t; i = m.start(); prev = (re.search(r"(\w+)[ “‘]*$", s[:i]) or [None, ''])[1].lower()
        before = re.split(r'[,.;:?!]', s[:i])[-1].lower(); after = s[m.end():m.end()+12].lower().lstrip()
        if w == 'let' and obj == 'us' or ref == '2KI5:26': return None
        if re.match(r'(only|because|as|but|alone|merely)\b', after): return None
        if after.startswith('to ') and w not in ('suffers','suffered','allowed','permitted','wished','consented','dared','cared','sought','ceased','desired','suffer','cease','delay','fear','neglect','refrain','failed'): return None
        if clause_start(s, i): prev = ''
        o = f' {obj}' if obj else ''
        if w in PAST and w not in VERBS or w in ('saw','found','fell','left','felt'):
            if re.search(r"\b(have|has|had|having|is|are|was|were|be|been|being|am|not|did|do|does|the|a|an|of|all)\s*$", ' '.join(before.split()[-1:])): return None
            if re.search(r"\b(have|has|had|having|is|are|was|were|be|been|being)\b", ' '.join(before.split()[-4:])) and prev not in SUBJ+['they','who','i']: return None
            return cap(m[1], f'did not {PAST[w]}{o}')
        if w in THIRD and w not in NOUNISH and w not in VERBS:
            if prev in ('the','his','her','their','my','your','our','of','these','those','all','these'): return None
            return cap(m[1], f'does not {THIRD[w]}{o}')
        if w in VERBS and VERBS[w][0] != w or w in ('put','cut','set','cast','let','shed','hurt','read') and w in VERBS:
            if w in ('have','name','land','man','people'): return None
            seg = seg_before(s, i)
            if w in ('cast','put','cut','set','let','shed','hurt','read') and prev in ('i','you','we','they','who'): return None
            if prev in ('i','you','we','they','who'):
                if re.search(r'\b(did|do|shall|will|should|may|let|that|lest)\b[^,]*$', before) and prev not in ('i','you','we','they'): return None
                if re.search(r'\blest (you|they|we|i)$', before.strip()): return None
                return f'do not {w}{o}'
            if prev in ('he','she','it'):
                return f'does not {w}{o}' if re.search(rf'\b(if|though|whether|unless|because)\b[^,]*\b{prev}$', before.strip()) else None
            if prev in ('', 'and', 'but', 'therefore', 'then', 'yet', 'or', 'also', 'now'):
                if w == 'fear' and not obj and (not after or not after[0].isalpha() or re.match(r'(for|neither|nor|and)\b', after)): return None   # "fear not", as the ESV keeps
                if MODAL.search(seg) and not (prev == '' and re.search(r'[“‘]\s*$', s[:i])): return None
                return cap(m[1], f'do not {w}{o}')
        return None
    for _ in range(2): t = sub('verb + not', r"\b([A-Za-z]+)(?: (me|him|her|it|you|us|them))? not\b", vnot, t)
    # --- "is come" -> "has come"
    BE = {'is':'has','are':'have','am':'have','was':'had','were':'had'}
    t = sub('is come', r'\b(is|are|am|was|were)((?: (?:not|now|he|she|it|you|they|we|I|there|also|already|indeed|again)){0,2}) (come|gone|become|fallen|fled|risen|escaped|departed|returned|grown|entered|passed)\b(?! by the)',
            lambda m: f'{BE[m[1]]}{m[2]} {m[3]}', t)
    t = sub('is come', r'\bshall be (come|gone|become|fallen|fled|risen|returned|departed)\b', lambda m: f'shall have {m[1]}', t)
    # --- who / whom / those who
    t = sub('those who', r'\b([Tt])he(?:y|m)( all)? who\b', lambda m: (('All t' if m[1]=='T' else 'all t') if m[2] else m[1])+'hose who', t)
    def which(m):
        w = m[1]; nx = m[4].lower(); b = t[:m.start()]
        of = re.search(r"(\w+)[ ]of(?: (?:the|his|her|my|your|their|our|all|these|those|a))* $", b)
        if of and of[1].lower() not in PERSON: return None
        if m[2] and ref not in COMMA_OK or ref in ('1KI12:8','1KI12:13','1KI10:3','TOB4:7h'): return None
        who = 'whom' if nx in ('i','you','he','she','we','they','the','moses','god') else 'who' if nx in WHO_V|{'came','were','did','would','should','could','cannot','can','may','will','do'} or nx in PAST else None
        return f'{w}{m[2]}{m[3]}{who} {m[4]}' if who and w.lower() in PERSON|{'he','him','those'} and not (w.lower()=='those') else None
    t = sub('who for people', r"\b(\w+)(,?)( )which (\w+)", which, t)
    t = sub('who for people', r'\b([Hh]im|[Hh]e|[Nn]one|[Oo]ne|[Mm]an|[Mm]en|[Ww]oman|[Pp]eople|[Pp]ersons?|[Pp]riests?|[Ss]ervants?) that (\w+)',
            lambda m: f'{m[1]} who {m[2]}' if m[2] in WHO_V and not re.search(r'\b(told|said|so|see|saw|know|knew|show|such)\b[^,]*$', t[max(0,m.start()-25):m.start()]) else None, t)
    t = sub('who for people', r'\b([Ee])very one (?:that|who) (\w+)', lambda m: f'{m[1]}veryone who {m[2]}', t)
    t = sub('who for people', r'\b([Aa]ll) that (dwell|dwelt|inhabit|hate|hated|trust|fear|feared|seek|sought|hear|heard|call|help|know|saw|afflicted|afflict|love|loved|mourn|rejoice|pass|serve|worship|bless|curse|walk|sat|sit|stood|stand|sinned|died)\b', lambda m: f'{m[1]} who {m[2]}', t)
    # --- if it be
    t = sub('if it be', r'\b([Ii]f|[Ww]hether|[Tt]hough|[Uu]nless|[Ee]xcept|[Uu]ntil|[Tt]ill|[Ww]hen|[Ww]hoever|[Ww]hatever) (it|he|she|there|they|you|we|I) be\b',
            lambda m: f"{m[1]} {m[2]} {'am' if m[2]=='I' else 'are' if m[2] in ('they','you','we') else 'is'}", t)
    t = sub('if it be', r'\b([Ii]f|[Ww]hether|[Uu]nless|[Uu]ntil|[Tt]ill) ((?:the|any|your|his|her|this|that|a|an|my|our) (\w+)) be\b', lambda m: f"{m[1]} {m[2]} {'are' if re.search('[^s]s$', m[3]) else 'is'}", t)
    t = sub('if he command', SUBJ_RX, subjunctive, t)
    # --- neither -> nor
    def neither(m):
        a, _ = seg_after(t, m.end()); b = seg_before(t, m.start())
        if re.search(r'\bnor\b', a) and not re.match(r' (shall|will|did|has|have|had|was|were|is|are|do|does|could|would|should|must|can|may)\b', a): return None
        if not re.search(r'\b(not|no|nor|never|none|nothing|neither)\b', b+' '+t[max(0,m.start()-120):m.start()], re.I): return None
        return m[1]+'nor'
    t = sub('neither -> nor', r'([,;:] )neither\b', neither, t)
    # --- wherein, thereof ...
    WH = {'wherein':'in which','whereof':'of which','whereby':'by which','whereon':'on which','whereto':'to which','wherewith':'with which'}
    t = sub('wherein', r'\b(wherein|whereof|whereby|whereon|whereto|wherewith)\b', lambda m: None if ref == 'SIR18:8' else WH[m[1]], t)
    k = collections.defaultdict(int)
    def there(m, adv):
        L = THEREOF.get(f'{ref}/{adv}', []); n = k[adv]; k[adv] += 1; return L[n] if len(L) == t.lower().count(adv) else '?'
    def thereof(m):
        g = there(m, 'thereof')
        if ref in ('SIR48:17','EZK14:22'): return None
        if g == '?': return None
        if m[1]: return f"{cap(m[1], 'its' if g=='s' else 'their')} {m[2]}"
        return ('of it' if g == 's' else 'of them')
    t = sub('thereof', r'(?:\b([Tt]he) (\w+) )?\bthereof\b', thereof, t)
    for a, p in (('therein','in'),('therewith','with')): t = sub('thereof', rf'\b{a}\b', lambda m: {'s':p+' it','p':p+' them'}.get(there(m, a)), t)
    # --- names after "said"
    t = sub('said + name', r'\b(Then|And|So|Now|But|then|and) (said|answered|spoke) ([A-Z][a-z]+|the (?:king|woman|angel|man|priest|prophet|servant|people|men|elders|others?))(?= to\b| again\b|,)(?! and)', lambda m: f'{m[1]} {m[3]} {m[2]}' if m[3] not in ('You','He','They','She') else None, t)
    # --- numbers
    t = sub('numbers', r'\b(' + '|'.join(UNITS) + r') and (' + '|'.join(TENS) + r')\b', lambda m: f'{m[2]}-{m[1]}', t)
    t = sub('numbers', r'\b(' + '|'.join(UNITS) + r') and (' + '|'.join(ORD) + r')\b', lambda m: f'{ORD[m[2]]}-{UNITS[m[1]]}', t)
    # --- spelling
    for rx, r in ((r'for evermore','forevermore'),(r'for ever(?!last)','forever'),(r'(?<!day )to[ -]day','today'),(r'to[ -]morrow','tomorrow'),(r'to[ -]night','tonight'),(r'any thing','anything'),(r'every thing(?!s)','everything'),
                  (r'any where','anywhere'),(r'every where','everywhere'),(r'some one','someone'),(r'whil(?:es|st)','while'),(r'amongst','among'),(r'such an one','such a one'),(r'first-born','firstborn'),(r'mean while','meanwhile')):
        t = sub('spelling', rf'\b{rx}\b', lambda m, r=r: cap(m.group(), r), t, re.I)
    t = sub('spelling', r'\bwhole-burnt-(offerings?)\b', lambda m: f'whole burnt {m[1]}', t, re.I)
    t = sub('spelling', r'\b(burnt|sin|peace|drink|meat|trespass|heave|wave|thank|freewill|incense)-(offerings?)\b', lambda m: f'{m[1]} {m[2]}', t, re.I)
    t = sub('spelling', r'\b(father|mother|son|daughter|brother|sister|sons|daughters)[ -]in[ -]law\b', lambda m: f'{m[1]}-in-law', t, re.I)
    return t

PATCH = {'2KI': '5:26 | verb + not | Went not my heart with you | Did not my heart go with you', 'NUM': '23:11 | restore "you" | behold have greatly | behold you have greatly\n24:10 | restore "you" | behold have decidedly | behold you have decidedly',
 'JOB': '35:7 | restore "you" | do you suppose are righteous | suppose you are righteous', 'WIS': '12:2 | restore "you" | Therefore chasten them | Therefore you chasten them',
 'DAN': '8:22 | a thing, not a person | the one who was broken | the one that was broken', '2MA': '4:6 | keep "should" sense | unless the king looked thereunto | unless the king did look thereunto',
 'JER': '19:12 | a thing, not a person | as one who is falling | as one that is falling', 'EZK': '20:8 | verb + not | they cast not away | they did not cast away', 'TOB': """
1:6 | word order | them gave I at the altar to the priests | I gave them at the altar to the priests
1:18 | was come | when he had come, and fled | when he had come, fleeing
1:18 | passive | sought for of the king | sought for by the king
5:13 | word order | do not be now angry | do not now be angry
1:21 | word order | there did not pass fifty days, before | fifty days did not pass before
2:2 | word order | what poor man soever you shall find | whatever poor man you shall find
3:5 | nor | nor have walked | nor have we walked
3:8 | extra word | because that she | because she
3:8 | word order | you have had already seven husbands, nor were you named | you have already had seven husbands, and you were not named
3:9 | if they be | if they be dead | if they are dead
3:9 | extra word | go your ways after them | go after them
3:10 | to have + verb | she thought to have strangled herself | she thought to strangle herself
3:13 | word order | that I may hear no more the reproach | that I may hear the reproach no more
3:15 | nor | to be his heir, neither any near kinsman | to be his heir, nor any near kinsman
3:15 | verb + not | if it please not you | if it does not please you
3:17 | word order | The self-same time came Tobit home | At the self-same time Tobit came home
4:2 | verb + not | wherefore do I not call | why do I not call
4:7 | nor | neither turn your face | nor turn your face
4:7c | extra word | Because that alms do deliver | Because alms delivers
4:7d | that/who | to all that give it | to all who give it
4:7e | who for people | wife, which is not of | wife, who is not of
4:7e | extra word | from the beginning, even that they all married | from the beginning all married
4:7g | who for people | any man, which has worked for you, wait | any man who has worked for you wait
4:7g | word order | give him it out of hand | give it to him out of hand
4:7h | word order | Do that to no man which you hate | Do to no man that which you hate
4:7h | nor | neither let drunkenness go | and do not let drunkenness go
4:7i | those who | to them who are naked | to those who are naked
4:7l | that/who | all that are wise | all who are wise
4:19 | word order | every nation has not counsel | not every nation has counsel
4:19 | nor | neither let them be put | and do not let them be put
5:3 | word order | while I yet live | while I still live
5:4 | that/who | Raphael that was an angel | Raphael, who was an angel
5:5 | question | know you those places well? | do you know those places well?
5:8 | that/who | one which will go | one who will go
5:8 | if they be | whether he be a trusty man | whether he is a trusty man
5:16 | word order | they went forth both | they both went forth
6:7 | word order | shall be no more vexed | shall be vexed no more
6:10 | word order | he also has one only daughter | he also has only one daughter
6:11 | word order | For to you does the right of her appertain, seeing you only are of her kindred | For the right of her appertains to you, since you alone are of her kindred
6:14 | those who | those which come to her | those who come to her
6:15 | word order | for this same night shall she be given you | for this same night she shall be given to you
6:15 | word order | she shall be given you to wife | she shall be given to you for a wife
6:16 | tense | when you shall come into | when you come into
6:17 | tense | when you shall come to her | when you come to her
7:8 | extra word | after that they had killed | after they had killed
7:2 | word order | How like is this young man to Tobit my cousin! | How like Tobit my cousin this young man is!
7:3 | who for people | Naphtali, which are captives | Naphtali, who are captives
7:11 | word order | who died that night they came in to her | who died the night they came in to her
7:16 | after | After Raguel called | Afterward Raguel called
7:17 | which | Which when she had done as he had bidden her | When she had done as he had bidden her
8:3 | which | The which smell when the evil spirit had smelled, he fled | When the evil spirit had smelled the smell, he fled
8:4 | extra word | after that they were both shut in together | after they were both shut in together
8:9 | word order | So they slept both that night | So they both slept that night
8:12 | if they be | whether he be alive | whether he is alive
8:12 | if they be | if \\add he be\\add* not | if \\add he is\\add* not
8:16 | was come | that is not come to me | that has not come to me
8:20 | till | till the fourteen days of the marriage were expired | till the fourteen days of the marriage had expired
8:21 | if they be | when I and my wife be dead | when I and my wife are dead
9:6 | word order | they went forth both together | they both went forth together
10:1 | was come | the days of the journey were expired | the days of the journey had expired
10:7 | was come | days of the wedding were expired | days of the wedding had expired
10:13 | which | your father and your mother-in-law, which | your father-in-law and your mother-in-law, who
10:9 | hyphen | father in law | father-in-law
10:13 | hyphen | mother in law | mother-in-law
11:16 | hyphen | daughter in law | daughter-in-law
11:17 | hyphen | daughter in law | daughter-in-law
11:17 | who for people | God be blessed, which has brought | God be blessed, who has brought
12:1 | who for people | see that the man have his wages, which went with you | see that the man who went with you has his wages
12:6 | that/who | all that live | all who live
12:12 | hyphen | daughter in law | daughter-in-law
12:14 | hyphen | daughter in law | daughter-in-law
12:15 | which | saints, and which go in | saints, and who go in
12:19 | did/does + verb | I did neither eat nor drink | I neither ate nor drank
12:20 | that/who | him that sent me | him who sent me
13:1 | that/who | God that lives | God, who lives
13:2 | that/who | nor is there any that can avoid | nor is there any who can avoid
13:6 | word order | then will he turn to you | then he will turn to you
13:6 | did/does + verb | do I praise him | I praise him
13:7c | word order | let him make joyful there in you those that are captives | let him make those who are captives joyful there in you
13:7c | that/who | those that are miserable | those who are miserable
13:12 | word order | blessed shall all be which love you | blessed shall be all who love you
13:18 | who for people | Blessed be God, which has | Blessed be God, who has
14:2 | numbers | eight and fifty years old | fifty-eight years old
14:7 | those who | all those which love | all those who love
14:8 | extra word | because that those things | because those things
14:9 | word order | But keep you the law | But keep the law
14:10 | that/who | Achiacharus that brought him up | Achiacharus who brought him up
14:11 | numbers | a hundred and eight and fifty years old | a hundred and fifty-eight years old
14:12 | hyphen | father in law | father-in-law
14:13 | hyphen | father and mother-in-law | father-in-law and mother-in-law
14:14 | numbers | a hundred and seven and twenty years old | a hundred and twenty-seven years old
"""}
def split(s):
    c = v = '0'; out = []
    for x in re.split(r'(\\c \S+|\\v \S+)', s):
        if x.startswith('\\c '): c, v = x[3:], '0'; out.append((None, None, x))
        elif x.startswith('\\v '): v = x[3:]; out.append((None, None, x))
        else: out.append((c, v, x))
    return out
MASK = re.compile(r'\\f .*?\\f\*|\\x .*?\\x\*|\\s\d? [^\n]*|\\\+?[a-z]+\d*\*?', re.S)
def run(orig, text, ref, why):
    keep = []
    def hide(m): keep.append(m.group()); return chr(0xE000+len(keep)-1)
    t = MASK.sub(hide, text); o = MASK.sub(' ', orig); t = rules(t, o, ref, why); t = rules(t, o, ref, why)
    return re.sub('[\ue000-\uf8ff]', lambda m: keep[ord(m.group())-0xE000], t)
SKIP = ('FRT','INT','OTH','XXA','XXB','XXC','BAK')     # front matter and appendices: no grammar pass

def grammar_book(original, text, b):
    """Grammar pass over one book. `original` is the original Brenton USFM, or None if there is none.
    Returns (new text, [(ref, rule, before, after, context)] for each edit)."""
    if original is None or b in SKIP: return text, []
    O = collections.defaultdict(str); pat = collections.defaultdict(list); L = []
    for c, v, t in split(original):
        if c: O[c, v] += t
    for l in PATCH.get(b, '').strip().split('\n'):
        if l: r, k, x, y = [z.strip() for z in l.split(' | ')]; pat[r].append((k, x, y))
    res = []
    for c, v, t in split(text):
        if c and v != '0' and t.strip():
            why = []; u = run(O.get((c, v), ''), t, f'{b}{c}:{v}', why)
            for k, x, y in pat.get(f'{c}:{v}', []):
                if x in u: u = u.replace(x, y); why.append((k, x, y, ''))
                elif y not in u: print('patch not found', b, c, v, x)
            for x, y in SUBJ_LIST.get(f'{b}{c}:{v}', []):
                n = listed(u, x, y)
                if n: u = n; why.append(('if he command', x, y, 'data/subjunctives.tsv'))
                else: print('subjunctive not found', b, c, v, x)
            u2 = re.sub(r'\b([Dd]o) you do not\b', r'\1 you not', u); u2 = re.sub(r'\b([Dd]o) you do (?=[a-z])', r'\1 you ', u2)
            if u2 != u: why.append(('extra word', 'do you do', 'do you', '')); u = u2
            if u != t: L += [(f'{b} {c}:{v}',)+w for w in why]
            t = u
        res.append(t)
    return ''.join(res), L

def show(s):
    """A log field: private-use placeholders removed, on one line."""
    return re.sub('[\ue000-\uf8ff]', '', s).replace('\n', ' ').replace('\t', ' ')
