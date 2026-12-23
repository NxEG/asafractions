#!/usr/bin/env python3
"""Give every page in the sitemap a dateModified taken from its own history.

Why: the freshness guard only asks questions about pages that carry a date, so a page
without one is outside the question entirely. On asafractions that was 492 of 534 pages -
92% of the site - which makes "the site is guarded" a sentence about 42 pages.

The date is the last commit whose visible content differs from its parent's: not today, not
the commit date of the newest commit, and not a markup-only edit. Same rule as the pages that
already had one, which is why they are left alone.

  python3 scripts/backfill_datemodified.py            # every page missing a date
  python3 scripts/backfill_datemodified.py --limit 5  # a sample first
  python3 scripts/backfill_datemodified.py --dry-run
"""
import argparse
import html as htmllib
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOMAIN = "https://nxeg.github.io/asafractions"
SITEMAP = "sitemap.xml"


def sh(*args):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True)


def visible(html):
    """What a visitor reads: no head, chrome, scripts, and no dateModified value."""
    html = re.sub(r"<script[^>]*application/ld\+json[^>]*>.*?</script>", " ", html, flags=re.S | re.I)
    html = re.sub(r"<head[^>]*>.*?</head>", " ", html, flags=re.S | re.I)
    for tag in ("header", "nav", "footer"):
        html = re.sub(r"<%s[^>]*>.*?</%s>" % (tag, tag), " ", html, flags=re.S | re.I)
    html = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    text = htmllib.unescape(re.sub(r"<[^>]+>", " ", html))
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r'"dateModified"\s*:\s*"[0-9-]{10}"', "", text)


def last_content_date(rel):
    """The date of the last commit that changed what a visitor reads on this page."""
    shas = [l for l in sh("git", "log", "-n", "40", "--format=%H", "--", rel).stdout.split() if l]
    if not shas:
        return None
    for sha in shas:
        cur = sh("git", "show", "%s:%s" % (sha, rel))
        if cur.returncode != 0:
            continue
        prev = sh("git", "show", "%s^:%s" % (sha, rel))
        if prev.returncode != 0:
            return sh("git", "log", "-1", "--format=%cs", sha).stdout.strip()
        if visible(cur.stdout) != visible(prev.stdout):
            return sh("git", "log", "-1", "--format=%cs", sha).stdout.strip()
    return sh("git", "log", "-1", "--format=%cs", shas[-1]).stdout.strip()


def add_block(html, url, date):
    m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
    name = htmllib.unescape(m.group(1)).strip() if m else url
    name = re.sub(r"\s+", " ", name).replace('"', "'")
    block = ('<script type="application/ld+json">{"@context":"https://schema.org",'
             '"@type":"WebPage","@id":"%s#webpage","url":"%s","name":"%s",'
             '"dateModified":"%s","inLanguage":"en"}</script>' % (url, url, name, date))
    if "</head>" not in html:
        return None
    return html.replace("</head>", block + "\n</head>", 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    sm_path = os.path.join(ROOT, SITEMAP)
    sm = open(sm_path, encoding="utf-8").read()
    locs = re.findall(r"<loc>([^<]+)</loc>", sm)
    todo, done = [], 0
    for loc in locs:
        rel = loc.replace(DOMAIN + "/", "") or "index.html"
        if rel.endswith("/"):
            rel += "index.html"
        elif not rel.endswith(".html"):
            rel += ".html"
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            continue
        page = open(path, encoding="utf-8").read()
        if re.search(r'"dateModified"\s*:\s*"[0-9-]{10}"', page):
            done += 1
            continue
        todo.append((loc, rel, path))

    if args.limit:
        todo = todo[: args.limit]
    print("%d page(s) already dated, %d to date in this run" % (done, len(todo)))

    changed = 0
    for loc, rel, path in todo:
        date = last_content_date(rel)
        if not date:
            print("SKIP %s - no history" % rel)
            continue
        page = open(path, encoding="utf-8").read()
        new = add_block(page, loc, date)
        if new is None:
            print("SKIP %s - no </head>" % rel)
            continue
        if args.dry_run:
            print("WOULD %-60s %s" % (rel, date))
            continue
        open(path, "w", encoding="utf-8").write(new)
        # the sitemap entry has to agree with the page, or the guard fails on the pair
        sm = re.sub(r"(<url><loc>%s</loc><lastmod>)[^<]*(</lastmod>)" % re.escape(loc),
                    r"\g<1>%s\g<2>" % date, sm)
        changed += 1
    if not args.dry_run:
        open(sm_path, "w", encoding="utf-8").write(sm)
    print("%d page(s) dated%s" % (changed, " (dry run)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
