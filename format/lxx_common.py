"""Shared helpers for the LXX USFM enrichment pipeline (parser, schema, prompt)."""
import json
import re
from dataclasses import dataclass, field

# --- USFM patterns ---------------------------------------------------------
# Single source of truth for paragraph/line markers (mt_guide.py and apply_patches.py import it).
# Longer names are listed before their prefixes only for readability; matching is anchored anyway.
PARA_MARKERS = (r"(?:p|m|mi|nb|b|pi\d?|pc|pr|pm|pmo|pmc|pmr|po|ph\d?|"
                r"q\d?|qr|qc|qm\d?|qd|li\d?|lim\d?|lh|lf)")
PURE_PARA = re.compile(rf'^\\{PARA_MARKERS}\s*$')
# Markers the model cannot emit (see PARA_OPS) -> the op that stands in for them in the guide.
# List markers (li#, lim#) are real ops now and are kept as-is; only the unnumbered forms are
# normalised to level 1.
MARK_MAP = {"li": "li1", "lim": "lim1",
            "pmo": "p", "pm": "p", "pmc": "p", "pmr": "p", "po": "p", "pc": "p", "pr": "p"}
HEADING = re.compile(r'^\\(?:s\d?|ms\d?|mr|r|sr|sp|qa|d)(?:\s.*)?$')
VERSE_RE = re.compile(r'\\v\s+(\d+[a-z]?(?:[-\u2013]\d+[a-z]?)?)(?:\s+|$)')

PARA_OPS = ["p", "m", "nb", "q1", "q2", "q3", "q4",
            "li1", "li2", "li3", "li4", "lim1", "lim2", "lim3", "lim4", "d"]   # start a paragraph/line
PROSE_BREAK_OPS = {"p", "m", "nb"}      # prose paragraph starts: only allowed at LXX sentence boundaries
OTHER_OPS = ["b", "H"]                                       # stanza break / heading-by-id
FOOTNOTE_OPS = ["F"]                                          # move a footnote to follow its referent
OPENERS = {"\u201c", "\u2018"}          # “ ‘
CLOSERS = {"\u201d", "\u2019"}          # ” ’
QUOTE_OPS = ["\u201c", "\u201d", "\u2018", "\u2019"]
ALL_OPS = PARA_OPS + OTHER_OPS + QUOTE_OPS + FOOTNOTE_OPS

# --- JSON schema (compact keys keep output tokens, i.e. cost, low) ----------
PATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "ops": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "v": {"type": "string"},
                    "op": {"type": "string", "enum": ALL_OPS},
                    "a": {"type": ["string", "null"]},
                    "h": {"type": ["string", "null"]},
                    "n": {"type": "integer"},
                },
                "required": ["v", "op", "a", "h", "n"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["ops"],
    "additionalProperties": False,
}


def to_gemini_schema(s):
    """Convert the JSON schema to Gemini's OpenAPI-subset dialect."""
    if isinstance(s, dict):
        out = {}
        for k, v in s.items():
            if k == "additionalProperties":
                continue
            if k == "type" and isinstance(v, list):
                non_null = [t for t in v if t != "null"]
                out["type"] = non_null[0]
                if "null" in v:
                    out["nullable"] = True
            else:
                out[k] = to_gemini_schema(v)
        return out
    if isinstance(s, list):
        return [to_gemini_schema(x) for x in s]
    return s


# --- Prompt ------------------------------------------------------------------
SYSTEM_PROMPT = """You annotate ONE chapter of the Brenton English Septuagint (LXX, 1851, KJV-like English) with USFM structure. You never write, quote back, or change scripture text. You output ONLY a JSON object {"ops":[...]} listing insertions; a program applies them.

Each op: {"v": verse number as shown, "op": what to insert, "a": anchor text or null, "h": heading id or null, "n": which occurrence of the anchor within that verse (1 = first)}. Use h only for heading ops (otherwise null).

ANCHORS
- Copy verbatim, character for character, from the LXX verse as shown (same spelling, capitalisation, punctuation). 1-6 words; use the shortest that is unique within the verse, otherwise set n. No backslash markup. Never invent, correct, or modernise words. Anchors always come from the LXX text, never from the MT guide.

FORMATTING: COPY THE MT GUIDE
Your input normally contains an MT FORMATTING GUIDE: the USFM formatting of a Masoretic-based English edition for this same chapter, with its \\v numbers ALREADY CONVERTED to LXX verse numbers, so "\\v 12" in the guide corresponds to [12] in the target chapter. Its wording differs from the LXX; use it only as a model for structure. Reproduce its structure on the LXX text as closely as the LXX allows: the same paragraph breaks, poetry lines and indent levels, stanza breaks, psalm titles and headings.
Format ops (op = p, m, nb, q1, q2, q3, q4, li1, li2, li3, li4, lim1, lim2, lim3, lim4, b, d, H) start a new paragraph/line immediately BEFORE the anchor; a = null means the start of verse v.
- If the guide gives a verse its own marker (e.g. "\\q1 \\v 5 ..." or a marker line just above it), give LXX verse v the same marker with a = null. If the guide has no marker on a verse (it continues the previous line or paragraph), emit nothing for it.
- If the guide breaks a line inside a verse (a later line such as "\\q2 ..." within the same verse), emit that marker mid-verse, with a = the first words of the LXX clause that corresponds in meaning. The LXX often words, splits or orders things differently: align by meaning, and if the LXX verse has no clear counterpart, omit the op.
- li1-li4 / lim1-lim4: list items and embedded list items. Treat them like q ops (same placement rules) but copy the guide's marker exactly: never turn a list marker into a q marker or vice versa.
- b: blank line between stanzas; shown in the guide as a bare "\\b" line; use only with a = null.
- d: psalm title. Where the guide shows \\d, tag the LXX's own title text: d with a = null at the start of the verse that begins with the title. If the title is followed by the psalm's first line inside the same verse, also put a q op at the anchor where the poem begins. Emit d only if the LXX text actually contains a title.
- H: heading. The guide lists headings as "\\s1 {H3} Some heading". To insert one, emit {"v":..,"op":"H","a":..,"h":"H3","n":..} at the LXX verse (a = null for the verse start) where that section begins. Give the id ONLY; never write heading text. Use each id at most once; omit it if that section is absent from the LXX. Also emit the paragraph/poetry op that the guide has at that spot, as its own op.
- SENTENCE BOUNDARIES: a prose paragraph op (p, m, nb) or an H op may only go where an LXX sentence ENDS: at the start of the chapter, at the start of a verse whose previous LXX verse ends with . ? or !, or mid-verse right after a . ? or !. If the LXX sentence is still running at that spot (previous text ends in a comma, semicolon, colon or mid-clause), OMIT the op, even though the guide breaks there: the MT often divides sentences differently. Poetry and list lines (q1-q4, li*, lim*) and d are exempt.
- Do not invent breaks the guide does not have. If an LXX verse has no counterpart in the guide, leave it alone unless the surrounding pattern makes the answer obvious.
- If the guide says "none" (LXX-only material), emit NO formatting ops, only quote ops.

QUOTE OPS (op = the character itself: \u201c \u201d \u2018 \u2019): insert that character. Openers (\u201c \u2018) go immediately BEFORE the anchor; closers (\u201d \u2019) go immediately AFTER the anchor.
- Quote only direct speech (spoken words, prayers, oracles delivered as speech, e.g. after "said," / "saying,"). Not indirect speech, not narration, not titles.
- Outer level \u201c \u201d; speech inside speech \u2018 \u2019.
- Opener anchor = first words of the speech. Closer anchor = last words of the speech INCLUDING its final punctuation (e.g. "into the land.").
- Anchor a closer on the last word of the speech. A colon or semicolon that follows the speech stays outside the quote (the engine puts the closer before it), and a closer is never placed after one. Periods, commas, question marks and exclamation marks belong inside the closing quote.
- A speech spanning several verses: opener in its first verse, closer in its last verse.
- If a paragraph/line break (p or q op) falls inside a continuing speech, re-open it (\u201c) at the start of the new paragraph and do not close before the break; close only where the speech ends. Do not re-open at each poetry line.
- PREVIOUS CHAPTER TAIL (if given) is context only, never emit ops for it. If a speech is still in progress at the start of the target chapter, open it again at the chapter's first words.
- If unsure whether something is speech, or where it ends, omit the op. Omission is better than a wrong guess.

FOOTNOTE POSITION (op = F): The Brenton text often places a footnote (\\f ... \\f*) directly BEFORE the word or short phrase it comments on, instead of after it as is conventional. You never touch the footnote's own wording. When a footnote's content (its alternate/literal reading, e.g. after \\fqa Gr. or \\fqa Lit.) clearly corresponds to the word(s) immediately following the footnote marker in the LXX text - i.e. the footnote sits right up against that phrase with nothing but the footnote itself between them - emit {"v":.., "op":"F", "a": <that phrase, copied verbatim from the LXX text after the footnote>, "n":..} so the engine moves the footnote to follow the phrase instead of preceding it.
- The anchor is the referent phrase itself (1-4 words, the same verbatim/uniqueness rules as other anchors), NOT the footnote's own text.
- Only emit F when the footnote you intend to move is immediately adjacent to your anchor (nothing but whitespace between the footnote's closing \\f* and the anchor's first word). If other words sit between the footnote and the phrase you think it explains, omit the op - the engine cannot verify a footnote-to-phrase link that isn't already textually adjacent, and neither should you guess one.
- If a footnote already reads naturally where it is (e.g. it clearly comments on the word(s) immediately BEFORE it, not after), do not emit an op for it - it stays untouched.
- If you are not confident which word(s) a footnote is about, or whether moving it would help, omit the op. Omission is always safe; a wrong move is not.

Output the JSON object and nothing else."""

NARRATIVE = {"GEN", "EXO", "LEV", "NUM", "DEU", "JOS", "JDG", "RUT", "1SA", "2SA", "1KI", "2KI",
             "1CH", "2CH", "EZR", "NEH", "EST", "TOB", "JDT", "1MA", "2MA", "3MA", "4MA",
             "1ES", "2ES", "SUS", "BEL"}
POETRY = {"PSA", "PRO", "JOB", "ECC", "SNG", "WIS", "SIR", "LAM", "ODA", "PS2"}
PROPHETS = {"ISA", "JER", "EZK", "DAN", "HOS", "JOL", "AMO", "OBA", "JON", "MIC", "NAM", "HAB",
            "ZEP", "HAG", "ZEC", "MAL", "BAR", "LJE"}


def genre_hint(book):
    if book in POETRY:
        return "poetry book"
    if book in NARRATIVE:
        return "prose narrative/law with occasional embedded poems"
    if book in PROPHETS:
        return "prophetic book: mix of verse oracles and prose"
    return "mixed prose and poetry"


# --- USFM chapter model ------------------------------------------------------
@dataclass
class Verse:
    num: str
    text: str
    pre: list = field(default_factory=list)   # raw lines (headings/para markers) before \v


@dataclass
class Chapter:
    number: int
    head: str
    verses: list


def vint(label):
    return int(re.match(r"\d+", label).group())


def peel_trailing(chunk):
    """Split trailing marker/heading lines (which belong to the NEXT verse) off a chunk."""
    lines = chunk.split("\n")
    pre = []
    while lines:
        s = lines[-1].strip()
        if s == "":
            lines.pop()
        elif PURE_PARA.match(s) or HEADING.match(s):
            pre.insert(0, s)
            lines.pop()
        else:
            break
    return "\n".join(lines), pre


def parse_chapter(raw):
    m = re.match(r'\\c\s+(\d+)', raw)
    if not m:
        raise ValueError("chapter text must start with \\c N")
    parts = VERSE_RE.split(raw)
    head, pre = peel_trailing(parts[0])
    verses = []
    i = 1
    while i < len(parts):
        num = parts[i]
        chunk = parts[i + 1] if i + 1 < len(parts) else ""
        if i + 2 >= len(parts):
            body, nxt = chunk, []
        else:
            body, nxt = peel_trailing(chunk)
        verses.append(Verse(num, body.strip(), pre))
        pre = nxt
        i += 2
    return Chapter(int(m.group(1)), head.rstrip(), verses)


def verses_for_prompt(ch):
    return "\n".join(f"[{v.num}] {' '.join(v.text.split())}" for v in ch.verses)


def build_user_message(book, ch, prev_tail=None, guide_text=None):
    out = [f"Book: {book} - {genre_hint(book)}", f"Chapter: {ch.number}"]
    if prev_tail:
        out += ["PREVIOUS CHAPTER TAIL (context only, no ops):", prev_tail]
    if guide_text:
        out += ["MT FORMATTING GUIDE (verse numbers already converted to LXX numbering):", guide_text]
    else:
        out.append("MT FORMATTING GUIDE: none (quote ops only)")
    out += ["TARGET LXX CHAPTER:", verses_for_prompt(ch)]
    return "\n".join(out)


# --- Reading batch results (any provider) ------------------------------------
def _loads_lenient(text):
    text = text.strip()
    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
    return json.loads(text)


def extract_result(rec):
    """Return (custom_id, parsed_dict_or_None) from one batch-output line."""
    try:
        if "ops" in rec and ("custom_id" in rec or "key" in rec):         # plain changes file
            return rec.get("custom_id") or rec["key"], {"ops": rec["ops"]}
        if "custom_id" in rec and "response" in rec:                      # OpenAI
            body = rec["response"]["body"]
            return rec["custom_id"], _loads_lenient(body["choices"][0]["message"]["content"])
        if "key" in rec:                                                  # Gemini
            parts = rec["response"]["candidates"][0]["content"]["parts"]
            return rec["key"], _loads_lenient("".join(p.get("text", "") for p in parts))
        if "custom_id" in rec and "result" in rec:                        # Anthropic
            msg = rec["result"]["message"]
            for block in msg["content"]:
                if block.get("type") == "tool_use":
                    return rec["custom_id"], block["input"]
            text = "".join(b.get("text", "") for b in msg["content"])
            return rec["custom_id"], _loads_lenient(text)
    except Exception:
        pass
    cid = rec.get("custom_id") or rec.get("key")
    return cid, None
