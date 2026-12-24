#!/usr/bin/env bash
# Build the Brenton Septuagint Modernized text.
#
#   ./build.sh            modernize (writes output/eng-BrentonM_usfm)
#   ./build.sh --format   first re-apply the formatting patches (rewrites format/enriched)
#
# Stages:
#   1. format     format/full + changes*.jsonl -> format/enriched   (only with --format)
#   2. modernize  format/enriched -> output/eng-BrentonM_usfm, logs -> logs/
#                 rules, then repair and grammar passes that compare each verse with the
#                 original Brenton (source/eng-Brenton_usfm; Greek Daniel: source/engwebu_usfm)
set -euo pipefail
cd "$(dirname "$0")"

if [[ "${1:-}" == "--format" ]]; then
    echo "==> Applying formatting patches"
    python3 format/apply_patches.py --workdir format/full --results format/full/changes.jsonl format/full/changes_web.jsonl --out format/enriched
fi

echo "==> Modernizing"
rm -rf output/eng-BrentonM_usfm
python3 modernize/modernize.py --input format/enriched --original source/eng-Brenton_usfm \
    --fallback-original source/engwebu_usfm --output output/eng-BrentonM_usfm --logs logs

echo "==> Done: output/eng-BrentonM_usfm"
echo "    Copy it into River Bible with ./sync-to-river-bible.sh"
