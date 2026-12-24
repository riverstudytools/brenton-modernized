#!/usr/bin/env python3
"""Run a prepare_batch.py request file through Claude Code (`claude -p`) on a Claude subscription.

Each request becomes one headless call with the same system prompt, user message and JSON schema as
the API batch. Results are appended as plain {"custom_id", "ops"} lines that apply_patches.py reads.
Chapters already in the results file are skipped, so the run can be stopped and resumed.

The plan's weekly usage is read from `claude -p /usage` every --check-every chapters; the run stops
once it reaches --stop-at percent. When the 5-hour session limit is near, it waits for the reset.

  python3 run_claude_code.py --batch full/batch_anthropic.jsonl --results full/changes.jsonl
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CLAUDE_FLAGS = ["--output-format", "json", "--tools", "", "--no-session-persistence",
                "--strict-mcp-config", "--disable-slash-commands", "--setting-sources", ""]


def usage(cwd):
    """Return (session %, week %) from `claude -p /usage`, or (None, None)."""
    try:
        out = subprocess.run(["claude", "-p", "/usage"], capture_output=True, text=True,
                             timeout=120, cwd=cwd).stdout
    except Exception:
        return None, None
    s = re.search(r"Current session: (\d+)% used", out)
    w = re.search(r"Current week \(all models\): (\d+)% used", out)
    return (int(s.group(1)) if s else None), (int(w.group(1)) if w else None)


def call(req, model, effort, cwd, sysdir):
    p = req["params"]
    sysfile = Path(sysdir) / "system.txt"
    cmd = ["claude", "-p", "--model", model, "--system-prompt-file", str(sysfile),
           "--json-schema", json.dumps(p["tools"][0]["input_schema"]), *CLAUDE_FLAGS]
    if effort:
        cmd += ["--effort", effort]
    r = subprocess.run(cmd, input=p["messages"][0]["content"], capture_output=True, text=True,
                       timeout=1800, cwd=cwd)
    try:
        d = json.loads(r.stdout)
    except json.JSONDecodeError:
        return None, (r.stdout + r.stderr)[-500:]
    so = d.get("structured_output")
    if d.get("is_error") or not so or "ops" not in so:
        return None, str(d.get("result") or d.get("api_error_status") or d)[-500:]
    return so["ops"], None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", required=True, type=Path, help="batch_anthropic.jsonl from prepare_batch.py")
    ap.add_argument("--results", required=True, type=Path, help="changes file to append to")
    ap.add_argument("--model", default="claude-opus-5-6")
    ap.add_argument("--effort", default=None)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--stop-at", type=int, default=50, help="stop at this weekly usage percent")
    ap.add_argument("--session-max", type=int, default=95, help="wait for reset above this session percent")
    ap.add_argument("--check-every", type=int, default=10)
    ap.add_argument("--only", type=Path, help="text file of custom_ids to run")
    args = ap.parse_args()

    reqs = [json.loads(l) for l in args.batch.open()]
    systems = {r["params"]["system"] for r in reqs}
    if len(systems) != 1:
        sys.exit("expected one system prompt in the batch")
    done = set()
    if args.results.exists():
        for l in args.results.open():
            if l.strip():
                done.add(json.loads(l)["custom_id"])
    only = set(args.only.read_text().split()) if args.only else None
    todo = [r for r in reqs if r["custom_id"] not in done and (only is None or r["custom_id"] in only)]
    print(f"{len(reqs)} requests, {len(done)} done, {len(todo)} to run", flush=True)

    tmp = tempfile.mkdtemp(prefix="brenton-format-")      # neutral cwd: no project settings or CLAUDE.md
    (Path(tmp) / "system.txt").write_text(systems.pop(), encoding="utf-8")
    errlog = args.results.with_name(args.results.stem + "_errors.jsonl")
    lock = threading.Lock()
    stop = threading.Event()

    def gate():
        while True:
            s, w = usage(tmp)
            print(f"  usage: session {s}%, week {w}%", flush=True)
            if w is not None and w >= args.stop_at:
                stop.set()
                return
            if s is not None and s >= args.session_max:
                time.sleep(600)
                continue
            return

    def work(req):
        if stop.is_set():
            return
        cid = req["custom_id"]
        for attempt in range(2):
            t = time.time()
            ops, err = call(req, args.model, args.effort, tmp, tmp)
            if ops is not None:
                with lock, args.results.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"custom_id": cid, "ops": ops}, ensure_ascii=False) + "\n")
                print(f"{cid}: {len(ops)} ops, {time.time() - t:.0f}s", flush=True)
                return
            print(f"{cid}: error ({attempt + 1}): {err[:200]}", flush=True)
            if re.search(r"limit|429|overloaded", err or "", re.I):
                gate()
                if stop.is_set():
                    return
        with lock, errlog.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"custom_id": cid, "error": err}, ensure_ascii=False) + "\n")

    gate()
    i = 0
    with ThreadPoolExecutor(args.jobs) as ex:
        while i < len(todo) and not stop.is_set():
            chunk = todo[i:i + args.check_every]
            list(ex.map(work, chunk))
            i += len(chunk)
            if i < len(todo):
                gate()
    if stop.is_set():
        print(f"stopped: weekly usage reached {args.stop_at}%", flush=True)
    print("finished" if i >= len(todo) and not stop.is_set() else f"ran {i} of {len(todo)}", flush=True)


if __name__ == "__main__":
    main()
