# sp500-future-perf

Claude plugin built by **Team 3 – Intro to Fintech and Analytical Finance (EC3370/FN3370), John Carroll
University** for Presentation 2, "Building an AI Finance Tool (Agent)".

**Question:** which S&P 500 stocks will outperform and underperform SPY over the next 12 months?
**User:** a portfolio manager. **Definition:** outperform = 12-month forward total return above SPY's.

## Run it
```
/sp500-future-perf            # latest close
/sp500-future-perf 2025-12-01 # "as of" a past date (news and live checks skipped)
```
Outputs (in `runs/<date>/`): dashboard (published as an artifact), Excel workbook, PM memo,
verification report. Nothing is published if verification fails.

## Architecture
| Step | Skill | What it does |
|---|---|---|
| 1 | `market-data-prep` | Pinned GitHub data snapshot, point-in-time SEC fundamentals, Twelve Data price cross-check |
| 2 | `macro-stress-gauge` | FRED curve / credit / Sahm signals -> stress score s -> factor weights (live FRED MCP check) |
| 3 | `stock-factor-ranking` | 12 factors, sector-neutral z-scores, composite, deciles, per-stock drivers |
| 4 | `ranking-backtest` | Same model rebuilt at 132 month-ends since 2015, 4 pre-registered variants |
| 5 | `sector-news-brief` | Sourced, dated 30-day sector news (context only, never changes a score) |
| 6 | `pm-deliverables` | key_figures.json -> dashboard, Excel, memo |
| 7 | `results-verifier` | 28 independent PASS / WARN / FAIL checks before publishing |

The slash command is the orchestrator skill `skills/sp500-future-perf/` (invoked as `/sp500-future-perf`). Shared Python code is in `lib/sp500fp/`
(point-in-time fundamentals, factor model, pre-registered weights). Each skill folder has a
`SKILL.md` (instructions for Claude) and a `README.md` (for humans).

## Data and connectors
- **Data repo** [leofabien/sp500-data](https://github.com/leofabien/sp500-data): GitHub Actions
  fetch every weekday after the US close - Wikipedia (constituents), Yahoo Finance via yfinance
  (prices), SEC EDGAR XBRL companyfacts (fundamentals), FRED API (macro history).
- **FRED MCP connector**: live latest values; the run stops if the stored history disagrees.
- **Twelve Data MCP connector**: live price cross-check and company press releases.
- Free sources only. No API key is stored in this repository (the FRED key is a GitHub secret of
  the data repo).

## Results (run of 4 Dec 2026)
493 stocks ranked; macro stress s = 0. Backtest 2015-2025 (pre-registered weights, never tuned):
no reliable edge (top-decile hit rate 43.6% vs base rate 46.2%, spread -7.4%/yr); the
fundamentals-only variant's top decile beat the equal-weight S&P 500 by 2.7%/yr. The tool reports
this plainly and presents the ranking as a structured screen, not a forecast.

## Credits
- Chart.js 4.4.1 (MIT License) embedded in the dashboard (`skills/pm-deliverables/assets/`).
- Python libraries: pandas, NumPy, SciPy, pyarrow, openpyxl, requests, yfinance (data repo).
- Data: Wikipedia, Yahoo Finance, SEC EDGAR, Federal Reserve Bank of St. Louis (FRED), Twelve Data.
- Factor ideas from the academic literature: Fama & French (value), Novy-Marx (2013), Sloan (1996),
  Asness, Frazzini & Pedersen (Quality Minus Junk), Jegadeesh & Titman (1993), Ang et al. (2006),
  Daniel & Moskowitz (2016).
- Built with the help of Claude (Anthropic); every design choice is documented in the team's
  decision log and explained in each skill's README.

**Not investment advice.** The tool presents rankings, evidence and trade-offs, never buy/sell calls.
