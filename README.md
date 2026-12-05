# sp500-future-perf

Claude plugin built by **Team 3 – Intro to Fintech and Analytical Finance (EC3370/FN3370), John Carroll
University** for Presentation 2, "Building an AI Finance Tool (Agent)".

**Question:** which S&P 500 stocks will outperform and underperform SPY over the next 12 months?
**User:** a portfolio manager. **Definition:** outperform = 12-month forward total return above SPY's.

## Run it
```
/sp500-future-perf            # latest close
/sp500-future-perf 2025-12-01 # "as of" a past date (news and live checks skipped)
/sp500-future-perf latest --with-news # add the sector news brief
```
Outputs (in `runs/<date>/`): dashboard (published as an artifact), Excel workbook, PM memo,
verification report. Nothing is published if verification fails.

## Architecture
| Step | Skill | What it does |
|---|---|---|
| 1 | `market-data-prep` | Pinned GitHub data snapshot, point-in-time SEC fundamentals, Twelve Data price cross-check |
| 2 | `macro-stress-gauge` | FRED curve / credit / Sahm signals -> stress score s -> factor weights (live FRED MCP check) |
| 3 | `stock-factor-ranking` | 13 factors, peer-group z-scores, composite, deciles, per-stock drivers |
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

## Results (run of 4 Dec 2026): v1.0 and v1.1 side by side

Full model A, 12-month horizon, month-end formations Jan 2015 - Nov 2025, t-stats Newey-West (11 lags).
v1.0 is the pre-registered model and its numbers are never replaced (archived in `docs/results/v1.0/`).

| | v1.0 (pre-registered) | v1.1 model on v1.0 universe | v1.1 |
|---|---|---|---|
| Backtest universe | current members already in the index | same | index members at each date (Wikipedia change log; 90 of 247 removed companies recovered, ~41 per date) |
| Rank IC (t) | -0.027 (-1.1) | -0.028 (-1.3) | +0.012 (+0.5) |
| Spread top - bottom decile (t) | -7.4%/yr (-2.7) | -7.0%/yr (-2.5) | -2.9%/yr (-0.9) |
| Top decile vs RSP | +0.3%/yr | +0.3%/yr | -0.7%/yr |
| Top decile vs SPY | -2.5%/yr | -2.6%/yr | -3.6%/yr |

Reading: the v1.1 model changes alone (peer groups for financials, earnings surprise, macro as context
only) barely move the results; almost all of the change comes from the survivorship-corrected
universe. Neither version shows a reliable edge, so the tool labels the deciles "top-ranked /
bottom-ranked" and presents the ranking as a structured screen, not a forecast. 1/3/12-month ICs are all
near zero (t 0.2 / 0.3 / 0.5). The macro overlay failed its pre-set rule (it cost 0.6 pt/yr of spread
and 0.005 of IC), so the stress score is now shown as context only. Today's ranking: 492 of 495
eligible stocks scored, verification PASS (29/29). Decisions: `docs/decision-log-v1.1.md`.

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
