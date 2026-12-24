# Format: headings, paragraphs and quotation marks

The eBible Brenton text has almost no paragraphing, no section headings and straight quotation marks.
This stage adds them without changing a word of the text.

1. `prepare_batch.py` splits the raw Brenton USFM into chapters and builds a *formatting guide* for each:
   - from the Berean Standard Bible (`../source/bsb_usfm`), renumbered to Septuagint versification with
     `../source/versification_links.tsv` (`mt_guide.py`);
   - for the Apocrypha and Greek Daniel, which the BSB lacks, from the World English Bible
     (`../source/web_usfm`, already in Septuagint numbering, passed with `--guide-lxx`). That folder is
     built by `make_web_guides.py` from River Bible's `import/sources/engwebu_usfm` (WEB Baruch 6 becomes
     the Letter of Jeremiah, WEB Greek Daniel 1–12 / 13 / 14 become Daniel / Susanna / Bel).

   It writes one request per chapter for an LLM.
2. The LLM answers each chapter with a list of insertion ops (paragraph markers, heading ids, curly quotes,
   footnote moves) at anchor positions. It never supplies text. `run_claude_code.py` sends the requests
   through Claude Code (`claude -p`) on a Claude subscription, resumes where it stopped, and stops at a
   given share of the weekly usage.
3. `apply_patches.py` applies the ops deterministically. Heading text comes from the guide by id. Anchors
   are found across `\add` markers and footnotes; quotes go outside `\add` markers; a speech that runs on
   into a new prose paragraph gets its quote reopened there. Each chapter is then compared with the
   original with markers and quotes removed; any difference and the chapter falls back to its original
   form and is listed in `failed_ids.txt`.

```bash
python3 make_web_guides.py ../../river-bible/import/sources/engwebu_usfm ../source/web_usfm
python3 prepare_batch.py --input ../source/eng-Brenton_usfm --mt ../source/bsb_usfm \
    --guide-lxx ../source/web_usfm --links ../source/versification_links.tsv --workdir full \
    --provider anthropic --model claude-opus-5-6
python3 run_claude_code.py --batch full/batch_anthropic.jsonl --results full/changes.jsonl --stop-at 50
python3 apply_patches.py --workdir full --results full/changes.jsonl full/changes_web.jsonl --out enriched/
```

## What's committed

- `enriched/`: the formatted text, the modernizer's input. `DAG.usfm` (Greek Daniel as the modernizer
  uses it) is the World English Bible text, added by hand; `apply_patches.py` leaves it alone.
- `full/`: the December 2026 run, everything `apply_patches.py` reads (`manifest.json`, `chapters/`,
  `headers/`, `guides/*.json`) and the results:
  - `changes.jsonl`: Claude Opus 5.6, all 1,118 chapters (BSB guides; no guide for the Apocrypha).
  - `changes_web.jsonl`: the Apocrypha and Daniel again with WEB guides (`web_ids.txt`), 174 of 186
    chapters; the other 12 use `changes.jsonl`. A later results file wins for a chapter.
  - `audit.txt` (guide coverage), `failed_ids.txt`, `run.log`, `run_web.log`.

Left out of git: the request file (`full/batch_anthropic.jsonl`) and the guide prompt text
(`full/guides/*.txt`); `prepare_batch.py` rebuilds them. The earlier partial runs (`work/`, 179 chapters)
are in the git history.

## Status

All 1,118 chapters are formatted and pass the text check. Left over: 1 Kings 8:53, where the model
formatted Septuagint text Brenton's verse doesn't have, and one Psalm 21:2 line break. A quote-nesting
check over the whole text still flags about 75 places, mostly speeches that carry on across a chapter
break or into poetry, which are usually fine; the rest are small quote slips to fix by hand. To finish
the 12 Apocrypha chapters without WEB-guided results, rebuild the requests with `--only full/web_ids.txt`
and run `run_claude_code.py --results full/changes_web.jsonl` (it skips finished chapters).
