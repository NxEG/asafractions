#!/usr/bin/env python3
"""Fail the build on structured data Google cannot use. Portable across the sites.

Same rules as the Prayer-times checker, with no site-specific assumptions:
  1. every application/ld+json block must parse with json.loads (reports the char);
  2. every @id used as a reference must be defined as a node on the same page;
  3. required fields per type;
  4. every FAQPage question must also be visible on the page.

Usage:
  python3 scripts/check_structured_data.py [--root DIR] [--site HOST] [page ...]

Exit 0 clean, 1 on any problem. Run tests/guard_cases.py to prove it can fail.
"""
import argparse
import html
import json
import os
import re
import sys

BLOCK = re.compile(r'(?is)<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>')
# mainEntityOfPage is a URL pointer, not an entity reference: Google accepts
# {"@id": <page url>} there without a matching node, so it is not checked.
REF_KEYS = ('publisher', 'isPartOf', 'author', 'provider', 'about')
# Skip by PROPERTY, never by name: a directory holding real .html pages must be
# checked whatever it is called. asafractions keeps three calculator pages under
# /tools/, and a name-based skip reported "clean (534 pages)" while the site had 537.
# Only version-control and dependency trees are skipped; a directory with no .html
# anywhere beneath it contributes nothing anyway.
SKIP_DIRS = {'.git', '.github', 'node_modules', '.venv', 'venv', '__pycache__', '.next', 'dist'}
DIAC = re.compile(r'[\u064B-\u0652\u0670\u06D6-\u06ED]')


def norm(t):
    # unescape first: the visible question may carry &#x27; where the JSON-LD has '
    # (found on YES999, 22 Dec: three pages flagged "not visible" when they were)
    t = html.unescape(re.sub(r'<[^>]+>', ' ', t))
    return re.sub(r'\s+', ' ', DIAC.sub('', t)).strip()


def nodes(obj):
    if isinstance(obj, list):
        for o in obj:
            yield from nodes(o)
    elif isinstance(obj, dict):
        if '@graph' in obj:
            yield from nodes(obj['@graph'])
        yield obj
        for k, v in obj.items():
            if k != '@context' and isinstance(v, (dict, list)):
                yield from nodes(v)


def check_page(path, site=None):
    bad = []
    src = open(path, encoding='utf-8', errors='replace').read()
    blocks = BLOCK.findall(src)
    if not blocks:
        return bad
    defined, refs, found = set(), set(), []
    for i, b in enumerate(blocks, 1):
        try:
            data = json.loads(b)
        except json.JSONDecodeError as e:
            bad.append('%s: JSON-LD block %d does not parse: %s (char %d)'
                       % (path, i, e.msg, e.pos))
            continue
        for o in nodes(data):
            found.append(o)
            if o.get('@id') and (set(o) - {'@id', '@type', '@context'}):
                defined.add(o['@id'])
            for k in REF_KEYS:
                v = o.get(k)
                if isinstance(v, dict) and v.get('@id'):
                    refs.add(v['@id'])
    for r in sorted(refs - defined):
        bad.append('%s: @id %s is referenced but never defined on this page' % (path, r))

    body = re.sub(r'(?is)<(nav|header|footer)[^>]*>.*?</\1>', ' ', src)
    visible = [norm(x) for x in re.findall(r'<h3[^>]*>(.*?)</h3>', body, re.S)
               + re.findall(r'<summary[^>]*>(.*?)</summary>', body, re.S)
               + re.findall(r'<h2[^>]*>(.*?)</h2>', body, re.S)]
    for o in found:
        t = o.get('@type')
        ts = t if isinstance(t, list) else [t]
        # a node carrying only @id/@type is a reference stub (mainEntityOfPage,
        # isPartOf...): its @id is the URL, so it needs no name/image/date fields
        if not (set(o) - {'@id', '@type', '@context'}):
            continue
        for tt in ts:
            if tt in ('Article', 'BlogPosting', 'NewsArticle'):
                for f in ('headline', 'image', 'datePublished', 'dateModified'):
                    if not o.get(f):
                        bad.append('%s: %s is missing %s' % (path, tt, f))
                a = o.get('author') or {}
                if not (isinstance(a, dict) and (a.get('name') or a.get('@id'))):
                    bad.append('%s: %s is missing author' % (path, tt))
                p = o.get('publisher') or {}
                if not (isinstance(p, dict) and (p.get('name') or p.get('@id'))):
                    bad.append('%s: %s is missing publisher' % (path, tt))
            elif tt == 'Organization':
                for f in ('name', 'url', 'logo'):
                    if not o.get(f):
                        bad.append('%s: Organization is missing %s' % (path, f))
            elif tt == 'WebPage':
                for f in ('name', 'url'):
                    if not o.get(f):
                        bad.append('%s: WebPage is missing %s' % (path, f))
            elif tt == 'FAQPage':
                ents = o.get('mainEntity') or []
                if not ents:
                    bad.append('%s: FAQPage has no mainEntity' % path)
                for q in ents:
                    if not q.get('name') or not (q.get('acceptedAnswer') or {}).get('text'):
                        bad.append('%s: FAQPage entry missing name or acceptedAnswer.text' % path)
                    elif norm(q['name']) not in visible:
                        bad.append('%s: FAQPage question is not visible on the page: %s'
                                   % (path, q['name'][:50]))
            elif tt == 'BreadcrumbList':
                items = o.get('itemListElement') or []
                if not items:
                    bad.append('%s: BreadcrumbList has no items' % path)
                for j, it in enumerate(items):
                    if not it.get('position'):
                        bad.append('%s: BreadcrumbList item %d has no position' % (path, j + 1))
                    if 'item' not in it and j != len(items) - 1:
                        bad.append('%s: BreadcrumbList item %d has no item (only the last may omit it)'
                                   % (path, j + 1))
    return bad


def discover(root):
    """Every complete HTML document under root, plus the list of .html files skipped.

    Skipping is by PROPERTY, never by folder name: asafractions keeps three real
    calculator pages under /tools/, and a name-based skip reported "clean (534
    pages)" while the site served 537. The only files left out are ones that are not
    a complete document (no closing </html>: a head shell, a nav include, a Google
    verification stub), and every skipped file is printed, never dropped silently.
    """
    pages, skipped = [], []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith('.'))
        for f in sorted(filenames):
            if not f.endswith('.html'):
                continue
            path = os.path.join(dirpath, f)
            try:
                src = open(path, encoding='utf-8', errors='replace').read()
            except OSError:
                skipped.append(path)
                continue
            # a partial that carries structured data (a head shell, a nav include)
            # is not a page: checking it reports its questions as "missing" from a
            # fragment. A fragment with no JSON-LD cannot produce a verdict, so it
            # stays in the count instead of being hidden from it.
            if '</html>' not in src.lower() and 'application/ld+json' in src:
                skipped.append(path)
                continue
            pages.append(path)
    return sorted(pages), sorted(skipped)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=os.getcwd())
    ap.add_argument('--site', default=None, help='host, only for messages')
    ap.add_argument('pages', nargs='*')
    a = ap.parse_args(argv)
    pages, skipped = ([], []) if a.pages else discover(a.root)
    pages = a.pages or pages
    if skipped:
        print('check_structured_data: %d .html file(s) skipped as not a complete page: %s'
              % (len(skipped), ', '.join(os.path.relpath(x, a.root) for x in skipped)))
    problems = []
    for p in pages:
        problems += check_page(p, a.site)
    if problems:
        for p in problems:
            print('STRUCTURED DATA:', p)
        print('check_structured_data: %d problem(s) on %d page(s)' % (len(problems), len(pages)))
        return 1
    print('check_structured_data: clean (%d pages)' % len(pages))
    return 0


if __name__ == '__main__':
    sys.exit(main())
