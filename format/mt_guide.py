"""Build MT formatting guides: renumber a Masoretic-based USFM edition to LXX versification.

Assumptions (check with the audit report):
  * versification_links.tsv columns: book, from_tradition, from_chapter, from_verse, to_tradition, to_ref
  * only MT -> LXX rows are used (Vulgate rows are ignored)
  * an MT verse with NO row keeps its own chapter:verse (rows list only the verses that move)
  * a row whose to_ref cannot be parsed (empty, '-', etc.) means "no LXX counterpart"
"""
import csv
import re
from pathlib import Path

from lxx_common import MARK_MAP, PARA_MARKERS, PURE_PARA, parse_chapter, vint

USFM = set("GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SNG "
           "ISA JER LAM EZK DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL".split())
ALIASES = {"exod": "EXO", "ex": "EXO", "deut": "DEU", "josh": "JOS", "judg": "JDG", "1sam": "1SA",
           "2sam": "2SA", "1kgs": "1KI", "2kgs": "2KI", "1kings": "1KI", "2kings": "2KI",
           "1chr": "1CH", "2chr": "2CH", "ezra": "EZR", "esth": "EST", "ps": "PSA", "pss": "PSA",
           "psalm": "PSA", "psalms": "PSA", "prov": "PRO", "eccl": "ECC", "qoh": "ECC",
           "song": "SNG", "cant": "SNG", "sos": "SNG", "songofsongs": "SNG", "ezek": "EZK",
           "eze": "EZK", "joel": "JOL", "amos": "AMO", "obad": "OBA", "jonah": "JON",
           "nah": "NAM", "zeph": "ZEP", "zech": "ZEC", "genesis": "GEN", "exodus": "EXO"}


def usfm_code(name):
    k = re.sub(r"[\s.]", "", name).lower()
    return k.upper() if k.upper() in USFM else ALIASES.get(k, k.upper())


# --- cleaning MT text down to what the guide needs -------------------------------------
FOOT = re.compile(r"\\(f|fe|x|ef|ex)\s.*?\\\1\*", re.S)
WORD = re.compile(r"\\\+?w\s+([^|\\]*?)(?:\|[^\\]*)?\\\+?w\*")
CHAR = re.compile(r"\\\+?[A-Za-z]+\d?\*?")
LINE_MARK = re.compile(rf"^(\\{PARA_MARKERS})(?=\s|$)\s*(.*)$")
HEAD_LINE = re.compile(r"^\\(s\d?|ms\d?|sp|qa)\s+(.*\S)\s*$")
D_LINE = re.compile(r"^\\d(?:\s+(.*))?$")


def norm_mark(marker):
    """\\pmo etc. -> a marker the model can emit as an op (see MARK_MAP)."""
    name = marker.strip().lstrip("\\")
    return "\\" + MARK_MAP.get(name, name)


def clean_inline(s):
    s = WORD.sub(r"\1", FOOT.sub("", s))      # headings can carry footnotes too
    s = CHAR.sub("", s)
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def clean_text(text):
    text = FOOT.sub("", text)
    out = []
    for line in text.split("\n"):
        m = LINE_MARK.match(line.strip())
        line = (norm_mark(m.group(1)) + " " + clean_inline(m.group(2))).rstrip() if m else clean_inline(line)
        if line:
            out.append(line)
    return "\n".join(out)


def split_pre(pre):
    """pre-lines of an MT verse -> (headings [(marker,text)], marks [raw marker lines])."""
    heads, marks = [], []
    for ln in pre:
        h = HEAD_LINE.match(ln)
        d = D_LINE.match(ln)
        if h:
            heads.append((h.group(1), clean_inline(h.group(2))))
        elif d:
            marks.append(("\\d " + clean_inline(d.group(1) or "")).rstrip())
        elif PURE_PARA.match(ln):
            marks.append(norm_mark(ln))
        # anything else (\r, \mr, \sr ...) is deliberately not copied
    return heads, marks


# --- loading -------------------------------------------------------------------------------
def load_mt_books(mt_path):
    path = Path(mt_path)
    files = [path] if path.is_file() else sorted(p for p in path.iterdir()
                                                 if p.suffix.lower() in {".usfm", ".sfm"})
    books = {}
    for p in files:
        text = p.read_text(encoding="utf-8").replace("\r\n", "\n")
        m = re.search(r"(?m)^\\id\s+(\w{3})", text)
        code = usfm_code(m.group(1) if m else p.stem)
        recs, seq = [], 0
        for raw in re.split(r"(?m)^(?=\\c\s)", text)[1:]:
            ch = parse_chapter(raw)
            for v in ch.verses:
                recs.append({"ch": ch.number, "v": vint(v.num), "pre": v.pre,
                             "text": clean_text(v.text), "seq": seq})
                seq += 1
        books[code] = recs
    return books


def load_links(tsv_path):
    """-> ({USFM code: {(mt_ch, mt_v): (lxx_ch, lxx_v) | None}}, set of unrecognised book names)"""
    links, unknown = {}, set()
    with open(tsv_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row["from_tradition"].strip().upper() != "MT" or row["to_tradition"].strip().upper() != "LXX":
                continue
            code = usfm_code(row["book"])
            if code not in USFM and not re.match(r"^[0-9A-Z]{3}$", code):
                unknown.add(row["book"])
            try:
                key = (int(row["from_chapter"]), vint(row["from_verse"].strip()))
            except (ValueError, AttributeError):
                continue
            t = re.match(r"^\s*(\d+):(\d+)", row["to_ref"] or "")
            links.setdefault(code, {}).setdefault(key, (int(t.group(1)), int(t.group(2))) if t else None)
    return links, unknown


# --- guide construction ------------------------------------------------------------------
def build_guides(mt_recs, book_links, lxx_verse_sets):
    """Return ({lxx_chapter: guide dict}, audit dict). guide = {"text", "headings", "n_verses"}."""
    audit = {"mt_unmapped": [], "mt_no_lxx_verse": [], "lxx_without_mt": {}, "mt_lost_headings": 0}
    entries, carry = {}, []
    for r in mt_recs:                                    # MT document order
        heads, marks = split_pre(r["pre"])
        tgt = book_links.get((r["ch"], r["v"]), (r["ch"], r["v"]))
        if tgt is None:
            carry += heads
            audit["mt_unmapped"].append(f"{r['ch']}:{r['v']}")
            continue
        entries.setdefault(tgt[0], []).append({"v": tgt[1], "seq": r["seq"], "heads": carry + heads,
                                               "marks": marks, "text": r["text"], "mt": f"{r['ch']}:{r['v']}"})
        carry = []
    audit["mt_lost_headings"] += len(carry)

    guides = {}
    for ch, ents in entries.items():
        vs = lxx_verse_sets.get(ch)
        if not vs:
            audit["mt_no_lxx_verse"] += [e["mt"] for e in ents]
            continue
        ents.sort(key=lambda e: (e["v"], e["seq"]))
        kept, hold = [], []
        for e in ents:
            if e["v"] not in vs:
                hold += e["heads"]
                audit["mt_no_lxx_verse"].append(e["mt"])
                continue
            e["heads"] = hold + e["heads"]
            hold = []
            kept.append(e)
        audit["mt_lost_headings"] += len(hold)
        headings, lines, n = {}, [], 0
        for e in kept:
            for mk, tx in e["heads"]:
                n += 1
                headings[f"H{n}"] = {"marker": mk, "text": tx}
                lines.append(f"\\{mk} {{H{n}}} {tx}")
            marks, prefix = e["marks"], ""
            if marks:
                if re.match(r"^\\\w+$", marks[-1]):      # bare marker: join to the verse line
                    lines += marks[:-1]
                    prefix = marks[-1] + " "
                else:
                    lines += marks
            tl = e["text"].split("\n")
            lines.append(f"{prefix}\\v {e['v']} {tl[0]}".rstrip())
            lines += tl[1:]
        guides[ch] = {"text": "\n".join(lines), "headings": headings, "n_verses": len(kept)}
        missing = sorted(vs - {e["v"] for e in kept})
        if missing:
            audit["lxx_without_mt"][ch] = missing
    for ch, vs in lxx_verse_sets.items():
        if ch not in guides:
            audit["lxx_without_mt"][ch] = sorted(vs)
    return guides, audit
