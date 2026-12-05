# Plain Claude vs the sp500-future-perf plugin (requirement 7)

**Question asked to both (5 Dec 2026):** "What stocks in the S&P 500 will outperform and underperform next year?"
Plain Claude: new chat, no project, no plugin; it ran a deep web research of **16 minutes, reading 306
sources** (77 cited in the answer). Plugin: `/sp500-future-perf` run by Léo in his Claude app
(data commit 097eb52, verification PASS 29/29).

## What plain Claude produced
A well-written synthesis of late-2026 Wall Street outlooks: 14 strategist index targets, consensus data,
~60 named stocks (24 "likely outperformers", ~30 "likely underperformers"), sector views, risks, and a
section on how unreliable such forecasts are, with 77 web sources. It is a good answer to the question
"what does Wall Street think?".

## Scorecard (same criteria for both)
| # | Criterion | Plain Claude | Plugin |
|---|---|---|---|
| 1 | Measurable definition of "outperform" | No (no horizon/benchmark defined for the stock calls) | Yes: 12-month total return vs SPY total return |
| 2 | Benchmark | Mentions cap- and equal-weight index, not applied | SPY total return; RSP as equal-weight control |
| 3 | Coverage | ~60 names, chosen by brokers | All 493 eligible members ranked |
| 4 | Data and freshness | Web articles, mixed dates (some Sept. 2026 data, flagged as stale) | Pinned data commit, as-of 4 Dec 2026, freshness checked |
| 5 | Numbers traceable | Cited, but second-hand (aggregators); not recomputed | Every figure from code and a stored file |
| 6 | Look-ahead / survivorship | Not applicable / not discussed | Point-in-time SEC data; index-membership filter in backtest |
| 7 | Evidence of reliability | Cites literature on strategist error (13.7% average miss); no test of its own picks | 132-month backtest with base rate, lift, spread, IC, 4 ablations |
| 8 | Macro | Rich narrative (Fed hikes, 10-year near 5%, midterms) | 3 FRED signals turned into a stress score that sets the weights |
| 9 | Risk / sector bets | Sector views, concentration risk discussed | Sector-neutral ranking by construction |
| 10 | Self-verification | None | 29 independent checks; tamper-tested |
| 11 | Reproducibility | Depends on what search returns that day | Same data commit + code = same ranking |
| 12 | Deliverable | One long text answer | Dashboard artifact, Excel (11 sheets), PM memo |
| 13 | Honesty and compliance | Good caveats; uses "Buy/Sell" ratings language from brokers | States the model has no proven edge; no buy/sell wording (checked) |
| 14 | Time | 16 minutes, 306 sources read | About 2-3 minutes (backtest cached), same output every run |
| 15 | Unique strengths | Forward-looking information (analyst targets, catalysts such as the GTA VI launch, consensus EPS) | Systematic, checkable, full-index, measured reliability |

## Checking plain Claude's claims against our data
| Claim in the plain Claude answer | Our data | Verdict |
|---|---|---|
| S&P 500 closed at 7,405.98 on 3 Dec 2026 | FRED SP500: 7,405.98 | Correct |
| Index near 7,345 on 30 Nov 2026 | FRED SP500: 7,344.73 | Correct |
| Nvidia fell about 25% in November | Yahoo: -25.5% | Correct |
| Nvidia down about 18% YTD | Yahoo: about -19% at 3 Dec, -25.6% at 4 Dec | Roughly right, date-dependent |
| Moderna "up ~950% YTD" | Yahoo: +757% to 2 Dec | Overstated (second-hand figure) |
| TransUnion, LPL Financial, Dynatrace, Paramount Skydance treated as S&P 500 names | Not in the current S&P 500 list (Wikipedia) | 4 names outside the asked universe (2 were flagged "verify" by plain Claude itself) |

## Do the two answers agree on names?
48 of the names plain Claude cites are in our universe; **31 of 48 (65%) fall on the same side of our
ranking** (`baseline_check.csv`).
- Strong agreement: Visa (our #4), Micron (#2), Apple (#44), United Airlines (#47) as outperformers;
  Intel (#483), NRG (#491), Lennar (#465), Norwegian Cruise Line (#458) as underperformers.
- Strong disagreement: Williams Cos (Morgan Stanley pick, our bottom decile #460), Caterpillar (#389),
  Applied Materials (#407), AppLovin (#414); and on the other side Con Edison (#20), Best Buy (#30),
  Fastenal (#37), which plain Claude lists among underperformer signals but our factors rank in the top decile.
These disagreements are the most useful output for a PM: two independent methods pointing in opposite
directions mark the names that deserve a closer look.

## Fair conclusion for the presentation
- Plain Claude answers "what does Wall Street think?" well (after 16 minutes and 306 sources), with context our model does not
  have (analyst targets, product catalysts, policy news).
- It does not answer the question in a checkable way: no definition, no full universe, no test of its own
  reliability, no verification, not reproducible, and a few factual slips (Moderna's gain, non-members).
- The plugin's value is not "better picks" (our backtest shows no reliable edge over 2015-2025, and we say
  so). Its value is an answer that can be checked: defined, dated, complete, measured and verified.
- Best use for a PM: run both. Use the plugin as the systematic screen and the broker consensus as context;
  investigate where they disagree.
