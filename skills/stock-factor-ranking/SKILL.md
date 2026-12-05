---
name: stock-factor-ranking
description: Scores and ranks every eligible S&P 500 stock for the sp500-future-perf workflow with 13 point-in-time factors (value, quality, growth, momentum, low volatility, trend), peer-group z-scores (sector, with banks and insurers as their own group) and today's weights, then assigns deciles (decile 10 = top-ranked, decile 1 = bottom-ranked vs SPY) and explains each stock's score factor by factor. Use it as step 3 of /sp500-future-perf, or when the user asks for the model's ranking, the top or bottom stocks, or why a given stock ranks where it does.
---

# stock-factor-ranking

Step 3 of `/sp500-future-perf`. Needs the outputs of market-data-prep and macro-stress-gauge in
`runs/<as_of>/`. All numbers come from code; never estimate a score or a ratio in text.

## Steps

1. **Rank the universe:**
   ```
   python <this skill's folder>/scripts/rank_stocks.py --run runs/<as_of>
   ```
   Writes `factors.csv` (raw factor values and peer-group z-scores, with a `peer_group` column), `ranking.csv` (composite score,
   rank, decile, label, block scores, top positive / negative drivers) and `ranking_summary.json`.
   If it prints `GATE FAILED` (fewer than 90% of eligible stocks scored, incomplete deciles, or a
   macro file from another date), stop and report the reason.

2. **Report in 4-5 lines**, reading only `ranking_summary.json` and `ranking.csv`: number scored,
   weights used, the 10 highest and 10 lowest ranked names, and the sector mix of the top and bottom
   deciles (it should be spread across sectors: factors are compared within peer groups).

3. **When asked why a stock ranks where it does**, read its row in `ranking.csv` (drivers and
   `contrib_*` columns) and `factors.csv` (raw values), and explain using those numbers only.
   Use "top-ranked (decile 10) / bottom-ranked (decile 1)"; say "expected outperformer" only if the backtest 12-month IC has t >= 2. Never "buy" or "sell".

## Method (explain if asked)
| Block (normal weight) | Factors (higher = better unless marked) |
|---|---|
| Value 25% | earnings yield, FCF yield, book-to-market |
| Quality 30% | ROE, gross profitability (ROA for banks/insurers), leverage (lower = better), accruals (lower = better) |
| Growth 15% | TTM revenue growth, change in ROA vs one year earlier, earnings surprise (latest quarter's net income minus the same quarter a year earlier, over assets; Bernard & Thomas 1989) |
| Momentum 15% | total return from 12 months to 1 month ago |
| Low volatility 10% | 12-month volatility of daily returns (lower = better) |
| Trend 5% | price vs its 200-day average |

1. Raw factors use only data known at the date (SEC figures after their filing date, prices up to the date).
2. Each factor is winsorized at the 2.5th / 97.5th percentiles, z-scored **within its peer group** (GICS sector; balance-sheet financials apart),
   capped at +/-3 and signed so that higher = better.
3. A block's weight is split equally among its factors; the composite is the weighted average of the
   factors available for that stock (weights renormalized). Stocks with < 60% of the weight
   available are "Not scored".
4. Banks, insurers and similar form their own peer group ("<sector> (balance-sheet)"); they use ROA in
   the gross-profitability slot, and leverage, FCF yield and accruals are excluded (not meaningful for
   balance-sheet businesses); the excluded weight is redistributed inside the block.
5. Weights come from macro-stress-gauge (`weights_applied`). Since v1.1 the macro overlay is context only
   (rule D29: the backtest did not support it), so these are the normal weights.
6. Decile 10 = top-ranked, decile 1 = bottom-ranked (~50 names each).

The same code (`lib/sp500fp/factors.py`) is used by ranking-backtest, so what is tested is exactly
what is presented today.
