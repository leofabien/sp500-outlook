"""Step 8 helper: check the stocks named by plain Claude (no plugin) against the tool's run.

Usage:
    python docs/baseline/compare_baseline.py --run runs/<as_of> --out AAPL,NVDA,... --under INTC,...

For every ticker named by the baseline answer it prints the tool's rank, decile, label, composite
score and main drivers, so the comparison rests on data rather than on opinion. Writes
baseline_check.csv in the run folder.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", default="", help="tickers plain Claude expects to OUTperform, comma-separated")
    ap.add_argument("--under", default="", help="tickers plain Claude expects to UNDERperform, comma-separated")
    a = ap.parse_args()
    run = Path(a.run)
    r = pd.read_csv(run / "ranking.csv", index_col=0)
    n = int(r["composite"].notna().sum())
    rows = []
    for side, lst in (("baseline: outperform", a.out), ("baseline: underperform", a.under)):
        for t in [x.strip().upper() for x in lst.split(",") if x.strip()]:
            if t not in r.index:
                rows.append({"ticker": t, "baseline_call": side, "tool_rank": None, "tool_decile": None,
                             "tool_label": "not in S&P 500 universe / not scored", "agrees": None})
                continue
            x = r.loc[t]
            dec = x["decile"]
            agrees = (dec >= 6) if side.endswith("outperform") and "under" not in side else (dec <= 5)
            rows.append({"ticker": t, "baseline_call": side, "tool_rank": f"{int(x['rank'])}/{n}" if pd.notna(x["rank"]) else None,
                         "tool_decile": int(dec) if pd.notna(dec) else None, "tool_label": x["label"],
                         "composite": round(x["composite"], 2) if pd.notna(x["composite"]) else None,
                         "agrees": bool(agrees) if pd.notna(dec) else None,
                         "tool_drivers": x["top_positive_drivers"] if side.endswith("outperform") and "under" not in side
                         else x["top_negative_drivers"]})
    df = pd.DataFrame(rows)
    df.to_csv(run / "baseline_check.csv", index=False)
    pd.set_option("display.width", 220, "display.max_colwidth", 70)
    print(df.to_string(index=False))
    known = df["agrees"].dropna()
    if len(known):
        print(f"\nAgreement with the tool (same half of the ranking): {int(known.sum())}/{len(known)}")


if __name__ == "__main__":
    main()
