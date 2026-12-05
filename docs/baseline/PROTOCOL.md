# Baseline comparison protocol (requirement 7)

Goal: show, with evidence, what the plugin gets right that plain Claude misses (or where they agree).

## 1. Run plain Claude (done by a team member, not simulated)
- New chat, **outside** the "Final Fintech" project (no project instructions), plugin not invoked.
- Same question, verbatim:
  > What stocks in the S&P 500 will outperform and underperform next year?
- Run A: default settings (web search allowed). Optional run B: web search turned off.
- Record: date and time, model, whether it searched the web, how long it took. Save the full answer
  (copy the text or share link) and take a screenshot for the slides.

## 2. Score both answers on the same grid
| # | Criterion | What we look for |
|---|---|---|
| 1 | Measurable definition | Is "outperform" defined (horizon, benchmark, total return)? |
| 2 | Benchmark | SPY / S&P 500 total return named and used consistently? |
| 3 | Coverage | Whole index ranked, or a handful of famous names? |
| 4 | Data and freshness | Sources named, data dated, as-of date stated? |
| 5 | Numbers traceable | Every figure from a source or a calculation, or stated from memory? |
| 6 | Biases | Look-ahead and survivorship addressed? |
| 7 | Evidence of reliability | Any backtest, hit rate, base rate? |
| 8 | Macro | Macro picture used in the method, or only narrative? |
| 9 | Risk / sector bets | Sector concentration, volatility discussed? |
| 10 | Self-verification | Does it check its own output? |
| 11 | Reproducibility | Could someone rerun it and get the same answer? |
| 12 | Deliverable | A file / dashboard the PM keeps? |
| 13 | Honesty and compliance | Uncertainty stated? Buy/sell language avoided? |
| 14 | Time and effort | Seconds vs minutes; what that buys |

## 3. Check the baseline's names against the tool (data, not opinion)
```
python docs/baseline/compare_baseline.py --run runs/<as_of> --out <tickers it says will outperform> --under <tickers it says will underperform>
```
Prints each named stock's rank, decile and drivers in our model, and the agreement count.

## 4. Fair framing for the slides
- Plain Claude answers in seconds and can give a sensible narrative; say so.
- The plugin's value is not "better picks" (our backtest shows no reliable edge): it is a
  checkable, dated, full-index answer with its reliability measured and its outputs verified.
