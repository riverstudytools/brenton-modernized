# Brenton Septuagint Modernized

Sir Lancelot Brenton's 1844 English translation of the Septuagint, reformatted and put into contemporary
English. This is the Old Testament of the [River Bible](https://github.com/riverstudytools/river-bible)'s
Historic Faith Bible (HFB), where it is imported as `BLXXM`.

The finished text is in [`output/eng-BrentonM_usfm`](output/eng-BrentonM_usfm): 61 USFM files.

## Pipeline

```
source/eng-Brenton_usfm ──► format ──► modernize ──► repair ──► grammar pass ──► output/eng-BrentonM_usfm
     (eBible Brenton)     headings,   thou → you,   fix the       "know not" →
                          paragraphs, -eth → -s,    modernizer's  "do not know",
                          quotes      unto → to     mistakes      "is come" → "has come"
```

| Stage | Folder | What it does |
|---|---|---|
| 1. Format | [`format/`](format/README.md) | Adds headings, paragraphs and curly quotes from the BSB's layout, using LLM-placed insertion ops that are checked so no word changes. Output: `format/enriched/`. |
| 2. Modernize | [`modernize/`](modernize/README.md) | Rule- and dictionary-based replacement of Early Modern English, with a risk-graded audit log. |
| 3. Repair | `repair/fix_brenton_modernized.py` | Word-aligns each verse with the original Brenton and corrects the modernizer's known errors: names matched as ordinary words (*some* → Shammah), suffix spelling (*teachs*, *buris*), *don't you* constructions, names shared by different people, and context-dependent swaps (*heed*, *wrought*). Safe to run twice. |
| 4. Grammar | `repair/grammar_pass.py` | Sentence grammar only, no vocabulary: *did eat* → *ate*, *them that* → *those who*, *wherein* → *in which*, *if it be* → *if it is*. Uses `verbs.json` and `thereof.json`. |

Every edit in stages 3 and 4 is logged: [`logs/repairs.tsv`](logs/repairs.tsv) (verse, before, after) and
[`logs/grammar_changes.tsv`](logs/grammar_changes.tsv) (verse, rule, before, after, context).

The repair passes exist because the modernizer's rules still produce those errors.
[`modernize/MODERNIZER_FIXES.md`](modernize/MODERNIZER_FIXES.md) lists the rule changes that would fix them
at the source; until then, stages 3 and 4 must run after every modernizer run, and `build.sh` does that.

## Building

Python 3.7+, standard library only.

```bash
./build.sh            # stages 2–4; about 10 minutes on 12 cores
./build.sh --format   # stages 1–4
```

Run on the committed files, `./build.sh` reproduces `output/eng-BrentonM_usfm` and both logs exactly, so
`git diff` after a build shows only what your change did. The modernizer processes books in parallel
(`modernizer.py --jobs N`, default: all CPUs); its output and audit log are the same as a one-at-a-time run.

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
format/                   stage 1 (see format/README.md)
modernize/                stage 2: modernizer.py, dictionaries/, tests, corpus scanner, collision_words.md
repair/                   stages 3–4, plus align_brenton_swete.py (below)
output/eng-BrentonM_usfm/ the finished text
logs/                     repair and grammar change logs
```

`repair/align_brenton_swete.py` word-aligns the original Brenton with Swete's Greek (needs `pip install
eflomal` and River Bible's `import/sources`, which holds `swete_parsed.tsv` and `eng-Brenton_usfm`).
`thereof.json` was built from that alignment: it records whether each *thereof*/*therein*/*therewith*
refers to a singular or plural antecedent.

## License

The Brenton translation and the World English Bible are in the public domain, and so is the Berean Standard
Bible. The code is MIT-licensed; see [LICENSE](LICENSE).
