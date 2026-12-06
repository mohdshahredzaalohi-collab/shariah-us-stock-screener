"""Apply CLAUDE.md: business screen, 8 standards, grade, stability, fail price, purification, ETF cross-check.

Inputs: data/sp500.csv, sec_fin.csv (fallback only), sec_repull.json, market.csv, etf_holdings.json.
Outputs: data/screened.csv, data/screened.json, data/audit_debt.csv.
A test with a missing input is None (N/A). It is never counted as a pass or a fail.
"""
import os
import json
import math
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
# Optional private companion project (holdings, sector rules, exclusions). Set SCREENER_EXTRA to its folder; absent = skipped.
_NEW = Path(os.environ.get("SCREENER_EXTRA", "__none__"))
BOTS = _NEW if _NEW.is_dir() else _NEW

EXCLUDED_GICS = {
    "Diversified Banks", "Regional Banks", "Asset Management & Custody Banks", "Investment Banking & Brokerage",
    "Consumer Finance", "Financial Exchanges & Data", "Multi-Sector Holdings", "Life & Health Insurance",
    "Multi-line Insurance", "Property & Casualty Insurance", "Reinsurance", "Insurance Brokers", "Mortgage REITs",
    "Tobacco", "Brewers", "Distillers & Vintners", "Casinos & Gaming",
}
# Stocks outside the S&P 500 have yfinance (Morningstar-style) industry names, not GICS. Same exclusions, other names.
EXCLUDED_INDUSTRY = ["Banks", "Asset Management", "Capital Markets", "Credit Services", "Insurance", "Financial Conglomerates",
                     "Mortgage Finance", "REIT - Mortgage", "Tobacco", "Brewers", "Wineries & Distilleries", "Gambling",
                     "Resorts & Casinos", "Financial Data & Stock Exchanges", "Shell Companies",
                     # Nasdaq.com industry names (used where yfinance gave none)
                     "Investment Managers", "Investment Bankers", "Finance: Consumer Services", "Finance Companies",
                     "Finance/Investors Services", "Insurers", "Savings Institutions", "Diversified Financial Services",
                     "Multi-Sector Companies", "Trusts Except Educational"]
REVIEW_INDUSTRY = {"Aerospace & Defense": "Defence: most indices allow, KMI excludes explosives",
                   "Lodging": "Alcohol or gaming revenue not measured", "Restaurants": "Alcohol or pork revenue not measured",
                   "Entertainment": "Content revenue not measured", "Broadcasting": "Content revenue not measured",
                   "Travel Services": "Alcohol or gaming revenue not measured",
                   "Real Estate Investment Trusts": "REIT type unknown: mortgage REITs fail the business screen",
                   "Hotels/Resorts": "Alcohol or gaming revenue not measured", "Military/Government": "Defence: most indices allow, KMI excludes explosives",
                   "Ordnance": "Defence: most indices allow, KMI excludes explosives",
                   "Beverages (Production": "Alcohol revenue not measured", "Amusement & Recreation": "Gaming revenue not measured",
                   "Movies/Entertainment": "Content revenue not measured", "Food Chains": "Alcohol or pork revenue not measured"}
# Judgement calls from CLAUDE.md's "known for" clause. Listed so the user can overrule them.
NAMED_EXCLUDE = {"HRL": "Pork products are a core line", "TSN": "Pork products are a core line",
                 "SFD": "Pork products are a core line"}
REVIEW_NAMES = {"F": "Finance arm (Ford Credit)", "GM": "Finance arm (GM Financial)", "CAT": "Finance arm (Cat Financial)",
                "DE": "Finance arm (John Deere Financial)", "PCAR": "Finance arm (PACCAR Financial)"}
REVIEW_GICS = {"Aerospace & Defense": "Defence: most indices allow, KMI excludes explosives",
               "Transaction & Payment Processing Services": "Payments: check interest and credit income",
               "Hotels, Resorts & Cruise Lines": "Alcohol or gaming revenue not measured",
               "Restaurants": "Alcohol or pork revenue not measured",
               "Movies & Entertainment": "Content revenue not measured",
               "Broadcasting": "Content revenue not measured"}


def num(v):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)


def debt_from_tags(t):
    """Interest-bearing debt: LT debt + current portion + ST borrowings/CP + finance leases. Returns (value, how)."""
    g = t.get
    a, b, nc, cur = g("LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"), g("LongTermDebt"), g("LongTermDebtNoncurrent"), g("LongTermDebtCurrent")
    ltcl, ltclc = g("LongTermDebtAndCapitalLeaseObligations"), g("LongTermDebtAndCapitalLeaseObligationsCurrent")
    cur_ltd = max(cur or 0, ltclc or 0)
    cands = {}
    if a is not None: cands["LTD+leases incl. current"] = a
    if b is not None: cands["LongTermDebt"] = b
    if nc is not None: cands["LTD noncurrent+current"] = nc + cur_ltd
    if ltcl is not None: cands["LTD+leases noncurrent+current"] = ltcl + (ltclc or 0)
    parts = sum(g(k) or 0 for k in ("LongTermNotesPayable", "LongTermLineOfCredit", "ConvertibleLongTermNotesPayable",
                                    "ConvertibleDebtNoncurrent", "OtherLongTermDebtNoncurrent", "SeniorLongTermNotes",
                                    "UnsecuredLongTermDebt", "SecuredLongTermDebt"))
    if g("LongTermNotesAndLoans") is not None: parts += g("LongTermNotesAndLoans")
    if parts: cands["noncurrent note lines"] = parts + cur_ltd
    if not cands:
        for k in ("DebtLongtermAndShorttermCombinedAmount", "DebtAndCapitalLeaseObligations", "DebtInstrumentCarryingAmount",
                  "NotesPayable", "SeniorNotes", "ConvertibleNotesPayable", "ConvertibleDebt", "LineOfCredit",
                  "UnsecuredDebt", "SecuredDebt", "OtherLongTermDebt"):
            if g(k) is not None:
                cands[k] = g(k)
                break
    st = max(g("ShortTermBorrowings") or 0, (g("CommercialPaper") or 0) + (g("OtherShortTermBorrowings") or 0),
             g("NotesPayableCurrent") or 0, g("LinesOfCreditCurrent") or 0)
    dc = g("DebtCurrent")
    conv_cur = g("ConvertibleDebtCurrent") or g("ConvertibleNotesPayableCurrent") or 0
    if not cands and dc is None and not st and not conv_cur:
        return None, None
    how = max(cands, key=cands.get) if cands else "current lines only"
    lt = cands.get(how, 0)
    st = max(st, g("LoansPayableCurrent") or 0, g("OtherLongTermDebtCurrent") or 0)
    # These sources hold only the noncurrent part, so the current lines must be added on top.
    has_split = how in ("LTD noncurrent+current", "LTD+leases noncurrent+current", "noncurrent note lines")
    if has_split or not cands:
        total = lt - cur_ltd + max(dc or 0, cur_ltd + st, conv_cur)
    else:  # a single LT total usually already holds the current portion, so DebtCurrent would double count
        total = lt + st
    if how not in ("LTD+leases incl. current", "LTD+leases noncurrent+current"):
        fl = g("FinanceLeaseLiability")
        if fl is None:
            fl = (g("FinanceLeaseLiabilityNoncurrent") or 0) + (g("FinanceLeaseLiabilityCurrent") or 0)
        total += fl
    return total, how


# A company reporting one of these has told us its full long-term debt. Current lines, leases or one secured
# facility alone are only part of the debt: a total built from those could wrongly pass a stock.
FULL_LT = ("LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities", "LongTermDebt", "LongTermDebtNoncurrent",
           "LongTermDebtAndCapitalLeaseObligations", "LongTermNotesAndLoans", "LongTermNotesPayable", "SeniorLongTermNotes",
           "UnsecuredLongTermDebt", "DebtLongtermAndShorttermCombinedAmount", "DebtAndCapitalLeaseObligations", "NotesPayable",
           "SeniorNotes", "ConvertibleDebt", "ConvertibleNotesPayable", "ConvertibleLongTermNotesPayable", "ConvertibleDebtNoncurrent",
           "OtherLongTermDebtNoncurrent", "LoansPayable", "LoansPayableNoncurrent")


def resolve_debt(rec):
    """(debt, source text, status) with status: current | last_10k | partial | none."""
    at_d = rec.get("debt_tags", {})
    val, how = debt_from_tags(at_d) if at_d else (None, None)
    if any(k in at_d for k in FULL_LT):
        return val, f"SEC XBRL at {rec.get('asof')}: {how}", "current"
    hist = rec.get("debt_hist", {})
    ends = sorted({e for k in FULL_LT for e in hist.get(k, {})}, reverse=True)
    if ends:
        e = ends[0]
        tags_e = {k: v[e] for k, v in hist.items() if e in v}
        old, how_e = debt_from_tags(tags_e)
        if val is not None and val > old:  # the newer partial total is already higher
            return val, f"SEC XBRL at {rec.get('asof')}: partial lines, above the {e} total", "last_10k"
        return old, f"SEC XBRL at {e}: {how_e} (newer filing doesn't tag long-term debt)", "last_10k"
    if val is not None or hist:
        return None, "Only partial debt lines tagged, no long-term total", "partial"
    return None, "No debt tag in the last year of filings", "none"


def cash_from_tags(t):
    if not t:
        return None
    if t.get("CashCashEquivalentsAndShortTermInvestments") is not None:
        return t["CashCashEquivalentsAndShortTermInvestments"]
    base = t.get("CashAndCashEquivalentsAtCarryingValue")
    if base is None:
        base = t.get("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents")
    if base is None:
        return None
    return base + max(t.get("ShortTermInvestments") or 0, t.get("MarketableSecuritiesCurrent") or 0,
                      t.get("AvailableForSaleSecuritiesDebtSecuritiesCurrent") or 0, t.get("AvailableForSaleSecuritiesCurrent") or 0,
                      t.get("DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent") or 0)


def recv_from_tags(t):
    main = [t[k] for k in ("ReceivablesNetCurrent", "AccountsReceivableNetCurrent", "AccountsNotesAndLoansReceivableNetCurrent",
                           "AccountsAndOtherReceivablesNetCurrent", "AccountsReceivableNet", "AccountsReceivableGrossCurrent") if t.get(k) is not None]
    if not main and t.get("NontradeReceivablesCurrent") is None:
        return None
    return (max(main) if main else 0) + (t.get("NontradeReceivablesCurrent") or 0)


def lt(x, y, limit):
    """x/y < limit, or None if an input is missing."""
    if x is None or y is None or y <= 0:
        return None
    return x / y < limit


def both(*tests):
    if any(t is False for t in tests):
        return False
    if any(t is None for t in tests):
        return None
    return True


def sum_lt(cash, recv, den, limit):
    if cash is None or den is None or den <= 0:
        return None
    if recv is None:  # cash alone already over the limit is a definite fail; otherwise unknown
        return False if cash / den >= limit else None
    return (cash + recv) / den < limit


def ratio(x, y):
    return None if x is None or y is None or y <= 0 else x / y


ASSET_BASED = ("MSCI", "FTSE", "SC")  # near-identical tests on total assets: one family, not three votes

SNAP_COLS = ["sym", "name", "price", "grade", "stab", "eligible", "strong", "cushion", "n_pass", "n_known", "conf"]


def history(rows):
    """Save today's result to data/history/YYYY-MM-DD.csv and list what changed since the last earlier day."""
    hist = DATA / "history"
    hist.mkdir(exist_ok=True)
    today = datetime.now().strftime("%Y-%m-%d")
    pd.DataFrame([{k: r[k] for k in SNAP_COLS} for r in rows]).to_csv(hist / f"{today}.csv", index=False)
    older = sorted(p for p in hist.glob("????-??-??.csv") if p.stem < today)
    if not older:
        return {"since": None, "items": []}
    prev = pd.read_csv(older[-1], keep_default_na=False, na_values=[""]).set_index("sym")
    items = []
    for r in rows:
        if r["sym"] not in prev.index:
            items.append({"sym": r["sym"], "name": r["name"], "what": "New in the list", "from": "", "to": r["grade"]})
            continue
        p = prev.loc[r["sym"]]
        for key, label in (("grade", "Grade"), ("stab", "Stability")):
            if str(p[key]) != str(r[key]):
                items.append({"sym": r["sym"], "name": r["name"], "what": label, "from": str(p[key]), "to": str(r[key])})
        if bool(p["eligible"]) != bool(r["eligible"]):
            items.append({"sym": r["sym"], "name": r["name"], "what": "Eligible", "from": "Yes" if p["eligible"] else "No",
                          "to": "Yes" if r["eligible"] else "No"})
        if "strong" in p and bool(p["strong"]) != bool(r["strong"]):
            items.append({"sym": r["sym"], "name": r["name"], "what": "Strong", "from": "Yes" if p["strong"] else "No",
                          "to": "Yes" if r["strong"] else "No"})
    return {"since": older[-1].stem, "items": items}


def main():
    sp = pd.read_csv(DATA / "universe.csv")
    orig = pd.read_csv(DATA / "sec_fin.csv").set_index("cik")
    rep = json.loads((DATA / "sec_repull.json").read_text(encoding="utf-8"))
    mkt = pd.read_csv(DATA / "market.csv").set_index("Symbol")
    closes = pd.read_csv(DATA / "monthly_closes.csv", index_col=0)
    yf_path = DATA / "yf_debt.json"
    yfd = json.loads(yf_path.read_text(encoding="utf-8")) if yf_path.exists() else {}
    etf = json.loads((DATA / "etf_holdings.json").read_text(encoding="utf-8"))
    overrides_path = DATA / "debt_overrides.json"
    overrides = json.loads(overrides_path.read_text(encoding="utf-8")) if overrides_path.exists() else {}
    spus = set(etf["SPUS"]["tickers"])
    excl_path = BOTS / "bots" / "shariah_exclude.json"
    personal = json.loads(excl_path.read_text(encoding="utf-8-sig"))["stocks"] if excl_path.exists() else {}

    rows, audit = [], []
    for _, s in sp.iterrows():
        sym, sub, in_sp = s["Symbol"], s["Sub"] if isinstance(s["Sub"], str) else "Unknown", bool(s["sp500"])
        cik = int(s["CIK"]) if s["CIK"] == s["CIK"] else None
        r = rep.get(str(cik), {}) if cik else {}
        if not r.get("assets_m"):
            r = {}  # no usable US-GAAP data (most foreign filers): yfinance supplies the financials below
        o = orig.loc[cik] if cik in orig.index else None
        ov = lambda k: num(o[k]) if o is not None else None
        m = mkt.loc[sym]
        flags = []

        debt_new, src, debt_status = resolve_debt(r)
        if str(sym) in overrides or str(cik) in overrides:
            x = overrides.get(str(sym)) or overrides.get(str(cik))
            debt_new, src, debt_status = x["debt_m"], x["source"], "filing"
        y = yfd.get(sym)
        if debt_new is None and y and y.get("date"):
            ltd_cur = [v for v in (y.get("ltd_m"), y.get("cur_m")) if v is not None]
            if ltd_cur:
                debt_new, how_y = sum(ltd_cur), "long-term + current debt"
            elif y.get("total_m") is not None:
                debt_new, how_y = y["total_m"] - (y.get("lease_m") or 0), "total debt minus leases"
            else:
                debt_new, how_y = 0.0, "no debt reported"
            src, debt_status = f"yfinance balance sheet {y['date']}: {how_y}", "yfinance"
            flags.append("Debt from yfinance (no debt reported)" if how_y == "no debt reported"
                         else "Debt from yfinance, leases not included")
        debt = debt_new
        csv_src = o["debt_src"] if o is not None and isinstance(o["debt_src"], str) else None
        if debt is None and ov("debt_m") is not None and csv_src in ("LTD", "LTDCL"):
            debt, src, debt_status = ov("debt_m"), f"sec_fin.csv ({csv_src})", "csv"
            flags.append("Debt from the original CSV, not confirmed by the re-pull")
        if debt_status == "last_10k":
            flags.append("Debt from an older filing")
        elif debt_status == "partial":
            flags.append("Debt N/A: only partial lines tagged, needs the balance sheet")
        elif debt_status == "none":
            flags.append("Debt N/A: no debt tag, may be debt-free, needs the balance sheet")
        ie = r.get("intexp")
        implied = ie[0] / debt if ie and debt and ie[0] > 0 else None
        suspect = implied is not None and implied > 0.15
        if suspect:
            flags.append(f"Check debt: interest expense is {implied:.0%} of debt, so debt may be understated")
        ms, ss = num(m["issued_shares_m"]), r.get("sec_shares_m")
        if ms and ss and abs(ms / ss - 1) > 0.15:
            flags.append(f"Share count differs: market-data {ms:,.0f}M, SEC cover page {ss:,.0f}M (multi-class stocks often do)")
        if r.get("asof") and r["asof"] < "2026-04-01":
            flags.append("Balance sheet older than 7 months")
        assets = r.get("assets_m") or ov("assets_m")
        full_y = bool(y and y.get("full") and y.get("date"))
        if assets is None and full_y and y.get("assets_m"):
            assets = y["assets_m"]
            cur = y.get("currency") or "USD"
            flags.append(f"Financials from yfinance {y['date']}" + (f", converted from {cur} at today's rate" if cur != "USD" else "")
                         + " (no US-GAAP SEC data)")
        c = cash_from_tags(r.get("cash_tags", {}))
        rc = recv_from_tags(r.get("recv_tags", {})) if r.get("recv_tags") else None
        cash = c if c is not None else ov("cash_m")
        if cash is None and y and y.get("cash_m") is not None:
            cash = y["cash_m"]
            flags.append(f"Cash from yfinance balance sheet {y['date']}")
        recv = rc if rc is not None else ov("recv_m")
        if recv is None and full_y:
            recv = y.get("recv_m")
        rv, ii = r.get("rev"), r.get("intinc")
        if rv and ii and rv[2] == ii[2]:
            rev, intinc, inc_asof = rv[0], ii[0], rv[2]
        elif full_y and not rv:
            rev, intinc, inc_asof = y.get("rev_m"), y.get("intinc_m"), y.get("inc_date")
        else:
            rev, intinc, inc_asof = (rv[0] if rv else ov("rev_m")), ov("intinc_m"), (rv[2] if rv else "FY2025")
        audit.append({"Symbol": sym, "cik": cik, "asof_new": r.get("asof"), "asof_csv": o["asof"] if o is not None else None,
                      "debt_csv": ov("debt_m"), "debt_src_csv": o["debt_src"] if o is not None else None,
                      "debt_new": debt_new, "debt_how": src, "debt_status": debt_status, "debt_used": debt, "implied_rate": implied,
                      "tags_recent": ",".join(r.get("debt_tags_recent", [])),
                      "assets_new": r.get("assets_m"), "assets_csv": ov("assets_m"), "sec_shares_m": r.get("sec_shares_m"),
                      "mkt_shares_m": num(m["issued_shares_m"])})

        price, mcap = num(m["price"]), num(m["mcap_m"])
        a24, a36 = num(m["avg_mcap_24m"]), num(m["avg_mcap_36m"])
        if mcap is None and price and r.get("sec_shares_m"):  # the quote source has no cap or share count for REITs
            mcap = price * r["sec_shares_m"]
            flags.append("Market cap = quote price x SEC cover-page shares")
            c = closes[sym].dropna() if sym in closes else None
            if c is not None and len(c) >= 24:
                a24 = float(c.tail(24).mean() * r["sec_shares_m"])
            if c is not None and len(c) >= 36:
                a36 = float(c.tail(36).mean() * r["sec_shares_m"])
        if mcap is None and price:  # last resort, the fallback CLAUDE.md names
            try:
                import yfinance as yf
                yf_shares = float(yf.Ticker(sym.replace(".", "-")).fast_info["shares"]) / 1e6
                mcap = price * yf_shares
                flags.append("Market cap = quote price x yfinance shares")
                c = closes[sym].dropna() if sym in closes else None
                if c is not None and len(c) >= 24:
                    a24 = float(c.tail(24).mean() * yf_shares)
                if c is not None and len(c) >= 36:
                    a36 = float(c.tail(36).mean() * yf_shares)
            except Exception as e:
                print("no market cap:", sym, e)
        shares = mcap / price if price and mcap else None

        biz, biz_note = True, None
        if in_sp and sub in EXCLUDED_GICS:
            biz, biz_note = False, f"GICS excluded: {sub}"
        elif not in_sp and any(k.lower() in sub.lower() for k in EXCLUDED_INDUSTRY):
            biz, biz_note = False, f"Industry excluded: {sub}"
        elif sym in NAMED_EXCLUDE:
            biz, biz_note = False, NAMED_EXCLUDE[sym]
        inc_pct = ratio(intinc, rev)
        inc5 = None if inc_pct is None else inc_pct < 0.05
        if biz and inc5 is False:
            biz_note = f"Interest income {inc_pct:.1%} of revenue, over 5%"
        if inc_pct is None:
            flags.append("Interest income not tagged, income test not run")
        if sub in REVIEW_GICS:
            flags.append(REVIEW_GICS[sub])
        elif not in_sp:
            for k, why in REVIEW_INDUSTRY.items():
                if k.lower() in sub.lower():
                    flags.append(why)
                    break
            if sub == "Unknown":
                flags.append("No industry from yfinance: business screen not run")
        if sym in REVIEW_NAMES:
            flags.append(REVIEW_NAMES[sym])

        pass_inc = inc5 is not False  # N/A income doesn't block; it is flagged above
        std = {
            "AAOIFI": both(lt(debt, mcap, .30), lt(cash, mcap, .30)),
            "MSCI": both(lt(debt, assets, 1 / 3), lt(cash, assets, 1 / 3), sum_lt(cash, recv, assets, 1 / 3)),
            "FTSE": both(lt(debt, assets, 1 / 3), lt(cash, assets, 1 / 3), sum_lt(cash, recv, assets, .5)),
            "DJIM": lt(debt, a24, .33),
            "SP": both(lt(debt, a36, .33), lt(cash, a36, .33), lt(recv, a36, .49)),
            "SC": both(lt(debt, assets, .33), lt(cash, assets, .33)),
            "KMI": lt(debt, assets, .33),  # the investments test has no data: debt only, reference column
            "DSN": lt(debt, assets, .45),
        }
        # DSN-MUI's non-halal income limit fell from 10% to 5% under POJK 8/2025 (in force one year after April 2025),
        # so every standard now uses the same 5% income test.
        for k in std:
            if not biz or not pass_inc:
                std[k] = False
        counted = [std[k] for k in ("AAOIFI", "MSCI", "FTSE", "DJIM", "SP", "SC")]
        n_pass, n_known = sum(v is True for v in counted), sum(v is not None for v in counted)

        a, mf = std["AAOIFI"], [std["MSCI"], std["FTSE"]]
        low = [std["DJIM"], std["SP"], std["SC"]]
        if a is True:
            grade = "A"
        elif a is None:
            grade = "N/A"
        elif True in mf:
            grade = "B"
        elif None in mf:
            grade = "N/A"
        elif True in low:
            grade = "C"
        elif None in low:
            grade = "N/A"
        else:
            grade = "D"

        dm, da = ratio(debt, mcap), ratio(debt, assets)
        fail_px = debt / 0.30 / shares if debt is not None and shares else None
        cushion = (price - fail_px) / price if fail_px is not None and price else None
        cash_px = cash / 0.30 / shares if cash is not None and shares else None
        if cash_px is not None and fail_px is not None and cash_px > fail_px and a is True:
            flags.append(f"Cash test would breach first, at ${cash_px:,.2f}")
        if a is None or (biz and da is None):
            stab = "N/A"
        elif a is False or not biz:
            stab = "Fails"
        elif not da < .33 or cushion < .20:
            stab = "Price-dependent"
        else:
            stab = "Stable"

        in_spus = sym in spus
        disc = None
        if not in_sp:
            pass  # SPUS only holds S&P 500 stocks, so it can't confirm or contradict anything else
        elif in_spus and std["SP"] is False:
            disc = "In SPUS, but our S&P screen fails"
        elif not in_spus and std["SP"] is True:
            disc = "Our S&P screen passes, but not in SPUS"
        ban = sym in personal or (sym == "GOOG" and "GOOGL" in personal)
        if ban:
            flags.append("On your Shariah exclusion list")
        if num(m["months_available"]) is not None and m["months_available"] < 36:
            flags.append(f"Only {int(m['months_available'])} months of price history")

        # Data confidence: how much to trust the inputs. It says nothing about Shariah compliance.
        low, med = [], []
        if suspect: low.append("debt looks understated")
        if src and "no debt reported" in src: low.append("no debt reported, counted as zero")
        if debt_status == "csv": low.append("debt from the old CSV")
        if sub == "Unknown": low.append("no industry, business screen not run")
        if grade == "N/A": low.append("no grade")
        if num(m["months_available"]) is not None and m["months_available"] < 24: low.append("short price history")
        if debt_status == "last_10k": med.append("debt from an older filing")
        if debt_status == "yfinance" and not (src and "no debt reported" in src): med.append("debt from yfinance")
        if any(f.startswith("Market cap =") for f in flags): med.append("market cap from share count")
        if any(f.startswith("Cash from yfinance") for f in flags): med.append("cash from yfinance")
        if any(f.startswith("Financials from yfinance") for f in flags): med.append("financials from yfinance")
        if recv is None: med.append("receivables missing")
        if any(f.startswith("Balance sheet older") for f in flags): med.append("old balance sheet")
        if any(f.startswith("Share count differs") for f in flags): med.append("share counts disagree")
        conf, conf_why = ("Low", low) if low else ("Medium", med) if med else ("High", [])

        rows.append({
            "sym": sym, "name": s["Security"], "sector": s["Sector"] if isinstance(s["Sector"], str) else "Other", "sub": sub,
            "sp500": in_sp, "cik": cik, "asof": r.get("asof") or (o["asof"] if o is not None else None),
            "form": r.get("form"), "price": price, "mcap": mcap, "a24": a24, "a36": a36, "assets": assets, "debt": debt, "debt_src": src,
            "cash": cash, "recv": recv, "rev": rev, "intinc": intinc, "inc_asof": inc_asof, "shares": shares,
            "dm": dm, "da": da, "cm": ratio(cash, mcap), "biz": biz, "biz_note": biz_note, "std": std, "grade": grade, "stab": stab,
            "fail": fail_px, "cushion": cushion, "purif": inc_pct, "spus": in_spus, "disc": disc, "ban": ban, "flags": flags,
            "debt_status": debt_status, "suspect": suspect, "n_pass": n_pass, "n_known": n_known,
            "conf": conf, "conf_why": conf_why,
            # the default rule (06/11/2026): Eligible = Grade A (AAOIFI) AND passes DJIM AND S&P, i.e. all three
            # market-cap standards. Strong = Eligible AND passes all three asset-based ones (MSCI, FTSE, SC).
            "eligible": (elig := grade == "A" and std["DJIM"] is True and std["SP"] is True and not ban and not suspect),
            "strong": elig and all(std[k] is True for k in ASSET_BASED), "quote_time": m["quote_time"], "price_src": m["price_src"],
        })

    pd.DataFrame(audit).to_csv(DATA / "audit_debt.csv", index=False)
    flat = pd.DataFrame([{**{k: v for k, v in x.items() if k not in ("std", "flags")}, **{f"std_{k}": v for k, v in x["std"].items()},
                          "flags": "; ".join(x["flags"])} for x in rows])
    flat.to_csv(DATA / "screened.csv", index=False)
    meta = {"built": datetime.now().strftime("%d/%m/%Y %H:%M MYT"), "spus_as_of": etf["SPUS"]["as_of"], "hlal_as_of": etf.get("HLAL", {}).get("as_of"),
            "last_month": pd.read_csv(DATA / "monthly_closes.csv", usecols=[0]).iloc[-1, 0]}
    meta["changes"] = history(rows)
    clean = lambda o: None if isinstance(o, float) and math.isnan(o) else o
    payload = json.loads(json.dumps({"meta": meta, "rows": rows}, default=clean).replace("NaN", "null"))
    (DATA / "screened.json").write_text(json.dumps(payload), encoding="utf-8")

    print(flat["grade"].value_counts().to_string())
    print(flat["stab"].value_counts().to_string())
    print("debt None:", flat[flat["debt"].isna()]["sym"].tolist())
    print("eligible:", int(flat["eligible"].sum()), "| strong:", int(flat["strong"].sum()), "| discrepancies:", flat["disc"].value_counts().to_dict())


if __name__ == "__main__":
    main()
