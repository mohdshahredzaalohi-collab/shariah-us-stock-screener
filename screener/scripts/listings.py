"""Free public listings and quotes, shared by build_universe.py and fetch_market.py. No broker account needed.

- Listed symbols and exchange: Nasdaq Trader symbol directory (nasdaqlisted.txt, otherlisted.txt).
- Price and market cap for every US stock in one call: the Nasdaq.com screener endpoint (unofficial, can change).
- Anything either source lacks is filled from yfinance, one ticker at a time.
"""
import io
import re
from datetime import date

import time

import pandas as pd
import requests

H = {"User-Agent": "Mozilla/5.0"}
DIR = "https://www.nasdaqtrader.com/dynamic/SymDir/"
SCREENER = "https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=20000&offset=0&download=true"
NOT_COMMON = re.compile(r"\b(?:warrants?|units?|rights?|preferred|pfd|depositary shares? each|notes due|debentures|funds?|etf|closed-end)\b|%", re.I)
BAD_CODE = re.compile(r"[-*/^$ ]")  # preferreds, when-issued and test codes
# Yahoo and Nasdaq.com sector names onto GICS-style sector names
YAHOO_SECTOR = {"Technology": "Information Technology", "Financial Services": "Financials", "Finance": "Financials",
                "Healthcare": "Health Care", "Consumer Cyclical": "Consumer Discretionary",
                "Consumer Defensive": "Consumer Staples", "Basic Materials": "Materials",
                "Telecommunications": "Communication Services", "Miscellaneous": "Other"}


def _get(url, tries=5):
    """GET with retries: the public endpoints drop connections when called too often."""
    for i in range(tries):
        try:
            r = requests.get(url, headers=H, timeout=90)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if i == tries - 1:
                raise
            time.sleep(15 * (i + 1))


def _table(url):
    t = _get(url).text
    return pd.read_csv(io.StringIO(t), sep="|", dtype=str).iloc[:-1]  # last line is a file-creation footer


def listed():
    """Common stocks on NYSE, Nasdaq and NYSE American: Symbol, Security, exchange (US_NASDAQ / US_NYSE / US_AMEX)."""
    n = _table(DIR + "nasdaqlisted.txt")
    n = n[(n["ETF"] == "N") & (n["Test Issue"] == "N")]
    n = pd.DataFrame({"Symbol": n["Symbol"], "Security": n["Security Name"], "exchange": "US_NASDAQ"})
    o = _table(DIR + "otherlisted.txt")
    o = o[(o["ETF"] == "N") & (o["Test Issue"] == "N") & o["Exchange"].isin(["N", "A"])]
    o = pd.DataFrame({"Symbol": o["CQS Symbol"], "Security": o["Security Name"],
                      "exchange": o["Exchange"].map({"N": "US_NYSE", "A": "US_AMEX"})})
    d = pd.concat([n, o]).dropna(subset=["Symbol"])
    d["Symbol"] = d["Symbol"].str.strip().str.upper()
    d = d[~d["Security"].astype(str).str.contains(NOT_COMMON) & ~d["Symbol"].str.contains(BAD_CODE)]
    return d.drop_duplicates("Symbol").reset_index(drop=True)


def quotes():
    """{symbol: {price, mcap_m, industry, sector}} for every stock the Nasdaq.com screener lists."""
    rows = _get(SCREENER).json()["data"]["rows"]
    out = {}
    for r in rows:
        sym = r["symbol"].strip().upper().replace("/", ".")
        px = pd.to_numeric(str(r.get("lastsale", "")).replace("$", "").replace(",", ""), errors="coerce")
        mc = pd.to_numeric(r.get("marketCap"), errors="coerce")
        out[sym] = {"price": None if pd.isna(px) else float(px), "mcap_m": None if pd.isna(mc) or mc <= 0 else float(mc) / 1e6,
                    "industry": r.get("industry") or None, "sector": r.get("sector") or None}
    return out


def yahoo_quote(sym):
    """Fallback for one ticker: {price, mcap_m, issued_shares_m} from yfinance, or None."""
    import yfinance as yf
    try:
        fi = yf.Ticker(sym.replace(".", "-")).fast_info
        return {"price": float(fi["lastPrice"]), "mcap_m": float(fi["marketCap"]) / 1e6, "issued_shares_m": float(fi["shares"]) / 1e6}
    except Exception:
        return None


def today():
    return date.today().isoformat()
