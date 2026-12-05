---
name: stock-factor-ranking
description: Scores and ranks every eligible S&P 500 stock for the sp500-future-perf workflow with 12 point-in-time factors (value, quality, growth, momentum, low volatility, trend), sector-neutral z-scores and the macro-adjusted weights, then assigns deciles (top = expected outperformers vs SPY, bottom = expected underperformers) and explains each stock's score factor by factor. Use it as step 3 of /sp500-future-perf, or when the user asks for the model's ranking, the top or bottom stocks, or why a given stock ranks where it does.
---

# stock-factor-ranking

Step 3 of `/sp500-future-perf`. Needs the outputs of market-data-prep and macro-stress-gauge in
`runs/<as_of>/`. All numbers come from code; never estimate a score or a ratio in text.

## Steps

1. **Rank the universe:**
   ```
   python <this skill's folder>/scripts/rank_stocks.py --run runs/<as_of>
   ```
   Writes `factors.csv` (raw factor values and sector z-scores), `ranking.csv` (composite score,
   rank, decile, label, block scores, top positive / negative drivers) and `ranking_summary.json`.
   If it prints `GATE FAILED` (fewer than 90% of eligible stocks scored, incomplete deciles, or a
   macro file from another date), stop and report the reason.

2. **Report in 4-5 lines**, reading only `ranking_summary.json` and `ranking.csv`: number scored,
   weights used, the 10 highest and 10 lowest ranked names, and the sector mix of the top and bottom
   deciles (it should be spread across sectors: the ranking is sector-neutral).

3. **When asked why a stock ranks where it does**, read its row in `ranking.csv` (drivers and
   `contrib_*` columns) and `factors.csv` (raw values), and explain using those numbers only.
   Use "expected outperformer / underperformer", never "buy" or "sell".

## Method (explain if asked)
| Block (normal weight) | Factors (higher = better unless marked) |
|---|---|
| Value 25% | earnings yield, FCF yield, book-to-market |
| Quality 30% | ROE, gross profitability (ROA for banks/insurers), leverage (lower = better), accruals (lower = better) |
| Growth 15% | TTM revenue growth, change in ROA vs one year earlier |
| Momentum 15% | total return from 12 months to 1 month ago |
| Low volatility 10% | 12-month volatility of daily returns (lower = better) |
| Trend 5% | price vs its 200-day average |

1. Raw factors use only data known at the date (SEC figures after their filing date, prices up to the date).
2. Each factor is winsorized at the 2.5th / 97.5th percentiles, z-scored **within its GICS sector**,
   capped at +/-3 and signed so that higher = better.
3. A block's weight is split equally among its factors; the composite is the weighted average of the
   factors available for that stock (weights renormalized). Stocks with < 60% of the weight
   available are "Not scored".
4. Banks, insurers and similar: leverage and FCF yield are not meaningful and are excluded; their
   weight is redistributed inside the block.
5. Weights come from macro-stress-gauge: W(s) = (1 - s) x normal + s x stress (pre-registered).
6. Decile 10 = expected outperformers, decile 1 = expected underperformers (~50 names each).

The same code (`lib/sp500fp/factors.py`) is used by ranking-backtest, so what is tested is exactly
what is presented today.
