#!/usr/bin/env python3
"""Apply LLM insertion patches to the original LXX USFM chapters, deterministically.

Usage:
  python apply_patches.py --workdir work --results results.jsonl --out enriched/

The LLM never supplies text. Heading text comes from work/guides/*.json (i.e. from the MT
edition) by id; everything else is markers/quote characters at validated anchor positions, or
(for F ops) an existing footnote lifted from directly before an anchor and dropped in directly
after it - the footnote's own wording is never touched, only its position.
After patching, the chapter is compared to the original with all paragraph markers, curly
quotes and inserted heading lines removed (and, if any footnotes moved, with footnotes stripped
from both sides and their multiset of exact spans compared separately). Any difference => the
chapter falls back to the untouched original and is listed in work/failed_ids.txt.
"""
import argparse
import difflib
import json
import re
from collections import Counter
from pathlib import Path

from lxx_common import (OPENERS, PARA_MARKERS, PARA_OPS, PROSE_BREAK_OPS, PURE_PARA, QUOTE_OPS,
                        extract_result, parse_chapter)

PROTECTED = re.compile(r"\\(f|fe|x)\s.*?\\\1\*", re.S)   # footnotes / cross-refs
# footnote body may not contain a closing marker, so a match can never swallow neighbouring text
_FN_BODY = r"\\(?:f|fe|x)\s(?:(?!\\(?:f|fe|x)\*).)*\\(?:f|fe|x)\*"
CANON_MARK = re.compile(rf"(?m)^\\(?:{PARA_MARKERS}|d)(?=\s|$)")


# --- sentence-boundary check for prose paragraph breaks ----------------------------
SENT_END = re.compile(r"[.?!][\"'\u201d\u2019)\]]*$")


def ends_sentence(s):
    t = PROTECTED.sub("", s).rstrip()
    return t == "" or bool(SENT_END.search(t))


def break_is_sentence_boundary(verses, i, v, pos, at_start):
    """A prose paragraph (or heading) may only start where the LXX sentence has ended."""
    if at_start:
        return i == 0 or ends_sentence(verses[i - 1].text)
    return ends_sentence(v.text[:pos])


# --- footnote relocation (footnote placed BEFORE its referent -> move AFTER it) ------
# Which footnote is "about" which words can't be decided deterministically (the footnote's
# wording is often a paraphrase, not a keyword match) - so the model decides via F ops
# (see SYSTEM_PROMPT) and this just performs the move, after checking it's a footnote that
# is genuinely adjacent to the anchor the model named. No footnote text is ever altered.
FN_ONLY = r"\\(?P<t>f|fe)\s.*?\\(?P=t)\*"
FN_SPAN = re.compile(FN_ONLY, re.S)


def footnote_list(s):
    return sorted(m.group(0) for m in FN_SPAN.finditer(s))


def compute_footnote_move(v, op):
    """For an F op: if a footnote sits immediately before the named anchor, return
    (new_verse_text, move_record). Otherwise return (None, reason_string)."""
    anchor, n = op.get("a"), int(op.get("n") or 1)
    label = f"v{v.num} F {anchor!r}"
    if not anchor:
        return None, f"{label}: missing anchor"
    m, count = find_anchor(v.text, anchor, n)
    if m is None:
        return None, f"{label}: anchor not found (matches={count}, n={n})"
    j = m.start()
    opener = re.search(r"\\\+?" + CHAR_KINDS + r" $", v.text[:j])
    if opener:                                          # anchor opens a styled run: \f ...\f*\add truth\add*
        j = opener.start()
    while j > 0 and v.text[j - 1] in " \t":            # skip whitespace back to the footnote
        j -= 1
    fnm = next((fm for fm in FN_SPAN.finditer(v.text) if fm.end() == j), None)
    if fnm is None:
        return None, f"{label}: anchor is not immediately preceded by a footnote"
    fn_text = fnm.group(0)
    removed = fnm.end() - fnm.start()
    new_text = v.text[:fnm.start()] + v.text[fnm.end():]     # lift the footnote out...
    end = m.end() - removed
    closer = re.match(r"\\\+?" + CHAR_KINDS + r"\*", new_text[end:]) if opener else None
    if closer:                                               # (outside the styled run it closed)
        end += closer.end()
    new_text = new_text[:end] + fn_text + new_text[end:]     # ...and drop it after the anchor
    return new_text, {"v": v.num, "anchor": v.text[m.start():m.end()]}


def canon(s):
    s = CANON_MARK.sub("", s)
    s = re.sub("[\u201c\u201d\u2018\u2019]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    # Brenton often has no space after a dash or a footnote ("—and", "\f*and"); a line break
    # inserted there adds one, which is not a change to the text.
    return re.sub(r" ?(—) ?|(\\f\*) ", r"\1\2", s)


def strip_inserted(new, heading_lines):
    pool, out = Counter(heading_lines), []
    for ln in new.split("\n"):
        if pool.get(ln, 0) > 0:
            pool[ln] -= 1
            continue
        out.append(ln)
    return "\n".join(out)


def closer_pos(text, end):
    """Where a closing quote goes, given `end` = index just after its anchor.

    American convention: . , ? ! stay inside the quote (skip past them if the anchor stopped
    short); : and ; stay outside, so a closer never lands after one. If the anchor itself ends
    on : or ; the closer moves back before it. This also covers a speech that ends mid-verse
    and is followed by narration after a colon (...you\u201d: for the mouth of the Lord...).
    """
    while end > 0 and text[end - 1] in ":;":
        end -= 1
    while end < len(text) and text[end] in ".,?!":
        end += 1
    return end


BAD_QUOTE_PUNCT = re.compile(r"[:;][\u201d\u2019]|\s[\u201d]")   # closer after : or ; / after a space


def find_anchor(text, anchor, n):
    words = anchor.split()
    if not words:
        return None, 0
    gap = r"\s+(?:" + _FN_BODY + r"\s*)*"          # words may be separated by a footnote
    pat = re.compile(r"(?<!\w)" + gap.join(re.escape(w) for w in words) + r"(?!\w)", re.S)
    prot = [(m.start(), m.end()) for m in PROTECTED.finditer(text)]
    ms = [m for m in pat.finditer(text) if not any(s <= m.start() < e for s, e in prot)]
    if not ms:
        ms = [m for m in find_anchor_loose(text, words)
              if not any(s <= m.start() < e for s, e in prot)]
    if not ms or n < 1 or n > len(ms):
        return None, len(ms)
    return ms[n - 1], len(ms)


CHAR_KINDS = r"(?:add|nd|sc|wj|it|bd|em|bdit|qt|tl|k|w|pn|qs)"
CHAR_MARK = re.compile(r"\\\+?" + CHAR_KINDS + r"(?:\*| )")
SKIP_SPAN = re.compile(_FN_BODY + "|" + CHAR_MARK.pattern, re.S)


class Span:
    """A match-like (start, end) pair."""
    def __init__(self, s, e):
        self._s, self._e = s, e

    def start(self):
        return self._s

    def end(self):
        return self._e


def find_anchor_loose(text, words):
    """Fallback when the anchor's words are split by character markers or footnotes that the
    model left out ("\\add the captives\\add*", "he \\f ...\\f*shall surely die"). Searches a
    copy of the text with those removed, then maps the match back. An opener lands before any
    character marker that opens on its first word; a closer lands after any that closes on its
    last word."""
    plain, pos, i = [], [], 0
    for m in SKIP_SPAN.finditer(text):
        for j in range(i, m.start()):
            plain.append(text[j]); pos.append(j)
        if m.group(0)[1:2] in ("f", "x") and m.start() > 0 and text[m.start() - 1].isalnum() \
                and m.end() < len(text) and text[m.end()].isalnum():
            plain.append(" "); pos.append(m.start())       # a footnote between words separates them
        i = m.end()
    for j in range(i, len(text)):
        plain.append(text[j]); pos.append(j)
    plain = "".join(plain)
    pat = re.compile(r"(?<!\w)" + r"\s+".join(re.escape(w) for w in words) + r"(?!\w)")
    out = []
    for m in pat.finditer(plain):
        s, e = pos[m.start()], pos[m.end() - 1] + 1
        while True:                                     # opener before an opening marker
            b = re.search(r"\\\+?" + CHAR_KINDS + " $", text[:s])
            if not b:
                break
            s = b.start()
        while True:                                     # closer after a closing marker
            a = re.match(r"\\\+?" + CHAR_KINDS + r"\*", text[e:])
            if not a:
                break
            e += a.end()
        out.append(Span(s, e))
    return out


def build_text(text, items):
    items = sorted(items, key=lambda x: (x[0], x[1], x[2]))
    buf, last = "", 0
    for pos, _prio, _seq, s in items:
        buf += text[last:pos]
        last = pos
        if s.startswith("\n"):
            buf = buf.rstrip()
        buf += s
    return buf + text[last:]


def quotes_outside_markers(text):
    """An opening quote goes before a character marker that starts on the same word
    (“\\add If\\add*, not \\add “If\\add*); a closing quote goes after one that ends there."""
    text = re.sub(r"(\\\+?" + CHAR_KINDS + r" )([“‘]+)", r"\2\1", text)
    return re.sub(r"([”’]+)(\\\+?" + CHAR_KINDS + r"\*)", r"\2\1", text)


PROSE_PARA = re.compile(r"\\(?:p|m|nb|pmo|pi\d?)(?=\s|$)")
QUOTE_CHAR = re.compile("[\u201c\u201d\u2018\u2019]")
PAIR = {"\u201c": "\u201d", "\u2018": "\u2019"}


def continue_quotes(chapter):
    """Reopen a speech that runs on into a new prose paragraph: the new paragraph starts with
    the open quote marks again (\u201c, or \u201c\u2018 for a quote within a quote). Done only when
    the next quote mark after the paragraph break closes the open speech, so a speech that
    really ended is left alone. Returns (text, [verse refs changed])."""
    lines = chapter.split("\n")
    lead_re = re.compile(r"\s*(?:\\[\w+]+\*?(?:\s+|$)(?:\d\S*\s+)?)*")
    stack, cands, changed = [], [], []            # cands: [target line or None, saved stack], ...
    for i, ln in enumerate(lines):
        if ln.startswith("\\c ") or re.match(r"\\(?:s\d?|ms\d?|r|d|b)(?=\s|$)", ln):
            continue
        body = PROTECTED.sub(lambda m: " " * len(m.group(0)), ln)
        has_text = bool(re.sub(r"\\v \S+", "", body[lead_re.match(body).end():]).strip())
        if PROSE_PARA.match(ln) and stack:
            run = re.match("[\u201c\u2018]*", body[lead_re.match(body).end():]).group(0)
            if not run:
                cands.append([i if has_text else None, list(stack)])
            else:
                stack = stack[:len(run)] if list(run) == stack[:len(run)] else []
        elif cands and cands[-1][0] is None and has_text:
            cands[-1][0] = i
        for m in QUOTE_CHAR.finditer(body):
            q = m.group(0)
            if q == "\u2019" and 0 < m.start() < len(body) - 1 and body[m.start() - 1].isalpha() \
                    and body[m.start() + 1].isalpha():
                continue                               # apostrophe
            if cands and cands[0][0] is not None:
                st = cands[0][1]
                if q == PAIR[st[-1]] or (q in PAIR and q != st[-1]):  # the speech goes on (it closes,
                    # or a quote opens inside it): reopen it in each paragraph
                    for j, _ in (c for c in cands if c[0] is not None):
                        at = lead_re.match(lines[j]).end()
                        lines[j] = quotes_outside_markers(lines[j][:at] + "".join(st) + lines[j][at:])
                        vm = re.search(r"\\v (\S+)", lines[j])
                        changed.append(vm.group(1) if vm else "?")
                else:                                  # it had ended
                    stack = []
                cands = []
            if q in PAIR:
                stack.append(q)
            elif stack and PAIR[stack[-1]] == q:
                stack.pop()
            else:
                stack = []
    return "\n".join(lines), changed


# insertion priority at the same position: closers, headings, paragraph breaks, openers
P_CLOSE, P_HEAD, P_PARA, P_OPEN = 0, 1, 2, 3


def enrich_chapter(ch, ops, guide=None, strict=False, keep_existing=False, fn_mode="move"):
    heads_def = (guide or {}).get("headings", {})
    if guide and not keep_existing:                      # mirror the MT: drop old paragraph markers
        for v in ch.verses:
            v.pre = [x for x in v.pre if not PURE_PARA.match(x)]
    rep = {"applied": 0, "skipped": [], "ambiguous": [], "auto": [], "quotes": {},
           "heading_lines": [], "unplaced_headings": [], "declined": [], "fn_moves": []}
    by_num = {v.num: v for v in ch.verses}

    # F ops (footnote reposition) run first and mutate v.text directly, before anchor
    # positions for every other op are computed against it.
    for op in ops:
        if op.get("op") != "F":
            continue
        vnum = str(op.get("v", "")).strip()
        v = by_num.get(vnum)
        if v is None:
            rep["skipped"].append(f"v{vnum} F {op.get('a')!r}: no such verse")
            continue
        if fn_mode == "off":
            rep["skipped"].append(f"v{vnum} F {op.get('a')!r}: footnote ops disabled (--footnotes off)")
            continue
        new_text, result = compute_footnote_move(v, op)
        if new_text is None:
            rep["skipped"].append(result)
            continue
        result["applied"] = fn_mode == "move"
        rep["fn_moves"].append(result)
        if fn_mode == "move":
            v.text = new_text
        rep["applied"] += 1

    vidx = {v.num: i for i, v in enumerate(ch.verses)}
    ins = {v.num: [] for v in ch.verses}
    prot = {v.num: [(m.start(), m.end()) for m in PROTECTED.finditer(v.text)] for v in ch.verses}
    markers, blanks, vheads = {}, set(), {}
    mid_head, mid_para, used = {}, {}, set()

    for seq, op in enumerate(ops):
        try:
            vnum, kind = str(op["v"]).strip(), op["op"]
            anchor, n = op.get("a"), int(op.get("n") or 1)
        except Exception:
            rep["skipped"].append(f"malformed op {op!r}")
            continue
        if kind == "F":
            continue                                    # handled in the pre-pass above
        label = f"v{vnum} {kind} {anchor!r}" + (f" h={op.get('h')}" if kind == "H" else "")
        v = by_num.get(vnum)
        if v is None:
            rep["skipped"].append(f"{label}: no such verse")
            continue
        m = None
        if anchor is not None:
            m, count = find_anchor(v.text, anchor, n)
            if m is None:
                rep["skipped"].append(f"{label}: anchor not found (matches={count}, n={n})")
                continue
            if count > 1:
                if strict and n == 1:
                    rep["skipped"].append(f"{label}: ambiguous anchor")
                    continue
                rep["ambiguous"].append(label)

        if kind in QUOTE_OPS:
            if m is None and kind in OPENERS:            # no anchor: the quote opens the verse
                pos = 0                                   # (a speech continuing into a new paragraph)
            elif m is None:
                rep["skipped"].append(f"{label}: quote needs anchor")
                continue
            elif kind in OPENERS:
                pos = m.start()
            else:
                pos = closer_pos(v.text, m.end())
        elif kind in PARA_OPS or kind in ("b", "H"):
            pos = 0 if m is None else m.start()
        else:
            rep["skipped"].append(f"{label}: unknown op")
            continue
        at_start = PROTECTED.sub("", v.text[:pos]).strip() == ""    # a leading footnote doesn't count
        if not at_start and any(s < pos < e for s, e in prot[vnum]):
            rep["skipped"].append(f"{label}: inside footnote/xref")
            continue
        if (kind in PROSE_BREAK_OPS or kind == "H") and \
                not break_is_sentence_boundary(ch.verses, vidx[vnum], v, pos, at_start):
            rep["declined"].append(f"{label}: would start a paragraph/heading mid-sentence")
            continue

        if kind in QUOTE_OPS:
            ins[vnum].append((pos, P_OPEN if kind in OPENERS else P_CLOSE, seq, kind))
            rep["quotes"][kind] = rep["quotes"].get(kind, 0) + 1
        elif kind == "b":
            if not at_start:
                rep["skipped"].append(f"{label}: \\b only allowed at verse start")
                continue
            blanks.add(vnum)
        elif kind == "H":
            hid = op.get("h")
            rec = heads_def.get(hid)
            if rec is None:
                rep["skipped"].append(f"{label}: unknown heading id")
                continue
            if hid in used:
                rep["skipped"].append(f"{label}: heading already placed")
                continue
            line = f"\\{rec['marker']} {rec['text']}"
            if at_start:
                vheads.setdefault(vnum, []).append(line)
            else:
                ins[vnum].append((pos, P_HEAD, seq, "\n" + line))
                mid_head.setdefault(vnum, set()).add(pos)
            used.add(hid)
            rep["heading_lines"].append(line)
        else:                                            # paragraph / poetry marker
            if at_start:
                if vnum in markers:
                    rep["skipped"].append(f"{label}: duplicate verse-start marker")
                    continue
                markers[vnum] = kind
            elif kind == "d":
                rep["skipped"].append(f"{label}: \\d only allowed at verse start")
                continue
            else:
                ins[vnum].append((pos, P_PARA, seq, f"\n\\{kind} "))
                mid_para.setdefault(vnum, set()).add(pos)
        rep["applied"] += 1

    # Structural safety nets (needed for valid USFM, not creative choices)
    for vnum, poss in mid_head.items():
        for pos in poss - mid_para.get(vnum, set()):
            ins[vnum].append((pos, P_PARA, 10**6 + pos, "\n\\p "))
            rep["auto"].append(f"v{vnum}: added \\p after mid-verse heading")

    def has_marker(v):
        return v.num in markers or any(PURE_PARA.match(x) for x in v.pre)

    for i, v in enumerate(ch.verses):
        prev_d = i > 0 and markers.get(ch.verses[i - 1].num) == "d"
        if (i == 0 or prev_d or v.num in vheads or v.num in blanks) and not has_marker(v):
            markers[v.num] = "q1" if (prev_d or v.num in blanks) else "p"
            rep["auto"].append(f"v{v.num}: added \\{markers[v.num]} (needed for valid structure)")

    lines = [ch.head]
    for v in ch.verses:
        raw_marks = [x for x in v.pre if PURE_PARA.match(x)]
        raw_other = [x for x in v.pre if not PURE_PARA.match(x)]
        mk = markers.get(v.num)
        if mk == "d":                                    # the d op supplies the title marker itself
            raw_other = [x for x in raw_other if x.strip() != "\\d"]
        if mk and raw_marks:
            raw_marks = raw_marks[:-1]                   # the MT-derived marker replaces it
        lines += raw_other + vheads.get(v.num, []) + (["\\b"] if v.num in blanks else []) + raw_marks
        text = quotes_outside_markers(build_text(v.text, ins[v.num]))
        lines.append((f"\\{mk} " if mk else "") + f"\\v {v.num} {text}")
    rep["unplaced_headings"] = sorted(set(heads_def) - used)
    return "\n".join(lines) + "\n", rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True, type=Path)
    ap.add_argument("--results", required=True, nargs="+", type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--strict-anchors", action="store_true",
                    help="reject anchors that occur more than once when n=1")
    ap.add_argument("--keep-existing-paras", action="store_true",
                    help="keep paragraph markers already in the LXX file (default: replace them "
                         "with the MT-derived ones in chapters that have a guide)")
    ap.add_argument("--footnotes", choices=["move", "report", "off"], default="move",
                    help="what to do with F (footnote reposition) ops the model emits: move = apply "
                         "them, relocating the footnote to follow its named referent; report = compute "
                         "and list them in _report.json (fn_moves) without changing the text; "
                         "off = ignore all F ops, footnotes stay exactly where Brenton has them")
    ap.add_argument("--max-skip-ratio", type=float, default=0.25,
                    help="flag a chapter for retry if more than this share of ops were rejected")
    args = ap.parse_args()

    wd = args.workdir
    manifest = json.loads((wd / "manifest.json").read_text())
    patches = {}
    for rp in args.results:
        for line in rp.read_text(encoding="utf-8").splitlines():
            if line.strip():
                # Regex to escape backslashes not followed by valid JSON escape characters
                cleaned_line = re.sub(r'\\(?![/"bfnrtu])', r'\\\\', line)
                cid, data = extract_result(json.loads(cleaned_line))
                if cid and data is not None:
                    patches[cid] = data.get("ops", [])

    args.out.mkdir(parents=True, exist_ok=True)
    report, failed = {}, []

    for book, info in manifest["books"].items():
        pieces = [(wd / info["header"]).read_text(encoding="utf-8")]
        for cid in info["chapters"]:
            raw = (wd / manifest["chapters"][cid]["path"]).read_text(encoding="utf-8")
            if cid not in patches:
                failed.append(cid)
                report[cid] = {"status": "no valid result"}
                pieces.append(raw)
                continue
            gp = wd / "guides" / f"{cid}.json"
            guide = json.loads(gp.read_text(encoding="utf-8")) if gp.exists() else None
            ch = parse_chapter(raw)
            new, rep = enrich_chapter(ch, patches[cid], guide, args.strict_anchors, args.keep_existing_paras,
                                      args.footnotes)
            new, rep["continued_quotes"] = continue_quotes(new)
            total = rep["applied"] + len(rep["skipped"])
            body_new = strip_inserted(new, rep["heading_lines"])
            if any(d["applied"] for d in rep["fn_moves"]):   # footnotes moved: compare text and notes separately
                # Drop footnotes entirely rather than blanking to a space: a moved footnote can end
                # up flush against punctuation with no space on either side, and substituting a
                # space there would create a spurious mismatch against the original spacing.
                nofn = lambda t: canon(FN_SPAN.sub("", t))
                a, b = nofn(raw), nofn(body_new)
                fn_same = footnote_list(raw) == footnote_list(body_new)
            else:
                a, b, fn_same = canon(raw), canon(body_new), True
            if a != b or not fn_same:
                bad = next((t for t in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
                            if t[0] != "equal"), None)
                rep["status"] = "REJECTED: " + ("text differs" if a != b else "footnote text changed") + \
                    (f" near {a[max(0, bad[1]-30):bad[2]+30]!r}" if bad else "")
                failed.append(cid)
                pieces.append(raw)
                rep["fn_moves"] = []                        # fell back to the original: nothing moved
            else:
                q = rep["quotes"]
                imbalance = (q.get("\u201c", 0) != q.get("\u201d", 0)
                             or q.get("\u2018", 0) != q.get("\u2019", 0))
                rep["status"] = "ok" + (" (quote imbalance - check)" if imbalance else "")
                if BAD_QUOTE_PUNCT.search(strip_inserted(new, rep["heading_lines"])):
                    rep["status"] += " (quote punctuation - check)"
                if rep["unplaced_headings"]:
                    rep["status"] += f" ({len(rep['unplaced_headings'])} MT heading(s) unplaced)"
                if total and len(rep["skipped"]) / total > args.max_skip_ratio:
                    rep["status"] += " (many rejected ops - consider retry)"
                    failed.append(cid)
                pieces.append(new)
            report[cid] = rep
        (args.out / f"{book}.usfm").write_text("".join(pieces), encoding="utf-8")

    (args.out / "_report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    (wd / "failed_ids.txt").write_text("\n".join(sorted(set(failed))) + "\n")
    ok = sum(1 for r in report.values() if str(r.get("status", "")).startswith("ok"))
    print(f"chapters ok: {ok}/{len(report)}   flagged for retry: {len(set(failed))} (see {wd/'failed_ids.txt'})")


if __name__ == "__main__":
    main()
