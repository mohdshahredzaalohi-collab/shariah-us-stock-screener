"""Re-pull balance-sheet facts for every S&P 500 CIK from SEC companyfacts.

Writes data/sec_repull.json (one record per CIK, resumable). data/sec_fin.csv is never modified.
No figure is estimated: each value carries the XBRL tag and period it came from.
"""
import os
import json
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sec_repull.json"
UA = {"User-Agent": os.environ.get("SEC_USER_AGENT", "ShariahUSStockScreener/1.0 (set SEC_USER_AGENT to your contact email)")}
FORMS = {"10-Q", "10-K", "10-Q/A", "10-K/A", "20-F", "40-F", "10-KT"}

# Balance-sheet tags read at the latest balance-sheet date.
DEBT_TAGS = [
    "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities", "LongTermDebt", "LongTermDebtNoncurrent",
    "LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndCapitalLeaseObligationsCurrent",
    "DebtCurrent", "ShortTermBorrowings", "CommercialPaper", "OtherShortTermBorrowings", "NotesPayableCurrent",
    "LinesOfCreditCurrent", "LineOfCredit", "LongTermLineOfCredit", "NotesPayable", "LongTermNotesPayable",
    "SeniorNotes", "SeniorLongTermNotes", "ConvertibleNotesPayable", "ConvertibleNotesPayableCurrent",
    "ConvertibleLongTermNotesPayable", "ConvertibleDebt", "ConvertibleDebtNoncurrent", "ConvertibleDebtCurrent",
    "UnsecuredDebt", "UnsecuredLongTermDebt", "SecuredDebt", "SecuredLongTermDebt", "OtherLongTermDebt",
    "OtherLongTermDebtNoncurrent", "DebtInstrumentCarryingAmount", "DebtLongtermAndShorttermCombinedAmount",
    "DebtAndCapitalLeaseObligations", "FinanceLeaseLiability", "FinanceLeaseLiabilityNoncurrent",
    "FinanceLeaseLiabilityCurrent", "BorrowingsUnderGuaranteedInvestmentAgreements", "FederalHomeLoanBankAdvances",
    "LongTermNotesAndLoans", "OtherLongTermDebtCurrent", "LoansPayable", "LoansPayableCurrent", "LoansPayableNoncurrent",
    "Deposits",
]
CASH_TAGS = [
    "CashCashEquivalentsAndShortTermInvestments", "CashAndCashEquivalentsAtCarryingValue",
    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "ShortTermInvestments",
    "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
    "AvailableForSaleSecuritiesCurrent", "DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent",
]
RECV_TAGS = [
    "ReceivablesNetCurrent", "AccountsReceivableNetCurrent", "AccountsNotesAndLoansReceivableNetCurrent",
    "AccountsAndOtherReceivablesNetCurrent", "AccountsReceivableNet", "AccountsReceivableGrossCurrent",
    "NontradeReceivablesCurrent",
]
REV_TAGS = ["RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax",
            "Revenues", "SalesRevenueNet", "RevenuesNetOfInterestExpense", "SalesRevenueGoodsNet"]
INT_TAGS = ["InvestmentIncomeInterest", "InterestIncomeOther", "InvestmentIncomeInterestAndDividend",
            "InterestAndDividendIncomeOperating", "InterestIncomeOperating"]


def instants(gaap, tag):
    """[(end, val, form, accn, filed)] for a USD instant fact, filings only."""
    units = gaap.get(tag, {}).get("units", {}).get("USD", [])
    return [(u["end"], u["val"], u.get("form"), u.get("accn"), u.get("filed"))
            for u in units if u.get("form") in FORMS and "start" not in u]


def at_date(gaap, tag, end):
    rows = [r for r in instants(gaap, tag) if r[0] == end]
    if not rows:
        return None
    return max(rows, key=lambda r: r[4] or "")[1] / 1e6


def latest_annual(gaap, tags):
    """Latest ~12-month duration value across the tags: (val_m, tag, end). The newest period wins."""
    best = None
    for tag in tags:
        for u in gaap.get(tag, {}).get("units", {}).get("USD", []):
            if "start" not in u or u.get("form") not in FORMS:
                continue
            days = (date.fromisoformat(u["end"]) - date.fromisoformat(u["start"])).days
            if 340 <= days <= 380 and (best is None or (u["end"], u.get("filed") or "") > (best[2], best[3])):
                best = (u["val"] / 1e6, tag, u["end"], u.get("filed") or "")
    return best[:3] if best else None


def extract(j):
    facts = j.get("facts", {})
    gaap = facts.get("us-gaap")
    if not gaap:
        return {"error": "no us-gaap facts", "taxonomies": list(facts)}
    assets = instants(gaap, "Assets")
    if not assets:
        return {"error": "no Assets tag"}
    end, _, form, accn, _ = max(assets, key=lambda r: (r[0], r[4] or ""))
    rec = {"name": j.get("entityName"), "asof": end, "form": form, "accn": accn,
           "assets_m": at_date(gaap, "Assets", end),
           "debt_tags": {t: v for t in DEBT_TAGS if (v := at_date(gaap, t, end)) is not None},
           "cash_tags": {t: v for t in CASH_TAGS if (v := at_date(gaap, t, end)) is not None},
           "recv_tags": {t: v for t in RECV_TAGS if (v := at_date(gaap, t, end)) is not None}}
    # Every debt-tag value since a year before the balance-sheet month, so the last 10-K figure can stand in
    # when a 10-Q drops the tag.
    since = f"{int(end[:4]) - 1}-{end[5:7]}-01"
    since = min(since, end)
    prev = {}
    for tag in DEBT_TAGS[:-1]:
        vals = {r[0]: r[1] / 1e6 for r in sorted(instants(gaap, tag), key=lambda r: r[4] or "") if r[0] >= since}
        if vals:
            prev[tag] = vals
    rec["debt_hist"] = prev
    liab = at_date(gaap, "Liabilities", end)
    rec["liabilities_m"] = liab
    rec["intexp"] = latest_annual(gaap, ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt", "InterestIncomeExpenseNonoperatingNet"])
    rec["rev"] = latest_annual(gaap, REV_TAGS)
    rec["intinc"] = latest_annual(gaap, INT_TAGS)
    # Debt tags seen in the prior 3 years: tells "never had a tag" apart from "tag dropped this quarter".
    cutoff = f"{int(end[:4]) - 3}{end[4:]}"
    rec["debt_tags_recent"] = sorted(t for t in DEBT_TAGS[:-1]
                                     if any(cutoff <= r[0] < end and r[1] for r in instants(gaap, t)))
    shares = facts.get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    if shares:
        last = max(u["end"] for u in shares)
        rec["sec_shares_m"] = sum(u["val"] for u in {u.get("frame") or u["accn"]: u for u in shares if u["end"] == last}.values()) / 1e6
    return rec


def main():
    ciks = sorted(int(c) for c in pd.read_csv(ROOT / "data" / "universe.csv")["CIK"].dropna().unique())
    done = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    s = requests.Session()
    s.headers.update(UA)
    for i, cik in enumerate(ciks, 1):
        if str(cik) in done and "http" not in done[str(cik)]:
            continue
        t0 = time.time()
        try:
            r = s.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json", timeout=60)
            done[str(cik)] = extract(r.json()) if r.ok else {"http": r.status_code}
        except Exception as e:
            done[str(cik)] = {"http": "error", "detail": str(e)[:200]}
        if i % 25 == 0:
            OUT.write_text(json.dumps(done), encoding="utf-8")
            print(f"{i}/{len(ciks)}", flush=True)
        time.sleep(max(0, 0.13 - (time.time() - t0)))  # stays under the SEC's 10 requests a second
    OUT.write_text(json.dumps(done), encoding="utf-8")
    bad = {k: v for k, v in done.items() if "http" in v or "error" in v}
    print(f"done {len(done)} | problems {len(bad)}: {bad}")


if __name__ == "__main__":
    main()

