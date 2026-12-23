#!/usr/bin/env bash
# Build the Brenton Septuagint Modernized text.
#
#   ./build.sh            modernize -> repair -> grammar pass   (writes output/eng-BrentonM_usfm)
#   ./build.sh --format   first re-apply the formatting patches (rewrites format/enriched)
#
# Stages:
#   1. format     format/work + changes.jsonl  -> format/enriched        (only with --format)
#   2. modernize  format/enriched              -> build/modernized       (slow: about an hour)
#   3. repair     fix_brenton_modernized.py edits build/modernized in place, log -> logs/repairs.tsv
#   4. grammar    build/modernized             -> output/eng-BrentonM_usfm, log -> logs/grammar_changes.tsv
#
# Stages 3 and 4 compare every verse with the original Brenton in source/eng-Brenton_usfm.
# Greek Daniel (DAG) comes from the World English Bible, source/engwebu_usfm.
set -euo pipefail
cd "$(dirname "$0")"
ROOT=$PWD

if [[ "${1:-}" == "--format" ]]; then
    echo "==> 1. Applying formatting patches"
    python3 format/apply_patches.py --workdir format/work --results format/work/changes.jsonl --out format/enriched
fi

echo "==> 2. Modernizing (format/enriched -> build/modernized)"
rm -rf build/modernized
mkdir -p build/modernized modernize/logs
(cd modernize && python3 modernizer.py --input "$ROOT/format/enriched" --output "$ROOT/build/modernized" \
    --dictionaries dictionaries --log logs/audit_log.json)

echo "==> 3. Repairing known modernizer errors"
python3 repair/fix_brenton_modernized.py source/eng-Brenton_usfm build/modernized --log logs/repairs.tsv

echo "==> 4. Grammar pass"
rm -rf output/eng-BrentonM_usfm
python3 repair/grammar_pass.py source/eng-Brenton_usfm build/modernized output/eng-BrentonM_usfm logs/grammar_changes.tsv

echo "==> Done: output/eng-BrentonM_usfm"
echo "    Copy it into River Bible with ./sync-to-river-bible.sh"
