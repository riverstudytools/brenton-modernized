#!/usr/bin/env python3
"""
Idempotency + spot-check harness for the USFM modernizer.

Usage:
    python test_idempotency.py --dictionaries dictionaries

What it does:
1. Runs the modernizer once over a small set of built-in sample lines
   that exercise recently-fixed rules (mine/thine before vowel, the
   "quit yourself" rewrite, -est/-eth suffix stripping in question
   reordering, canst/durst/etc.).
2. Prints the before/after for manual review. There is no hand-authored
   "expected" output here on purpose - you verify these by eye once,
   then they become your regression baseline (diff future runs against
   a saved copy of this script's output).
3. Runs the modernizer a SECOND time on its own output and diffs
   against the first pass. Any non-empty diff here means a rule isn't
   converging (it keeps matching and keeps rewriting) and needs
   attention regardless of whether the wording looks fine on pass 1.

Add lines to SAMPLE_LINES as you find new edge cases worth pinning down.
"""
import sys
import os
import re
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rules import USFMModernizer

SAMPLE_LINES = [
    r"\v 1 Thou shalt not fear, for thine eyes have seen the wonders thou hast known.",
    r"\v 2 Mine own heart declareth what mine eyes have witnessed in the land.",
    r"\v 3 Quit thyself well, and let all them that see thee take heed.",
    r"\v 4 Why seekest thou the living among the dead?",
    r"\v 5 Knowest thou not that he loveth thee, and believeth in thy strength?",
    r"\v 6 Comest thou hither, or goest thou thither, when thou wilt?",
    r"\v 7 Thou canst not do this, neither durst thou try, though thou wouldst.",
    r"\v 8 Blessed is the man that walketh not in the counsel of the ungodly, but his delight is in the law of the LORD.",
    r"\v 9 Said he unto them, Quit yourselves like men, and be strong.",
    r"\v 10 Speaketh he not also unto the Gentiles, and giveth he not freely?",
    r"\v 11 Peradventure the man which spoke unto thee was howbeit a stranger, and albeit young he came straightway.",
    r"\v 12 Asked he not of a truth, and sware he not, that they should in nowise depart, threescore men and twain?",
    r"\v 13 The brethren besought him privily, howbeit he was wroth, and wist not why they tarried thence withal.",
    r"\v 14 He set a tax of an hundred talents upon an house and an host, but an honest and an honourable man kept an hour's watch.",
    r"\v 15 Wherefore hast thou rent thy garments? Wherefore now we do declare unto thee, O king, that this city was made desolate.",
    r"\v 16 And he said, Knowest thou, wherefore I am come to thee",
    r"\v 17 and now I will return to fight with the prince of Persia?",
]

# Errors the rules used to make (see MODERNIZER_FIXES.md), with the output they must give now.
EXPECTED = [
    ("Hast thou not heard?", "Have you not heard?"),
    ("so shall ye not prosper.", "so you shall not prosper."),
    ("Go ye not after other gods.", "Do not go after other gods."),
    ("Know ye not that the Lord is God?", "Don't you know that the Lord is God?"),
    ("he teacheth them, and burieth the dead, and sitteth in the gate", "he teaches them, and buries the dead, and sits in the gate"),
    ("he leaveth and changeth and humbleth", "he leaves and changes and humbles"),
    ("he layeth it down and hideth it", "he lays it down and hides it"),
    ("in the twentieth year the strongest priest", "in the twentieth year the strongest priest"),
    ("some of the people, and the same day", "some of the people, and the same day"),
    ("for the kingdom is thine, and thine house", "for the kingdom is yours, and your house"),
    ("and thine hand is upon thine enemies", "and your hand is upon your enemies"),
    ("all the men that he that came", "all the men who he who came"),
    ("he went from whence he came, and from thence to the sea", "he went from where he came, and from there to the sea"),
    ("he was fain to flee", "he was glad to flee"),
    ("a man skilled in every art, who art my servant", "a man skilled in every art, who are my servant"),
    ("shewn and shewing, builded and digged", "shown and showing, built and dug"),
    ("Whither went ye? and why wentest thou not forth", "Where did you go? and why did you not go forth"),
]


def run_pass(modernizer, lines, label):
    print(f"\n=== {label} ===")
    results = []
    for line in lines:
        parts = re.split(r'(\\[a-zA-Z0-9\+\-\*]+)', line)
        out_parts = []
        for part in parts:
            if part.startswith("\\") or not part.strip():
                out_parts.append(part)
            else:
                mod_text, _logs = modernizer.process_text_segment(part, "test", "sample")
                out_parts.append(mod_text)
        rebuilt = "".join(out_parts)
        results.append(rebuilt)
        print(f"  IN:  {line}")
        print(f"  OUT: {rebuilt}")
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dictionaries", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictionaries"))
    args = parser.parse_args()

    modernizer = USFMModernizer(dict_dir=args.dictionaries)

    first_pass = run_pass(modernizer, SAMPLE_LINES, "PASS 1 (original -> modernized)")
    second_pass = run_pass(modernizer, first_pass, "PASS 2 (modernized -> re-modernized)")

    print("\n=== Idempotency check ===")
    ok = True
    for i, (a, b) in enumerate(zip(first_pass, second_pass)):
        if a != b:
            ok = False
            print(f"  Line {i + 1} CHANGED ON SECOND PASS:")
            print(f"    pass 1: {a}")
            print(f"    pass 2: {b}")
    if ok:
        print("  All sample lines are stable under a second pass.")
    else:
        print("  ^ Investigate the rule(s) responsible before trusting this on the full corpus.")

    print("\n=== Known past errors ===")
    bad = 0
    for src, want in EXPECTED:
        got, _ = modernizer.process_text_segment(src, "test", "sample")
        if got != want:
            bad += 1
            print(f"  FAIL: {src}\n    want: {want}\n    got:  {got}")
    print(f"  {len(EXPECTED) - bad}/{len(EXPECTED)} correct")
    if bad or not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
