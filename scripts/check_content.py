#!/usr/bin/env python3
"""Fail if a built page carries a sentence that says nothing.

Two things are checked, both of which came from real pages:

1. A rounding sentence that repeats the value it claims to round:
   "0.5 becomes 0.5 at two decimal places" - true, and empty. Any "X becomes X" is caught.
2. An empty answer box: <div class="a"></div>. If a question has nothing to answer, the
   question itself must not be printed.

Usage: check_content.py [--root DIR]   (default: the folder this script's parent holds)
Exit code 0 when clean, 1 when anything is found.
"""
import argparse
import os
import re
import sys

# "0.5 becomes 0.5", "0.75 becomes 0.75" and any other value rounded to itself.
SELF_ROUND = re.compile(r"(?<![\d./])(\d+(?:\.\d+)?)\s+becomes\s+\1(?![\d/]|\.\d)", re.I)
EMPTY_ANSWER = re.compile(r'<div class="a">\s*</div>', re.I)
EMPTY_PROSE = re.compile(r"<p>\s*</p>", re.I)


def pages(root):
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in (".git", "assets", "scripts", "tests")]
        for name in sorted(files):
            if name.endswith(".html"):
                yield os.path.join(base, name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    hits = []
    count = 0
    for path in pages(root):
        count += 1
        html = open(path, encoding="utf-8", errors="replace").read()
        rel = os.path.relpath(path, root)
        for m in SELF_ROUND.finditer(html):
            hits.append("%s: value rounded to itself: %s" % (rel, m.group(0)))
        for m in EMPTY_ANSWER.finditer(html):
            hits.append("%s: empty answer box" % rel)
        for m in EMPTY_PROSE.finditer(html):
            hits.append("%s: empty paragraph" % rel)
    if hits:
        print("check_content: %d problem(s) in %d page(s)" % (len(hits), count))
        for h in hits[:40]:
            print("  " + h)
        return 1
    print("check_content: clean (%d pages)" % count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
