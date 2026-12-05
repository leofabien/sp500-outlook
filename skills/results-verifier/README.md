# results-verifier

**What it does:** the tool checks its own work before showing anything (assignment requirement 5).
It runs 28 independent checks on the data, the macro score, the ranking, the backtest, the news brief
and the deliverables, and returns PASS, WARN or FAIL. On FAIL nothing is published.

**Independent by design:** it recomputes what it checks from the saved files (macro signals and
weights, sample composite scores, backtest tie-outs, SPY vs the FRED S&P 500 index) instead of
trusting the producer skills or calling their code.

**Highlights:** SPY vs FRED S&P 500 price return over 12 months (gap 0.04 pt in the first test);
no look-ahead (every SEC fact filed by the as-of date, usable only after its filing day); every
memo figure traced to `key_figures.json`, and the key ones re-read one by one; no buy/sell wording;
no API key or token anywhere.

**Tested against tampering (5 Dec 2026):** on a copy of the run, a changed hit rate (51.3% instead
of 43.6%), a changed score, the sentence "we recommend you buy the top decile" and a fake API key
were each caught as FAIL.

**First real result (5 Dec 2026):** 28 PASS, 1 WARN (news test covered only 3 sectors with 2+
items), 0 FAIL -> "Verified with warnings".

**Run alone:** `python scripts/verify.py --run runs/<date>` -> `verification_report.md`.
