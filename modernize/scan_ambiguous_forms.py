#!/usr/bin/env python3
"""
Scan a directory of USFM/text files for word formations that are worth a
human look before they're added to the modernizer's dictionaries -
either because the correct modern form depends on context the modernizer
can't determine ("an hundred" vs "an hour"), or because a new rule's
target words are worth eyeballing in situ before trusting it at scale.

This script makes NO changes. It only reports counts and short excerpts
so you can tell Claude "convert these, leave these."

Usage:
    python scan_ambiguous_forms.py --input path/to/usfm_dir
    python scan_ambiguous_forms.py --input path/to/usfm_dir --context 60
    python scan_ambiguous_forms.py --input path/to/usfm_dir --out report.json

Categories checked:
  an_h_word          "an" immediately before a word starting with h -
                      some (an hundred, an house) want "a"; some (an
                      hour, an honest man) are correctly "an" today
                      because the h is silent. Needs a human per word,
                      not a blanket rule.
  wherefore          "wherefore" - genuinely ambiguous between "why"
                      (question) and "therefore" (connector) in this
                      corpus; handled case-by-case as exact phrases,
                      not a general rule.
  score_numbers      threescore/fourscore/twoscore and neighbors
                      (sixscore, tenscore, tenscore-and-...) - confirms
                      actual spelling/spacing used in this text before
                      the exact_replacements.json entries are relied on.
  which_person       "which" directly after man/men/woman/women/he/
                      she/they/them/person/people - the target set for
                      the new pronoun_which_to_who rule. Reported so you
                      can sanity-check real occurrences, even though the
                      subject list is closed and low-risk.
"""
import argparse
import glob
import os
import re
from collections import defaultdict

CATEGORIES = {
    "an_h_word": re.compile(r'\ban\s+(h[a-zA-Z]+)\b', re.IGNORECASE),
    "score_numbers": re.compile(
        r'\b((?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)?\s*score)\b',
        re.IGNORECASE
    ),
    "which_person": re.compile(
        r'\b(man|men|woman|women|he|she|they|them|person|people)\s+(which)\b',
        re.IGNORECASE
    ),
}

WHEREFORE_PATTERN = re.compile(r'\bwherefore\b', re.IGNORECASE)
TERMINAL_PUNCT = re.compile(r'[.?!;]')
USFM_TAG_TOKEN = re.compile(r'\\[a-zA-Z0-9\+\-\*]+\s*\d*')


def classify_wherefore(path: str, text: str, lookahead: int = 500):
    """'Wherefore' is genuinely ambiguous between 'why' (question) and
    'therefore' (connector) in this corpus - a fixed-width context window
    isn't reliable, since the deciding punctuation can fall outside it, or
    the clause can continue past a verse/paragraph boundary. Instead,
    follow each occurrence forward to its real terminal punctuation
    (skipping over USFM tag tokens like '\\v 12' or '\\p', which aren't
    sentence boundaries) and classify by what's found."""
    buckets = defaultdict(list)
    for m in WHEREFORE_PATTERN.finditer(text):
        window = text[m.end(): m.end() + lookahead]
        cleaned = USFM_TAG_TOKEN.sub(' ', window)
        tm = TERMINAL_PUNCT.search(cleaned)
        start = max(0, m.start() - 40)
        snippet = text[start:m.end() + 60].replace("\n", " ").strip()
        entry = {
            "file": os.path.basename(path),
            "verse": find_verse_ref(text, m.start()),
            "context": snippet,
        }
        if tm is None:
            buckets["uncertain"].append(entry)
        elif tm.group(0) == '?':
            buckets["likely_why"].append(entry)
        else:
            buckets["likely_therefore"].append(entry)
    return buckets


def print_wherefore_report(files):
    combined = defaultdict(list)
    for path in files:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        buckets = classify_wherefore(path, text)
        for label, items in buckets.items():
            combined[label].extend(items)

    total = sum(len(v) for v in combined.values())
    print(f"\n=== wherefore ({total} occurrence(s), classified by what follows) ===")
    for label, heading in (
        ("likely_why", "Likely 'why' (a '?' comes before the next '.'/'!'/';')"),
        ("likely_therefore", "Likely 'therefore' (a '.'/'!'/';' comes first, no '?')"),
        ("uncertain", "Uncertain (no terminal punctuation found within the lookahead)"),
    ):
        items = combined.get(label, [])
        print(f"\n  -- {heading}: {len(items)} --")
        for i in items[:8]:
            print(f"    [{i['file']} {i['verse']}] ...{i['context']}...")
        if len(items) > 8:
            print(f"    ... and {len(items) - 8} more")
    return combined


def find_verse_ref(text: str, pos: int) -> str:
    """Best-effort: look backward from pos for the nearest \v marker."""
    preceding = text[:pos]
    matches = list(re.finditer(r'\\v\s+(\S+)', preceding))
    if matches:
        return f"v{matches[-1].group(1)}"
    chapter = list(re.finditer(r'\\c\s+(\S+)', preceding))
    if chapter:
        return f"ch{chapter[-1].group(1)} (no verse marker yet)"
    return "?"


def scan_file(path: str, context: int):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    results = defaultdict(list)
    for label, pattern in CATEGORIES.items():
        for m in pattern.finditer(text):
            start = max(0, m.start() - context)
            end = min(len(text), m.end() + context)
            snippet = text[start:end].replace("\n", " ").strip()
            results[label].append({
                "file": os.path.basename(path),
                "verse": find_verse_ref(text, m.start()),
                "match": m.group(0),
                "context": snippet,
            })
    return results


# --------------------------------------------------------------------------
# Cross-check against fozzy76/kjv-archaic-words (CC BY 4.0):
# https://github.com/fozzy76/kjv-archaic-words
# 117 archaic KJV words, data-driven from actual KJV word frequency, with
# 27 flagged as "false friends" (still-common words whose 1611 sense has
# drifted - meat, suffer, charity, let, etc). Definitions are original to
# that dataset; reused here under its CC BY 4.0 terms with attribution.
#
# This was built from the KJV, not Brenton's LXX - presence/frequency here
# is not guaranteed. Each word below is tagged with what Claude did with it
# and why, so this report tells you which judgment calls are worth a look:
#   added         - already added to exact_replacements.json this session
#   false_friend  - deliberately NOT added: word is fine alone, but has a
#                   drifted sense in only some occurrences, so a blind
#                   substitution would be wrong in others. Needs manual,
#                   per-occurrence review if you want to tackle these at all.
#   skipped_other - deliberately NOT added, for a reason given per word
#                   (unit of measure/currency, still-standard modern word,
#                   idiom needing phrase-level handling, translation-style
#                   choice, rare/uncertain - "check scan" means Claude
#                   wasn't confident enough about frequency to commit).
# --------------------------------------------------------------------------
KJV_ARCHAIC_WORDLIST = [
    ("abide", "skipped_other", "still intelligible in modern English"),
    ("abideth", "skipped_other", "resolves via e_verbs.json whitelist already (abide -> abides)"),
    ("albeit", "added", ""),
    ("apparel", "added", ""),
    ("asunder", "added", ""),
    ("beseech", "added", ""),
    ("besought", "added", ""),
    ("betwixt", "added", ""),
    ("bewray", "added", ""),
    ("bottle", "skipped_other", "concept-level footnote (skin vs glass), not a word swap"),
    ("bowels", "false_friend", "drifted sense (seat of compassion) only in some occurrences"),
    ("brethren", "added", ""),
    ("candle", "skipped_other", "translation-fidelity nuance (oil lamp vs wax candle), not vocabulary"),
    ("centurion", "skipped_other", "historical title, still standard modern English"),
    ("charity", "false_friend", "drifted sense (self-giving love vs almsgiving)"),
    ("chasteneth", "skipped_other", "would resolve via e-verb fallback if 'chasten' root reached it"),
    ("chastening", "skipped_other", "still standard modern English word"),
    ("cleave", "false_friend", "two opposite senses (cling vs split) - context-dependent"),
    ("cleaveth", "false_friend", "same ambiguity as cleave"),
    ("comfort", "false_friend", "drifted sense (strengthen vs console)"),
    ("compassed", "added", "(already present before this session)"),
    ("concupiscence", "skipped_other", "no settled single-word modern equivalent; theological term"),
    ("conversation", "false_friend", "drifted sense (conduct vs speech)"),
    ("corn", "false_friend", "drifted sense (grain in general vs maize)"),
    ("countenance", "skipped_other", "still standard modern English"),
    ("cubit", "skipped_other", "unit of measure - shouldn't be silently converted to a value"),
    ("durst", "added", "(already present before this session)"),
    ("emerods", "added", ""),
    ("ephod", "skipped_other", "specific garment name, kept untranslated in modern translations too"),
    ("eschew", "added", ""),
    ("fain", "added", ""),
    ("farthing", "skipped_other", "unit of currency - shouldn't be silently converted"),
    ("fetch", "false_friend", "drifted/dual sense (bring vs make a circuit)"),
    ("firmament", "skipped_other", "translation-style choice (sky/expanse/vault) - Lynn's call, not auto-picked"),
    ("fornication", "skipped_other", "theologically loaded translation choice - Lynn's call"),
    ("fourscore", "added", "(already present before this session)"),
    ("froward", "added", ""),
    ("girded", "skipped_other", "idiom-level phrase ('gird up your loins'), needs phrase not word handling"),
    ("girdle", "added", ""),
    ("graven", "added", ""),
    ("haply", "added", ""),
    ("hither", "added", "(already present before this session)"),
    ("hoar", "skipped_other", "rare, mostly in compounds ('hoar frost') - check scan before adding"),
    ("holpen", "skipped_other", "rare irregular past participle of 'help' - check scan before adding"),
    ("howbeit", "added", ""),
    ("husbandman", "skipped_other", "no single clean modern equivalent (farmer undersells tenant-farmer sense)"),
    ("insomuch", "added", ""),
    ("instant", "false_friend", "drifted sense (urgent/persistent vs 'a moment')"),
    ("kine", "skipped_other", "rare archaic plural of cow - check scan before adding"),
    ("lasciviousness", "skipped_other", "theologically loaded term - Lynn's call"),
    ("laver", "skipped_other", "specific ritual object name, kept untranslated in modern translations too"),
    ("lest", "skipped_other", "still standard modern English"),
    ("let", "false_friend", "drifted sense - opposite of the modern meaning"),
    ("letteth", "false_friend", "same as let"),
    ("longsuffering", "skipped_other", "used as both noun and adjective - one fixed gloss breaks one of them"),
    ("meat", "false_friend", "drifted sense (food in general vs flesh)"),
    ("mete", "added", ""),
    ("mite", "skipped_other", "specific coin name (the widow's mite) - shouldn't be silently converted"),
    ("murrain", "added", ""),
    ("naughty", "false_friend", "drifted sense - far stronger in 1611 than today"),
    ("nay", "added", "(already present before this session)"),
    ("nigh", "added", ""),
    ("notwithstanding", "skipped_other", "still standard modern English"),
    ("nought", "added", ""),
    ("obeisance", "added", ""),
    ("ought", "skipped_other", "still standard modern English"),
    ("peculiar", "false_friend", "drifted sense (treasured/one's own vs odd)"),
    ("penny", "skipped_other", "specific coin name (denarius) - shouldn't be silently converted"),
    ("peradventure", "added", ""),
    ("prevent", "false_friend", "drifted sense (precede/anticipate vs hinder)"),
    ("privily", "added", ""),
    ("propitiation", "skipped_other", "theologically loaded technical term - Lynn's call"),
    ("publican", "skipped_other", "historical title, still standard modern English usage"),
    ("quick", "false_friend", "drifted sense (alive vs fast)"),
    ("quicken", "false_friend", "same as quick"),
    ("quickened", "false_friend", "same as quick"),
    ("raiment", "added", ""),
    ("recompence", "added", ""),
    ("rent", "false_friend", "drifted sense (torn vs a payment)"),
    ("requite", "added", ""),
    ("sackcloth", "skipped_other", "transparent compound, comprehensible as-is"),
    ("scrip", "added", ""),
    ("selah", "skipped_other", "liturgical marker, untranslatable - left as-is even in modern translations"),
    ("simple", "false_friend", "drifted sense (naive vs unintelligent)"),
    ("sojourn", "added", ""),
    ("sore", "skipped_other", "still standard modern English ('sore afraid')"),
    ("sorely", "skipped_other", "still standard modern English"),
    ("straitly", "added", ""),
    ("suffer", "false_friend", "drifted sense (allow vs endure pain)"),
    ("suffered", "false_friend", "same as suffer"),
    ("sware", "added", "(already resolves via sware -> swore)"),
    ("tabernacle", "skipped_other", "specific structure name, still standard usage"),
    ("talent", "skipped_other", "unit of currency/weight - shouldn't be silently converted"),
    ("tarry", "added", ""),
    ("thence", "added", ""),
    ("thither", "added", "(already present before this session)"),
    ("threescore", "added", "(already present before this session)"),
    ("threshingfloor", "skipped_other", "transparent compound, comprehensible as-is"),
    ("thrice", "added", ""),
    ("twain", "added", "(already present before this session)"),
    ("unction", "skipped_other", "theological technical term - Lynn's call"),
    ("vail", "added", ""),
    ("verily", "added", ""),
    ("vile", "false_friend", "drifted sense (low value/estate vs wicked)"),
    ("ward", "false_friend", "drifted sense (custody/guard vs a hospital ward)"),
    ("wax", "false_friend", "drifted sense (grow/become vs the substance)"),
    ("waxed", "false_friend", "same as wax"),
    ("whence", "added", "(already present before this session)"),
    ("wherefore", "skipped_other", "genuinely ambiguous why/therefore - handled case-by-case, not as a rule"),
    ("whither", "added", "(already present before this session)"),
    ("wine", "false_friend", "drifted sense (sometimes fresh juice, not always fermented)"),
    ("winepress", "skipped_other", "transparent compound, comprehensible as-is"),
    ("wist", "added", ""),
    ("withal", "added", ""),
    ("wot", "added", ""),
    ("wroth", "added", ""),
    ("yea", "added", "(already present before this session)"),
]


def scan_kjv_wordlist(files, context: int):
    results = defaultdict(list)
    for path in files:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        for word, disposition, note in KJV_ARCHAIC_WORDLIST:
            pattern = re.compile(r'\b' + re.escape(word) + r'\b', re.IGNORECASE)
            for m in pattern.finditer(text):
                start = max(0, m.start() - context)
                end = min(len(text), m.end() + context)
                snippet = text[start:end].replace("\n", " ").strip()
                results[(word, disposition, note)].append({
                    "file": os.path.basename(path),
                    "verse": find_verse_ref(text, m.start()),
                    "context": snippet,
                })
    return results


def print_kjv_wordlist_report(files, context: int):
    combined = defaultdict(list)
    for path in files:
        file_results = scan_kjv_wordlist([path], context)
        for key, items in file_results.items():
            combined[key].extend(items)

    print("\n\n################ KJV archaic-word cross-check ################")
    print("(source: fozzy76/kjv-archaic-words, CC BY 4.0 - built from the KJV, not Brenton;")
    print(" only words actually found below are worth acting on)")

    for disposition, heading in (
        ("added", "Already added to exact_replacements.json this session - confirm these actually occur"),
        ("false_friend", "False friends - NOT added; only worth pursuing with per-occurrence review"),
        ("skipped_other", "Skipped for other reasons - reconsider any that turn out frequent/relevant"),
    ):
        group = [(w, n, combined.get((w, disposition, n), [])) for w, d, n in KJV_ARCHAIC_WORDLIST if d == disposition]
        group.sort(key=lambda t: len(t[2]), reverse=True)
        found = [g for g in group if g[2]]
        print(f"\n=== {heading} ===")
        print(f"  {len(found)} of {len(group)} found in this corpus")
        for word, note, items in found:
            note_str = f" [{note}]" if note else ""
            print(f"  {word}: {len(items)} occurrence(s){note_str}")
            for i in items[:3]:
                print(f"      [{i['file']} {i['verse']}] ...{i['context']}...")
            if len(items) > 3:
                print(f"      ... and {len(items) - 3} more")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="Directory of .usfm/.txt files")
    parser.add_argument("--context", type=int, default=50, help="Characters of context on each side")
    parser.add_argument("--out", default=None, help="Optional path to write a full JSON report")
    parser.add_argument("--kjv-list", action="store_true",
                         help="Also cross-check the 117-word fozzy76/kjv-archaic-words list "
                              "against this corpus (slower: 117 words x every file)")
    args = parser.parse_args()

    files = sorted(
        glob.glob(os.path.join(args.input, "*.usfm")) +
        glob.glob(os.path.join(args.input, "*.txt"))
    )
    if not files:
        print(f"No .usfm or .txt files found in '{args.input}'.")
        return

    combined = defaultdict(list)
    for path in files:
        file_results = scan_file(path, args.context)
        for label, items in file_results.items():
            combined[label].extend(items)

    for label in CATEGORIES:
        items = combined.get(label, [])
        distinct = sorted({i["match"].lower() for i in items})
        print(f"\n=== {label} ({len(items)} occurrence(s), {len(distinct)} distinct form(s)) ===")
        if not items:
            print("  (none found)")
            continue
        print(f"  Distinct forms: {', '.join(distinct)}")
        print("  Sample occurrences:")
        for i in items[:15]:
            print(f"    [{i['file']} {i['verse']}] ...{i['context']}...")
        if len(items) > 15:
            print(f"    ... and {len(items) - 15} more (see --out for the full list)")

    if args.out:
        import json
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(combined, f, indent=2)
        print(f"\nFull report written to: {args.out}")

    wherefore_results = print_wherefore_report(files)
    if args.out:
        import json
        combined_all = dict(combined)
        combined_all["wherefore"] = dict(wherefore_results)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(combined_all, f, indent=2)

    if args.kjv_list:
        print_kjv_wordlist_report(files, args.context)


if __name__ == "__main__":
    main()
