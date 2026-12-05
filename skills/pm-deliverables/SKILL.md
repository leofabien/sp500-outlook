---
name: pm-deliverables
description: Builds the portfolio-manager outputs of the sp500-future-perf workflow from the computed files - key_figures.json (single source of truth for every figure), an interactive HTML dashboard published as an artifact, an Excel workbook with the full ranking, factors, backtest and news, and a PM memo with the sector-news box - then finalizes them with the verification status. Use it as step 6 of /sp500-future-perf (and again with --finalize after results-verifier), or when the user asks for the dashboard, the spreadsheet or the memo.
---

# pm-deliverables

Step 6 of `/sp500-future-perf`. Every figure in the deliverables is written by code from
`key_figures.json`; never type or retype a number into the memo or the dashboard yourself.
Say "top-ranked / bottom-ranked"; the script writes "expected outperformer / underperformer" only when the backtest 12-month IC has t >= 2. Never "buy" or "sell". Keep the disclaimer.

## Steps

1. **Build (before verification):**
   ```
   python <this skill's folder>/scripts/build_deliverables.py --run runs/<as_of>
   ```
   Writes `key_figures.json`, `sp500_future_perf_<as_of>.xlsx`, `pm_memo.md`, `dashboard.html`
   (status "Verification pending"). Inputs it uses when present: data_manifest, macro_stress,
   ranking + factors, backtest outputs, news_brief. A missing backtest or news brief is shown as
   unavailable, never invented.

2. **Run results-verifier** (next skill).

3. **Finalize (after verification):**
   ```
   python <this skill's folder>/scripts/build_deliverables.py --run runs/<as_of> --finalize
   ```
   Adds the PASS / WARN / FAIL badge and any verification notes to the dashboard, the memo, the
   Excel file and `key_figures.json`.

4. **Deliver according to the verification status:**
   - **FAIL:** publish nothing. Tell the user which checks failed (from `verification_report.md`).
   - **PASS or WARN:** publish `dashboard.html` as an artifact if an artifact tool is available
     (title: "S&P 500 12-month outlook vs SPY - <as_of>"); otherwise send it as a file. Send the
     Excel file and `pm_memo.md` as files. With WARN, state the warnings in one line.

5. **Close with 3-4 lines**: as-of date, verification status, the reliability sentence from
   `key_figures.json` (backtest), and where the full lists are (Excel). Do not restate the tables.

## What is in each deliverable
- **Dashboard** (self-contained HTML, Chart.js embedded so it works offline, light/dark mode):
  KPI tiles, the reliability callout, top and bottom deciles with drivers, sector mix chart (+ table),
  macro stress history, backtest by year, single-factor ICs, the 1/3/12-month horizons, v1.0 vs v1.1 side by side, the 4 variants, the sector news box,
  method and caveats.
- **Excel**: About, Ranking (all stocks), Top decile, Bottom decile, Factors (raw + z), Backtest
  summary, Backtest by year, Macro, Macro history, Sector news, Verification.
- **Memo**: bottom line, top/bottom 15 tables, backtest table, the "Brief note to take into account"
  sector-news box (labeled qualitative, not backtested), caveats, verification notes, data sources.
