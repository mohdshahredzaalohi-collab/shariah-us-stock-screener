# Shariah US Stock Screener

Open-source Shariah screening for US-listed stocks (NYSE, Nasdaq, NYSE American, market cap of at least US$500M).
Every ratio traces to an SEC filing or a price source, and missing data shows as N/A, never a guess.

> **Disclaimer.** This is a screening tool, **not a fatwa and not financial advice**. Check results with a
> qualified Shariah scholar and do your own research before trading. Data may be stale or wrong.

**New here?** Start with [`INSTALL.md`](INSTALL.md) (step by step for beginners), then [`VIEWING.md`](VIEWING.md) (how to read the pages) and [`CONSIDERATIONS.md`](CONSIDERATIONS.md) (limits and good practice).

## What it does
`screener/` screens each stock against 8 standards: AAOIFI, MSCI Islamic, FTSE Shariah, DJIM, S&P Shariah,
SC Malaysia, Pakistan KMI and Indonesia DSN-MUI. Steps:
1. **Business screen:** excludes banks, insurance, tobacco, alcohol, gambling and similar, and caps non-compliant income.
2. **Financial ratios:** debt, cash and receivables ratios per standard.
3. **Grade and stability:** A to D by the strictest standard passed, plus the price at which a stock would fail and the cushion to it.

Outputs: `screener/dashboard.html` (offline, single file), `screener/lookup.html`, and `screener/data/screened.json|csv`.

`multicheck/` is an optional tool that cross-checks a ticker against public Shariah websites and SPUS holdings.
Its collected verdicts are included (see the last section). Respect each site's terms before running it yourself.

## Data sources
SEC XBRL (data.sec.gov), S&P 500 constituents, SP Funds ETF holdings, Nasdaq Trader symbol directory, the
Nasdaq.com screener (unofficial endpoint, prices and market caps) and yfinance (monthly closes, industry). No broker account is needed. Standards' thresholds are in the scripts and were checked against official sources
on 06/11/2026; AAOIFI Standard 21 is not freely published, and S&P's thresholds may have changed, so re-verify.

## Running
```
pip install -r requirements.txt
python screener/scripts/run_all.py
```
Set `SEC_USER_AGENT` to your contact email (the SEC requires one). Set `SCREENER_EXTRA` to an optional folder of
private extras (holdings, exclusions); without it those parts are skipped. Yahoo rate-limits bursts, so a full rebuild
can take 15 to 30 minutes and retries by itself.

Results in this repo were rebuilt with these public sources on 06/12/2026. Filings for stocks new to the universe were
not re-pulled yet, so some show N/A until `run_all.py --full` is run.

## Contributing
Issues and pull requests welcome, especially for correcting thresholds or adding sources.

## Website verdicts (multicheck data)
`multicheck/cache/` and `multicheck/sweep.json` hold each website's Shariah verdict per ticker, collected by
`multicheck/sweep.py` on 05/12/2026. Each record links to the source page. The verdicts belong to their respective
sites (Musaffa, Zoya, Halal Screener and others), and are shown for comparison only. Rights holders who want their
data removed can open an issue and it will be taken down. A site's verdict can change at any time, so check it
at the source before acting.
