# sector-news-brief

**What it does:** collects the last 30 days of news for each of the 11 GICS sectors (web search plus
company press releases from the **Twelve Data MCP connector**), tags each item -1 / 0 / +1 for the
sector's 12-month outlook with a one-line rationale, and builds the "Brief note to take into account"
box of the PM memo.

**What it does not do:** it never changes a score or a rank. News cannot be backtested (no free
point-in-time news archive) and the impact tag is a judgment, so it stays clearly separated from the
quantitative model and is labeled "Qualitative context - model judgment, not backtested".

**Safeguards:** every item needs a source, a publication date inside the 30-day window and an https
link or a Twelve Data press-release id. Invalid items are rejected and listed by `build_brief.py`. A
sector with fewer than 2 valid items is reported as "insufficient evidence". News that mentions a top-
or bottom-decile stock is flagged for the PM.

**Outputs:** `news_request.json`, `news_items.json`, `news_brief.json`.

**Run alone:** `python scripts/prepare_news_request.py --run runs/<date>`, research, write
`news_items.json`, then `python scripts/build_brief.py --run runs/<date>`.

**First test (5 Dec 2026, partial: 6 sectors searched):** 10 items accepted, 1 deliberately invalid
item rejected (dated 2025, outside the window). Information Technology negative (new AI-chip export
licensing rule of 19 Nov 2026), Financials positive (bank capital rules being eased), Energy mixed
(Brent rebound vs a weak November), Health Care -1 (second round of Medicare price cuts, GILD and LLY
mentioned). Twelve Data press releases have no web link; they are cited by their release id.
