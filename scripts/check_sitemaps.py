#!/usr/bin/env python3
"""Fail loudly when a sitemap and the pages it lists stop telling the same story.

Ported from the Prayer repo on 23 Dec 2026, after the incident that started this family
of guards happened here: a structured-data commit changed the JSON-LD on twelve pages
and moved their sitemap lastmod without changing a word a visitor reads. Prayer had the
guard; the site where it happened did not.

Four questions, plus a warning:
  1. Does the sitemap parse, and is every required static page still listed?
  2. Does each entry's lastmod agree with its page's dateModified?
  3. Did dateModified move when the visible body moved, and only then?
  4. Did a dateModified move backwards (warning: a correction is sometimes right)?
  5. Did a URL listed in the sitemap before this run disappear (warning: deleting is sometimes right)?
"""
import datetime
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"

# every sitemap must parse, and these static pages must stay listed in sitemap.xml
def _base_ref():
    """The commit this run compares against: the branch as it was before the run.

    A push event carries the right answer in github.event.before - the SHA the branch
    pointed at before the push, whether that push held one commit or ten. The workflow
    passes it in as BASE_REF. Without it the fallback is origin/main, which is only
    correct when this run's own commit has not happened yet, which is the nightly's
    shape. On a push, origin/main already holds the pushed commit, so the comparison
    asked the new content whether it matched the new content and answered yes every
    time. That no-op is what this fixes (23 Dec 2026): it had let a body change with a
    frozen dateModified pass as ok.
    """
    ref = (os.environ.get("BASE_REF") or "").strip()
    if ref and not re.fullmatch(r"0+", ref):
        return ref
    return None


def _reference_blob(rel, base=None):
    """The page as the branch had it before this run, or None if it did not have it.

    With an explicit base the answer is final: if the file was not in that commit, this
    run added it and there is nothing to compare against. Without one, fall back to
    origin/main and then HEAD, which is right for a check that runs before its own commit.
    """
    if base:
        r = subprocess.run(["git", "-C", ROOT, "show", "%s:%s" % (base, rel)],
                           capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None
    for ref in ("origin/main", "HEAD"):
        r = subprocess.run(["git", "-C", ROOT, "show", "%s:%s" % (ref, rel)],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout
    return None


def _today_riyadh():
    return datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=3))).strftime("%Y-%m-%d")


def _without_date_modified(html):
    """What the visitor reads, plus the markup around it, with two things ignored.

    The dateModified value itself: the question is whether the body moved, not whether
    the two dates differ. And every <script type="application/ld+json"> block: on
    22 Dec 2026 a structured-data commit changed the JSON-LD on twelve SeoCraft pages
    and nothing a visitor reads, and that must not count as a content change. Dropping
    it here is only safe because scripts/check_prices.py guards the prices those blocks
    declare, which is the part that would otherwise be invisible in both places.
    """
    html = re.sub(r'<script[^>]*application/ld\+json[^>]*>.*?</script>', " ", html, flags=re.S)
    html = re.sub(r'"dateModified"\s*:\s*"[0-9]{4}-[0-9]{2}-[0-9]{2}"',
                  '"dateModified":"<ignored>"', html)
    # Three build stamps, ignored for the same reason: none of them is content a visitor
    # reads differently from one build to the next, and all three move on their own.
    #   "Recomputed <date>"      the page's own stamp, rewritten every build
    #   "&copy; <year>"          the footer year, which rewrote all 539 pages on 1 Jan 2027
    #   "Last full check <date>" about.html's rebuild stamp
    # On 1 Jan 2027 the footer year alone changed every page's body, and this guard then
    # demanded a date move on all 539 while the build had correctly frozen their lastmod.
    html = re.sub(r"Recomputed \d{1,2} [A-Za-z]{3} \d{4}", "Recomputed <ignored>", html)
    html = re.sub(r"&copy; \d{4} ", "&copy; <ignored> ", html)
    html = re.sub(r"(Last full check(?:<[^>]*>)+)\s*\d{1,2} [A-Za-z]{3} \d{4}",
                  r"\1<ignored>", html)
    # The social card sits in <head>; no visitor reads it in the page. Swapping it on
    # 1 Jan 2027 changed every page's body by this much and nothing else.
    html = re.sub(r'<meta (?:property="og:image"|name="twitter:image") content="[^"]*">',
                  "<meta card>", html)
    return re.sub(r'<meta property="og:image:alt" content="[^"]*">\n?', "", html)


def _date_modified(html):
    m = re.search(r'"dateModified"\s*:\s*"([0-9-]{10})"', html)
    return m.group(1) if m else None


DOMAIN = "https://nxeg.github.io/asafractions"
SITEMAPS = ("sitemap.xml",)
SITE_ROOT = "."
# The homepage is advertised as the canonical /, matching the page's own canonical tag
# and og:url. It used to be listed as /index.html (fixed 23 Dec 2026); /index.html still
# answers 200 on GitHub Pages, so existing links and indexed URLs keep working.
REQUIRED = ["/"]
FORBIDDEN = []

def _head(html):
    return html.split("</head>")[0] if "</head>" in html else html[:4000]


def _is_noindex(html):
    return re.search(r"noindex", _head(html), re.I) is not None


def _is_redirect(html):
    return re.search(r"""http-equiv=["']refresh""", _head(html), re.I) is not None


def _site_pages():
    """Every real page on the site, whether or not a sitemap mentions it.

    Not pages: noindex pages, redirect stubs, 404 pages, files starting with an underscore
    (partials), Google verification files, and anything in a directory declared as not a page.
    """
    base = os.path.join(ROOT, SITE_ROOT) if SITE_ROOT != "." else ROOT
    out = {}
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for fn in filenames:
            if not fn.endswith(".html"):
                continue
            rel = os.path.relpath(os.path.join(dirpath, fn), base).replace(os.sep, "/")
            if fn.startswith("_") or fn.startswith("404") or re.match(r"google[0-9a-f]{6,}\.html$", fn):
                continue
            if any(rel.startswith(d) for d in NOT_ADVERTISED_DIRS):
                continue
            with open(os.path.join(dirpath, fn), encoding="utf-8", errors="ignore") as f:
                html = f.read()
            if _is_noindex(html) or _is_redirect(html):
                continue
            out[rel] = html
    return out


# Pages that exist and are deliberately not in any sitemap, with the reason. Everything
# else that exists and is missing from every sitemap fails the run: a page nobody lists is
# a page no question above can see.
NOT_ADVERTISED = {
}
NOT_ADVERTISED_DIRS = ()

def main():
    base = _base_ref()
    label = base if base else "origin/main"
    print(f"comparing against {label}"
          + (" (github.event.before)" if base else " (no push base: this run has not committed yet)"))
    bad = []
    warns = []
    seen = {}
    for name in SITEMAPS:
        p = os.path.join(ROOT, SITE_ROOT, name) if SITE_ROOT != "." else os.path.join(ROOT, name)
        if not os.path.exists(p):
            continue
        try:
            tree = ET.parse(p)
        except ET.ParseError as e:
            bad.append(f"{name}: not valid XML ({e})")
            continue
        locs = [e.text for e in tree.getroot().iter(NS + "loc")]
        print(f"{name}: {len(locs)} urls")
        # one URL belongs in one sitemap. On 16 Dec 2026 ramadan-imsakiya.html was
        # listed in both articles.xml and ramadan-1448.xml; that must fail the run.
        for l in set(locs):
            if l in seen:
                bad.append(f"{l} is listed in both {seen[l]} and {name}")
            else:
                seen[l] = name

        # lastmod must agree with the page's own dateModified: a publishing run once
        # moved a page's date and left the sitemap behind, and nothing caught it.
        # how much of this site the freshness questions can actually see: a page with no
        # dateModified is outside them entirely. asafractions was 42 of 534 pages - 92% of
        # the site - while the guard reported ok (23 Dec 2026).
        under = 0
        entries = 0
        for e in tree.getroot().findall(NS + "url"):
            loc = e.findtext(NS + "loc") or ""
            lm = (e.findtext(NS + "lastmod") or "").strip()
            if not lm or not loc.startswith(DOMAIN):
                continue
            rel = loc.replace(DOMAIN + "/", "") or "index.html"
            if rel.endswith("/"):
                rel += "index.html"
            elif not rel.endswith(".html"):
                rel += ".html"
            page = os.path.join(ROOT, SITE_ROOT, rel) if SITE_ROOT != "." else os.path.join(ROOT, rel)
            if not os.path.isfile(page):
                bad.append(f"{name}: {loc} is listed but the file does not exist")
                continue
            now_html = open(page, encoding="utf-8").read()
            dm_now = _date_modified(now_html)
            entries += 1
            if dm_now:
                under += 1
            if dm_now and dm_now != lm:
                bad.append(f"{name}: {loc} lastmod {lm} but the page says dateModified {dm_now}")
            # Second question, and the one that matters: did dateModified move when the
            # body moved? On 22 Dec 2026 the equality check above passed while 207 pages
            # kept a frozen dateModified, because both numbers agreed on the stale date.
            # Agreeing is not freshness.
            if not dm_now:
                continue
            prev_html = _reference_blob(os.path.join(SITE_ROOT, rel) if SITE_ROOT != "." else rel,
                                        base=base)
            if prev_html is None:
                continue                      # added by this run: nothing to compare
            dm_prev = _date_modified(prev_html)
            if dm_prev is None:
                continue                      # page gained its dateModified this run
            # A backwards date is sometimes a correct correction (22 Dec 2026: lastmod
            # was being stamped from the build clock and had to be walked back to the
            # page's real date). Blocking corrections teaches everyone to loosen the
            # guard, so this is loud but green: the daily report surfaces every one.
            if dm_now < dm_prev:
                msg = f"dateModified moved backwards {dm_prev} -> {dm_now} on {loc}"
                warns.append(msg)
                print(f"WARN: {msg}")
            body_moved = _without_date_modified(now_html) != _without_date_modified(prev_html)
            # dateModified has day precision, so a page that changes twice in one day
            # cannot move it a second time: it is already today. Fail only when the body
            # moved and the field is not today's date, which is the honest question.
            if body_moved and dm_now == dm_prev and dm_now != _today_riyadh():
                bad.append(f"{name}: {loc} body changed but dateModified stayed {dm_now} "
                           f"(today is {_today_riyadh()})")
            # A page that already carries today's date cannot move it again: the date is still
            # true, so this is not a failure, but a second change in the same day would
            # otherwise leave no trace at all. Loud, and it goes into the daily report.
            elif body_moved and dm_now == dm_prev and dm_now == _today_riyadh():
                msg = (f"body changed again on {loc} while dateModified is already {dm_now}: "
                       f"the date cannot move, so this change shows here and nowhere else")
                warns.append(msg)
                print(f"WARN: {msg}")
            if not body_moved and dm_now != dm_prev:
                # A date that moves forward with no body change is a freshness bump and
                # fails. A date that moves BACKWARD with no body change is a correction:
                # on 2 Jan 2027 the footer-year bug had stamped all 539 pages with 1 Jan
                # and the true dates had to be put back, with no page edited to do it.
                # Corrections are loud and green, exactly like a backwards move after an edit.
                if dm_now < dm_prev:
                    msg = (f"dateModified corrected backwards {dm_prev} -> {dm_now} on {loc} "
                           f"with no body change")
                    warns.append(msg)
                    print(f"WARN: {msg}")
                else:
                    bad.append(f"{name}: {loc} dateModified moved {dm_prev} -> {dm_now} but the body did not change")
        if entries:
            print("%s: %d/%d page(s) under the question (%.0f%% coverage)"
                  % (name, under, entries, 100.0 * under / entries))
        # A URL that was listed before and is gone now is a warning, not a failure:
        # deleting a page is sometimes right. But Ahmed's rule is that an indexed URL is
        # never removed silently, so every disappearance has to pass a person's eye.
        prev = _reference_blob(os.path.join(SITE_ROOT, name) if SITE_ROOT != "." else name,
                               base=base)
        if prev:
            try:
                prev_locs = {e.text for e in ET.fromstring(prev).iter(NS + "loc")}
            except ET.ParseError:
                prev_locs = set()
            for gone in sorted(prev_locs - set(locs)):
                msg = f"{gone} was in {name} on {label} and is not there now"
                warns.append(msg)
                print(f"WARN: {msg}")
        if name == "sitemap.xml":
            paths = {l.replace(DOMAIN, "") for l in locs}
            for r in REQUIRED:
                if r not in paths:
                    bad.append(f"sitemap.xml is missing {r}")
            for f in FORBIDDEN:
                if f in paths:
                    bad.append(f"sitemap.xml advertises the retired page {f}")
    # The other face of coverage: a page that exists on the site and is in no sitemap is
    # invisible to every question above, because this guard only ever looked at URLs that
    # were already inside a sitemap. On 24 Dec 2026 a published page missing from all of
    # them would have passed as ok.
    listed = set()
    for loc in seen:
        if not loc.startswith(DOMAIN):
            continue
        rel = loc.replace(DOMAIN + "/", "") or "index.html"
        if rel.endswith("/"):
            rel += "index.html"
        elif not rel.endswith(".html"):
            rel += ".html"
        listed.add(rel)
    on_site = _site_pages()
    for rel in sorted(set(on_site) - listed):
        if rel in NOT_ADVERTISED:
            continue
        bad.append(f"{rel} exists on the site and is in no sitemap")
    for rel in sorted(listed - set(on_site)):
        path = os.path.join(ROOT, SITE_ROOT, rel) if SITE_ROOT != "." else os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            html = f.read()
        why = "noindex" if _is_noindex(html) else "a redirect"
        bad.append(f"{rel} is in a sitemap but the page is {why}: a sitemap should list neither")

    if bad:
        for b in bad:
            print("FAIL:", b)
        sys.exit(1)
    if warns:
        print(f"{len(warns)} warning(s) - listed above, run stays green")
    print("sitemaps ok")

if __name__ == "__main__":
    main()
