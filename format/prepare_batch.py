#!/usr/bin/env python3
"""Split raw LXX USFM into chapters, attach renumbered MT formatting guides, build batch JSONL.

Usage:
  python3 prepare_batch.py --input raw_usfm/ --mt bsb_usfm/ --links versification_links.tsv \
      --workdir work --provider anthropic --model opus
  (omit --mt/--links to get quote-only requests)
  python3 prepare_batch.py ... --only work/failed_ids.txt      # retry batch

Writes: work/manifest.json, headers/, chapters/, guides/ (guide .txt + heading .json), audit.txt,
        batch_<provider>.jsonl
"""
import argparse
import json
import re
from pathlib import Path

from lxx_common import (PATCH_SCHEMA, SYSTEM_PROMPT, build_user_message, parse_chapter,
                        to_gemini_schema, verses_for_prompt, vint)
from mt_guide import build_guides, load_links, load_mt_books, usfm_code


def make_request(provider, model, cid, user, max_out):
    if provider == "openai":
        return {"custom_id": cid, "method": "POST", "url": "/v1/chat/completions",
                "body": {"model": model, "temperature": 0, "max_completion_tokens": max_out,
                         "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                      {"role": "user", "content": user}],
                         "response_format": {"type": "json_schema",
                                             "json_schema": {"name": "usfm_patch", "strict": True,
                                                             "schema": PATCH_SCHEMA}}}}
    if provider == "anthropic":
        return {"custom_id": cid,
                "params": {"model": model, "max_tokens": max_out, "temperature": 0,
                           "system": SYSTEM_PROMPT,
                           "tools": [{"name": "emit_patch", "description": "Emit the insertion ops.",
                                      "input_schema": PATCH_SCHEMA}],
                           "tool_choice": {"type": "tool", "name": "emit_patch"},
                           "messages": [{"role": "user", "content": user}]}}
    if provider == "gemini":
        return {"key": cid,
                "request": {"system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                            "contents": [{"role": "user", "parts": [{"text": user}]}],
                            "generation_config": {"temperature": 0, "max_output_tokens": max_out,
                                                  "response_mime_type": "application/json",
                                                  "response_schema": to_gemini_schema(PATCH_SCHEMA)}}}
    raise SystemExit(f"unknown provider {provider}")


def iter_books(src):
    if src.is_file():
        yield src
        return
    for p in sorted(src.iterdir()):
        if p.suffix.lower() in {".usfm", ".sfm"}:
            yield p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, type=Path, help="raw LXX USFM file or folder")
    ap.add_argument("--workdir", required=True, type=Path)
    ap.add_argument("--provider", required=True, choices=["openai", "anthropic", "gemini"])
    ap.add_argument("--model", required=True)
    ap.add_argument("--mt", type=Path, help="MT-based USFM file or folder (formatting source)")
    ap.add_argument("--guide-lxx", type=Path,
                    help="USFM folder of guides already in Septuagint numbering (no --links applied); "
                         "used before --mt for the books it has")
    ap.add_argument("--links", type=Path, help="versification_links.tsv")
    ap.add_argument("--book-map", type=Path, help='JSON like {"2ES": "EZR"}: LXX book code -> MT book code')
    ap.add_argument("--context", type=int, default=2, help="verses of previous chapter shown as context")
    ap.add_argument("--max-out", type=int, default=16000)
    ap.add_argument("--only", type=Path, help="text file of custom_ids to include (retry batch)")
    args = ap.parse_args()

    wd = args.workdir
    for d in ("headers", "chapters", "guides"):
        (wd / d).mkdir(parents=True, exist_ok=True)
    only = set(args.only.read_text().split()) if args.only else None

    mt_books = load_mt_books(args.mt) if args.mt else {}
    lxx_books = load_mt_books(args.guide_lxx) if args.guide_lxx else {}
    links, unknown = load_links(args.links) if args.links else ({}, set())
    bookmap = {usfm_code(k): usfm_code(v) for k, v in json.loads(args.book_map.read_text()).items()} \
        if args.book_map else {}
    audit_lines = []
    if unknown:
        audit_lines.append(f"TSV book names not recognised (extend ALIASES in mt_guide.py): {sorted(unknown)}")

    manifest = {"books": {}, "chapters": {}}
    requests, est_chars = [], 0

    for path in iter_books(args.input):
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        m = re.search(r"(?m)^\\id\s+(\w{3})", text)
        book = m.group(1).upper() if m else path.stem.upper()[:12]
        parts = re.split(r"(?m)^(?=\\c\s)", text)
        header, raws = parts[0], parts[1:]
        chs = [parse_chapter(r) for r in raws]

        hp = wd / "headers" / f"{book}.usfm"
        hp.write_text(header, encoding="utf-8")
        manifest["books"][book] = {"header": str(hp.relative_to(wd)), "chapters": []}

        mtcode = bookmap.get(usfm_code(book), usfm_code(book))
        guides = {}
        if usfm_code(book) in lxx_books or mtcode in mt_books:
            vsets = {c.number: {vint(v.num) for v in c.verses} for c in chs}
            if usfm_code(book) in lxx_books:
                src, recs, blinks = "guide", lxx_books[usfm_code(book)], {}
            else:
                src, recs, blinks = "MT source", mt_books[mtcode], links.get(mtcode, {})
            guides, audit = build_guides(recs, blinks, vsets)
            audit_lines.append(f"== {book} ({src} {mtcode}): guides for {len(guides)}/{len(chs)} chapters")
            if audit["mt_unmapped"]:
                audit_lines.append(f"   MT verses with no LXX counterpart: {audit['mt_unmapped'][:15]}")
            if audit["mt_no_lxx_verse"]:
                audit_lines.append(f"   MT verses mapped to LXX verses that are absent from your text: "
                                   f"{audit['mt_no_lxx_verse'][:15]}")
            for c, missing in sorted(audit["lxx_without_mt"].items()):
                audit_lines.append(f"   LXX ch {c}: {len(missing)} verse(s) without MT counterpart {missing[:12]}")
            if audit["mt_lost_headings"]:
                audit_lines.append(f"   headings lost (no verse to attach to): {audit['mt_lost_headings']}")
        else:
            audit_lines.append(f"== {book}: no MT source ({mtcode}); quote-only")

        prev = None
        for raw, ch in zip(raws, chs):
            cid = f"{book}-{ch.number:03d}"
            cp = wd / "chapters" / f"{cid}.usfm"
            cp.write_text(raw, encoding="utf-8")
            manifest["books"][book]["chapters"].append(cid)
            manifest["chapters"][cid] = {"book": book, "chapter": ch.number, "path": str(cp.relative_to(wd))}

            guide = guides.get(ch.number)
            gj, gt = wd / "guides" / f"{cid}.json", wd / "guides" / f"{cid}.txt"
            if guide:
                gj.write_text(json.dumps({"headings": guide["headings"]}, ensure_ascii=False), encoding="utf-8")
                gt.write_text(guide["text"], encoding="utf-8")
            else:
                for f in (gj, gt):
                    f.unlink(missing_ok=True)

            tail = None
            if prev and args.context > 0 and prev.verses:
                tail = verses_for_prompt(type(prev)(prev.number, "", prev.verses[-args.context:]))
            prev = ch
            if only is not None and cid not in only:
                continue
            user = build_user_message(book, ch, tail, guide["text"] if guide else None)
            est_chars += len(user) + len(SYSTEM_PROMPT)
            requests.append(make_request(args.provider, args.model, cid, user, args.max_out))

    (wd / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    (wd / "audit.txt").write_text("\n".join(audit_lines) + "\n", encoding="utf-8")
    out = wd / f"batch_{args.provider}.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for r in requests:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(requests)} requests -> {out}")
    print(f"approx input tokens: {est_chars // 4:,}   audit: {wd / 'audit.txt'}")


if __name__ == "__main__":
    main()
