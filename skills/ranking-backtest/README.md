# ranking-backtest

**What it does:** checks whether the ranking would have worked in the past. At every month-end since
January 2015 it rebuilds the exact same model with only the data known at that date, then measures
which stocks actually beat SPY over the following 12 months.

**Why it matters:** the assignment asks for an answer that can be checked against data. This skill is
that check, and it reports bad news as clearly as good news.

**Key metrics:** hit rate of the top decile vs the base rate (lift), top-minus-bottom decile spread,
rank IC, top decile vs SPY and vs RSP (equal-weight S&P 500), year-by-year table, and four
pre-registered variants (A full, B fundamentals only, C technical only, D no macro overlay).

**Biases handled:** no look-ahead (SEC figures only after filing; checked by the script); future index
additions removed (only members already in the index at each date). Residual bias: companies removed
from the index since then are missing.

**Outputs:** `backtest_summary.json`, `backtest_monthly.csv`, `backtest_yearly.csv`,
`backtest_factor_ic.csv`. Cached by data commit + code version (load ~1 s, recompute ~25 s).

**Run alone:** `python scripts/run_backtest.py --run runs/<date> [--force]`.

**Results (Dec 2026 run, 132 month-ends, Jan 2015 - Dec 2025 formations, weights never tuned):**

| Variant | Hit top | Base rate | Lift (t NW) | Spread D10-D1 (t NW) | IC | Top vs SPY | Top vs RSP |
|---|---|---|---|---|---|---|---|
| A full | 43.7% | 46.2% | -2.5 pts (-1.6) | -7.4%/yr (-2.7) | -0.03 | -2.5% | +0.3% |
| B fundamentals | 45.9% | 46.1% | -0.2 pt (-0.1) | -2.9%/yr (-2.4) | -0.01 | -0.1% | +2.7% |
| C technical | 44.8% | 46.0% | -1.1 pts (-0.5) | -7.3%/yr (-1.9) | -0.02 | -1.7% | +1.2% |
| D no macro | 43.6% | 46.2% | -2.6 pts (-1.5) | -6.5%/yr (-2.4) | -0.02 | -2.3% | +0.5% |

**Honest reading:** the pre-registered model shows no reliable edge over 2015-2025. Single-factor
diagnostics show the drag comes mainly from low volatility (high-volatility stocks led in 2020-25) and
momentum; value factors were negative in 2015-19 and positive in 2020-25. The first version of the
backtest was even worse (spread -16%/yr) because future index additions (e.g. Tesla, Moderna in the
Dec 2019 bottom decile) were wrongly included; fixing it halved the gap.
