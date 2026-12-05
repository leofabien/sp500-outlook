# macro-stress-gauge

**What it does:** reads three classic US recession warning signals from FRED and turns them into
one stress score s between 0 (calm) and 1 (all three signals flashing). The score shifts the model's
factor weights from "normal" toward "defensive".

| Signal | FRED series | Flashes when |
|---|---|---|
| Inverted yield curve | `T10Y3M` | 10-year minus 3-month Treasury < 0 (21-day average) |
| Credit stress | `BAA10Y` | Baa spread > its 3-year mean + 1 standard deviation |
| Labor market | `SAHMREALTIME` | Real-time Sahm rule >= 0.5 |

**Why:** momentum strategies crash at market turning points and quality / low-volatility stocks
hold up better in downturns, so the model leans defensive when stress rises (weights are fixed in
advance, never tuned on backtest results).

**Data:** full history from our GitHub data repo (FRED official API, refreshed nightly) and a live
check of the 12-13 latest monthly values through the **FRED MCP connector**. The run stops if the two
disagree or if a series is stale.

**Outputs:** `macro_stress.json` (today's signals, s, weights), `macro_stress_history.csv` (month-end
history since 2014 for the backtest), `macro_series.csv`.

**Run alone:** fetch the 4 series via the FRED MCP into `fred_mcp_latest.json`, then
`python scripts/compute_stress.py --run runs/<date>`.

**First test (5 Dec 2026):** s = 0 (curve +0.68 pp, Baa spread 1.55 vs threshold 1.75, Sahm 0.00 for
Oct 2026) -> normal weights. MCP vs GitHub history: max gap 0.005 pp over 12 months for every series.
History check: the gauge flags the 2015-16 credit stress, the 2019 and 2022-25 curve inversions,
COVID in 2020 (s = 2/3 from May 2020) and the Sahm rule trigger of Aug-Oct 2024 (s = 2/3).
