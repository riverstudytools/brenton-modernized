# Brenton Septuagint Modernized

Sir Lancelot Brenton's 1844 English translation of the Septuagint, reformatted and put into contemporary
English. This is the Old Testament of the [River Bible](https://github.com/riverstudytools/river-bible)'s
Historic Faith Bible (HFB), where it is imported as `BLXXM`.

The finished text is in [`output/eng-BrentonM_usfm`](output/eng-BrentonM_usfm): 61 USFM files.

## Pipeline

```
source/eng-Brenton_usfm ──► format ──────────► modernize ─────────────────────────► output/eng-BrentonM_usfm
     (eBible Brenton)       headings,          1. rules     thou → you, unto → to, teacheth → teaches
                            paragraphs,        2. repair    corrections checked against the original Brenton
                            quotes             3. grammar   "know not" → "do not know", "is come" → "has come"
```

| Stage | Folder | What it does |
|---|---|---|
| Format | [`format/`](format/README.md) | Adds headings, paragraphs and curly quotes from the BSB's layout, using LLM-placed insertion ops that are checked so no word changes. Output: `format/enriched/`. |
| Modernize | [`modernize/`](modernize/README.md) | One program, `modernize.py`, running three steps on each book. |

The three modernize steps:

1. **Rules** (`rules.py`, `dictionaries/`): dictionary and regex replacement of Early Modern English, with a
   risk-graded audit log. Names that stand for different people in different books (Bersabee: Bathsheba or
   Beersheba) get the right one for each chapter.
2. **Repair** (`repair.py`): word-aligns each verse with the original Brenton and corrects what the rules
   get wrong or can't decide alone. Examples: *wrought* as committed, performed or did depending on its
   object; *heed* as be careful, watch or pay attention; and single-verse fixes.
3. **Grammar** (`grammar.py`, `data/`): sentence grammar only, no vocabulary: *did eat* → *ate*, *them that*
   → *those who*, *wherein* → *in which*, *if it be* → *if it is*,
   *if he command* → *if he commands* (by rule for pronouns; other subjects and follow-on verbs are listed in
   `data/subjunctives.tsv`). Clauses with *lest*, *that* and *should* keep their form.

Last, **names** (`names.py`, `data/names.tsv`) puts Brenton's Greek-style names into their usual English form:
*Melchol* → *Michal*, *Achaab* → *Ahab*, *Elisaie* → *Elisha*. The table was made by matching every verse with the BSB
(the WEB for the Apocrypha), and a line can apply to one book, chapter or verse, so a spelling shared by several
people gets the right name in each place. Places the Greek calls something else (Syria for Aram, Idumea for Edom,
Hades for Sheol) keep Brenton's name.

**Passages with no Hebrew** (`greek_only.py`, `data/greek_only.tsv`) are marked in the finished files with a pair of
USFM milestones, `\zgreek-s\*` … `\zgreek-e\*`: the additions to Esther and Daniel, 1 Kings 12:24a-z, the close of
Job, Psalm 151, the extra proverbs and so on, 86 in all. The list was checked verse by verse, and lettered verses that
only stand elsewhere in the Hebrew aren't on it (its header says which). Add a line to mark another passage. River
Bible stores the marks as `words.no_hebrew` and can color those words.

Every change is logged in [`logs/`](logs): `flagged_for_review.json` (the riskiest rule changes),
`repairs.tsv` (verse, before, after) `grammar_changes.tsv` (verse, rule, before, after, context) and `names.tsv` (verse, before, after).
The full rule log, `audit_log.json`, is written too but not committed (14 MB).

The repair step started out as a separate script that fixed 3,434 verses after the rules ran. Most of
those fixes now happen in the rules themselves, and it corrects 455.
[`modernize/MODERNIZER_FIXES.md`](modernize/MODERNIZER_FIXES.md) lists what moved and what it still does.

## Building

Python 3.7+, standard library only.

```bash
./build.sh            # modernize: about 35 seconds
./build.sh --format   # re-apply the formatting first
```

Run on the committed files, `./build.sh` reproduces `output/eng-BrentonM_usfm` and the logs exactly, so
`git diff` after a build shows only what your change did. Test the rules with
`python3 modernize/test_idempotency.py`.

## Using it in River Bible

River Bible keeps its own copy of the text in `import/sources/eng-BrentonM_usfm`, so it builds without this
repo. To update that copy from a sibling checkout (`../river-bible` by default):

```bash
./sync-to-river-bible.sh                       # copy the USFM files
./sync-to-river-bible.sh ../river-bible --import   # also re-import BLXXM and merge it into HFB
```

Then commit `import/sources/eng-BrentonM_usfm` in River Bible.

## Layout

```
source/
  eng-Brenton_usfm/       original Brenton (eBible.org), the same files River Bible imports as BLXX
  engwebu_usfm/           World English Bible Greek Daniel (DAG), which Brenton doesn't have in this form
  bsb_usfm/               Berean Standard Bible, used only as a formatting guide
  versification_links.tsv MT → LXX verse mapping for the guides
format/                   formatting (see format/README.md)
modernize/                modernize.py (rules.py, repair.py, grammar.py), dictionaries/, data/, tests,
                          corpus scanner, collision_words.md, align_brenton_swete.py (below)
output/eng-BrentonM_usfm/ the finished text
output/swete_interlinear.tsv  the Greek word behind each English word
logs/                     change logs
```

## Interlinear with Swete's Greek

`output/swete_interlinear.tsv` gives the Greek word behind each word of the finished text, for River Bible's
word popups. `modernize/align_brenton_swete.py` makes it, by statistical alignment (needs `pip install eflomal`
and River Bible's `import/sources`; about 3 minutes):

```bash
python3 modernize/align_brenton_swete.py ../river-bible/import/sources /tmp/aligned.tsv \
    --text output/eng-BrentonM_usfm --interlinear output/swete_interlinear.tsv
```

`build.sh` doesn't run it. After small edits to the text the old file still works (River matches the words that
are left and gives a changed word its neighbour's place); run it again after large ones. It favours completeness
over certainty: every Greek word of every matched verse is placed, and links marked `?` are weaker guesses. The
script's header describes the format.

`modernize/data/thereof.json` was built from an earlier run on the original Brenton: it records whether each
*thereof*/*therein*/*therewith* refers to a singular or plural antecedent.

## License

The Brenton translation and the World English Bible are in the public domain, and so is the Berean Standard
Bible. The code is MIT-licensed; see [LICENSE](LICENSE).
