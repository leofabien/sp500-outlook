# sp500-future-perf

Claude plugin built by **Team 3 – Intro to Fintech and Analytical Finance (John Carroll University)**
for Presentation 2, "Building an AI Finance Tool".

**Question:** which S&P 500 stocks will outperform and underperform SPY over the next 12 months?
**User:** a portfolio manager.

`/sp500-future-perf [date]` runs seven skills: market-data-prep, macro-stress-gauge,
stock-factor-ranking, ranking-backtest, sector-news-brief, pm-deliverables, results-verifier.
Each skill folder has a `SKILL.md` (instructions for Claude) and a `README.md` (for humans).

Data comes from [leofabien/sp500-data](https://github.com/leofabien/sp500-data) (GitHub Actions:
Wikipedia, Yahoo Finance, SEC EDGAR) and from the FRED and Twelve Data MCP connectors.
No API key is stored anywhere in this repository.

Not investment advice: the tool presents rankings, evidence and trade-offs, never buy/sell calls.

Status: all 7 skills built and tested; plugin packaging in progress.
