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

## Loose ends

- 12 of the 186 Apocrypha/Daniel chapters in `format/full/web_ids.txt` have no WEB-guided result yet
  (they use the unguided `changes.jsonl` one). To finish: rebuild the requests with `prepare_batch.py
  ... --guide-lxx source/web_usfm --only format/full/web_ids.txt`, run `format/run_claude_code.py
  --results format/full/changes_web.jsonl`, then `./build.sh --format`.
- About 75 places fail a strict quote-nesting check (see `format/README.md`, Status); most are speeches
  continued across chapters or into poetry. The owner said to place leftover punctuation by judgment.
- The modernizer runs the rules on whole verses (line breaks and footnotes set aside, `rules.py`), and
  repair/grammar on flattened verses (`modernize/decor.py`); quotes, line breaks and footnotes must come
  through unchanged in count. Check that after changing either.
