# pm-deliverables

**What it does:** turns the computed files into what a portfolio manager keeps:
- `key_figures.json`: the single source of truth; every number in the other outputs comes from it.
- `dashboard.html`: interactive dashboard (published as a Claude artifact).
- `sp500_future_perf_<date>.xlsx`: full ranking, all factor values, backtest by year, macro, news.
- `pm_memo.md`: one-page memo with the "Brief note to take into account" sector-news box.

**Honesty built in:** the memo and dashboard print a reliability sentence chosen by code from the
backtest (significant edge / right direction but not significant / no reliable edge). With the Dec
2026 results it says the model did not show a reliable edge and should be read as a structured screen.

**Two passes:** build before verification ("Verification pending"), then `--finalize` after
results-verifier to stamp PASS / WARN / FAIL. On FAIL nothing is published.

**Offline-safe:** Chart.js 4.4.1 (MIT license, see `assets/CHARTJS_LICENSE.md`) is embedded in the
page, so the dashboard renders without internet access.

**Run alone:** `python scripts/build_deliverables.py --run runs/<date> [--finalize]`.

**First test (5 Dec 2026):** 4 files built in ~3 s; dashboard rendered headless in light and dark
mode with no console error; Excel has 10 sheets (11 after --finalize); memo lists the top/bottom 15 with drivers, the
4-variant backtest table and 10 validated news items.
