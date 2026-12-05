---
name: sector-news-brief
description: Builds a sourced, dated brief of the last 30 days of sector news for the 11 GICS sectors (web search plus Twelve Data company news via MCP), tags each item's likely impact on the sector's 12-month outlook, and validates every item before use. Context only - it never changes any score or rank. Use it in parallel with steps 2-4 of /sp500-future-perf, or when the user asks what recent news matters for a sector or for the model's top and bottom names.
---

# sector-news-brief

Runs in parallel with macro-stress-gauge / stock-factor-ranking / ranking-backtest in
`/sp500-future-perf` (it needs `ranking.csv` for step 1; if the ranking is not ready yet, run step 1
as soon as it is). Skipped in historical runs (no point-in-time news archive).

This is the only skill that uses judgment. Keep it honest: real articles only, dates checked,
your own words for rationales, no buy/sell language. Its output is labeled
"Qualitative context - model judgment, not backtested" and never feeds the score.

## Steps

1. **Prepare the request:**
   ```
   python <this skill's folder>/scripts/prepare_news_request.py --run runs/<as_of>
   ```
   `news_request.json` gives the 30-day window, and per sector the 2 largest companies, the top- and
   bottom-decile names and a suggested search query.

2. **Research each of the 11 sectors.**
   - Web search (standard mode) with the suggested query; run the searches in parallel. If a sector
     has fewer than 2 usable items, run one more search with a different angle.
   - Twelve Data `get_company_news` for the largest company of each sector
     (`start_date` = window start, `outputsize` = 3). The free plan allows ~8 calls per minute:
     send at most 8, then the rest.
   - Keep only items whose publication date is shown and falls inside the window. Prefer policy,
     regulation, pricing and demand news that affects the whole sector over single-company PR,
     law-firm "investor alerts" or sponsored commentary. Maximum 4 items per sector.

3. **Write `runs/<as_of>/news_items.json`** as `{"items": [...]}`, one object per item:
   `sector` (exactly as in the request), `headline` (as published, short), `source`, `date`
   (YYYY-MM-DD), `url` (https) or `twelve_data_id` (the press-release id), `impact`
   (-1 / 0 / +1 for the sector's 12-month outlook), `rationale` (one sentence, your own words),
   `tickers` (S&P 500 tickers mentioned, may be empty).

4. **Validate and build the brief:**
   ```
   python <this skill's folder>/scripts/build_brief.py --run runs/<as_of>
   ```
   Items with a missing field, a date outside the window, no evidence link/id or an invalid impact are
   rejected and listed, never silently fixed. A sector with fewer than 2 valid items is shown as
   "insufficient evidence". Output: `news_brief.json` (per sector: tone, items, flagged ranked names).

5. **Report in 2-3 lines:** items accepted / rejected, sectors with a clear tone, and any top- or
   bottom-decile names mentioned in the news (`flagged_ranked_names`). Never suggest changing a rank
   because of news.
