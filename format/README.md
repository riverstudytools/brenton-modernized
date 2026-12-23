# Format: headings, paragraphs and quotation marks

The eBible Brenton text has almost no paragraphing, no section headings and straight quotation marks.
This stage adds them without changing a word of the text.

1. `prepare_batch.py` splits the raw Brenton USFM into chapters and builds a *formatting guide* for each
   from the Berean Standard Bible (`../source/bsb_usfm`), renumbered to Septuagint versification with
   `../source/versification_links.tsv` (`mt_guide.py`). It writes a batch request file for an LLM.
2. The LLM answers each chapter with a list of insertion ops (paragraph markers, heading ids, curly quotes,
   footnote moves) at anchor positions. It never supplies text. Results are in `work/changes.jsonl`.
3. `apply_patches.py` applies the ops deterministically. Heading text comes from the guide (that is, from
   the BSB) by id. Each chapter is then compared with the original with markers and quotes removed; any
   difference and the chapter falls back to its original form and is listed in `work/failed_ids.txt`.

```bash
python3 apply_patches.py --workdir work --results work/changes.jsonl --out enriched/
```

## What's committed

- `enriched/`: the formatted text, the modernizer's input. `DAG.usfm` (Greek Daniel) is the World English
  Bible text, added by hand; it isn't in `work/manifest.json`, and `apply_patches.py` leaves it alone.
- `work/manifest.json`, `work/chapters/`, `work/headers/`, `work/guides/*.json`, `work/changes.jsonl`:
  everything `apply_patches.py` reads, so `enriched/` can be rebuilt exactly.
- `work/audit.txt`, `work/failed_ids.txt`: the reports from the last run.
- `work/Psalms/`: chapter, guide and prompt files from a separate Psalms 121–151 run.

Left out of git: the batch request file (`work/batch_anthropic.jsonl`, 17 MB) and the guide prompt text
(`work/guides/*.txt`). `prepare_batch.py` rebuilds them, though the committed `work/` was assembled over
several runs, so a fresh run won't match it byte for byte.

## Status

`work/changes.jsonl` holds results for 179 of the 1,118 chapters, and 943 chapters are listed in
`work/failed_ids.txt`: most of the text still has its original eBible formatting. To format more of it,
rebuild the batch with `prepare_batch.py ... --only work/failed_ids.txt`, run it, append the results to
`changes.jsonl` and run `../build.sh --format`.
