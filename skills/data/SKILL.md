---
name: data
description: Downloads and prepares all S&P 500 inputs for the sp500-outlook workflow - the pinned GitHub data snapshot (Wikipedia constituents, Yahoo Finance prices, SEC EDGAR fundamentals), point-in-time trailing-twelve-month fundamentals, and a live Twelve Data price cross-check. Use it as step 1 of /sp500-outlook, or when the user asks to load, refresh, or check the S&P 500 price and fundamentals data.
---

# data

Step 1 of `/sp500-outlook`. Every number used later must come from the files this skill writes.
Never type or estimate a price or an accounting figure yourself.

## Inputs
- `as_of`: `latest` (default) or a past date `YYYY-MM-DD`.
- Data repo: `github.com/leofabien/sp500-data` (refreshed every weekday by GitHub Actions).
- Twelve Data MCP connector (price cross-check).

## Steps

1. **Check Python packages** (once per session): `pandas`, `numpy`, `pyarrow`.
   If one is missing: `pip install --break-system-packages pandas numpy pyarrow`.

2. **Prepare the data.** From the user's working folder run:
   ```
   python <this skill's folder>/scripts/prep_data.py --as-of <as_of>
   ```
   The script pins the latest commit of the data repo (or `--sha <commit>` to reproduce an older run),
   downloads it into `cache/<sha>/`, and writes to `runs/<as_of>/`:
   `universe.csv`, `prices_tr.parquet`, `prices_raw.parquet`, `fundamentals_pit.parquet`,
   `crosscheck_request.json`, `data_manifest.json`.
   If it prints `GATE FAILED`, stop the workflow and tell the user the exact reason.

3. **Cross-check prices with Twelve Data.** Read `runs/<as_of>/crosscheck_request.json`.
   For each ticker in `tickers`, call the Twelve Data tool `get_time_series` with
   `symbol=<ticker>`, `interval=1day` and, to land on the right day, `start_date=<date>` and
   `end_date=<date + 1 day>` (or `outputsize=2` when `date` is the latest close).
   One symbol per call (batch requests are refused). Take the `close` of the row dated `date`.
   Write `runs/<as_of>/twelve_data_quotes.json` as `{"TICKER": close, ...}` using the numbers exactly
   as returned. If Twelve Data is unavailable, skip this file and say so.

4. **Score the cross-check:**
   ```
   python <this skill's folder>/scripts/crosscheck_prices.py --run runs/<as_of>
   ```
   Gate: median absolute difference must be <= 1%; tickers above 2% are flagged.

5. **Report in 3-4 lines**, reading only `data_manifest.json`: as-of date, data commit (first 7
   characters), companies / eligible, coverage, price cross-check result, and any missing or
   ineligible tickers.

## What the data rules guarantee (explain if asked)
- **Point-in-time:** a SEC figure becomes usable on the first business day after its filing date;
  the first-reported value is kept (later restatements are ignored).
- **TTM:** fiscal-year value at year ends, otherwise the sum of the last four quarters; a quarter that is
  not reported directly is derived from cumulative periods with the same start (Q4 = FY - 9M, Q3 = 9M - H1,
  Q2 = H1 - Q1, and stub years after a merger or fiscal-year change).
- **Staleness:** a figure whose period ended more than 18 months before `as_of` is not used.
- **Market cap** = shares known at the date x raw (split-undone) price at the date.
- **Universe:** current S&P 500 members, one share class per company (GOOGL, FOXA, NWSA), for
  today's ranking. For the backtest it also writes `universe_full.csv` (current + companies removed
  since 2015 that have prices and SEC data and pass the ticker-reuse guard) and
  `constituent_changes.csv` (Wikipedia change log); coverage is in `data_manifest.json`
  (`removed_coverage`), always mention it.
- **`--with-news`:** records `news_requested = true` so the verifier expects a news brief.
- **Financials flag:** banks, insurers, asset managers and consumer finance get `is_financial = True`
  (some factors are not meaningful for them).
