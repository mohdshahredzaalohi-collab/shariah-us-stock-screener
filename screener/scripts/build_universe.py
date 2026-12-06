"""Universe: every common stock on NYSE, Nasdaq or NYSE American with market cap of at least US$500M (MIN_CAP).

Listings come from the Nasdaq Trader symbol directory, market caps from the Nasdaq.com screener (see listings.py),
CIKs from the SEC's public ticker file, industry from yfinance. S&P 500 members keep their GICS sector from
data/sp500.csv. Needs no broker account. Writes data/universe.csv.
"""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf
import logging

import listings

logging.getLogger("yfinance").setLevel(logging.CRITICAL)

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": os.environ.get("SEC_USER_AGENT", "ShariahUSStockScreener/1.0 (set SEC_USER_AGENT to your contact email)")}
MIN_CAP = 5e8  # US$500M (the user, 07/11/2026; was US$2B)



def yahoo_info(sym):
    """Industry and sector from yfinance, with a gentle back-off: Yahoo rate-limits bursts."""
    for attempt in range(3):
        try:
            info = yf.Ticker(sym.replace(".", "-")).get_info() or {}
            return {"industry": info.get("industry"), "sector": info.get("sector")}
        except Exception:
            time.sleep(4 * (attempt + 1))
    return {"industry": None, "sector": None}


NEEDS_REFINING = {"Finance", "Real Estate", "Miscellaneous", None}  # Nasdaq.com sectors where the exact business matters


def fill_industry(df):
    """Non-S&P names start with Nasdaq.com's industry (always available). Finance, real estate and unclassified names
    are refined from yfinance, which tells mortgage REITs apart; if Yahoo refuses, the Nasdaq.com name stays."""
    miss = df[~df["sp500"] & (df["Sector"].isin(NEEDS_REFINING) | df["Sector"].isna())]
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(yahoo_info, miss["Symbol"]))
    done = 0
    for i, r in zip(miss.index, res):
        if r["industry"]:
            df.loc[i, ["industry", "Sub", "Sector"]] = [r["industry"], r["industry"], listings.YAHOO_SECTOR.get(r["sector"], r["sector"] or "Other")]
            done += 1
    df["Sector"] = df["Sector"].map(lambda s: listings.YAHOO_SECTOR.get(s, s) if isinstance(s, str) else "Other")
    print(f"industry refined from yfinance for {done} of {len(miss)} finance / real-estate / unclassified names")
    return df


def main():
    if "--fill-industry" in sys.argv:  # repair an existing universe.csv without rebuilding it
        path = ROOT / "data" / "universe.csv"
        fill_industry(pd.read_csv(path)).to_csv(path, index=False)
        return
    sp = pd.read_csv(ROOT / "data" / "sp500.csv")
    sp_set = set(sp["Symbol"])
    lst = listings.listed()
    print("listed common stocks:", len(lst), flush=True)
    q = listings.quotes()
    rows, no_cap = [], []
    for _, r in lst.iterrows():
        cap = (q.get(r["Symbol"]) or {}).get("mcap_m")
        if cap is None:
            no_cap.append(r["Symbol"])
        elif cap * 1e6 >= MIN_CAP:
            rows.append({"code": r["Symbol"], "mcap": cap * 1e6})
    print(f"above ${MIN_CAP / 1e6:,.0f}M by Nasdaq.com:", len(rows), "| no cap there:", len(no_cap), flush=True)
    with ThreadPoolExecutor(8) as ex:  # the screener has no cap for some listings: ask yfinance for those only
        for c, yq in zip(no_cap, ex.map(listings.yahoo_quote, no_cap)):
            if yq and yq["mcap_m"] * 1e6 >= MIN_CAP:
                rows.append({"code": c, "mcap": yq["mcap_m"] * 1e6})
    print(f"above ${MIN_CAP / 1e6:,.0f}M in total:", len(rows), flush=True)
    names = dict(zip(lst["Symbol"], lst["Security"]))
    exch = dict(zip(lst["Symbol"], lst["exchange"]))

    t = requests.get("https://www.sec.gov/include/ticker.txt",
                     headers=UA, timeout=30).text
    cik = {a.upper(): int(b) for a, b in (ln.split("\t") for ln in t.splitlines() if "\t" in ln)}
    gics = sp.set_index("Symbol")
    out = []
    for r in rows:
        sym = r["code"]
        sector, industry = (q.get(sym) or {}).get("sector"), (q.get(sym) or {}).get("industry")
        industry = industry.strip() if isinstance(industry, str) else None
        rec = {"Symbol": sym, "Security": str(names[r["code"]]).split(" (")[0], "exchange": exch[r["code"]],
               "sp500": sym in sp_set, "CIK": cik.get(sym.replace(".", "-")), "mcap_m": round(r["mcap"] / 1e6, 1),
               "industry": industry, "Sector": sector, "Sub": industry}
        if sym in sp_set:
            g = gics.loc[sym]
            rec.update({"Security": g["Security"], "CIK": int(g["CIK"]), "Sector": g["GICS Sector"], "Sub": g["GICS Sub-Industry"]})
        out.append(rec)
    df = fill_industry(pd.DataFrame(out).sort_values("mcap_m", ascending=False))
    df.to_csv(ROOT / "data" / "universe.csv", index=False)
    print(f"universe {len(df)} | S&P 500 {int(df.sp500.sum())} | no CIK {int(df.CIK.isna().sum())} | "
          f"no industry {int(df.industry.isna().sum())}")
    missing_sp = sorted(sp_set - set(df["Symbol"]))
    print("S&P 500 members not in universe (cap below the floor or no quote):", missing_sp)


if __name__ == "__main__":
    main()
