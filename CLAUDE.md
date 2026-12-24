# brenton-modernized

Pipeline: `source/eng-Brenton_usfm` → **format** (headings, paragraphs, curly quotes; `format/`) →
**modernize** (rules → repair → grammar; `modernize/modernize.py`) → `output/eng-BrentonM_usfm` →
`sync-to-river-bible.sh` copies it into `../river-bible/import/sources/eng-BrentonM_usfm` (River Bible
imports it as BLXXM and merges it into HFB as the Old Testament). See `README.md`.

Rules for this repo:
- Verify a change by rebuilding (`./build.sh`) and diffing `output/` against the committed output.
- Don't push `../river-bible`: it has the owner's own unpushed commits. Commit there only, and say so.
- The old `../brenton-formatter/` and `../brenton-modernizer/` folders stay until the owner deletes them.
- Formatting runs go through `format/run_claude_code.py` (Claude Code on the owner's plan, no API key).
  Stop at 50% weekly usage (the script's default `--stop-at 50`).

## Unfinished: full re-format of the whole Septuagint (started 2026-12-23)

The old `format/work/` had LLM results for only 179 of 1,118 chapters. A complete new run lives in
`format/full/` (prepared with `prepare_batch.py` into that workdir; same chapters/manifest as before).

Done:
- `format/full/changes.jsonl`: Opus 5.6 results for all 1,118 chapters (BSB guides; the Apocrypha and
  Daniel had no guide in this run).
- `format/full/changes_web.jsonl`: re-run of the 186 Apocrypha + Daniel chapters (`format/full/web_ids.txt`)
  with World English Bible guides from `source/web_usfm/` (built by `format/make_web_guides.py` from
  `../river-bible/import/sources/engwebu_usfm`; passed with `prepare_batch.py --guide-lxx`).
  **174 of 186 done; stopped by the owner.**
- `format/apply_patches.py` fixes: a line break after "—" or "\f*" no longer rejects a chapter; anchors are
  found across `\add`-style character markers and footnotes; anchors inside footnotes are ignored; an
  opener with no anchor goes at the verse start; quotes are moved outside `\add` markers; a speech that
  runs into a new prose paragraph gets its quote reopened (`continue_quotes`, recorded as
  `continued_quotes` in `_report.json`). With these, all 1,118 chapters pass the text check.

To finish:
1. Finish the 12 missing Apocrypha chapters (the batch file is gitignored, so rebuild it first):
   ```bash
   python3 format/prepare_batch.py --input source/eng-Brenton_usfm --mt source/bsb_usfm \
     --guide-lxx source/web_usfm --links source/versification_links.tsv --workdir format/full \
     --provider anthropic --model claude-opus-5-6 --only format/full/web_ids.txt
   cd format && python3 run_claude_code.py --batch full/batch_anthropic.jsonl \
     --results full/changes_web.jsonl --stop-at 50
   ```
   (It skips chapters already in `changes_web.jsonl`.)
2. Apply both result files (later file wins per chapter) to a scratch folder:
   `python3 format/apply_patches.py --workdir format/full --results format/full/changes.jsonl format/full/changes_web.jsonl --out <tmp>`
   Expect `chapters ok: 1118/1118`. List skipped ops from `_report.json` (only 1KI 8:53, where the model
   formatted LXX text Brenton lacks, and a PSA 21:2 line break were left last time).
3. Check quote nesting across each book: “ ‘ “ must alternate and close in order; a prose paragraph
   (`\p`, `\m`, `\pi`) that continues a speech reopens it; poetry lines (`\q`) don't. About 90 problems
   were left before the WEB re-run, mostly in the Apocrypha; place the rest by judgment (the owner said
   to guess sensibly where the punctuation should go) — either improve `continue_quotes` or hand-fix.
4. Replace `format/enriched/` with the new output, keeping `format/enriched/DAG.usfm` (World English Bible
   Greek Daniel, added by hand; the modernizer uses it, not Brenton's DAN). Then retire `format/work/`
   in favour of `format/full/`: update `build.sh --format` and `format/README.md` to use
   `--workdir format/full --results format/full/changes.jsonl format/full/changes_web.jsonl`, and the
   README status section (no longer "179 of 1,118").
5. `./build.sh` to re-run the modernizer; run `python3 modernize/test_idempotency.py`; diff `output/`
   against the previous commit and spot-check (quotes and paragraphs change everywhere; words shouldn't,
   apart from the modernizer).
6. Commit and push this repo. Then `./sync-to-river-bible.sh` and commit in `../river-bible` (don't push);
   optionally `./sync-to-river-bible.sh --import` to rebuild `bible.sqlite`.
7. Delete this section.
