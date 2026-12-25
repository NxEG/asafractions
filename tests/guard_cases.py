#!/usr/bin/env python3
"""Prove check_structured_data.py can fail, not only pass.

Builds its own fixture page (no dependency on any site page, so the same file
drops into any repo), breaks exactly one thing per case, and requires the checker
to exit non-zero. The last case is the untouched fixture and must exit 0.

A guard that has never been shown to fail is not a guard: on 22 Dec 2026 a
structured-data checker reported "clean" on 211 pages while its node walker never
looked inside property values, so a reference nested one level down was invisible.

Run: python3 tests/guard_cases.py [--checker PATH]
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CHECKER = os.path.join(os.path.dirname(HERE), 'scripts', 'check_structured_data.py')

ORG = 'https://example.test/#org'
FIXTURE = """<!doctype html><html lang="ar"><head><meta charset="utf-8">
<title>صفحة اختبار</title>
<script type="application/ld+json">%s</script>
<script type="application/ld+json">%s</script>
<script type="application/ld+json">%s</script>
<script type="application/ld+json">%s</script>
</head><body><main>
<h1>صفحة اختبار</h1>
<h3>هل التحميل مجاني؟</h3><p>نعم.</p>
</main></body></html>
"""

ARTICLE = {"@context": "https://schema.org", "@type": "Article",
           "@id": "https://example.test/p.html#article",
           "headline": "صفحة اختبار",
           "image": "https://example.test/cover.jpg",
           "datePublished": "2026-12-01", "dateModified": "2026-12-22",
           "author": {"@id": ORG}, "publisher": {"@id": ORG},
           "mainEntityOfPage": {"@id": "https://example.test/p.html"}}
FAQ = {"@context": "https://schema.org", "@type": "FAQPage",
       "mainEntity": [{"@type": "Question", "name": "هل التحميل مجاني؟",
                       "acceptedAnswer": {"@type": "Answer", "text": "نعم."}}]}
CRUMB = {"@context": "https://schema.org", "@type": "BreadcrumbList",
         "itemListElement": [{"@type": "ListItem", "position": 1, "name": "الرئيسية",
                              "item": "https://example.test/"}]}
ORG_NODE = {"@context": "https://schema.org", "@type": "Organization", "@id": ORG,
            "name": "Example", "url": "https://example.test/",
            "logo": {"@type": "ImageObject", "url": "https://example.test/logo.png"}}


def render(article=ARTICLE, faq=FAQ, crumb=CRUMB, org=ORG_NODE):
    return FIXTURE % tuple(json.dumps(x, ensure_ascii=False) for x in (article, faq, crumb, org))


def run(checker, path):
    p = subprocess.run([sys.executable, checker, path], capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--checker', default=DEFAULT_CHECKER)
    a = ap.parse_args()

    def mutated(**kw):
        base = dict(article=json.loads(json.dumps(ARTICLE)), faq=json.loads(json.dumps(FAQ)),
                    crumb=json.loads(json.dumps(CRUMB)), org=json.loads(json.dumps(ORG_NODE)))
        base.update(kw)
        return render(**base)

    no_org = json.loads(json.dumps(ORG_NODE))
    no_org['@id'] = ORG + '-moved'

    dangling = json.loads(json.dumps(ARTICLE))
    dangling['publisher'] = {'@id': 'https://example.test/#missing'}

    nested = json.loads(json.dumps(ARTICLE))
    nested['about'] = {'@type': 'Thing', 'isPartOf': {'@id': 'https://example.test/#nowhere'}}

    nested_org = json.loads(json.dumps(ARTICLE))
    nested_org['author'] = {'@type': 'Organization', 'name': 'X', 'url': 'https://example.test/'}

    no_answer = json.loads(json.dumps(FAQ))
    no_answer['mainEntity'][0].pop('acceptedAnswer')

    invisible = json.loads(json.dumps(FAQ))
    invisible['mainEntity'][0]['name'] = invisible['mainEntity'][0]['name'] + ' زيادة'

    cases = [
        ('clean fixture passes', render(), False),
        ('Organization #org node removed', mutated(org=no_org), True),
        ('publisher points at a missing @id', mutated(article=dangling), True),
        ('JSON-LD block does not parse',
         render().replace('"@type": "FAQPage"', '"@type": "FAQ"Page"', 1)
                .replace('"@type":"FAQPage"', '"@type":"FAQ"Page"', 1), True),
        ('FAQPage question not visible on the page', mutated(faq=invisible), True),
        ('FAQPage question without acceptedAnswer', mutated(faq=no_answer), True),
        ('reference nested one level down is dangling', mutated(article=nested), True),
        ('Organization nested in author has no logo', mutated(article=nested_org), True),
    ]

    tmpdir = tempfile.mkdtemp(prefix='guardcases-')
    path = os.path.join(tmpdir, 'page.html')
    bad = 0
    for name, html, expect_fail in cases:
        open(path, 'w', encoding='utf-8').write(html)
        code, out = run(a.checker, path)
        ok = (code != 0) if expect_fail else (code == 0)
        print('%-4s %-48s exit=%d %s' % ('PASS' if ok else 'FAIL', name, code,
                                         '' if ok else out.strip().split('\n')[-1][:100]))
        bad += 0 if ok else 1

    # a page inside a folder called "tools" must still be walked: asafractions keeps
    # three real calculator pages there, and a name-based skip hid them (22 Dec 2026)
    tdir = os.path.join(tmpdir, 'tools')
    os.makedirs(tdir, exist_ok=True)
    open(os.path.join(tdir, 'page.html'), 'w', encoding='utf-8').write(mutated(article=dangling))
    p = subprocess.run([sys.executable, a.checker, '--root', tmpdir], capture_output=True, text=True)
    ok = p.returncode != 0 and 'tools' in (p.stdout + p.stderr)
    print('%-4s %-48s exit=%d %s' % ('PASS' if ok else 'FAIL',
                                     'page under a folder named tools is checked',
                                     p.returncode, '' if ok else (p.stdout + p.stderr).strip()[-100:]))
    bad += 0 if ok else 1
    total = len(cases) + 1
    print('%d/%d cases behaved' % (total - bad, total))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
