#!/usr/bin/env python3
"""Modernize the Brenton Septuagint: one command, three stages per book.

  1. rules    dictionary and regex rules (rules.py, dictionaries/)        thou -> you, unto -> to, -eth -> -s
  2. repair   word-aligns each verse with the original Brenton and        names, suffix spelling, "don't you",
              corrects what the rules got wrong (repair.py)               heed / wrought, single-verse fixes
  3. grammar  sentence grammar, no vocabulary (grammar.py, data/)         "know not" -> "do not know"

  python3 modernize.py --input ../format/enriched --original ../source/eng-Brenton_usfm \\
      --fallback-original ../source/engwebu_usfm --output ../output/eng-BrentonM_usfm --logs ../logs

Then names.py respells names and greek_only.py marks the passages that aren't in the Hebrew.

Stages 2 and 3 need the original text of each book: the unformatted eBible Brenton. A book with no
Brenton original (Greek Daniel, DAG) is repaired against --fallback-original and gets no grammar pass.

Logs written to --logs:
  audit_log.json          every stage-1 change, with a risk level
  flagged_for_review.json just the HIGH-risk and BLOCKED stage-1 entries
  repairs.tsv             every verse stage 2 changed (ref, before, after)
  grammar_changes.tsv     every stage-3 edit (verse, rule, before, after, context)
"""
import argparse
import collections
import glob
import json
import os
import sys
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from rules import USFMModernizer      # noqa: E402
from decor import flatten_book, restore_book
from repair import repair_book        # noqa: E402
from names import name_book
from greek_only import mark_book
from grammar import grammar_book, show  # noqa: E402

_RULES = None


def read(path):
    with open(path, encoding='utf-8', newline='') as f:
        return f.read()


def find_original(b, original_dir, fallback_dir):
    """(original for the repair stage, original for the grammar stage) of book code `b`."""
    g = glob.glob(os.path.join(original_dir, f'*{b}eng*.usfm'))
    r = g or glob.glob(os.path.join(original_dir, f'*{b}*.usfm'))
    if not r and fallback_dir:
        r = glob.glob(os.path.join(fallback_dir, f'*{b}*.usfm'))
    return (r[0] if r else None), (g[0] if g else None)


def process_book(task):
    """Run all three stages on one book. Runs in a worker process."""
    global _RULES
    path, args = task
    if _RULES is None:
        _RULES = USFMModernizer(dict_dir=args.dictionaries)
    name = os.path.basename(path); b = name[:3]
    with open(path, encoding='utf-8') as f:   # universal newlines, as the rules stage always read it
        text = f.read()
    text, audit = _RULES.modernize_text(text, name)
    repairs, grammar = [], []
    rep_orig, gram_orig = find_original(b, args.original, args.fallback_original)
    # repair and grammar read whole verses: hide line breaks from both, and quotation marks from
    # repair, which aligns each verse word by word with the unformatted original (grammar uses
    # an opening quote as a cue that a command starts)
    text, breaks = flatten_book(text, quotes=False, notes=True)
    if args.stages >= 2:
        if rep_orig:
            text, quotes = flatten_book(text, breaks=False)
            text, repairs = repair_book(read(rep_orig), text, b)
            text = restore_book(text, quotes)
        else:
            print(f'no original for {b} - repair skipped')
    if args.stages >= 3:
        text, grammar = grammar_book(read(gram_orig) if gram_orig else None, text, b)
    text = restore_book(text, breaks)
    names = []
    if args.stages >= 3 and rep_orig:
        text, names = name_book(read(rep_orig), text, b)
    if args.stages >= 3:
        text = mark_book(text, b)
    if not args.dry_run:
        with open(os.path.join(args.output, name), 'w', encoding='utf-8', newline='') as f:
            f.write(text)
    return name, audit, repairs, grammar, names


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--input', required=True, help='formatted Brenton USFM (format/enriched)')
    ap.add_argument('--original', required=True, help='original eBible Brenton USFM (source/eng-Brenton_usfm)')
    ap.add_argument('--fallback-original', help='originals for books Brenton lacks (source/engwebu_usfm)')
    ap.add_argument('--output', required=True, help='folder for the modernized USFM')
    ap.add_argument('--logs', required=True, help='folder for the logs')
    ap.add_argument('--dictionaries', default=os.path.join(HERE, 'dictionaries'))
    ap.add_argument('--stages', type=int, choices=(1, 2, 3), default=3,
                    help='run stages 1..N only (default 3: all); useful to see what the rules alone do')
    ap.add_argument('--jobs', type=int, default=os.cpu_count() or 1, help='books processed in parallel')
    ap.add_argument('--dry-run', action='store_true', help='write the logs but not the USFM')
    args = ap.parse_args()

    books = sorted(p for p in glob.glob(os.path.join(args.input, '*.usfm')))
    if not books:
        sys.exit(f'No USFM files in {args.input}')
    os.makedirs(args.output, exist_ok=True); os.makedirs(args.logs, exist_ok=True)
    tasks = [(p, args) for p in books]
    with Pool(max(1, min(args.jobs, len(tasks)))) as pool:
        results = pool.map(process_book, tasks)      # in book order, so the logs are stable

    audit = [e for _, book_audit, _, _, _ in results for e in book_audit]
    repairs = [r for _, _, book_repairs, _, _ in results for r in book_repairs]
    grammar = [g for _, _, _, book_grammar, _ in results for g in book_grammar]
    names = [n for *_, book_names in results for n in book_names]

    with open(os.path.join(args.logs, 'audit_log.json'), 'w', encoding='utf-8') as f:
        json.dump(audit, f, indent=2)
    with open(os.path.join(args.logs, 'flagged_for_review.json'), 'w', encoding='utf-8') as f:
        json.dump([e for e in audit if e['risk_level'] in ('HIGH', 'BLOCKED')], f, indent=2)
    if args.stages >= 2:
        with open(os.path.join(args.logs, 'repairs.tsv'), 'w', encoding='utf-8') as h:
            h.write('ref\tbefore\tafter\n'); h.writelines('\t'.join(r) + '\n' for r in repairs)
    if args.stages >= 3:
        with open(os.path.join(args.logs, 'grammar_changes.tsv'), 'w', encoding='utf-8') as h:
            h.write('verse\trule\tbefore\tafter\tcontext\n'); h.writelines('\t'.join(map(show, r)) + '\n' for r in grammar)

        with open(os.path.join(args.logs, 'names.tsv'), 'w', encoding='utf-8') as h:
            h.write('ref\tbefore\tafter\n'); h.writelines('\t'.join(r) + '\n' for r in names)

    risk = collections.Counter(e['risk_level'] for e in audit)
    print(f'{len(books)} books')
    print(f'1. rules:   {len(audit)} changes logged ({", ".join(f"{k} {risk[k]}" for k in ("LOW", "MEDIUM", "HIGH", "BLOCKED") if risk[k])})')
    if args.stages >= 2:
        print(f'2. repair:  {len(repairs)} verses corrected')
    if args.stages >= 3:
        rules = collections.Counter(r[1] for r in grammar)
        print(f'3. grammar: {len({r[0] for r in grammar})} verses, {len(grammar)} edits '
              f'({", ".join(f"{k} {n}" for k, n in rules.most_common(6))}, ...)')
        print(f'   names:   {len(names)} put into their usual English form')
    print(f'Output: {args.output}   Logs: {args.logs}')


if __name__ == '__main__':
    main()
