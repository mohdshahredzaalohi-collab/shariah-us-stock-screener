"""Per-platform Shariah verdict fetchers.

Each fetcher returns a dict:
  {"id", "name", "url", "status": green|amber|red|grey, "verdict": text, "detail": text}
green = halal / compliant, amber = doubtful / questionable,
red = not halal / non-compliant, grey = not covered or could not read.
"""
import os
import csv, html, json, re, urllib.request
from pathlib import Path

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
SCREENER_DATA = Path(__file__).resolve().parents[1] / "screener" / "data"  # sibling folder in this repo
# Optional private companion project (holdings, sector rules, exclusions). Set SCREENER_EXTRA to its folder; absent = skipped.
_NEW_PROJECT = Path(os.environ.get("SCREENER_EXTRA", "__none__"))


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.geturl(), r.read().decode("utf8", "ignore")


def _text(h):
    h = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<[^>]+>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(h)).strip()


def _title(h):
    m = re.search(r"<title[^>]*>(.*?)</title>", h, re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(m.group(1))).strip() if m else ""


def classify(word):
    w = (word or "").lower()
    if not w:
        return "grey"
    if re.search(r"\bnot\b|non[- ]?compliant|haram|\bno\b|fail", w):
        return "red"
    if re.search(r"doubt|question|mixed|review", w):
        return "amber"
    if re.search(r"halal|compliant|\byes\b|pass", w):
        return "green"
    return "grey"


def _result(pid, name, url, verdict="", detail="", status=None):
    return {"id": pid, "name": name, "url": url, "verdict": verdict or "Not covered",
            "detail": detail, "status": status or classify(verdict)}


# ---------- live web platforms ----------

def musaffa(t):
    url = f"https://musaffa.com/stock/{t}/"
    _, h = _get(url)
    m = re.search(r"\(" + re.escape(t) + r"\) is classified as ([A-Z ]+?) by Musaffa under its (\S+)", _text(h))
    if not m:
        return _result("musaffa", "Musaffa", url)
    return _result("musaffa", "Musaffa", url, m.group(1).title(), f"Method: {m.group(2)}")


def zoya(t):
    url = f"https://zoya.finance/stocks/{t.lower()}"
    _, h = _get(url)
    m = re.search(re.escape(t) + r" stock is\s+(not Shariah-compliant|Shariah-compliant|questionable|[a-zA-Z -]{3,30}?)\s+Get the", _text(h))
    if not m:
        return _result("zoya", "Zoya", url)
    return _result("zoya", "Zoya", url, m.group(1)[0].upper() + m.group(1)[1:], "AAOIFI standard")


def halalscreener(t):
    url = f"https://halalscreener.app/en/stock/{t}"
    _, h = _get(url)
    ti = _title(h)
    m = re.search(r"\(" + re.escape(t) + r"\) Stock Halal\? ([^,(]+?),\s*(\d+)/100", ti)
    if not m:
        return _result("halalscreener", "Halal Screener", url)
    return _result("halalscreener", "Halal Screener", url, m.group(1).strip(), f"Score {m.group(2)}/100")


def ismystockhalal(t):
    url = f"https://ismystockhalal.com/companies/{t}"
    _, h = _get(url)
    tx = _text(h)
    if f"({t})" not in _title(h):
        return _result("ismystockhalal", "Is My Stock Halal", url)
    m = re.search(r"halal\?\s+(Yes|No)\b", tx)
    s = re.search(r"supporting context for " + re.escape(t) + r"\.\s+([A-Za-z -]{3,25}?)\s+" + re.escape(t) + r"\b", tx)
    word = s.group(1).strip() if s else ("Halal" if m and m.group(1) == "Yes" else "Not halal" if m else "")
    return _result("ismystockhalal", "Is My Stock Halal", url, word)


def muslimxchange(t):
    url = f"https://muslimxchange.com/ticker/{t.lower()}/"
    _, h = _get(url)
    m = re.search(re.escape(t) + r"\s+[✓✗?!⚠]?\s*(NOT COMPLIANT|COMPLIANT|QUESTIONABLE|DOUBTFUL|NOT HALAL|HALAL)", _text(h))
    if not m:
        return _result("muslimxchange", "Muslim Xchange", url)
    return _result("muslimxchange", "Muslim Xchange", url, m.group(1).capitalize())


def halalterminal(t):
    url = f"https://www.halalterminal.com/stocks/{t}"
    _, h = _get(url)
    m = re.search(r"\(" + re.escape(t) + r"\) Halal\?\s+(Not Compliant|Non-Compliant|Compliant|Doubtful|Questionable)\s+[–-]\s+Halal Terminal", _title(h), re.I)
    if not m:
        return _result("halalterminal", "Halal Terminal", url)
    return _result("halalterminal", "Halal Terminal", url, m.group(1), "Screens 5 standards")


LIVE = [musaffa, zoya, halalscreener, ismystockhalal, muslimxchange, halalterminal]
NAMES = {"musaffa": ("Musaffa", "https://musaffa.com/stock/{t}/"),
         "zoya": ("Zoya", "https://zoya.finance/stocks/{l}"),
         "halalscreener": ("Halal Screener", "https://halalscreener.app/en/stock/{t}"),
         "ismystockhalal": ("Is My Stock Halal", "https://ismystockhalal.com/companies/{t}"),
         "muslimxchange": ("Muslim Xchange", "https://muslimxchange.com/ticker/{l}/"),
         "halalterminal": ("Halal Terminal", "https://www.halalterminal.com/stocks/{t}")}


# ---------- offline references (read-only from the Screener screener's data) ----------

def _universe():
    out = {}
    try:
        with open(SCREENER_DATA / "universe.csv", encoding="utf8") as f:
            for r in csv.DictReader(f):
                out[r["Symbol"]] = {"name": r["Security"], "sp500": r["sp500"] == "True",
                                    "sector": r.get("Sector", ""), "exchange": r.get("exchange", "")}
    except OSError:
        pass
    return out


_ROWS = {"mtime": None, "rows": {}}
STANDARDS = ["AAOIFI", "DJIM", "SP", "MSCI", "FTSE", "SC", "KMI", "DSN"]
BOTS = _NEW_PROJECT / "bots"  # optional private extras; unused when SCREENER_EXTRA is not set
SWEEP = Path(__file__).resolve().parent / "sweep.json"


def screen_rows():
    """{ticker: row} from the Screener screener's screened.json, reloaded when the file changes."""
    p = SCREENER_DATA / "screened.json"
    try:
        m = p.stat().st_mtime
        if m != _ROWS["mtime"]:
            _ROWS["rows"] = {r["sym"]: r for r in json.load(open(p, encoding="utf8"))["rows"]}
            _ROWS["mtime"] = m
    except (OSError, ValueError, KeyError):
        pass
    return _ROWS["rows"]


def own_passes(row):
    """Standards this stock passes on our own screen. Empty if it fails the business-activity screen or is banned.
    The "any one source" rule (12/11/2026): one passed standard is enough to treat the stock as Shariah."""
    if not row or not row.get("biz") or row.get("ban"):
        return []
    std = row.get("std") or {}
    return [s for s in STANDARDS if std.get(s)]


def sp_funds(t, universe):
    url = "https://www.sp-funds.com/spus/"
    try:
        d = json.load(open(SCREENER_DATA / "etf_holdings.json", encoding="utf8"))["SPUS"]
    except (OSError, KeyError, ValueError):
        return _result("spfunds", "SP Funds (SPUS)", url, "Holdings file missing", status="grey")
    asof = d.get("as_of", "?")
    if t in d["tickers"]:
        return _result("spfunds", "SP Funds (SPUS)", url, "Held in SPUS", f"S&P 500 Shariah index · holdings {asof}", "green")
    if universe.get(t, {}).get("sp500"):
        return _result("spfunds", "SP Funds (SPUS)", url, "Not held", f"S&P 500 member left out of the Shariah ETF · {asof}", "red")
    return _result("spfunds", "SP Funds (SPUS)", url, "Outside SPUS range", "SPUS only holds S&P 500 names", "grey")


MANUAL = [
    ("Islamicly", "https://www.islamicly.com", "App only; scholar-certified ratings"),
    ("Akinda", "https://akinda.io", "App; web certificate currently expired"),
    ("Practical Islamic Finance", "https://pif.finance", "Login required"),
    ("Tabadulat", "https://tabadulat.com", "Brokerage app (ADGM)"),
    ("halal.sh", "https://halal.sh", "Search on the site; API is paid"),
    ("Halal Stocks", "https://halalstocks.co", "Web certificate currently expired"),
    ("RizqX", "https://rizqx.sg", "Singapore app"),
    ("Amal Invest", "https://amalinvest.com", "Portfolio app"),
    ("BDS Halal", "https://bdshalal.com", "Adds BDS ethics screen"),
    ("Barakah", "https://barakah.io", "Community / wealth app"),
    ("ShariahLab AI", "https://shariahlab.io", "AI analysis tool"),
    ("Halal Trading Room", "https://halaltradingroom.com", "Signals / research, paid"),
    ("Shariah Quant", "https://shariahquant.com", "Model portfolios, not a per-stock lookup"),
]
