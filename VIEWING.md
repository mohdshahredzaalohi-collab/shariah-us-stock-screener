# How to view the front end

There are three pages. All open in any modern browser (Chrome, Edge, Firefox, Safari). Two are plain files; one needs a
small local server.

| Page | How to open | Best for |
|---|---|---|
| `screener/lookup.html` | Double-click it | Quick search of one stock: grade, which of the 8 standards it passes, price at which it would fail. Works on a phone too. |
| `screener/dashboard.html` | Double-click it | The full table of about 3,000 stocks with filters, plus the notes on method and data sources. |
| Multi-Check (`multicheck`) | Run `multicheck\Start Multi-Check.bat`, then open http://127.0.0.1:8765 | Compare one ticker across 6 Shariah websites, SPUS and our own screen side by side. |

## Reading the screener pages
- **Grade A to D:** A passes AAOIFI (the strictest). B fails AAOIFI but passes MSCI and FTSE. C passes only DJIM, S&P or SC
  Malaysia. D passes only Indonesia's DSN-MUI standard or none.
- **Eligible:** passes all 3 market-cap standards (AAOIFI, DJIM, S&P). **Strong:** eligible and also passes all 3
  asset-based standards (MSCI, FTSE, SC). These are our own working definitions.
- **Stability:** *Stable* passes on both market-cap and asset bases with at least a 20% price cushion. *Price-dependent* can
  flip with the share price. *Fails* does not pass.
- **Fail price and cushion:** the share price at which AAOIFI debt would hit 30% of market cap, and how far away it is.
- **Purification %:** non-compliant income as a share of revenue, used to work out the amount to give away per dividend.
- **N/A:** the data was missing. It is never guessed.
- **Confidence:** High means SEC figures at the latest date and nothing missing. Lower levels mean older filings or
  substituted data. Treat those rows with extra care.
- The "built" date at the top shows how old the snapshot is. Prices move daily.

## Reading Multi-Check
- Green is halal or compliant, amber is doubtful, red is not halal, grey is not covered or could not be read.
- The result is cached for 12 hours. The links open each site's own page so you can read the reasoning.
- If a site shows "Not covered" for many stocks, its page layout probably changed.

## Updating what you see
Re-run `python screener\scripts\run_all.py` (see `INSTALL.md`), then refresh the browser tab. The pages are rebuilt files, so
nothing updates until you re-run.
