# stock-factor-ranking

**What it does:** gives every eligible S&P 500 stock one composite score from 12 factors, ranks them,
and splits them into deciles: decile 10 = expected outperformers vs SPY over the next 12 months,
decile 1 = expected underperformers. For each stock it lists the factors that helped or hurt most.

**Factors:** 70% fundamental (value, quality, growth from SEC filings, point-in-time) and 30%
technical (12-1 momentum, low volatility, trend vs 200-day average). Weights shift toward quality and
low volatility when macro stress rises (from macro-stress-gauge).

**Sector-neutral:** each factor is compared with the stock's own sector peers (z-score within GICS
sector), so the top decile is not a hidden bet on one sector. Banks and insurers skip leverage and
FCF yield and use ROA instead of gross profitability.

**Outputs:** `ranking.csv` (score, rank, decile, label, drivers), `factors.csv` (raw and standardized
values), `ranking_summary.json` (counts, top/bottom lists, sector mix, factor coverage).

**Run alone:** `python scripts/rank_stocks.py --run runs/<date>` (after market-data-prep and
macro-stress-gauge).

**First test (5 Dec 2026, s = 0):** 493 of 495 eligible stocks scored (XOM and SKYD lack enough
fundamentals), deciles of 49-50 names, median weight coverage 92.5%. Top and bottom deciles each span
10-11 sectors. Factor coverage: momentum / volatility / trend 100%, earnings yield 98%, ROE 93%,
gross profitability 70%, leverage 67%, FCF yield 60% (missing factors are excluded and the weights
renormalized). Historical runs work too (413 stocks scored at Jan 2015, 461 at Mar 2020, ~0.1 s per date).
