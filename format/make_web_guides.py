#!/usr/bin/env python3
"""Build formatting-guide USFM for the books the Berean Standard Bible doesn't have, from the
World English Bible (eBible engwebu), laid out to match Brenton's books:

  TOB JDT WIS SIR 1MA 2MA 1ES MAN 3MA 4MA   copied as they are
  BAR                                       chapters 1-5
  LJE (Letter of Jeremiah)                  WEB Baruch 6, as chapter 1
  DAN (Greek Daniel)                        WEB DAG 1-12
  SUS / BEL                                 WEB DAG 13 / 14, as chapter 1

  python3 make_web_guides.py ../../river-bible/import/sources/engwebu_usfm ../source/web_usfm
"""
import re
import sys
from pathlib import Path

COPY = ["TOB", "JDT", "WIS", "SIR", "1MA", "2MA", "1ES", "MAN", "3MA", "4MA"]


def read(src, code):
    return next(src.glob(f"*-{code}engwebu.usfm")).read_text(encoding="utf-8").replace("\r\n", "\n")


def chapters(text):
    parts = re.split(r"(?m)^(?=\\c\s)", text)
    return parts[0], {int(re.match(r"\\c\s+(\d+)", p).group(1)): p for p in parts[1:]}


def book(code, title, chs):
    out = f"\\id {code} World English Bible (WEB), guide for Brenton\n\\h {title}\n\\mt1 {title}\n"
    for n, body in enumerate(chs, 1):
        out += re.sub(r"^\\c\s+\d+", f"\\\\c {n}", body, count=1)
    return out


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for code in COPY:
        (out / f"{code}.usfm").write_text(read(src, code), encoding="utf-8")
    head, bar = chapters(read(src, "BAR"))
    (out / "BAR.usfm").write_text(head + "".join(bar[n] for n in range(1, 6)), encoding="utf-8")
    (out / "LJE.usfm").write_text(book("LJE", "Letter of Jeremiah", [bar[6]]), encoding="utf-8")
    head, dag = chapters(read(src, "DAG"))
    (out / "DAN.usfm").write_text(book("DAN", "Daniel", [dag[n] for n in range(1, 13)]), encoding="utf-8")
    (out / "SUS.usfm").write_text(book("SUS", "Susanna", [dag[13]]), encoding="utf-8")
    (out / "BEL.usfm").write_text(book("BEL", "Bel and the Dragon", [dag[14]]), encoding="utf-8")
    print(f"wrote {len(list(out.glob('*.usfm')))} books to {out}")


if __name__ == "__main__":
    main()
