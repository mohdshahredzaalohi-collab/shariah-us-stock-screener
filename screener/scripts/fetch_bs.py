"""Read the face balance sheet of each company's latest 10-Q/10-K from SEC EDGAR's rendered XBRL pages (R2.htm etc.).

XBRL companyfacts can miss debt that a company tags with custom or dimensional tags. The face statement can't.
Writes data/sec_bs.json: {cik: {url, title, asof_header, rows: [[label, value_in_usd_m], ...]}} (resumable).
Usage: python fetch_bs.py [cik cik ...]   (no args = every CIK in sec_repull.json)
"""
import os
import json
import re
import sys
import time
from html.parser import HTMLParser
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sec_bs.json"
UA = {"User-Agent": os.environ.get("SEC_USER_AGENT", "ShariahUSStockScreener/1.0 (set SEC_USER_AGENT to your contact email)")}
PAGES = [2, 4, 3, 5, 6, 7, 8]
TITLE = re.compile(r"balance sheet|financial position|financial condition|condition\b|assets and liabilities", re.I)
SKIP = re.compile(r"parenthetical|details|narrative|schedule|tables?\b|policies", re.I)


class Table(HTMLParser):
    """Rows of the first report table, as lists of cell text."""

    def __init__(self):
        super().__init__()
        self.rows, self.cur, self.buf, self.in_cell, self.done, self.skip = [], None, "", False, False, 0

    def handle_starttag(self, tag, attrs):
        if self.done:
            return
        if tag in ("sup", "script", "style") or (tag == "a" and dict(attrs).get("class") == "fn"):
            self.skip += tag in ("sup", "script", "style")
        if tag == "tr":
            self.cur = []
        elif tag in ("td", "th") and self.cur is not None:
            self.in_cell, self.buf = True, ""

    def handle_endtag(self, tag):
        if self.done:
            return
        if tag in ("sup", "script", "style") and self.skip:
            self.skip -= 1
        if tag in ("td", "th") and self.in_cell:
            self.cur.append(" ".join(self.buf.split()))
            self.in_cell = False
        elif tag == "tr" and self.cur is not None:
            self.rows.append(self.cur)
            self.cur = None
        elif tag == "table":
            self.done = True

    def handle_data(self, data):
        if self.in_cell and not self.skip:
            self.buf += data


def value(cell):
    t = cell.replace("$", "").replace(",", "").strip()
    m = re.fullmatch(r"\(?\s*(-?\d+(?:\.\d+)?)\s*\)?", t)
    if not m:
        return None
    v = float(m.group(1))
    return -v if t.startswith("(") else v


def parse(html):
    p = Table()
    p.feed(html)
    if not p.rows:
        return None
    head = " ".join(" ".join(r) for r in p.rows[:2])
    title = p.rows[0][0] if p.rows[0] else ""
    if not TITLE.search(title) or SKIP.search(title):
        return None
    low = head.lower()
    scale = 1.0 if "in millions" in low else 1e-3 if "in thousands" in low else 1e3 if "in billions" in low else 1e-6
    rows = []
    for r in p.rows[1:]:
        if len(r) < 2 or not r[0]:
            continue
        for c in r[1:]:  # the first numeric column is the latest balance-sheet date
            v = value(c)
            if v is not None:
                rows.append([r[0], round(v * scale, 3)])
                break
    if not any(re.search(r"total assets", r[0], re.I) for r in rows):
        return None
    return {"title": title, "header": head[:200], "rows": rows}


def fetch(s, cik, accn):
    base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}"
    for n in PAGES:
        t0 = time.time()
        r = s.get(f"{base}/R{n}.htm", timeout=30)
        time.sleep(max(0, 0.13 - (time.time() - t0)))  # under the SEC's 10 requests a second
        if r.status_code == 404:
            continue
        if not r.ok:
            return {"http": r.status_code}
        got = parse(r.text)
        if got:
            return {"url": f"{base}/R{n}.htm", **got}
    return {"http": "no balance sheet page"}


def main():
    rep = json.loads((ROOT / "data" / "sec_repull.json").read_text(encoding="utf-8"))
    only = sys.argv[1:]
    done = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    s = requests.Session()
    s.headers.update(UA)
    ciks = only or list(rep)
    for i, c in enumerate(ciks, 1):
        accn = rep.get(c, {}).get("accn")
        if not accn:
            done[c] = {"http": "no filing in companyfacts"}
            continue
        if not only and c in done and "rows" in done[c]:
            continue
        try:
            done[c] = fetch(s, int(c), accn)
        except Exception as e:
            done[c] = {"http": "error", "detail": str(e)[:200]}
        if only:
            d = done[c]
            print(c, rep[c].get("name"), rep[c].get("asof"), d.get("url") or d)
            for lab, v in d.get("rows", []):
                if re.search(r"debt|borrow|notes|paper|lease|total assets", lab, re.I):
                    print("    ", lab, v)
        elif i % 25 == 0:
            OUT.write_text(json.dumps(done), encoding="utf-8")
            print(f"{i}/{len(ciks)}", flush=True)
    if not only:
        OUT.write_text(json.dumps(done), encoding="utf-8")
        bad = {k: v for k, v in done.items() if "rows" not in v}
        print(f"done {len(done)} | no statement {len(bad)}: {bad}")


if __name__ == "__main__":
    main()
