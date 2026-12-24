"""Stage 1 of the modernizer: dictionary and regex rules, applied to the text between USFM tags.

Stages 2 and 3 (repair.py, grammar.py) correct what these rules get wrong, by comparing each verse
with the original Brenton. modernize.py runs all three.
"""
import io
import os
import re
import json
from typing import List, Dict, Any, Tuple

from grammar import PAST
from repair import N as PLACE_NAMES, like, modern_verb, name_for


def archaic_verb(word: str):
    """Modern form of an -eth / -est verb: teacheth -> teaches, buriest -> bury, sittest -> sit; None
    leaves the word alone (priest, honest, twentieth).

    A capitalized word may be a name (Shibboleth, Tapheth). It gets the plain suffix-stripping these
    rules always did, and the repair stage, which knows each name's correct form in each book, puts it
    right; it can only do that when the word was changed. A capitalized word with a stem of three
    letters or fewer (Peleth, Daleth) is left alone: the rules never reached those, so they are names."""
    if word[:1].isupper():
        if len(word) <= 6:
            return None
        return word[:-3] + ('s' if word.lower().endswith('eth') else '')
    good = modern_verb(word)
    return like(word, good) if good else None


def question_do(m):
    """'what seek you' -> 'what do you seek'; with a past tense, 'where went you' -> 'where did you go'."""
    wh, verb, suffix, pronoun = m.group(1), m.group(2), m.group(3) or '', m.group(4)
    if not suffix and re.search(r"[^s]s$", verb):
        return None                                  # "what ails you" is already modern
    base = PAST.get((verb + suffix).lower())
    if base:
        return f"{wh} did {pronoun} {base}"
    return f"{wh} do {pronoun} {verb}"


# Rules whose "function" names one of these compute their replacement in code: fn(match) -> new text,
# or None for no change.
RULE_FUNCTIONS = {
    "archaic_verb": lambda m: archaic_verb(m.group(0)),
    "question_do": question_do,
}

NOTE = "\u2029"      # stands for a footnote while the rules run (\s matches it)
FOOTNOTE = re.compile(r"\\(f|fe|x) .*?\\\1\*")
BREAK = "\u2028"     # stands for a line break inside a verse while the rules run (\s matches it)
CONTINUATION = re.compile(r"^(\\(?:q\d?|p|m|pi\d?|li\d?|nb|pmo|mi|pc)[ \t]+)(?!\\v\b|\\c\b)(?=\S)")
NOT_JOINED = ("\\s", "\\ms", "\\mt", "\\d", "\\r", "\\h", "\\toc", "\\id", "\\c", "\\b", "\\rem")


class USFMModernizer:
    def __init__(self, dict_dir: str = "dictionaries"):
        self.dict_dir = dict_dir
        self.protected_words = set()
        self.exact_replacements = {}
        self.context_rules = []
        self.e_verbs = set()
        self.load_dictionaries()

    def load_dictionaries(self):
        # 1. Load protected words
        protected_path = os.path.join(self.dict_dir, "protected_words.json")
        if os.path.exists(protected_path):
            with open(protected_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for category in data.values():
                    for word in category:
                        self.protected_words.add(word.lower())

        # 2. Load exact replacements
        exact_path = os.path.join(self.dict_dir, "exact_replacements.json")
        if os.path.exists(exact_path):
            with open(exact_path, "r", encoding="utf-8") as f:
                self.exact_replacements = json.load(f)

        # 3. Load context rules
        context_path = os.path.join(self.dict_dir, "context_rules.json")
        if os.path.exists(context_path):
            with open(context_path, "r", encoding="utf-8") as f:
                self.context_rules = json.load(f)

        # 4. Load e-verbs
        e_verbs_path = os.path.join(self.dict_dir, "e_verbs.json")
        if os.path.exists(e_verbs_path):
            with open(e_verbs_path, "r", encoding="utf-8") as f:
                self.e_verbs = set(word.lower() for word in json.load(f))

        # Compile every pattern once (there are over a thousand exact replacements; compiling them
        # per text segment was most of the run time).
        # A single capitalized word is a name: match it only as written or in capitals (titles), or
        # "Shammah" would replace "some" too. Everything else matches in any case, keeping its case.
        def exact_pattern(key):
            if ' ' not in key and key[:1].isupper():
                return re.compile(rf'\b(?:{re.escape(key)}|{re.escape(key.upper())})\b')
            return re.compile(rf'\b{re.escape(key)}\b', re.IGNORECASE)
        self._exact = [(orig, replacement, exact_pattern(orig))
                       for orig, replacement in self.exact_replacements.items()]
        self._rules = [(rule, re.compile(rule["pattern"], re.IGNORECASE if rule.get("case_insensitive") else 0))
                       for rule in self.context_rules]

    def is_protected(self, token: str) -> bool:
        clean_token = re.sub(r'[^a-zA-Z]', '', token)
        return clean_token.lower() in self.protected_words

    def _apply_case_matching(self, replaced_segment: str, matched_str: str) -> str:
        """For a fixed-literal replacement (no backreferences), match the
        case of what it's replacing - the same convention Step 1 (exact
        replacements) already uses. This lets a single case-insensitive
        rule stand in for what used to require hand-authored upper/lower
        rule pairs, without changing behavior for rules whose replacement
        is already correctly cased for the case they specifically match."""
        if not replaced_segment:
            return replaced_segment
        if matched_str.isupper():
            return replaced_segment.upper()
        if matched_str and matched_str[0].isupper():
            return replaced_segment[0].upper() + replaced_segment[1:]
        return replaced_segment

    def _fix_reorder_case(self, replaced_segment: str, matched_str: str) -> str:
        """For rules whose replacement relocates captured (backreferenced)
        words rather than introducing new ones - e.g. 'said he' -> 'he
        said' - a word that was sentence-initial in the source may no
        longer be first after reordering, and vice versa. Lowercase every
        word's leading letter (leaving ALL-CAPS words alone), then
        re-apply the original match's leading capitalization to the very
        first character of the result."""
        if not replaced_segment:
            return replaced_segment

        def decap(word: str) -> str:
            if not word or word.isupper():
                return word
            return word[0].lower() + word[1:]

        words = replaced_segment.split(' ')
        result = ' '.join(decap(w) for w in words)
        if matched_str and matched_str[0].isupper() and result:
            result = result[0].upper() + result[1:]
        return result

    def process_text_segment(self, text: str, verse_ref: str, filename: str,
                             place: Tuple[str, str, str] = None) -> Tuple[str, List[Dict[str, Any]]]:
        """`place` is (book, chapter, verse). With it, a Brenton name that stands for different people
        or places (Bersabee: Bathsheba or Beersheba) gets the right one from repair.N."""
        logs = []
        modified_text = text

        # Step 1: Exact Replacements (Overrides & Irregular Forms)
        for orig, replacement, pattern in self._exact:
            matches = list(pattern.finditer(modified_text))
            for m in reversed(matches):
                matched_str = m.group(0)
                if self.is_protected(matched_str):
                    logs.append({
                        "file": filename,
                        "verse": verse_ref,
                        "original_segment": text,
                        "match": matched_str,
                        "proposed_change": "No change",
                        "risk_level": "BLOCKED",
                        "flag_reason": "Word matched protection dictionary"
                    })
                    continue

                final_rep = replacement
                if place and matched_str == orig and orig in PLACE_NAMES:
                    here = name_for(orig, *place)       # None: the dictionary's name is right here
                    if here == orig:
                        continue                        # Brenton's own spelling is kept here
                    if here:
                        final_rep = here
                elif matched_str.isupper():
                    final_rep = replacement.upper()
                elif matched_str[0].isupper():
                    final_rep = replacement.capitalize()
                elif orig[:1].isupper() and replacement[:1].isupper():
                    # a capitalized key matched in lowercase: "he that" in mid-sentence -> "he who",
                    # not "He who". (A lowercase key with a capitalized value is a name: keep it.)
                    final_rep = replacement[0].lower() + replacement[1:]

                start, end = m.span()
                modified_text = modified_text[:start] + final_rep + modified_text[end:]
                logs.append({
                    "file": filename,
                    "verse": verse_ref,
                    "original_segment": text,
                    "match": matched_str,
                    "proposed_change": final_rep,
                    "risk_level": "LOW",
                    "flag_reason": "Exact dictionary replacement"
                })

        # Step 2: Silent 'e' Verb Suffix Engine (-est / -eth)
        e_verb_matches = list(re.finditer(r'\b([a-zA-Z]+)(est|eth)\b', modified_text))
        for m in reversed(e_verb_matches):
            full_word = m.group(0)
            stem = m.group(1)
            suffix = m.group(2)
            candidate_root = stem.lower() + 'e'

            if candidate_root in self.e_verbs and not self.is_protected(full_word):
                if suffix == 'est':
                    replacement = candidate_root
                elif suffix == 'eth':
                    replacement = candidate_root + 's'

                if full_word.isupper():
                    replacement = replacement.upper()
                elif full_word[0].isupper():
                    replacement = replacement.capitalize()

                start, end = m.span()
                modified_text = modified_text[:start] + replacement + modified_text[end:]
                logs.append({
                    "file": filename,
                    "verse": verse_ref,
                    "original_segment": text,
                    "match": full_word,
                    "proposed_change": replacement,
                    "risk_level": "LOW",
                    "flag_reason": f"e-verb engine match (Root: '{candidate_root}')"
                })

        # Step 3: Context Rules (Regex Patterns & Dynamic Phrases)
        for rule, pattern in self._rules:
            matches = list(pattern.finditer(modified_text))
            for m in reversed(matches):
                matched_str = m.group(0)
                words = re.findall(r'\b[a-zA-Z]+\b', matched_str)
                if any(self.is_protected(w) for w in words):
                    logs.append({
                        "file": filename,
                        "verse": verse_ref,
                        "original_segment": text,
                        "match": matched_str,
                        "proposed_change": "No change",
                        "risk_level": "BLOCKED",
                        "flag_reason": f"Protected word found in rule '{rule['id']}'"
                    })
                    continue

                if rule.get("function"):
                    replaced_segment = RULE_FUNCTIONS[rule["function"]](m)
                    if replaced_segment is None or replaced_segment == matched_str:
                        continue
                    start, end = m.span()
                    modified_text = modified_text[:start] + replaced_segment + modified_text[end:]
                    logs.append({
                        "file": filename,
                        "verse": verse_ref,
                        "original_segment": text,
                        "match": matched_str,
                        "proposed_change": replaced_segment,
                        "risk_level": rule.get("risk_level", "MEDIUM"),
                        "flag_reason": rule.get("description", f"Matched rule {rule['id']}")
                    })
                    continue

                try:
                    replaced_segment = m.expand(rule["replacement"])
                except Exception:
                    replaced_segment = rule["replacement"]

                if rule.get("reorder_case_fix"):
                    replaced_segment = self._fix_reorder_case(replaced_segment, matched_str)
                elif not re.search(r'\\\d', rule["replacement"]):
                    # Fixed-literal replacement (no backreferences): match
                    # case the way Step 1 does, so a single case-insensitive
                    # rule works for both 'quit' and 'Quit' without needing
                    # a hand-duplicated capitalized rule.
                    replaced_segment = self._apply_case_matching(replaced_segment, matched_str)

                start, end = m.span()
                modified_text = modified_text[:start] + replaced_segment + modified_text[end:]
                logs.append({
                    "file": filename,
                    "verse": verse_ref,
                    "original_segment": text,
                    "match": matched_str,
                    "proposed_change": replaced_segment,
                    "risk_level": rule.get("risk_level", "MEDIUM"),
                    "flag_reason": rule.get("description", f"Matched rule {rule['id']}")
                })

        return modified_text, logs

    def modernize_text(self, text: str, filename: str) -> Tuple[str, List[Dict[str, Any]]]:
        """Modernize a whole USFM book. Tags are left alone; the text between them goes through
        process_text_segment."""
        new_lines = []
        all_logs = []
        current_verse = "Header/Structure"
        book, chapter, verse = filename[:3], '0', '0'
        prev_tag = None

        # Lines that continue a verse (poetry and mid-verse paragraphs) are joined to the verse's
        # first line with a placeholder, so rules see the whole sentence; the placeholders become
        # the original line breaks again afterwards. If a rule swallows a placeholder, that verse
        # is redone line by line.
        units = []
        for line in io.StringIO(text).readlines():
            if units and CONTINUATION.match(line) and units[-1][-1].endswith("\n") \
                    and not units[-1][-1].lstrip().startswith(NOT_JOINED):
                units[-1].append(line)
            else:
                units.append([line])

        state = (current_verse, book, chapter, verse, prev_tag)
        for unit in units:
            if len(unit) > 1:
                marks = [CONTINUATION.match(ln).group(1) for ln in unit[1:]]
                joined = unit[0].rstrip("\n") + "".join(
                    BREAK + ln[len(m):].rstrip("\n") for ln, m in zip(unit[1:], marks)) + "\n"
                out, logs, st = self._modernize_line(joined, filename, state)
                if out.count(BREAK) == len(marks):
                    pieces = out.rstrip("\n").split(BREAK)
                    new_lines.append("".join([pieces[0] + "\n"] + [m + pc + "\n" for m, pc in zip(marks, pieces[1:])]))
                    all_logs.extend(logs)
                    state = st
                    continue
            for line in unit:
                out, logs, state = self._modernize_line(line, filename, state)
                new_lines.append(out)
                all_logs.extend(logs)

        return "".join(new_lines), all_logs

    def _modernize_line(self, line, filename, state):
        """One line, with footnotes set aside so the rules see the words on either side of a
        footnote together; each footnote is modernized on its own and put back."""
        notes = [m.group(0) for m in FOOTNOTE.finditer(line)]
        if notes:
            out, logs, st = self._modernize_lines([FOOTNOTE.sub(NOTE, line)], filename, state)
            if out[0].count(NOTE) == len(notes):
                done = []
                for n in notes:
                    nout, nlogs, _ = self._modernize_lines([n], filename, st)
                    done.append(nout[0]); logs.extend(nlogs)
                it = iter(done)
                return re.sub(NOTE, lambda _: next(it), out[0]), logs, st
        out, logs, st = self._modernize_lines([line], filename, state)
        return out[0], logs, st

    def _modernize_lines(self, lines, filename, state):
        current_verse, book, chapter, verse, prev_tag = state
        new_lines, all_logs = [], []
        for line in lines:
            v_match = re.match(r'^\\v\s+(\d+[\w\-]*)', line)
            if v_match:
                current_verse = f"Verse {v_match.group(1)}"

            # USFM line parsing: separate backslash tags from verse text
            parts = re.split(r'(\\[a-zA-Z0-9\+\-\*]+)', line)
            processed_line_parts = []

            for part in parts:
                if part.startswith("\\"):
                    prev_tag = part
                elif prev_tag in ("\\c", "\\v") and part.strip():
                    # the text after \c or \v starts with its number
                    if prev_tag == "\\c":
                        chapter, verse = part.split()[0], '0'
                    else:
                        verse = part.split()[0]
                    prev_tag = None
                if part.startswith("\\") or not part.strip():
                    processed_line_parts.append(part)
                else:
                    mod_text, logs = self.process_text_segment(part, current_verse, filename,
                                                               (book, chapter, verse))
                    processed_line_parts.append(mod_text)
                    all_logs.extend(logs)

            new_lines.append("".join(processed_line_parts))

        return new_lines, all_logs, (current_verse, book, chapter, verse, prev_tag)
