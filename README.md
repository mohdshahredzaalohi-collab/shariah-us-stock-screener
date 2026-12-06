# Shariah US Stock Screener

Open-source Shariah screening for US-listed stocks (NYSE, Nasdaq, NYSE American, market cap of at least US$500M).
Every ratio traces to an SEC filing or a price source, and missing data shows as N/A, never a guess.

> **Disclaimer.** This is a screening tool, **not a fatwa and not financial advice**. Check results with a
> qualified Shariah scholar and do your own research before trading. Data may be stale or wrong.

## What it does
`screener/` screens each stock against 8 standards: AAOIFI, MSCI Islamic, FTSE Shariah, DJIM, S&P Shariah,
SC Malaysia, Pakistan KMI and Indonesia DSN-MUI. Steps:
1. **Business screen:** excludes banks, insurance, tobacco, alcohol, gambling and similar, and caps non-compliant income.
2. **Financial ratios:** debt, cash and receivables ratios per standard.
3. **Grade and stability:** A to D by the strictest standard passed, plus the price at which a stock would fail and the cushion to it.

Outputs: `screener/dashboard.html` (offline, single file), `screener/lookup.html`, and `screener/data/screened.json|csv`.

`multicheck/` is an optional tool that cross-checks a ticker against public Shariah websites and SPUS holdings.
Scraped verdicts are **not** included in this repo. Respect each site's terms before running it.

## Data sources
SEC XBRL (data.sec.gov), S&P 500 constituents, SP Funds ETF holdings, yfinance, and moomoo OpenD (read-only)
for prices and market cap. Standards' thresholds are in the scripts and were checked against official sources
on 06/11/2026; AAOIFI Standard 21 is not freely published, and S&P's thresholds may have changed, so re-verify.

## Running
```
pip install pandas requests yfinance
python screener/scripts/run_all.py
```
Set a real contact email in the User-Agent in `fetch_sec.py`, `fetch_bs.py` (the SEC requires one). The universe
build needs a local moomoo OpenD (read-only). Set `SCREENER_EXTRA` to an optional folder of private extras
(holdings, sector rules, exclusions); without it those parts are skipped.

## Contributing
Issues and pull requests welcome, especially for correcting thresholds or adding sources.

## Website verdicts (multicheck data)
`multicheck/cache/` and `multicheck/sweep.json` hold each website's Shariah verdict per ticker, collected by
`multicheck/sweep.py` on 05/12/2026. Each record links to the source page. The verdicts belong to their respective
sites (Musaffa, Zoya, Halal Screener and others), and are shown for comparison only. Rights holders who want their
data removed can open an issue and it will be taken down. A site's verdict can change at any time, so check it
at the source before acting.
