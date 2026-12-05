# Decision log - v1.1 (written 5 Dec 2026, 16:40 ET, before rerunning the backtest)

Context: v1.0 (pre-registered) showed no reliable edge over 2015-2025 (results archived unchanged in
`docs/results/v1.0/`). Léo reviewed the plugin and proposed changes (file "modifications-sp500-outlook").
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


## Results of the v1.1 rerun (5 Dec 2026, about 17:30 ET; data commit 4883896)

- **No. 2 historical membership (done inside the 2 h box):** the change log moved to the Wikipedia page
  "Historical components of the S&P 500" (table id `changes`, 414 changes since 1976). Rebuilt
  membership has 501-506 names at every date checked, so the log is complete enough for 2015-2026.
  247 companies were removed since 2015: 111 still have Yahoo prices, 90 pass the ticker-reuse guard
  (prices and SEC filings in the year before removal) and are used, about 41 per formation date
  (max 60). Universe at Jan 2015: 386 names vs 314 in v1.0.
- **Backtest A (12m):** IC +0.012 (t +0.5), spread -2.9%/yr (t -0.9), top vs RSP -0.7%/yr, top vs SPY
  -3.6%/yr, hit vs RSP 46.8% vs base 48.3%. Still no reliable edge.
- **Isolation run (v1.1 model on the v1.0 universe):** IC -0.028, spread -7.0%/yr: the model changes
  are roughly neutral; the improvement comes from correcting survivorship bias. Low volatility, the
  main drag in v1.0, now has a slightly positive single-factor IC (+0.031, t +0.8): in v1.0, the
  surviving names were the ones that had rallied, which penalized calm stocks.
- **Macro rule D29 applied:** macro-on minus macro-off = -0.6 pt/yr spread and -0.005 IC, below the
  thresholds, so `MACRO_IN_SCORE = False`: the stress score is context only and variant D now shows
  the model with the overlay switched on.
- **Labels D31:** 12m IC t = 0.5 < 2, so the deliverables say "Top-ranked / Bottom-ranked".
- **Earnings surprise D27:** coverage 99.4%; Spearman correlation with delta_roa 0.56 today; single-factor IC
  +0.000 (t 0.0). Kept (decided in advance), flagged as adding little.
- **Horizons D25:** IC 1m +0.002 (t 0.2), 3m +0.005 (t 0.3), 12m +0.012 (t 0.5): no horizon works better.
- **Verification:** PASS 29/0/0 on the full run with --with-news.

**D34 - Renaming (5 Dec 2026, Léo's request).** Plugin `sp500-future-perf` -> `sp500-outlook`, slash
command `/sp500-outlook`; skills renamed to short names: data, macro, ranking, track-record, news,
report, verify (orchestrator: sp500-outlook). The old independent "sp500-outlook" plugin must be
uninstalled before installing this one (same name). GitHub repo renamed to leofabien/sp500-outlook by Léo. Rerun after renaming:
same numbers, PASS 29/0/0.

**D35 - Data-handling fixes, version 1.1.1 (5 Dec 2026, Léo's request).** Three stocks were not scored on
4 Dec 2026 (coverage below 60%) because of data handling, not because of the model:
- *SKYD* (Skydance merger, Aug 2025): the successor's first "fiscal year" is a stub (8 Aug-31 Dec 2025), so
  the old rule Q4 = FY (350-380 days) - 9M could not build the missing quarter and no TTM existed.
  Rule now: any quarter not reported directly = a cumulative period (110-380 days) minus a shorter one with
  the same start (within 7 days) ending 80-100 days earlier (FY - 9M, 9M - H1, H1 - Q1, stub years);
  filed = the later of the two filings, and a reported quarter beats a derived one filed the same day.
  The tie-break also fixes a side effect of the old code: when a 10-K reported Q4 directly, an unstable
  sort could keep FY - 9M instead, mixing restated and first-reported figures (e.g. LII Q4 2025 net income
  162.1 M -> reported 142.5 M). Rule written before the rerun; weights and factors unchanged.
- *BKNG*: net income in its 10-K/10-Q is tagged `NetIncomeLossAvailableToCommonStockholdersBasic`
  (`NetIncomeLoss` only appears in proxy statements). Added as the last net-income alias; the data repo
  now downloads that concept.
- *XOM*: ExxonMobil moved to a new SEC registrant (CIK 2115436, first 10-Q for Q2 2026); its history stays
  under CIK 34088. The data repo now fetches predecessor CIKs (`PREDECESSOR_CIKS`) and lists tickers with
  less than 3 years of filings (`short_history_tickers`) so future cases are spotted.
- Report: the survivorship caveat now matches the universe the backtest used (historical membership,
  removed names included / total), instead of the v1.0 text.

Rerun on data commit 4883896 (before the data-repo refresh, so BKNG and XOM are still unscored there):
493/495 scored (SKYD now scored); backtest A 12m IC +0.011 (t +0.5), spread -3.0%/yr (t -1.0), top vs RSP
-0.7%/yr: unchanged conclusion, no reliable edge. Verification PASS 27/0/0 (without --with-news).
Rerun after the data-repo refresh (data commit e6930c7): 495/495 scored (XOM decile 6, BKNG decile 3,
SKYD decile 1); backtest A 12m IC +0.012 (t +0.6), spread -3.0%/yr (t -1.0), top vs RSP -0.8%/yr: still no
reliable edge. Verification PASS 27/0/0. `short_history_tickers` also lists BG, BLK, FERG and SW, which may
have predecessor CIKs too (to check before adding them; spin-offs and IPOs are expected in that list).

**D35 addendum - what the quarter fix changes beyond SKYD (checked 5 Dec 2026 evening, data commit e6930c7).**
Cash-flow items (operating cash flow, capex) are reported in 10-Qs only as year-to-date totals (3M, 6M,
9M), never as discrete Q2 and Q3. Under the old rule (discrete quarters + Q4 = FY - 9M) the TTM could
never be built from four quarters, so it fell back to the last fiscal year: on 4 Dec 2026 the CFO figure
was a median 338 days old (413 of 488 stocks over 200 days), while net income was 65 days old. FCF yield
used stale cash flow, and accruals (TTM NI - CFO) mixed two different periods. With v1.1.1 the CFO
figure is a median 65 days old (31 of 489 over 200 days). Effect today: FCF yield changed for 260 stocks,
accruals for 382, and 181 of 495 stocks changed decile (e.g. MPC #12 -> #2, CVS #22 -> #10). The backtest
barely moves. Isolation row redone with v1.1.1 (v1.1 model on the v1.0 universe): IC -0.027 (t -1.3),
spread -7.3%/yr (t -2.7), top vs RSP -0.1%/yr. Full run with --with-news: PASS 29/0/0.
