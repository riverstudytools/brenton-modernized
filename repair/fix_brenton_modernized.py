#!/usr/bin/env python3
"""Repair known modernizer errors in eng-BrentonM_usfm, in place.

Every edit is anchored on the original Brenton text: each verse is word-aligned
with the original, so a word is only changed where the original shows what it
should have been. Headings, quotation marks, footnotes and tags are untouched.
Safe to run repeatedly (a second run changes nothing).

  python3 fix_brenton_modernized.py ORIGINAL_DIR MODERNIZED_DIR [--dry-run] [--log changes.tsv]
"""
import argparse, collections, difflib, glob, os, re

# ---------------------------------------------------------------- verbs
E_STEMS = set('''abat advis aris believ ceas caus chang chastis cleav clos com communicat conjectur
conceiv continu declar decreas defil despis destin devis displeas driv embrac encreas endur enforc entic
escap execut fad forc forsak fram giv glu griev groov hat hid imagin increas judg liv lodg los lov mak
measur mov mus nam nurtur observ perceiv plac pierc pleas polut pollut prais prepar presid preserv
promis pronounc prov provid provok purpos rag rais receiv recompens regulat rejoic remov reprov
requir requit reveng rid ris rul sacrific sav scourg serv shak shap shar smit smok snor spar striv
strok humbl undertak suppos tak trac troubl us wak writ appeas car chas dar leav declin hop bewar overtak inclin
forgiv arriv alleg revil reviv resolv translat exercis dispers discharg refus curs diminis_'''.split())
SPECIAL = {'hath':'has','doth':'does','doeth':'does','saith':'says','goeth':'goes','clotheth':'clothes',
 'dieth':'dies','lieth':'lies','belieth':'belies','seeth':'sees','foreseeth':'foresees','fleeth':'flees',
 'layeth':'lays','payeth':'pays','repayeth':'repays','buyeth':'buys','prieth':'pries','waxeth':'grows',
 'letteth':'lets','smotest':'struck','spakest':'spoke','brokest':'broke','leddest':'led','feddest':'fed',
 'satest':'sat','badest':'bade','liest':'lie','layest':'lay','sittest':'sit','wouldest':'would',
 'shouldest':'should','mightest':'might','goest':'go','doest':'do','seest':'see','criest':'cry',
 'putteth':'puts','wast':'were','wert':'were','art':'are','hast':'have','dost':'do','didst':'did',
 'shalt':'shall','wilt':'will','hadst':'had','sayest':'say','saidst':'said','shewedst':'showed','feardst':'feared','dealedst':'dealt'}
NOT_VERBS = set('''priest rest lest west harvest manifest forest best request greatest youngest highest tempest
nest lowest interest nearest honest dishonest eldest earnest wrest strongest contest earliest wisest molest
chest modest guest invest farthest blest drest goodliest southwest fittest chiefest thickest bravest quest
fondest est test justest fairest purest divest pest jest fattest noblest oldest mightiest teeth
beneath breath death heath wreath underneath'''.split())
DOUBLE_KEEP = ('ll','ss','ff','zz','dd','gg')      # tell, pass ... (dd/gg: add)
UNDOUBLE = set('''beginn sitt sett runn cutt gett forbidd forgett putt shedd skipp slipp sinn rott dimm
digg preferr abhorr rebell excell extoll worshipp counsell marvell revell hitt'''.split())

def base(stem):
    if stem in E_STEMS: return stem+'e'
    if stem in UNDOUBLE: return {'excell':'excel','extoll':'extol'}.get(stem, stem[:-1])
    if stem.endswith('i') and len(stem)>2: return stem[:-1]+'y'
    return stem

def third(b):
    if re.search(r'[^aeiou]y$', b): return b[:-1]+'ies'
    if re.search(r'(s|x|z|ch|sh|[^o]o)$', b): return b+'es'
    return b+'s'

def modern_verb(a):
    """Modern form of an archaic -eth / -est verb, or None if `a` is not one."""
    a = a.lower()
    if a in NOT_VERBS: return None
    if a in SPECIAL: return SPECIAL[a]
    if re.search(r'(ti|een|n|x|f|gh|nd|rd)eth$', a) and re.search(r'(twent|thirt|fort|fift|sixt|sevent|eight|ninet)ieth$', a): return None
    if a.endswith('edst'): return a[:-2]
    if a.endswith('eth') and len(a)>4: return third(base(a[:-3]))
    if a.endswith('est') and len(a)>4: return base(a[:-3])
    return None

def naive_forms(a):
    """What the modernizer's suffix-stripping rules produce for `a`."""
    a = a.lower(); out = set()
    if a.endswith('eth'): out.add(a[:-3]+'s')
    if a.endswith('est'): out.add(a[:-3])
    if a == 'wast': out.add('wa')
    return out

# ---------------------------------------------------------------- names
# original name -> [(corrected name, where)], first match wins. `where` is a
# space-separated list of BOOK, BOOKch or BOOKch:v ('*' = everywhere, '!X' = not X).
# Correction '=' restores Brenton's own spelling; '-' keeps what is there.
N = {
 'some':[('some','*')], 'same':[('same','*')], 'era':[('era','*')], 'sur':[('sur','*')], 'Some':[('Some','*')],
 'Same':[('-','NUM26'),('Same','*')], 'Anon':[('=','JOS15:50')],
 # Tobit (and Tobias in Maccabees)
 'Tobias':[('Tobias','TOB 1MA 2MA')], 'Raphael':[('Raphael','TOB')], 'Raguel':[('Raguel','TOB')],
 'Edna':[('Edna','TOB')], 'Asael':[('=','TOB')],
 'Sara':[('Sarah','TOB'),('Serah','GEN46:17 NUM26'),('=','JOS')],
 # people / places merged with a different name
 'Balaam':[('-','1CH1 GEN36'),('Balaam','*')], "Balaam's":[("Balaam's",'*')],
 'Balac':[('-','1CH1 GEN JOB'),('=','JDG1:27'),('Balak','*')],
 'Bersabee':[('-','1CH3 1KI1 1KI2:13 1KI2:16 1KI2:18 1KI2:19 2SA11 2SA12 PSA50'),('Beersheba','*')],
 'Orna':[('Ornan','1CH21 2CH3'),('Araunah','2SA')],
 'Selom':[('Shiloh','1SA JDG 1KI JER PSA JOS')],
 'Adar':[('-','NUM26'),('Adar','*')],
 'Jabis':[('Jabez','1CH2 1CH4'),('Jabin','JOS11 1SA12:9'),('Jabesh','*')],
 'Phogor':[('-','1CH GEN'),('Peor','*')],
 'Jether':[('Jetheth','1CH1:51 GEN36'),('Jattir','JOS15'),('Ether','JOS19'),('Jether','*')],
 'Aunan':[('Aner','GEN14')], 'Achar':[('Achan','1CH2 JOS')], 'Ethi':[('Ittai','2SA')],
 'Mosa':[('Mesha','2KI3')], 'Gæbal':[('Ebal','DEU JOS'),('Geba','2KI23')],
 'Hemath':[('Hamath','1CH13 1KI8 2SA8')], 'Joas':[('Jeush','1CH23'),('Joah','2KI18')],
 'Amasias':[('Amasiah','2CH17'),('Amasa','2CH28')], 'Noadia':[('Noadiah','EZR NEH')],
 'Ætam':[('=','JER')], 'Jarin':[('Jearim','JOS')], 'Naas':[('-','1CH4'),('Nahash','*')],
 'Saraia':[('Sheariah','1CH8 1CH9'),('Zerahiah','EZR8:4'),('Sherebiah','EZR8:24')],
 'Maron':[('Madon','JOS11:1'),('Merom','JOS11')],
 'Elionai':[('Elienai','1CH8'),('Elioenai','1CH4 EZR10')], 'Oduia':[('Hodiah','EZR20 NEH10')],
 'Gedson':[('Gershom','1CH15:7')], 'Ozi':[('-','EZR17 NEH7'),('Uzzi','*')],
 'Oza':[('-','NUM34'),('Uzza','2KI21'),('Uzzah','*')], 'Ælon':[('Elath','DEU2')],
 'Aseroth':[('Hazeroth','NUM')],
 'Ænan':[('Ashan','1CH6'),('=','1KI5'),('Anan','EZR20'),('Enaim','GEN38')],
 'Phua':[('Pul','2KI15'),('Puah','EXO JDG 1CH7')], 'Semeron':[('Samaria','1KI16')],
 'Jesia':[('Jeshaiah','EZR21 NEH11')],
 'Jerimuth':[('Jarmuth','JOS10'),('Jerimoth','2CH11'),('=','1SA30')], 'Aod':[('Ehud','JDG 1CH8')],
 'Gabaon':[('Gibeah','2CH13 2SA21')],
 'Sur':[('Zur','1CH JOS NUM'),('Hur','EZR13 NEH3'),('Sur','JDG7 JDT')],
 'Ares':[('Heres','JDG8'),('=','1CH9 1ES')], 'Gerson':[('=','1ES'),('Gershom','EZR8 JDG18')],
 'Jesu':[('Jeshua','EZR NEH 1ES')], 'Urias':[('Uri','2CH1 EXO')],
 'Osee':[('Joshua','1SA'),('Hoshea','2KI NUM')],
 'Gabaa':[('Gibeah','1SA10 1SA11 1SA13:2 1SA13:15 1SA14:16 1SA15 JDG JOS15')],
 'Ælom':[('Aijalon','2CH11'),('=','JOS15'),('Holon','JOS21')],
 'Aia':[('Avva','2KI17'),('Aiah','2SA21'),('Ahiah','EZR20 NEH10'),('=','EZR22 NEH12')],
 'Remmon':[('-','1CH6'),('Rimmon','*')], 'Ros':[('=','2SA JER')], 'Ariel':[('-','NUM26'),('Ariel','*')],
 'Heliopolis':[('=','EXO EZK')], 'Banui':[('Binnui','EZR17 EZR22 NEH7 NEH12')], 'Balla':[('Bela','GEN14')],
 'Petephres':[('Potiphar','GEN37 GEN39')], 'Nua':[('=','JDG20')],
 'Chenereth':[('Chinnereth','*')], 'Chennereth':[('Chinnereth','*')], 'Kenereth':[('Chinnereth','*')],
 'Adad':[('Oded','2CH15'),('Henadad','EZR13 NEH3')], 'Barad':[('Bered','GEN16 1CH7')],
 'Gethaim':[('Gittaim','2SA4')], 'Getthaim':[('Gittaim','1SA14')], 'Opher':[('Epher','1CH')],
 'Sobal':[('Zobah','1CH19 PSA59')], 'Nachor':[('Naharai','1CH11'),('Nacon','2SA6')],
 'Ælam':[('Helam','2SA10'),('Ulam','1CH8:39 1CH8:40'),('=','EZK48')],
 'Thamna':[('Timnah','2CH28 GEN38')], 'Semer':[('=','1KI22')], 'Mathusala':[('Methushael','GEN4')],
 'Esrom':[('=','1KI11')], 'Samaia':[('Shammah','2SA23')], 'Abigaia':[('Abihail','2CH11')],
 'Eleasa':[('Eleasah','1CH2'),('=','1MA')], 'Phadaia':[('Pedaiah','EZR21 NEH11')],
 'Bathuel':[('Pethuel','JOL')], 'Asiel':[('=','1CH4'),('Asahel','2CH17')],
 'Gaddi':[('Gadi','2KI15'),('Gaddi','NUM13:11')], 'Eldad':[('Eldad','NUM11')], 'Amiel':[('=','JOS')],
 'Regma':[('=','JOS')], 'Sobac':[('Shobach','2SA10')], 'Adia':[('Adaiah','2CH23')], 'Balec':[('=','JOS')],
 'Sela':[('Silla','2KI12')], 'Suphi':[('=','NUM')], 'Adai':[('=','1KI4')], 'Jasa':[('Jahaz','JDG11')],
 'Esriel':[('Azriel','JER')], 'Jasiel':[('Jahziel','1CH7')], 'Jeziel':[('=','JOS')], 'Osa':[('=','1KI16')],
 'Achire':[('=','1KI')], 'Suri':[('=','NUM')], 'Dodia':[('Dodavahu','2CH')], 'Cos':[('=','1MA')],
 'Gola':[('Giloh','2SA')], 'Adama':[('=','ISA')], 'Chobor':[('Heber','GEN46')], 'Tanach':[('Taanach','JOS21')],
 'Tharrha':[('=','ESG')], 'Orech':[('=','JOS')], 'Saruia':[('=','JER')], 'Elisaphan':[('Elizaphan','*')],
 'Sellem':[('Shallum','2CH 2KI JER')],
 # names whose -eth ending was "modernized" as if it were a verb
 'Tapheth':[('Topheth','*')], 'Maeleth':[('Mahalath','GEN'),('=','*')], 'Zoelethi':[('Zoheleth','*')],
 'Azbon':[('Azmaveth','*')], 'Azmoth':[('Azmaveth','*')], 'Bethasmoth':[('Beth-azmaveth','*')],
 'Sarmoth':[('Hazarmaveth','*')], 'Eleemeth':[('Alemeth','*')], 'Maspharath':[('Mispereth','*')],
 'Sapharat':[('Hassophereth','*')], 'Sephera':[('Hassophereth','*')],
}
for n in '''Malecheth Galemeth Matabeth Phacareth Thermeleth Azbazareth Samareth Gabaeth Aliphaleth Machanareth
Rapheth Sepheth Shibboleth Bectileth Thanaemeth Masereth Thapheth Anachereth Exeleketh Omathadaketh Gatheth'''.split():
    N[n] = [('=','*')]

def where(spec, b, c, v):
    for s in spec.split():
        if s in ('*', b, b+c, f'{b}{c}:{v}'): return True
    return False

def name_for(a, b, c, v):
    for new, spec in N.get(a, ()):
        if where(spec, b, c, v): return {'=':a, '-':None}.get(new, new)
    return None

# ---------------------------------------------------------------- leftovers & closed sets
LEFT = {'thou':'you','thee':'you','ye':'you','thy':'your','thine':'your','unto':'to','shewn':'shown','shewing':'showing',
        'shew':'show','shewed':'showed','builded':'built','digged':'dug','gat':'got','brethren':'brothers'}
ART_NOUN = '1CH28:21 1KI7:2 EXO27:16 EXO28:11 EXO30:25 EXO30:35 SIR49:1 WIS13:10 WIS14:4 WIS17:7 GEN3:11 GEN49:3 JDG12:3'
PREDICATE = re.compile(r"^(?:[^\w\s]|is|are|be|from|upon|and|also|you|even|appear|shall|will|were|was)$")
WHO = {  # "that"/"which" wrongly turned into "who"
 'that':'''1KI11:28 ESG3:4 TOB8:14 1ES8:45 1ES8:46 EXO9:13 EXO30:30 EZR2:63 GEN6:2 ISA9:15 LJE1:26 JDT13:13
           EZR12:10 NEH2:10 EXO5:2 ECC2:21 GEN43:6 1MA5:34 WIS12:19 DEU12:8 JDG19:24''',
 'whom':'1MA11:4 2SA22:44 ISA9:2', 'which':'TOB4:7h 1KI12:8 1KI12:13 AMO5:26'}
WHO_NEXT = set('he they she a i his you day which the'.split())

# single-verse repairs: ref -> [(regex, replacement)]
V = collections.defaultdict(list)
def add(ref, pat, rep): V[ref].append((pat, rep))
for r in ('1KI19:9','1KI19:13'): add(r, r'What do you here', 'What are you doing here')
for r in ('ECC8:4','EZK12:9'): add(r, r'What do you\?', 'What are you doing?')
for r in 'EZK16:7 EZK16:22 EZK16:39 EZK23:29 EZK26:4 EZK26:14 GEN27:16 ISA24:1 ISA32:11 ISA33:9 ISA47:2 JOB24:18 JOB28:11 JOB33:21 LEV10:6 NAM1:10 SIR13:5'.split():
    add(r, r'\bbore\b', 'bare')                      # the adjective, not the old past tense of "bear"
add('GEN4:3', r'after Shammah time', 'after some time')      # its footnote was moved, so it does not align
add('ECC2:2', r'Why do you this\?', 'Why are you doing this?')
add('JDG18:3', r'what do you in this place', 'what are you doing in this place')
add('2SA16:17', r'why do you went not forth', 'why did you not go forth')
add('JOB38:4', r'Where do you (wa|were) when', 'Where were you when')
add('SIR37:3', r'from where do you came in', 'from where did you come in')
add('SIR48:4', r'how do you (wa|were) honoured', 'how were you honoured')
add('GEN20:5', r'He said not to me', 'Did he not say to me')
add('GEN20:5', r'and she said not to me', 'and did she not say to me')
# "V-ed thee not" that was misread as a "Don't you" question
add('1SA3:6', r"I don't you called", 'I did not call you')
add('2SA14:2', r"don't you anoint with oil", 'do not anoint yourself with oil')
add('4MA8:4', r"I not only don't you counsel to share", 'I not only counsel you not to share')
add('4MA15:18', r"don't you turned", 'did not turn you')
add('DEU17:3', r"which he don't you commanded to do", 'which he commanded you not to do')
add('DEU23:5', r"because they don't you met", 'because they did not meet you')
add('GEN20:6', r"I don't you suffered to touch her", 'I did not suffer you to touch her')
add('ISA22:1', r"which don't you help", 'which do not help you')
add('ISA55:5', r"Nations which don't you know", 'Nations which do not know you')
add('JER36:25', r"I don't you sent", 'I did not send you')
add('SIR11:9', r"a matter that don't you concerns", 'a matter that does not concern you')
add('NUM12:8', r"why don't you were afraid", 'why were you not afraid')
add('2SA11:20', r"don't you knew", 'did you not know'); add('2SA11:22', r"don't you knew", 'did you not know')
add('DEU31:27', r"how don't you shall also be so", 'how shall you not also be so')
# Tobit: remaining word-order / idiom slips produced by the pronoun rules
add('TOB3:9', r'neither wast', 'neither were')
add('TOB5:3', r'Seek you a man', 'Seek a man')
add('TOB5:16', r'Go you with this man', 'Go with this man')
add('TOB6:15', r'make you no reckoning', 'make no reckoning')
add('TOB11:8', r'anoint you his eyes', 'anoint his eyes')

AUX = r'(have|did|do|will|shall|are|were)'
IMPERATIVE_NEXT = r"(go|be|fear|learn|trust|spare|listen|enter|walk|press|forsake|remember)"

def fix_dont(t):
    def aux(m):
        a = m.group(2).lower(); a = 'do' if a=='dost' else a
        rest = t[m.end():]; q = re.search(r'[?!.;]', re.sub(r'\\f .*?\\f\*', lambda x: '_'*len(x.group()), rest, flags=re.S))
        cap = m.group(1) == 'D'
        if a in ('shall',) and not (q and q.group()=='?'):  out = 'you shall not'
        else: out = f'{a} you not'
        return out[0].upper()+out[1:] if cap else out
    t = re.sub(r"\b([Dd])on't you (have|did|dost|do|will|shall|are|wert|were)\b", aux, t)
    t = re.sub(r'\b([Ww])ert you not\b', lambda m: m.group(1)+'ere you not', t)
    def imp(m):
        rest = t[m.end():]; q = re.search(r'[?!.;:]', rest)
        if q and q.group()=='?': return m.group()
        return ('Do' if m.group(1)=='D' else 'do')+' not '+m.group(2)
    return re.sub(r"\b([Dd])on't you "+IMPERATIVE_NEXT+r'\b', imp, t)

# ---------------------------------------------------------------- smoothing: heed, wrought, insomuch, fain
W_KEEP = """1KI6:36 1KI5:30 1KI15:12 2CH24:13 2CH31:21 2CH34:10 BAR3:18 EXO36:1 EXO36:8 EZK27:19 HAG1:14 ISA41:4 JER10:5 JOB23:9
 NUM31:51 NUM31:52 PSA30:20 PSA44:10 PSA128:3 RUT2:19 TOB4:7g WIS13:11 EZR14:12 NEH4:18"""
W_SPECIAL = {'EZK20:9':'acted','EZK20:14':'acted','EZK20:22':'acted','DEU8:17':'gained','PSA51:4':'practised','HOS7:1':'practised',
 'PSA103:24':'made','JER10:15':'made','EZK18:18':'caused','ISA48:3':'acted','JOB36:23':'done','EZR14:10':'did','NEH4:16':'did','ECC2:17':'done',
 'GEN24:44':'shown','2SA2:5':'shown','2SA3:8':'shown','EZK39:21':'executed'}
W_ACT = """wickedly foolishly valiantly faithfully craftily falsely unrighteously revengefully well kindly grievously
 mightily powerfully successfully""".split()
W_OBJ = [('committed','evil wickedness iniquity iniquities ungodliness abomination abominations folly lewdness impiety provocations'),
 ('performed','signs miracles wonders'), ('brought about','deliverance salvation destruction glory'),
 ('executed','judgments judgment vengeance')]

def wrought(out, m, ref):
    """Replacement for one 'worked' that stands for Brenton's 'wrought'."""
    if ref in W_SPECIAL: return W_SPECIAL[ref]
    clean = lambda t: re.sub(r'\\\+?[a-z]+\d*\*?', ' ', re.sub(r'\\f .*?\\f\*', ' ', t, flags=re.S))
    after = re.split(r'[.,;:?!]', clean(out[m.end():m.end()+260]))[0].split()[:6]
    before = re.split(r'[.;:?!]', clean(out[max(0, m.start()-90):m.start()]))[-1].lower().split()[-6:]
    if after and after[0] in W_ACT: return 'acted'
    if after[:3] == ['in','the','house']: return 'worked'
    if ref == '2SA7:21' and after[:1] == ['for']: return 'acted'
    if not (before and before[-1] in ('which','that')):
        for verb, nouns in W_OBJ:
            stop = next((n for n, w in enumerate(after) if w in ('in','before','among','for','upon','which','that')), len(after))
            if set(after[:stop]) & set(nouns.split()): return verb
    return 'done' if set(before) & {'has','have','had','is','are','was','were','been'} else 'did'

def smooth(orig, out, ref, b, c, v):
    A = [x[0] for x in toks(orig)]; low = [a.lower() for a in A]
    if 'wrought' in low and not where(W_KEEP, b, c, v):
        S = toks(out); B = [x[0] for x in S]; ed = []
        for op, i, j, x, y in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
            for q in range(x, y):
                if (op != 'equal' and B[q] == 'worked' and 'wrought' in low[i:j]) or (op == 'equal' and B[q] == 'wrought' and not re.match(r'\s+stones', out[S[q][2]:])):
                    w = wrought(out, re.compile(B[q]).match(out, S[q][1]), ref)
                    ed.append((S[q][1], S[q][2], w))
        for s, e, w in reversed(ed): out = out[:s]+w+out[e:]
    if 'heed' in low:
        def cap(m, w): return w[0].upper()+w[1:] if m.group()[0].isupper() else w
        T = r'\b[Tt]ake care '
        fixed = {'SIR6:13':(T+'of', 'be on your guard with'), 'SIR11:33':(T+'of', 'beware of'), 'ECC4:13':(r'\btake care', 'take warning'),
                 'EZK33:4':(r'\btake care', 'take warning'), 'DEU32:46':(r'\b[Tt]ake care', 'pay attention'), 'JER17:21':(T+'to', 'watch over'),
                 '1SA19:2':(T+'to yourself', 'be on your guard'), 'EXO23:21':(T+'to yourself', 'be on your guard')}
        if ref in fixed: out = re.sub(fixed[ref][0], lambda m: cap(m, fixed[ref][1]), out)
        out = re.sub(T+r'to yoursel(?:f|ves)(?=,? (?:that|lest|in)\b)', lambda m: cap(m, 'be careful'), out)
        out = re.sub(T+r'to (yoursel(?:f|ves))', lambda m: cap(m, 'watch ')+m.group(1), out)
        out = re.sub(T+r'to (?=(?:my|your|their|his) ways?\b)', lambda m: cap(m, 'watch '), out)
        out = re.sub(T+r'to (?!do\b|keep\b|speak\b|love\b)', lambda m: cap(m, 'pay attention to '), out)
        out = re.sub(r'\btake you heed to your spirit', 'watch your spirit', out)
        out = re.sub(r'\btake you great heed to', 'take great care to', out)
    if 'insomuch' in low:
        if ref in ('2MA1:11', 'WIS14:29', 'WIS19:13'):
            out = re.sub(r'\b([Tt])o such a degree as\b', lambda m: ('I' if m.group(1)=='T' else 'i')+'nasmuch as', out)
        out = re.sub(r'\b([Tt])o such a degree (?:as|that)\b', lambda m: ('S' if m.group(1)=='T' else 's')+'o that', out)
    if 'fain' in low: out = re.sub(r'\b(was|were) gladly to\b', r'\1 glad to', out)
    if ref == '3MA7:19': out = out.replace('their stay temporarily', 'their stay')
    return out

# ---------------------------------------------------------------- engine
TOK = re.compile(r"(\\\+?[a-z]+\d*\*?)|([^\W\d_]+(?:['’][^\W\d_]+)*)|(\d+[a-z]?)|([^\w\s])")
def toks(s): return [(m.group(), m.start(), m.end()) for m in TOK.finditer(s) if not m.group(1) and not m.group(3)]

def split(p):
    """[(chapter, verse, text)] whose texts concatenate back to the file."""
    s = open(p, encoding='utf-8', newline='').read(); c = v = '0'; out = []
    for part in re.split(r'(\\c \S+|\\v \S+)', s):
        if part.startswith('\\c '): c, v = part[3:], '0'; out.append((None, None, part))
        elif part.startswith('\\v '): v = part[3:]; out.append((None, None, part))
        else: out.append((c, v, part))
    return out

def like(src, w): return w.upper() if len(src)>1 and src.isupper() else w[0].upper()+w[1:] if src[0].isupper() else w

def fix_verse(orig, mod, b, c, v):
    ref = f'{b}{c}:{v}'; A = [x[0] for x in toks(orig)]; S = toks(mod); B = [x[0] for x in S]
    ed = []                                        # (start, end, text)
    def put(q, w, q2=None):
        if B[q] != w or q2: ed.append((S[q][1], S[q2 or q][2], w))
    for op, i, j, x, y in difflib.SequenceMatcher(None, A, B, autojunk=False).get_opcodes():
        src = A[i:j]; used = set(); q = x
        while q < y:
            w = B[q]; lw = w.lower(); nxt = B[q+1] if q+1 < len(B) else '.'
            if op == 'equal':
                a = lw
                if a == 'art':
                    if not where(ART_NOUN, b, c, v): put(q, like(w, 'are'))
                elif a in ('hast','hath','dost','doth','wast','wert','shalt','wilt','didst','hadst') : put(q, like(w, SPECIAL.get(a) or {'doth':'does'}[a]))
                elif a == 'thine' and PREDICATE.match(nxt): put(q, like(w, 'yours'))
                elif a in LEFT and not (a=='ye' and nxt=='.'): put(q, like(w, LEFT[a]))
                elif w.islower() and a != 'meanest' and re.search(r'(eth|est|edst|rdst|saith)$', a) and modern_verb(a): put(q, modern_verb(a))
                q += 1; continue
            # wrong-name repair: take source names in order
            hit = None
            for n, a in enumerate(src):
                if n in used or a not in N: continue
                if a in B[x:y]: continue
                hit = (n, a); break
            if hit and w[0].isupper():
                n, a = hit; new = name_for(a, b, c, v); k = q
                while k+2 < y and B[k+1] == '-' and S[k][2] == S[k+1][1]: k += 2     # Ir-nahash
                poss = a.lower() in ('some','same')          # ordinary words, not names
                is_name = B[q] in ('Shammah','Shuham') if poss else B[q] not in ('You','Your','He','Have','Will','Said')
                if is_name and B[q] not in src:
                    used.add(n)
                    if new: put(q, new, k if k > q else None)
                    q = k+1; continue
            if w == 'He' and nxt == 'who' and 'he' in src and 'He' not in src and not (q and B[q-1] in '“‘'): put(q, 'he')
            elif lw == 'yours' and not PREDICATE.match(nxt): put(q, like(w, 'your'))
            elif lw == 'who' and nxt.lower() in WHO_NEXT and 'who' not in src and 'whom' not in src:
                for new, refs in WHO.items():
                    if ref in refs.split(): put(q, new)
            elif lw in ('dost','wast','wert','shalt','wouldest','shouldest','hast','hath'): put(q, like(w, SPECIAL.get(lw,'has')))
            elif lw == 'art' and not where(ART_NOUN, b, c, v): put(q, like(w, 'are'))
            elif lw in LEFT and lw != 'thine' and w not in ('Ye',): put(q, like(w, LEFT[lw]))
            else:
                for a in src:
                    if a.lower() in NOT_VERBS or re.search(r'ieth$', a) and modern_verb(a) is None:
                        if lw in naive_forms(a) and lw not in [s.lower() for s in src]: put(q, a); break
                    elif re.search(r'(eth|est)$', a) and modern_verb(a):
                        good = modern_verb(a)
                        if lw in naive_forms(a) and lw != good and not a[0].isupper() | (a in N): put(q, like(w, good)); break
                else:
                    if w.islower() and re.search(r'(eth|edst|saith)$', lw) and modern_verb(lw): put(q, modern_verb(lw))
            q += 1
    out = mod
    for s, e, w in sorted(set(ed), reverse=True): out = out[:s]+w+out[e:]
    # phrase-level repairs
    ol = ' '.join(A).lower()
    if re.search(r'from (whence|thence|whither)', ol):
        out = re.sub(r'\b([Ff])rom from (where|there)\b', r'\1rom \2', out)
    out = re.sub(r'\b(he|she) \1 said\b', r'\1 said \1', out)
    out = re.sub(r'\bhe had he said would\b', 'he had said he would', out)
    for pat, rep in V.get(ref, ()): out = re.sub(pat, rep, out)
    return smooth(orig, fix_dont(out), ref, b, c, v)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('original'); ap.add_argument('modernized'); ap.add_argument('--dry-run', action='store_true'); ap.add_argument('--log')
    z = ap.parse_args(); total = files = 0; log = []
    for f in sorted(glob.glob(os.path.join(z.modernized, '*.usfm'))):
        b = os.path.basename(f)[:3]; g = glob.glob(os.path.join(z.original, f'*{b}eng*.usfm')) or glob.glob(os.path.join(z.original, f'*{b}*.usfm'))
        if not g:   # Greek Daniel (DAG) was modernized from the World English Bible, not from Brenton
            g = glob.glob(os.path.join(os.path.dirname(os.path.abspath(z.original)), 'engwebu_usfm', f'*{b}*.usfm'))
        if not g: print('no original for', b, '- skipped'); continue
        O = collections.defaultdict(str)
        for c, v, t in split(g[0]):
            if c: O[(c, v)] += re.sub(r'\\\+?w ([^|\\]*)(\|[^\\]*)?\\\+?w\*', r'\1', t)
        M = collections.OrderedDict()
        parts = split(f); new = []; n = 0
        for c, v, t in parts:
            if c and (c, v) in O and t.strip():
                u = fix_verse(O[(c, v)], t, b, c, v)
                if u != t: n += 1; log.append((f'{b} {c}:{v}', ' '.join(t.split()), ' '.join(u.split())))
                t = u
            new.append(t)
        if n:
            files += 1; total += n
            if not z.dry_run: open(f, 'w', encoding='utf-8', newline='').write(''.join(new))
    print(f'{total} verses changed in {files} files')
    if z.log:
        with open(z.log, 'w', encoding='utf-8') as h:
            h.write('ref\tbefore\tafter\n'); h.writelines('\t'.join(r)+'\n' for r in log)
if __name__ == '__main__': main()
