# Decision log - v1.1 (written 5 Dec 2026, 16:40 ET, before rerunning the backtest)

Context: v1.0 (pre-registered) showed no reliable edge over 2015-2025 (results archived unchanged in
`docs/results/v1.0/`). Léo reviewed the plugin and proposed changes (file "modifications-sp500-future-perf").
**Honesty note:** these changes are decided after seeing v1.0 results, including single-factor ICs. v1.1
is therefore partly in-sample. Both versions are reported side by side; v1.0 numbers are never replaced.

## Decisions (D23-D33)

**D23 - Bug fix: balance-sheet financials get their own peer group.** Since the 2023 GICS reform the
Financials sector mixes banks/insurers (whose `gross_profitability` slot holds ROA) with payment
networks and exchanges (true gross profitability). Z-scores are now computed within peer groups =
GICS sector, with balance-sheet financials as a separate group. `accruals` is also excluded for
balance-sheet financials (bank operating cash flow has no economic meaning), like leverage and FCF yield.

**D24 - Historical S&P 500 membership (time-boxed to 2 hours).** Rebuild membership at each date by
walking the Wikipedia change log backwards; add removed names' prices (yfinance) and SEC fundamentals
when available; a stock removed during its forward window keeps its last available price (cash
proceeds). Coverage of removed names is measured and published. If coverage is too low or the 2-hour
cap is reached, keep the v1.0 filter (`date_added <= t`) and document the residual bias.

**D25 - Multi-horizon diagnostics.** Rank IC and top-bottom spread vs RSP also at 1 and 3 months
(Newey-West lags 0 and 2), in addition to 12 months (lag 11). Diagnostic only: the product stays a
12-month ranking; the horizon is not changed after seeing results.

**D26 - Headline metrics.** Rank IC (t NW), top-minus-bottom spread and top decile vs RSP lead the
reliability sentence; hit rate vs SPY stays in the tables, explained as "model effect + size effect".
Hit rate, base rate and lift vs RSP are added.

**D27 - New factor: earnings surprise (growth block).** Latest quarter net income minus the same
quarter one year earlier, divided by total assets, point-in-time from SEC (Bernard & Thomas 1989,
post-earnings-announcement drift). It joins the growth block, whose weight is unchanged (15% / 10%),
now split over 3 factors. Expected to be correlated with change in ROA; the correlation is reported.

**D28 - trend_200d kept.** Rule written before the test: remove if Spearman correlation with 12-1
momentum on `factors.csv` > 0.6. Result: 0.46 on 4 Dec 2026 -> kept (historical average 0.60, at the
threshold, reported for transparency). Weights unchanged.

**D29 - Macro overlay decision rule.** If variant A (macro) does not beat variant D (no macro) by at
least 1 pt/yr of top-bottom spread AND 0.01 of rank IC, the macro overlay is removed from the score
and kept as a context indicator ("Macro regime") in the dashboard (the FRED MCP check stays).
Transparency: v1.0 already showed A below D, so this rule is not a genuine pre-registration.

**D30 - Sector news brief optional.** Runs only with `--with-news` (it changes no score and is the
slowest step). The demo will use `--with-news`.

**D31 - Labels.** "Expected outperformer / underperformer" -> "Top-ranked (decile 10)" / "Bottom-ranked
(decile 1)" / "Middle". "Expected outperformer" may be used only if the 12-month rank IC t-stat >= 2.

**D32 - Analyst revisions not implemented** (no point-in-time history; free-plan availability doubtful;
too slow for the demo).

**D33 - Robustness fixes, version 1.1.0.** `--cache` argument in verify.py; "current GICS sectors
applied to past dates" caveat; README section on data-repo dependency and `--sha` reproduction;
backtest cache key includes every model file.
