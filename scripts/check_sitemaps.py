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
  5. Did a URL listed on origin/main disappear (warning: deleting is sometimes right)?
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
def _reference_blob(rel):
    """The page as the branch has it, before this run's own commit.

    On the nightly the commit comes after this check, so HEAD and origin/main agree.
    On the push path pray_push.sh commits at its top and only then runs this check, so
    HEAD already holds the new content and origin/main is the only version that shows
    what actually changed. Comparing against HEAD there made both questions no-ops.
    """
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
    return re.sub(r'"dateModified"\s*:\s*"[0-9]{4}-[0-9]{2}-[0-9]{2}"',
                  '"dateModified":"<ignored>"', html)


def _date_modified(html):
    m = re.search(r'"dateModified"\s*:\s*"([0-9-]{10})"', html)
    return m.group(1) if m else None


DOMAIN = "https://nxeg.github.io/asafractions"
SITEMAPS = ("sitemap.xml",)
SITE_ROOT = "."
# The homepage is advertised as /index.html here, not /. Both resolve to the same page,
# but a sitemap should list the canonical /; flagged on 23 Dec 2026 rather than silently
# accepted. Until that is decided, this guard requires the URL that is actually listed.
REQUIRED = ["/index.html"]
FORBIDDEN = []

def main():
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
            if dm_now and dm_now != lm:
                bad.append(f"{name}: {loc} lastmod {lm} but the page says dateModified {dm_now}")
            # Second question, and the one that matters: did dateModified move when the
            # body moved? On 22 Dec 2026 the equality check above passed while 207 pages
            # kept a frozen dateModified, because both numbers agreed on the stale date.
            # Agreeing is not freshness.
            if not dm_now:
                continue
            prev_html = _reference_blob(os.path.join(SITE_ROOT, rel) if SITE_ROOT != "." else rel)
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
            if not body_moved and dm_now != dm_prev:
                bad.append(f"{name}: {loc} dateModified moved {dm_prev} -> {dm_now} but the body did not change")
        # A URL that was listed before and is gone now is a warning, not a failure:
        # deleting a page is sometimes right. But Ahmed's rule is that an indexed URL is
        # never removed silently, so every disappearance has to pass a person's eye.
        prev = _reference_blob(os.path.join(SITE_ROOT, name) if SITE_ROOT != "." else name)
        if prev:
            try:
                prev_locs = {e.text for e in ET.fromstring(prev).iter(NS + "loc")}
            except ET.ParseError:
                prev_locs = set()
            for gone in sorted(prev_locs - set(locs)):
                msg = f"{gone} was in {name} on origin/main and is not there now"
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
    if bad:
        for b in bad:
            print("FAIL:", b)
        sys.exit(1)
    if warns:
        print(f"{len(warns)} warning(s) - listed above, run stays green")
    print("sitemaps ok")

if __name__ == "__main__":
    main()
