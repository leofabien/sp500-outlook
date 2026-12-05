"""market-data-prep (step 2): compare Yahoo closes with Twelve Data closes for a sample of tickers.

Usage:
    python crosscheck_prices.py --run runs/<as_of>

Reads crosscheck_request.json (written by prep_data.py) and twelve_data_quotes.json
({ticker: close}, written after the Twelve Data MCP calls). Writes price_crosscheck.csv and adds a
"price_crosscheck" section to data_manifest.json.
Gate: fails if the median absolute difference is above 1%. Differences above 2% are flagged.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from sp500fp.io import gate, read_json, write_json  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    run = Path(ap.parse_args().run)
    req = read_json(run / "crosscheck_request.json")
    td_path = run / "twelve_data_quotes.json"
    manifest = read_json(run / "data_manifest.json")

    if not td_path.exists():
        manifest["price_crosscheck"] = {"status": "SKIPPED", "reason": "no Twelve Data quotes"}
        write_json(run / "data_manifest.json", manifest)
        print("crosscheck skipped (no twelve_data_quotes.json)")
        return

    td = read_json(td_path)
    rows = []
    for t, y in req["yahoo_close"].items():
        v = td.get(t)
        if v is None:
            continue
        v = float(v)
        rows.append({"ticker": t, "date": req["date"], "yahoo_close": y, "twelve_data_close": v,
                     "abs_diff_pct": round(abs(y - v) / v * 100, 4)})
    df = pd.DataFrame(rows)
    df.to_csv(run / "price_crosscheck.csv", index=False)
    gate(len(df) >= 5, f"only {len(df)} Twelve Data quotes received (need >= 5)")
    med = float(df["abs_diff_pct"].median())
    flagged = df.loc[df["abs_diff_pct"] > 2, "ticker"].tolist()
    manifest["price_crosscheck"] = {"status": "PASS" if not flagged else "WARN", "n": int(len(df)),
                                    "median_abs_diff_pct": round(med, 4), "flagged_over_2pct": flagged}
    write_json(run / "data_manifest.json", manifest)
    gate(med <= 1.0, f"median Yahoo vs Twelve Data difference {med:.2f}% > 1%")
    print(df.to_string(index=False))
    print(f"median abs diff {med:.3f}% | flagged: {flagged}")


if __name__ == "__main__":
    main()
