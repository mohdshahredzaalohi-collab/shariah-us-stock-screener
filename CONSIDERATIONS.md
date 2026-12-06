# Things to know before relying on this

## It is a screen, not a ruling
- Not a fatwa and not financial advice. Different scholars and index providers disagree on thresholds and on what counts
  as non-compliant income. Check your own scholar's view, especially for stocks near a threshold.
- Our thresholds were checked against official sources on 06/11/2026. AAOIFI Standard 21 is not freely published, and S&P's
  debt and cash limit may have been cut to 30%. Re-verify before you rely on a borderline result.
- Several business activities cannot be measured from filings (alcohol or gaming inside a hotel, pork in a restaurant,
  content in media, finance arms of carmakers). They show as review flags, not automatic fails.
- Our own results are our own calculation, not the official index results (SPUS, HLAL and so on).

## Data limits
- **Financial ratios come from the latest SEC filing**, which can be a quarter old. A big debt change since then is not seen.
- **Market-cap ratios move with the price.** A stock graded Stable today can fail after a fall. Use the fail price and
  cushion, and re-run often.
- **Foreign companies and ADRs** file differently with the SEC. They often have missing data (N/A) and no CIK.
- **New stocks** have no filings pulled until you run `run_all.py --full`.
- **Prices and market caps** come from the unofficial Nasdaq.com screener endpoint and yfinance. Both can change, throttle
  you, or be wrong for thinly traded names. Neither is a guaranteed source.
- Closed-end funds, ETFs, warrants, units and preferred shares are left out on purpose.

## Website cross-check (multicheck)
- Verdicts belong to each website. They are included for comparison only. Rights holders can ask for removal.
- If you scrape the sites yourself, read each site's terms of service and keep the built-in pauses. Do not run it in parallel.
- If a site redesigns its page, its reader in `multicheck/sources.py` stops working ("Not covered") and its pattern needs updating.
- Sites can disagree with each other and with our screen. Treat disagreement as a reason to look closer, not as an answer.
- The sweep checks only stocks our own 8 standards and SPUS do not already pass, so it is smaller than the full universe.

## Using it well
1. Re-run `run_all.py` weekly, and `--full` after each quarterly filing season.
2. Use the dashboard for the candidate list, `lookup.html` for one stock, Multi-Check as a second opinion.
3. Check the build date and the Confidence column before every decision.
4. Keep a purification record for any dividends from stocks with non-zero purification %.
5. Keep your own exclusion list. Set `SCREENER_EXTRA` to a private folder with a `shariah_exclude.json` if you want
   names banned regardless of the screen.
6. Be careful with leverage, shorting and options. A halal stock does not make every way of trading it halal.

## Contributing back
Found a wrong threshold, a broken site reader, or a better data source? Open an issue or pull request. Please include the
official source for any threshold change.
