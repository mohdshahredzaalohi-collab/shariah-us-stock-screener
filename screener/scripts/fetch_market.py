"""Current price and market cap from the Nasdaq.com screener (yfinance for any name it lacks), monthly closes from
yfinance, and Shariah ETF holdings for the cross-check. No broker account needed.

Writes data/market.csv and data/etf_holdings.json.
"""
import csv
import io
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf
import listings

ROOT = Path(__file__).resolve().parent.parent
SPUS = "https://www.sp-funds.com/wp-content/uploads/data/TidalFG_Holdings_SPUS.csv"
WAHED = "https://funds.wahedinvest.com/etf-holdings.csv"


def snapshots(symbols):
    """{symbol: quote}. Market cap and price from Nasdaq.com; shares are market cap / price (so they follow the
    source's own share count). Names it lacks are asked of yfinance one at a time."""
    q, out, stamp = listings.quotes(), {}, listings.today()
    for s in symbols:
        r = q.get(s)
        if r and r["price"] and r["mcap_m"]:
            out[s] = {"price": r["price"], "mcap_m": r["mcap_m"], "mcap_basis": "nasdaq.com marketCap",
                      "issued_shares_m": r["mcap_m"] / r["price"], "quote_time": stamp, "price_src": "Nasdaq.com screener"}
    return out


def monthly(symbols):
    """Split-adjusted, dividend-unadjusted monthly closes (auto_adjust=False). Downloaded in small chunks with retries,
    because Yahoo rate-limits one huge request. Tickers still missing after the retries are reported."""
    names = [s.replace(".", "-") for s in symbols]
    frames, todo = [], names
    for attempt in range(4):
        failed = []
        for i in range(0, len(todo), 100):
            chunk = todo[i:i + 100]
            try:
                df = yf.download(chunk, period="40mo", interval="1mo", auto_adjust=False, actions=False,
                                 threads=False, progress=False, group_by="column")["Close"]
                if isinstance(df, pd.Series):
                    df = df.to_frame(chunk[0])
            except Exception:
                df = pd.DataFrame()
            got = [c for c in df.columns if df[c].notna().any()]
            frames.append(df[got])
            failed += [c for c in chunk if c not in got]
            time.sleep(2)
        todo = failed
        if not todo:
            break
        print(f"monthly closes: {len(todo)} tickers missing, retrying after a pause (attempt {attempt + 1})", flush=True)
        time.sleep(30 * (attempt + 1))
    if todo:
        print("monthly closes still missing for:", todo, flush=True)
    df = pd.concat(frames, axis=1)
    df.columns = [c.replace("-", ".") for c in df.columns]
    df.index = pd.to_datetime(df.index)
    this_month = pd.Timestamp(datetime.now(timezone.utc).date()).to_period("M")
    return df[df.index.to_period("M") < this_month]  # completed months only


def etf_holdings():
    res = {}
    r = requests.get(SPUS, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    res["SPUS"] = {"as_of": rows[0]["Date"], "tickers": sorted({x["StockTicker"].strip().upper() for x in rows if x["StockTicker"].strip()}),
                   "source": SPUS}
    r = requests.get(WAHED, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    for fund in sorted({x["Account"] for x in rows}):
        fr = [x for x in rows if x["Account"] == fund]
        res[fund] = {"as_of": max({x["Date"] for x in fr}, key=lambda d: pd.to_datetime(d, errors="coerce")),
                     "dates_in_file": len({x["Date"] for x in fr}), "rows": len(fr),
                     "tickers": sorted({x["StockTicker"].strip().upper() for x in fr if (x["StockTicker"] or "").strip()}),
                     "source": WAHED}
    return res


def main():
    syms = pd.read_csv(ROOT / "data" / "universe.csv")["Symbol"].tolist()
    snap = snapshots(syms)
    print("Nasdaq.com quotes:", len(snap), "of", len(syms), "| missing:", sorted(set(syms) - set(snap)), flush=True)
    closes = monthly(syms)
    closes.to_csv(ROOT / "data" / "monthly_closes.csv")
    print("yfinance months:", closes.index.min().date(), "to", closes.index.max().date(), "| symbols", closes.shape[1], flush=True)
    rows = []
    for s in syms:
        q = snap.get(s)
        if q is None:  # fallback for the current quote only if Nasdaq.com has none
            try:
                fi = yf.Ticker(s.replace(".", "-")).fast_info
                q = {"price": float(fi["lastPrice"]), "mcap_m": float(fi["marketCap"]) / 1e6,
                     "issued_shares_m": float(fi["shares"]) / 1e6, "quote_time": listings.today(), "price_src": "yfinance"}
            except Exception as e:
                print(" yfinance fallback failed:", s, e, flush=True)
                q = {"price": None, "mcap_m": None, "issued_shares_m": None, "quote_time": "", "price_src": None}
        row = {"Symbol": s, **q}
        c = closes[s].dropna() if s in closes else pd.Series(dtype=float)
        shares = q["mcap_m"] / q["price"] if q["price"] and q["mcap_m"] else None
        row["months_available"] = len(c)
        for w in (24, 36):
            row[f"avg_mcap_{w}m"] = float(c.tail(w).mean() * shares) if shares and len(c) >= w else None
        rows.append(row)
    pd.DataFrame(rows).to_csv(ROOT / "data" / "market.csv", index=False)
    etfs = etf_holdings()
    (ROOT / "data" / "etf_holdings.json").write_text(json.dumps(etfs, indent=1), encoding="utf-8")
    print({k: (v["as_of"], len(v["tickers"])) for k, v in etfs.items()}, flush=True)


if __name__ == "__main__":
    main()

