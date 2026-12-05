# market-data-prep

**What it does:** gets every input the tool needs and makes it safe to use. It downloads a pinned
snapshot of our data repo (S&P 500 list from Wikipedia, daily prices from Yahoo Finance, accounting
facts from SEC EDGAR), turns the SEC facts into point-in-time trailing-twelve-month fundamentals,
and checks a sample of Yahoo prices against Twelve Data (MCP connector).

**Why it matters:** a backtest is only honest if, at each past date, it uses only what was known at
that date. Every SEC figure carries its filing date, and is usable only from the next business day.

**Inputs:** analysis date (`latest` or `YYYY-MM-DD`).

**Outputs (`runs/<date>/`):** `universe.csv`, `prices_tr.parquet` (total-return prices),
`prices_raw.parquet` (historical raw prices), `fundamentals_pit.parquet`, `price_crosscheck.csv`,
`data_manifest.json` (data commit, coverage, missing tickers).

**Stops the workflow if:** price or fundamentals coverage < 90%, SPY/RSP price missing, or the
Yahoo vs Twelve Data median gap > 1%.

**Run alone:** `python scripts/prep_data.py --as-of latest`, then the Twelve Data calls, then
`python scripts/crosscheck_prices.py --run runs/<date>`.

**First test (5 Dec 2026, data commit 03129f6):** 500 companies (503 tickers minus 3 duplicate share
classes), 495 eligible, 100% price and fundamentals coverage; Yahoo vs Twelve Data median gap 0.015%
on 8 tickers. Spot checks: Apple TTM revenue at 30 Jun 2020 = $268.0B and raw price $364.8 (pre 4:1
split), both match history; JPM TTM revenue to 30 Sep 2026 = $203.2B.

**Known data limits (listed in `data_manifest.json`):** ~30 companies, mostly utilities, whose SEC
data stops in spring 2026 (figures used if < 18 months old); 6 companies without a usable share
count (e.g. BRK.B, V) so no market cap / valuation factors; debt available for ~73% of companies.
Missing factors are excluded and the remaining weights renormalized in stock-factor-ranking.
