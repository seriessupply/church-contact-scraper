"""Research probe (Dec 3): where are the youth emails we miss?
Crawls a sample of not-yet-scanned church sites the normal way, then looks at sites WITH a youth ministry but
NO youth email found, and counts what they have instead. Prints counts only (this repo is public: no emails, no names).
Usage: python probe_depth.py <region code, e.g. US-WA> <n sites> [--deep]
--deep re-crawls the misses with 15 pages instead of 6 and also follows Church Center / Subsplash / PDF staff links."""
import re, sys, gzip, json, threading, collections
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse, urljoin
import scrape, extract

code, N = sys.argv[1], int(sys.argv[2]); DEEP = "--deep" in sys.argv
churches = json.load(gzip.open(f"state/overture/{code}.json.gz"))
sample = [c for c in churches[::-1] if c.get("website")][:N]   # from the END of the region, away from the nightly offset

TL = threading.local()
_orig = scrape.Site._get
def _get(self, url):
    text, final = _orig(self, url)
    if text: TL.pages.append((final, text))
    return text, final
scrape.Site._get = _get

EXT = {"churchcenter": re.compile(r"https?://[a-z0-9-]+\.churchcenter\.com[^\"'\s<>]*", re.I),
       "subsplash": re.compile(r"https?://(?:[a-z0-9-]+\.)?subsplash\.com[^\"'\s<>]*", re.I),
       "linktree": re.compile(r"https?://linktr\.ee/[^\"'\s<>]+", re.I),
       "pdf_staff": re.compile(r"href=[\"'][^\"']*(?:staff|newsletter|directory|bulletin|contact)[^\"']*\.pdf", re.I),
       "contact_form": re.compile(r"<form[^>]*>(?:(?!</form>).){0,4000}?(?:email|message)", re.I | re.S),
       "wix": re.compile(r"wixstatic|wix\.com|_wixCssImports", re.I),
       "squarespace": re.compile(r"squarespace", re.I),
       "obfuscated": re.compile(r"\b[a-z0-9._-]+\s*(?:\[at\]|\(at\)|\s+at\s+)\s*[a-z0-9-]+\s*(?:\[dot\]|\(dot\)|\s+dot\s+)\s*[a-z]{2,}", re.I),
       "js_email": re.compile(r"[\"'][a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}[\"']", re.I),
       "staff_page_link": re.compile(r"href=[\"'][^\"']*(?:staff|team|leadership|our-people|who-we-are)[^\"']*[\"']", re.I)}

def one(church):
    TL.pages = []
    try:
        rows, info = scrape.crawl_church(church, code.split("-")[1], code.split("-")[0])
    except Exception:
        return None
    tiers = {r["tier"] for r in rows}
    html_all = "\n".join(t for _, t in TL.pages)
    feats = {k: bool(rx.search(html_all)) for k, rx in EXT.items()}
    return dict(youth=info.get("youth"), pages=len(TL.pages), tiers=tiers, feats=feats)

with ThreadPoolExecutor(16) as pool:
    res = [r for r in pool.map(one, sample) if r]

tot = collections.Counter(); miss = collections.Counter(); nmiss = 0
for r in res:
    tot["sites"] += 1; tot["youth"] += bool(r["youth"])
    for t in "ABC": tot[t] += t in r["tiers"]
    if r["youth"] and not ({"A", "B"} & r["tiers"]):
        nmiss += 1
        for k, v in r["feats"].items(): miss[k] += v
        miss["hit_6_page_cap"] += r["pages"] >= scrape.MAX_PAGES
print(f"PROBE {code}: {tot['sites']} sites crawled, {tot['youth']} youth ministry, A={tot['A']} B={tot['B']} C={tot['C']}")
print(f"MISSES (youth ministry, no youth email): {nmiss}")
for k, v in miss.most_common(): print(f"  {k}: {v} ({v / max(nmiss, 1):.0%})")

if DEEP:   # what would a deeper crawl find?
    scrape.MAX_PAGES = 15; scrape.PER_SITE_SECONDS = 150
    misses = [c for c, r in zip(sample, res) if r and r["youth"] and not ({"A", "B"} & r["tiers"])]
    with ThreadPoolExecutor(16) as pool:
        deep = [r for r in pool.map(one, misses) if r]
    gained = collections.Counter()
    for r in deep:
        for t in "AB": gained[t] += t in r["tiers"]
    print(f"DEEP (15 pages) on {len(deep)} misses: new A={gained['A']} new B={gained['B']}")
