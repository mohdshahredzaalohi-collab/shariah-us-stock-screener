"""yfinance figures for tickers the SEC data can't settle.

Approved by the owner on 06/11/2026 as the fallback, instead of the SEC filing pages (those need a contact email).
- Debt mode: US filers whose SEC debt is partial or untagged, or whose cash is missing. Debt and cash only.
- Full mode: no usable US-GAAP SEC data at all (most foreign filers, which report under IFRS in their own currency).
  Also total assets, receivables, revenue and interest income, converted to US dollars at today's rate.
Writes data/yf_debt.json: {ticker: {date, currency, fx_to_usd, ..._m in USD millions}}.
"""
import json
import logging
import sys
from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from screen import resolve_debt  # noqa: E402

logging.getLogger("yfinance").setLevel(logging.CRITICAL)
ROWS = {"ltd_m": "Long Term Debt", "cur_m": "Current Debt", "total_m": "Total Debt", "lease_m": "Capital Lease Obligations",
        "cash_m": "Cash Cash Equivalents And Short Term Investments"}
FULL_ROWS = {"assets_m": "Total Assets", "recv_m": "Receivables"}
INCOME_ROWS = {"rev_m": "Total Revenue", "intinc_m": "Interest Income"}
_fx = {"USD": 1.0}


def fx(cur):
    if cur not in _fx:
        try:
            _fx[cur] = float(yf.Ticker(f"{cur}USD=X").fast_info["lastPrice"])
        except Exception:
            _fx[cur] = None
    return _fx[cur]


def pick(frame, rows, scale):
    col = frame.columns[0]
    out = {}
    for k, row in rows.items():
        v = frame.loc[row, col] if row in frame.index else None
        out[k] = None if v is None or v != v or scale is None else round(float(v) * scale / 1e6, 3)
    return out


def main():
    uni = pd.read_csv(ROOT / "data" / "universe.csv")
    rep = json.loads((ROOT / "data" / "sec_repull.json").read_text(encoding="utf-8"))
    full, need = set(), []
    for s, c in zip(uni["Symbol"], uni["CIK"]):
        r = rep.get(str(int(c)), {}) if c == c else {}
        if not r.get("assets_m"):
            full.add(s)
            need.append(s)
        elif resolve_debt(r)[0] is None:
            need.append(s)
    prev = ROOT / "data" / "screened.csv"
    if prev.exists():  # also tickers whose cash figure was missing after the SEC pull
        p = pd.read_csv(prev, keep_default_na=False, na_values=[""])
        need += [s for s in p.loc[p["cash"].isna(), "sym"] if s not in need]
    print(f"{len(need)} tickers to check, {len(full)} in full mode", flush=True)
    out = {}
    for i, s in enumerate(need, 1):
        try:
            t = yf.Ticker(s.replace(".", "-"))
            b = t.quarterly_balance_sheet
            if b is None or b.empty:
                b = t.balance_sheet
            if b is None or b.empty:
                out[s] = {"date": None}
                continue
            cur = "USD"
            if s in full:
                cur = (t.get_info() or {}).get("financialCurrency") or "USD"
            scale = fx(cur)
            rec = {"date": str(b.columns[0])[:10], "currency": cur, "fx_to_usd": scale, "full": s in full}
            rec.update(pick(b, ROWS, scale))
            if s in full:
                rec.update(pick(b, FULL_ROWS, scale))
                inc = t.income_stmt
                if inc is not None and not inc.empty:
                    rec.update(pick(inc, INCOME_ROWS, scale))
                    rec["inc_date"] = str(inc.columns[0])[:10]
            out[s] = rec
        except Exception as e:
            out[s] = {"date": None, "error": str(e)[:200]}
        if i % 50 == 0:
            print(f"{i}/{len(need)}", flush=True)
    (ROOT / "data" / "yf_debt.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    bad = [s for s, v in out.items() if not v.get("date")]
    print(f"{len(need)} tickers checked | no yfinance balance sheet: {len(bad)} {bad[:40]}")
    print("currencies:", pd.Series([v.get("currency") for v in out.values() if v.get("full")]).value_counts().to_dict())


if __name__ == "__main__":
    main()
