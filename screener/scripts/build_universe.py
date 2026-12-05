"""Universe: every common stock on NYSE, Nasdaq or NYSE American with market cap of at least US$500M (MIN_CAP).

Read-only moomoo calls (basic info, snapshots, owner plates). CIKs come from the SEC's public ticker file.
S&P 500 members keep their GICS sector from data/sp500.csv. Others get moomoo's industry and the Brief's sector rules.
Writes data/universe.csv.
"""
import os
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf
from moomoo import RET_OK, Market, OpenQuoteContext, SecurityType
import logging

logging.getLogger("yfinance").setLevel(logging.CRITICAL)

ROOT = Path(__file__).resolve().parent.parent
# Optional private companion project (holdings, sector rules, exclusions). Set SCREENER_EXTRA to its folder; absent = skipped.
_NEW = Path(os.environ.get("SCREENER_EXTRA", "__none__"))
BRIEF = (_NEW if _NEW.is_dir() else _NEW) / "brief"
sys.path.insert(0, str(BRIEF))
from scan import sector_of  # noqa: E402  (pure function: industry name -> sector)

MIN_CAP = 5e8  # US$500M (the user, 07/11/2026; was US$2B)
EXCHANGES = {"US_NYSE", "US_NASDAQ", "US_AMEX"}
NOT_COMMON = re.compile(r"\b(?:warrants?|units?|rights?|preferred|pfd|depositary shares? each|notes due|debentures)\b|%", re.I)
BAD_CODE = re.compile(r"[-*/]")  # preferreds (AIG-PRA), when-issued and test codes
BRIEF_TO_GICS = {"Technology": "Information Technology"}


def fill_industry(df):
    """moomoo gives no industry for most REITs. Ask yfinance for those, so mortgage REITs can't slip through."""
    miss = df[~df["sp500"] & df["industry"].isna()]
    for i, sym in miss["Symbol"].items():
        try:
            info = yf.Ticker(sym.replace(".", "-")).get_info() or {}
        except Exception:
            info = {}
        ind = info.get("industry")
        if ind:
            sector, _ = sector_of(sym, [ind], [])
            df.loc[i, ["industry", "Sub", "Sector"]] = [ind, ind, BRIEF_TO_GICS.get(sector, sector)]
    left = df[~df["sp500"] & df["industry"].isna()]["Symbol"].tolist()
    print(f"industry filled from yfinance for {len(miss) - len(left)} of {len(miss)}; still none: {left}")
    return df


def main():
    if "--fill-industry" in sys.argv:  # repair an existing universe.csv without rebuilding it
        path = ROOT / "data" / "universe.csv"
        fill_industry(pd.read_csv(path)).to_csv(path, index=False)
        return
    sp = pd.read_csv(ROOT / "data" / "sp500.csv")
    sp_set = set(sp["Symbol"])
    q = OpenQuoteContext(host="127.0.0.1", port=11111)
    try:
        frames = []
        for st in (SecurityType.STOCK, SecurityType.ETF):  # moomoo types most REITs as ETFs
            ret, d = q.get_stock_basicinfo(Market.US, st)
            if ret != RET_OK:
                raise RuntimeError(d)
            frames.append(d.assign(kind=st))
        info = pd.concat(frames)
        info = info[info["exchange_type"].astype(str).isin(EXCHANGES) & ~info["delisting"].astype(bool)]
        info = info[~info["name"].astype(str).str.contains(NOT_COMMON) & ~info["code"].str[3:].str.contains(BAD_CODE)]
        codes = info["code"].tolist()
        names = dict(zip(info["code"], info["name"]))
        exch = dict(zip(info["code"], info["exchange_type"].astype(str)))
        etf_typed = set(info.loc[info["kind"] == SecurityType.ETF, "code"])
        print("listed stocks and ETF-typed codes:", len(codes), flush=True)

        snap = {}
        for i in range(0, len(codes), 400):
            batch = codes[i:i + 400]
            ret, d = q.get_market_snapshot(batch)
            if ret != RET_OK:  # a bad code fails a whole batch: split it
                for j in range(0, len(batch), 50):
                    r2, d2 = q.get_market_snapshot(batch[j:j + 50])
                    if r2 == RET_OK:
                        for _, r in d2.iterrows():
                            snap[r["code"]] = r
                continue
            for _, r in d.iterrows():
                snap[r["code"]] = r
            time.sleep(0.6)
        rows, no_cap, reits = [], [], set()
        for c in codes:
            s = snap.get(c)
            if s is None:
                continue
            px = float(s["last_price"])
            if c in etf_typed:
                # A real ETF or closed-end fund has a net asset value. A REIT or other operating trust shows 0.
                nav, units = float(s.get("trust_netAssetValue", "nan")), float(s.get("trust_outstanding_units", "nan"))
                if not (nav == 0 and units == units and units > 0):
                    continue
                reits.add(c)
                if px * units >= MIN_CAP:
                    rows.append({"code": c, "mcap": px * units})
                continue
            tv, iss = float(s["total_market_val"]), float(s["issued_shares"])
            cap = tv if tv == tv and tv > 0 else (px * iss if iss == iss and iss > 0 else None)
            if cap is None:
                no_cap.append(c)
            elif cap >= MIN_CAP:
                rows.append({"code": c, "mcap": cap})
        print(f"above ${MIN_CAP / 1e6:,.0f}M by moomoo:", len(rows), f"(incl. {sum(r['code'] in reits for r in rows)} REITs/trusts)",
              "| no moomoo cap:", len(no_cap), flush=True)
        # moomoo has no cap for some REITs and trusts: ask yfinance for those only
        for c in no_cap:
            try:
                cap = yf.Ticker(c[3:].replace(".", "-")).fast_info["marketCap"]
                if cap and cap >= MIN_CAP:
                    rows.append({"code": c, "mcap": float(cap)})
            except Exception:
                pass
        print(f"above ${MIN_CAP / 1e6:,.0f}M in total:", len(rows), flush=True)

        keep = [r["code"] for r in rows]
        plates = {}

        def go(batch):
            ret, d = q.get_owner_plate(batch)
            time.sleep(3.1)  # owner-plate calls are rate-limited
            if ret == RET_OK:
                for code, g in d.groupby("code"):
                    plates[code] = ([p for p, t in zip(g.plate_name, g.plate_type) if t == "INDUSTRY"],
                                    [p for p, t in zip(g.plate_name, g.plate_type) if t != "INDUSTRY"])
            elif len(batch) > 1:
                go(batch[:len(batch) // 2])
                go(batch[len(batch) // 2:])

        for i in range(0, len(keep), 50):
            go(keep[i:i + 50])
    finally:
        q.close()

    t = requests.get("https://www.sec.gov/include/ticker.txt",
                     headers={"User-Agent": "ScreenerKapital-ShariahScreener/1.0"}, timeout=30).text
    cik = {a.upper(): int(b) for a, b in (ln.split("\t") for ln in t.splitlines() if "\t" in ln)}
    gics = sp.set_index("Symbol")
    out = []
    for r in rows:
        sym = r["code"][3:]
        ind, other = plates.get(r["code"], ([], []))
        sector, industry = sector_of(sym, ind, other)
        rec = {"Symbol": sym, "Security": str(names[r["code"]]).split(" (")[0], "exchange": exch[r["code"]],
               "sp500": sym in sp_set, "CIK": cik.get(sym.replace(".", "-")), "mcap_m": round(r["mcap"] / 1e6, 1),
               "industry": industry, "Sector": BRIEF_TO_GICS.get(sector, sector), "Sub": industry}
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
