# Brenton Septuagint USFM Language Modernizer

A human-in-the-loop, deterministic modernization engine for updating Early Modern English (KJV-style) phrasing in USFM files of the Brenton Septuagint translation to contemporary English.

## Key Features

1. **USFM Tag Protection**: Strictly ignores USFM markers (`\v`, `\p`, `\c`, `\h`, `\f`, `\x`, etc.) to prevent file corruption.
2. **Multi-Tiered Dictionary Engine**:
   - `protected_words.json`: Hard exclusions (proper names, common non-archaic `-eth`/`-est` nouns/adjectives).
   - `exact_replacements.json`: Low-risk direct word and phrase replacements (e.g., *unto* → *to*, *spake* → *spoke*, *an hundred* → *a hundred*).
   - `e_verbs.json`: Whitelist of verb roots ending in a silent *e* (*love*, *hope*, *believe*...), so the archaic `-est`/`-eth` suffix engine can correctly recover the modern form (*loveth* → *loves*) without guessing at words it doesn't recognize.
   - `context_rules.json`: Regex-based pattern matching for everything a fixed word list can't capture - pronoun conversion (*thou art* → *you are*), verb suffix stripping, word-order fixes (*said he* → *he said*, *what seek you* → *what do you seek*), and a couple of rules that use a lookahead to decide based on what follows (see **Wherefore Handling** below).
3. **Case-Insensitive Matching**: Rules match regardless of capitalization (sentence-initial *Quit*, *Why*, *Speaketh* are all caught, not just their lowercase forms) and reconstruct the correct case in their output, including for rules that reorder words. The exception is names: a single capitalized key in `exact_replacements.json` matches only as written or in capitals, so *Some* (a name) never touches *some*.
4. **Risk-Based Audit Logging**: Every modification is classified into **LOW**, **MEDIUM**, **HIGH**, or **BLOCKED** risk levels. All levels are applied automatically (this is not a review gate) - the classification exists so you can spot-check the riskier changes afterward without combing the full log. A `flagged_for_review.json` file is written alongside the audit log containing just the HIGH-risk and BLOCKED entries, and a risk-level breakdown is printed at the end of every run.
5. **Wherefore Handling**: *wherefore* is genuinely ambiguous between "why" (a question) and "therefore" (a connector), so it isn't handled by a blind rule. A lookahead-based rule converts it to *why* only when a `?` appears before the next sentence-ending punctuation in the same text - i.e. only when it's a genuine direct question. Statement-sense occurrences are left as *wherefore* for individual review as exact phrases (see `dictionaries/exact_replacements.json` for an example: `"Wherefore did the heathen"`).
6. **Dry-Run Mode**: Analyze text and generate complete audit logs before outputting updated files.

---

## Running It

`modernize.py` runs three steps on each book:

1. **rules** (`rules.py` with `dictionaries/`): everything described above.
2. **repair** (`repair.py`): word-aligns each verse with the original Brenton and corrects what the rules
   get wrong or can't decide from the words alone. Those are context-dependent choices (*wrought*, *heed*,
   *insomuch*), names the rules strip as if they were verbs, and single-verse fixes.
   `MODERNIZER_FIXES.md` lists what it still does.
3. **grammar** (`grammar.py` with `data/verbs.json` and `data/thereof.json`): sentence grammar only.

The top-level `build.sh` runs it on the whole text. To run it by hand (Python 3.7+, standard library only):

```bash
python3 modernize.py --input ../format/enriched --original ../source/eng-Brenton_usfm \
    --fallback-original ../source/engwebu_usfm --output /tmp/modernized --logs /tmp/logs
```

`--stages 1` runs the rules alone, which shows what they do before any repair. `--dry-run` writes only the
logs. Books run in parallel (`--jobs`, default: all CPUs).

`audit_log.json` gets every rule change and `flagged_for_review.json` just the HIGH-risk and BLOCKED ones.
Every change in the log has already been applied (or, for `BLOCKED`, deliberately left alone): the log is
for spotting a dictionary entry worth fixing, not for approving changes before they happen.

```json
{
  "file": "GEN.usfm",
  "verse": "Verse 9",
  "original_segment": "where art thou?",
  "match": "thou",
  "proposed_change": "you",
  "risk_level": "LOW",
  "flag_reason": "Lowercase 'thou' to 'you'"
}
```

### Rules that compute their replacement

A rule in `context_rules.json` may name a `"function"` instead of relying on its `"replacement"`; the
function, in `RULE_FUNCTIONS` in `rules.py`, gets the match and returns the new text (or None for no
change). `archaic_verb` gives the modern form of an -eth/-est verb (teacheth -> teaches, buriest -> bury)
from the verb tables in `repair.py`; `question_do` reorders questions and handles the past tense
("Whither went ye?" -> "Where did you go?").

---

## Testing & Regression

`test_idempotency.py` runs the rules against a small, hand-picked set of sample verses chosen to exercise past edge cases (case-insensitivity, word reordering, the *wherefore* lookahead, *an*/*a* handling, and more), then runs it a **second time on its own output** and diffs the two passes. A rule that keeps matching and keeps rewriting on a second pass - even if the first-pass wording looked fine - almost always means it needs a guard added (see the negative lookaheads already in `context_rules.json` for examples of this).

```bash
python3 test_idempotency.py
```

`SAMPLE_LINES` has no hand-authored expected output: you review the printed before/after once, and the diff-on-second-pass check catches regressions afterward. `EXPECTED` is different: each entry is an error the rules used to make, with the output they must give now (see `MODERNIZER_FIXES.md`). The script exits with an error if any check fails. Add to `SAMPLE_LINES` whenever you find an edge case worth locking in, and to `EXPECTED` whenever you fix one.

## Corpus Review Tools

`scan_ambiguous_forms.py` scans the formatted input (`../format/enriched/`) (or any directory of `.usfm`/`.txt` files) for constructs that are worth a human look *before* they become a rule - because the correct handling depends on real usage patterns in this specific corpus, not on what a general archaic-English rule "should" do.

```bash
python scan_ambiguous_forms.py --input ../format/enriched --context 50 --out report.json
```

Reports, with real occurrence counts and short context snippets for each:
- **an_h_word** - every `an <h-word>` occurrence, since some (*an hundred*, *an house*) want *a* and some (*an hour*, *an honest*) correctly keep *an* today (silent h) - this needs a human call per word, not a blanket rule.
- **score_numbers** - confirms the actual spelling/spacing of *threescore*/*fourscore*/etc. used in this text.
- **which_person** - every real occurrence the `pronoun_which_to_who` rule's closed subject list (man/men/woman/women/he/she/they/them/person/people) would touch.
- **wherefore** - classifies every occurrence as `likely_why` or `likely_therefore` by following it forward to its actual terminal punctuation (skipping over USFM tag tokens, so a clause that continues across a verse boundary is still classified correctly).

Add `--kjv-list` to also cross-check the 117-word archaic-KJV-vocabulary list from [fozzy76/kjv-archaic-words](https://github.com/fozzy76/kjv-archaic-words) (CC BY 4.0) against this corpus - grouped into words already added to `exact_replacements.json`, "false friends" that need per-occurrence review rather than a blind rule (*meat*, *suffer*, *charity*, *let*, and 23 others whose 1611 sense has drifted only in *some* occurrences), and words skipped for other reasons (units of measure/currency, proper nouns, translation-style choices left to your judgment).

```bash
python scan_ambiguous_forms.py --input ../format/enriched --kjv-list
```

---

## Refining Rules & Adding Overrides

1. **If a standard word or name gets wrongly modified**: Add it to `dictionaries/protected_words.json` under `proper_nouns` or `standard_nouns_and_adjectives`.
2. **If an exact word or phrase translation is missing**: Add `"old_word": "new_word"` to `dictionaries/exact_replacements.json`. Matching is case-insensitive and the output case is matched automatically, so one lowercase entry covers sentence-initial capitalized occurrences too.
3. **If a verb's `-est`/`-eth` form isn't resolving correctly**: check whether its root ends in a silent *e* (*love*, *hope*, *believe*) - if so, and it's missing, add the full root, e-ending included (e.g. `"love"`), to `dictionaries/e_verbs.json`. Roots ending in a consonant (*walk*, *speak*, *seek*) don't need a whitelist entry; they're already handled by the general `-est`/`-eth` fallback rules in `context_rules.json`.
4. **If complex context/pattern rules are needed**: Add a new rule object to `dictionaries/context_rules.json`. Set `"case_insensitive": true` unless the rule specifically depends on case (a few pronoun rules intentionally use case to distinguish a higher-risk sense, e.g. capitalized *Thou* referring to God vs. lowercase *thou* referring to a person - check for an existing capitalized counterpart before assuming a rule needs one added). If the rule's replacement relocates backreferenced words rather than introducing new fixed text (like the *said he* → *he said* rule), also set `"reorder_case_fix": true` so capitalization is recomputed correctly after the words move.
5. **Before trusting a new rule**: add a line exercising it to `test_idempotency.py` and confirm it's still correct on a second pass, not just the first.
