#!/usr/bin/env bash
# Copy the finished text into a River Bible checkout, and optionally rebuild it there.
#
#   ./sync-to-river-bible.sh [RIVER_BIBLE_DIR] [--import]
#
# RIVER_BIBLE_DIR defaults to ../river-bible.
# Without --import, only import/sources/eng-BrentonM_usfm and swete_interlinear.tsv are replaced; commit them in River Bible
# and its build_database.sh picks it up.
# With --import, BLXXM is also re-imported into bible.sqlite and merged into HFB as its Old Testament.
set -euo pipefail
cd "$(dirname "$0")"

RB=../river-bible; IMPORT=0
for a in "$@"; do
    case "$a" in
        --import) IMPORT=1 ;;
        *) RB=$a ;;
    esac
done
[[ -f "$RB/import/import_usfm.py" ]] || { echo "Not a River Bible checkout: $RB" >&2; exit 1; }
[[ -n "$(ls output/eng-BrentonM_usfm/*.usfm 2>/dev/null)" ]] || { echo "output/eng-BrentonM_usfm is empty; run ./build.sh" >&2; exit 1; }

DEST="$RB/import/sources/eng-BrentonM_usfm"
echo "==> Copying output/eng-BrentonM_usfm -> $DEST"
rm -rf "$DEST"; mkdir -p "$DEST"
cp output/eng-BrentonM_usfm/*.usfm "$DEST/"
cp output/swete_interlinear.tsv "$RB/import/sources/"

if (( IMPORT )); then
    echo "==> Importing BLXXM into $RB/bible.sqlite"
    (cd "$RB" && python3 import/import_usfm.py import/sources/eng-BrentonM_usfm --code BLXXM \
        --name "Brenton Septuagint Modernized" --db bible.sqlite --language "English" --replace)
    echo "==> Attaching Swete's Greek"
    (cd "$RB" && python3 import/import_interlinear.py import/sources/swete_interlinear.tsv --code BLXXM \
        --swete import/sources/swete_parsed.tsv --db bible.sqlite \
        --translit import/sources/LXX-Swete-1930-master/03-Swete_SBL_transliterations.csv)
    echo "==> Merging BLXXM into HFB as its Old Testament"
    (cd "$RB" && python3 import/merge_into.py --target HFB --ot BLXXM --ap BLXXM)
    for book in "Greek Daniel" "3 Maccabees" "4 Maccabees"; do      # HFB leaves these out (build_database.sh)
        (cd "$RB" && python3 import/remove_book.py --target HFB --book "$book")
    done
fi

echo "==> Done. In River Bible: git status import/sources"
