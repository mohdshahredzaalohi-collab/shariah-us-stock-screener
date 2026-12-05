"""Current price and market cap from moomoo OpenD (quote calls only), monthly closes from yfinance,
and Shariah ETF holdings for the cross-check. No trading context is opened. No history-kline allowance is used.

Writes data/market.csv and data/etf_holdings.json.
"""
import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf
from moomoo import RET_OK, OpenQuoteContext

ROOT = Path(__file__).resolve().parent.parent
SPUS = "https://www.sp-funds.com/wp-content/uploads/data/TidalFG_Holdings_SPUS.csv"
WAHED = "https://funds.wahedinvest.com/etf-holdings.csv"


def snapshots(symbols):
    out, ctx = {}, OpenQuoteContext(host="127.0.0.1", port=11111)
    try:
        for i in range(0, len(symbols), 300):
            batch = [f"US.{s}" for s in symbols[i:i + 300]]
            ret, df = ctx.get_market_snapshot(batch)
            if ret != RET_OK:  # one bad code fails a whole batch, so retry one at a time
                print("batch failed, retrying singly:", df, flush=True)
                frames = []
                for c in batch:
                    r1, d1 = ctx.get_market_snapshot([c])
                    if r1 == RET_OK:
                        frames.append(d1)
                    else:
                        print(" no quote:", c, d1, flush=True)
                df = pd.concat(frames) if frames else pd.DataFrame()
            for _, r in df.iterrows():
                tv, iss = float(r["total_market_val"]), float(r["issued_shares"])
                if not iss == iss and "trust_outstanding_units" in r and float(r["trust_outstanding_units"]) > 0:
                    iss = float(r["trust_outstanding_units"])  # REITs that moomoo types as trusts
                # moomoo leaves total_market_val blank for REITs: use its own price x issued shares there
                out[r["code"][3:]] = {"price": float(r["last_price"]), "mcap_m": (tv if tv == tv and tv > 0 else float(r["last_price"]) * iss) / 1e6,
                                      "mcap_basis": "total_market_val" if tv == tv and tv > 0 else "price x issued_shares",
                                      "issued_shares_m": float(r["issued_shares"]) / 1e6,
                                      "quote_time": str(r["update_time"]), "price_src": "moomoo OpenD"}
    finally:
        ctx.close()
    return out


def monthly(symbols):
    """Split-adjusted, dividend-unadjusted monthly closes (auto_adjust=False)."""
    df = yf.download([s.replace(".", "-") for s in symbols], period="40mo", interval="1mo", auto_adjust=False,
                     actions=False, threads=True, progress=False, group_by="column")["Close"]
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
    print("OpenD quotes:", len(snap), "of", len(syms), "| missing:", sorted(set(syms) - set(snap)), flush=True)
    closes = monthly(syms)
    closes.to_csv(ROOT / "data" / "monthly_closes.csv")
    print("yfinance months:", closes.index.min().date(), "to", closes.index.max().date(), "| symbols", closes.shape[1], flush=True)
    rows = []
    for s in syms:
        q = snap.get(s)
        if q is None:  # fallback for the current quote only if OpenD has none
            try:
                fi = yf.Ticker(s.replace(".", "-")).fast_info
                q = {"price": float(fi["lastPrice"]), "mcap_m": float(fi["marketCap"]) / 1e6,
                     "issued_shares_m": float(fi["shares"]) / 1e6, "quote_time": "", "price_src": "yfinance"}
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

