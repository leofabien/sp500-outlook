# stock-factor-ranking

**What it does:** gives every eligible S&P 500 stock one composite score from 13 factors, ranks them,
and splits them into deciles: decile 10 = top-ranked, decile 1 = bottom-ranked vs SPY over the next 12 months
(called "expected outperformers" only if the backtest IC is significant, which it is not today). For each stock it lists the factors that helped or hurt most.

**Factors:** 70% fundamental (value, quality, growth from SEC filings, point-in-time) and 30%
technical (12-1 momentum, low volatility, trend vs 200-day average). Since v1.1 the macro stress
score is context only (the backtest did not support moving the weights with it). v1.1 adds an
earnings-surprise factor in the growth block.

**Peer-group neutral:** each factor is compared with the stock's peers (z-score within GICS sector;
banks and insurers form their own group), so the top decile is not a hidden bet on one sector. Banks
and insurers skip leverage, FCF yield and accruals and use ROA instead of gross profitability.

**Outputs:** `ranking.csv` (score, rank, decile, label, drivers), `factors.csv` (raw and standardized
values), `ranking_summary.json` (counts, top/bottom lists, sector mix, factor coverage).

**Run alone:** `python scripts/rank_stocks.py --run runs/<date>` (after market-data-prep and
macro-stress-gauge).

**First test (5 Dec 2026, s = 0):** 493 of 495 eligible stocks scored (XOM and SKYD lack enough
fundamentals), deciles of 49-50 names, median weight coverage 92.5%. Top and bottom deciles each span
10-11 sectors. Factor coverage: momentum / volatility / trend 100%, earnings yield 98%, ROE 93%,
gross profitability 70%, leverage 67%, FCF yield 60% (missing factors are excluded and the weights
renormalized). Historical runs work too (413 stocks scored at Jan 2015, 461 at Mar 2020, ~0.1 s per date).
