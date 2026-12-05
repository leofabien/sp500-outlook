---
name: sp500-future-perf
description: Runs the full sp500-future-perf workflow for a portfolio manager - ranks all S&P 500 stocks vs SPY for the next 12 months (point-in-time fundamentals, technical factors, FRED macro context), backtests the ranking on the historical index membership, optionally adds a sourced sector-news brief, verifies every output and publishes a dashboard, an Excel workbook and a PM memo. Use it when the user types /sp500-future-perf (optionally with a date) or asks which S&P 500 stocks may outperform or underperform SPY next year.
argument-hint: "[YYYY-MM-DD | latest] [--with-news]"
---

Run the full sp500-future-perf workflow for a portfolio manager and deliver verified outputs.

**Input:** `$ARGUMENTS` = analysis date (empty or `latest` = latest close; a past `YYYY-MM-DD` runs
the model "as of" that day, with news and live MCP checks skipped) and optionally `--with-news`
(latest mode only) to add the sector news brief. Without `--with-news` the news step is skipped and
the deliverables say "News brief not requested".

**Rules for the whole run**
- Every number comes from a script output file. Never estimate, round by hand or retype a figure.
- Skills pass files, not numbers: all outputs live in `runs/<as_of>/` in the user's working folder.
- If a script prints `GATE FAILED`, stop and explain the reason (except where noted below).
- Say "top-ranked (decile 10) / bottom-ranked (decile 1)"; "expected outperformer" only if the backtest
  12-month IC has t >= 2 (the deliverables apply this). Never "buy" or "sell". Keep the disclaimer.
- Keep narration short: one line per step (what was done, the key number, PASS / WARN / FAIL).

**Setup (once):** `PLUGIN` = this plugin's root folder (`${CLAUDE_PLUGIN_ROOT}`; if empty, the folder
that contains `skills/market-data-prep/`). Make sure `pandas numpy pyarrow scipy openpyxl` are
installed (`pip install --break-system-packages ...` if needed). The FRED and Twelve Data
connectors must be connected.

**Workflow** (follow each skill's SKILL.md for the exact commands):

1. **market-data-prep** - `python $PLUGIN/skills/market-data-prep/scripts/prep_data.py --as-of <date> [--with-news]`,
   then the Twelve Data price cross-check (8 `get_time_series` calls, one symbol each) and
   `crosscheck_prices.py`. Read `as_of` from the printed line; use `runs/<as_of>` from here on.
2. **Only with `--with-news`: in parallel, start sector-news-brief research** as soon as step 4 has
   written `ranking.csv` (latest mode only); it must not delay steps 3-5.
3. **macro-stress-gauge** - 4 FRED MCP calls into `fred_mcp_latest.json` (latest mode), then `compute_stress.py`.
4. **stock-factor-ranking** - `rank_stocks.py`.
5. **ranking-backtest** - `run_backtest.py` (cached; a failure here does NOT stop the run: the
   deliverables will say "backtest unavailable").
6. **sector-news-brief** (only with `--with-news`) - finish: write `news_items.json`, run `build_brief.py` (a failure here does
   NOT stop the run).
7. **pm-deliverables** - `build_deliverables.py --run runs/<as_of>`.
8. **results-verifier** - `verify.py --run runs/<as_of>`.
9. **Publish:**
   - FAIL -> publish nothing; show the failing checks from `verification_report.md` and what to fix.
   - PASS / WARN -> `build_deliverables.py --run runs/<as_of> --finalize`, publish `dashboard.html`
     as an artifact (or send it as a file if no artifact tool), and send the Excel file and
     `pm_memo.md` as files.

**Final message (max 6 lines):** as-of date and data commit; verification status (+ warnings in one
line each); macro stress s (context only); the backtest universe line; the top 5 and bottom 5 names from `key_figures.json`; the backtest
reliability sentence from `key_figures.json`; the disclaimer.
