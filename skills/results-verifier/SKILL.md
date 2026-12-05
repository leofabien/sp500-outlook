---
name: results-verifier
description: Independently verifies every output of the sp500-future-perf workflow before anything is published - data freshness, coverage and provenance, the Yahoo vs Twelve Data and SPY vs FRED S&P 500 cross-checks, a recomputation of the macro stress score and of sample composite scores, ranking integrity, sector neutrality, no look-ahead, backtest tie-outs, news validity, every memo figure traced to key_figures.json, dashboard data, disclaimer, no buy/sell wording and no secrets - and writes a PASS / WARN / FAIL report. Use it as step 7 of /sp500-future-perf, or whenever the user asks to check or audit the outputs.
---

# results-verifier

Step 7 of `/sp500-future-perf`, after pm-deliverables has built the files and before anything is
published. It re-computes what it checks from the files; it never calls the ranking or backtest code,
so a bug in a producer skill cannot hide itself.

## Steps

1. **Run the checks:**
   ```
   python <this skill's folder>/scripts/verify.py --run runs/<as_of>
   ```
   Writes `verification_report.json` and `verification_report.md` (one row per check: area,
   check, PASS / WARN / FAIL, detail). Overall = FAIL if any check fails, WARN if any warns.

2. **Act on the status:**
   - **FAIL:** do not publish. Show the failing rows of `verification_report.md` and explain in plain
     words what is wrong and which skill produced it. Do not "fix" outputs by hand; rerun the
     responsible skill after correcting the cause.
   - **WARN or PASS:** run `pm-deliverables --finalize`, then publish (see pm-deliverables).
     With WARN, list each warning in one short line in the final message.

3. Never edit the report, never downgrade a FAIL, never skip the verifier to save time.

## What is checked (28 checks)
| Area | Checks |
|---|---|
| Data | data commit recorded; price freshness (<= 4 days PASS, <= 7 WARN); coverage; Yahoo vs Twelve Data cross-check; fundamentals freshness; SPY total return includes dividends; SPY vs FRED S&P 500 price return (gap <= 0.5 pt PASS) |
| Macro | same run date; signals, s and weights recomputed from the inputs; FRED history vs FRED MCP |
| Ranking | ranks 1..N unique, deciles balanced, labels match; composite recomputed independently for ~30 stocks from stored z-scores and weights; sector neutrality; plausible market caps; no look-ahead (every SEC fact filed by the as-of date and usable only after its filing day) |
| Backtest | >= 100 formation dates; forward windows inside the data; spread = top - bottom and summary = mean of monthly; built on the same data commit |
| News | every item dated in the window with a link or Twelve Data id; sector coverage; labeled qualitative |
| Deliverables | key_figures.json = computed files; every number in the memo traceable; reliability line, ranked rows and backtest table re-read and compared figure by figure; dashboard data = key_figures.json; disclaimer in memo, dashboard and Excel; no buy/sell language |
| Security | no API key or token in the plugin files or the outputs |
