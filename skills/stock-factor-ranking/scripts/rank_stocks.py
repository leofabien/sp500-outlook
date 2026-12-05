"""stock-factor-ranking: score and rank every eligible S&P 500 stock at the as-of date.

Usage:
    python rank_stocks.py --run runs/<as_of>

Reads  universe.csv, prices_tr.parquet, prices_raw.parquet, fundamentals_pit.parquet (market-data-prep)
       and macro_stress.json (macro-stress-gauge, for today's weights).
Writes factors.csv (raw values + sector z-scores), ranking.csv (composite, rank, decile, label,
       block scores, top drivers), ranking_summary.json.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from sp500fp.factors import BLOCKS, FACTORS, peer_group, score_universe  # noqa: E402
from sp500fp.io import gate, now_utc, read_json, write_json  # noqa: E402

LABELS = {
    "earnings_yield": "earnings yield", "fcf_yield": "FCF yield", "book_to_market": "book-to-market",
    "roe": "ROE", "gross_profitability": "gross profitability / ROA", "leverage": "low leverage",
    "accruals": "low accruals", "revenue_growth": "revenue growth", "delta_roa": "improving ROA", "earnings_surprise": "earnings surprise",
    "momentum_12_1": "12-1 momentum", "volatility_12m": "low volatility", "trend_200d": "trend vs 200d",
}


def drivers(row: pd.Series, positive: bool) -> str:
    c = pd.to_numeric(row.filter(like="contrib_"), errors="coerce")
    c = c[c > 0].nlargest(3) if positive else c[c < 0].nsmallest(3)
    return "; ".join(f"{LABELS[k.replace('contrib_', '')]} ({v:+.2f})" for k, v in c.items())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    run = Path(ap.parse_args().run)
    man = read_json(run / "data_manifest.json")
    macro = read_json(run / "macro_stress.json")
    as_of = pd.Timestamp(man["as_of"])
    gate(macro["as_of"] == man["as_of"], "macro_stress.json belongs to another run date")

    uni = pd.read_csv(run / "universe.csv")
    uni = uni[uni["eligible"]]
    prices_tr = pd.read_parquet(run / "prices_tr.parquet")
    prices_raw = pd.read_parquet(run / "prices_raw.parquet")
    pit = pd.read_parquet(run / "fundamentals_pit.parquet")
    weights = macro["weights_applied"]

    f, z, r = score_universe(as_of, uni, prices_tr, prices_raw, pit, weights)
    info = uni.set_index("ticker")[["name", "sector", "sub_industry", "is_financial"]]

    factors = info.join(peer_group(uni).rename("peer_group")).join(f).join(z.add_prefix("z_"))
    factors.index.name = "ticker"
    factors.to_csv(run / "factors.csv", float_format="%.6g")

    r = info.join(r).join(f[["market_cap"]])
    r["top_positive_drivers"] = r.apply(lambda x: drivers(x, True), axis=1)
    r["top_negative_drivers"] = r.apply(lambda x: drivers(x, False), axis=1)
    r = r.sort_values("rank")
    r.index.name = "ticker"
    keep = ["name", "sector", "sub_industry", "is_financial", "market_cap", "composite", "rank", "decile", "label",
            "coverage"] + [f"block_{b}" for b in BLOCKS] + ["top_positive_drivers", "top_negative_drivers"] \
        + [c for c in r.columns if c.startswith("contrib_")]
    r[keep].to_csv(run / "ranking.csv", float_format="%.6g")

    scored = r["composite"].notna()
    n_scored, n_elig = int(scored.sum()), int(len(uni))
    gate(n_scored >= 0.9 * n_elig, f"only {n_scored}/{n_elig} eligible stocks could be scored")
    dec_counts = r.loc[scored, "decile"].value_counts().sort_index()
    gate(len(dec_counts) == 10, "deciles are incomplete")
    gate(abs(r.loc[scored, "rank"].max() - n_scored) < 1e-9, "ranks are not 1..N")

    top = r[r["decile"] == 10]
    bot = r[r["decile"] == 1]
    write_json(run / "ranking_summary.json", {
        "skill": "stock-factor-ranking", "generated_at_utc": now_utc(), "as_of": man["as_of"],
        "weights_used": weights, "stress_score_s": macro["stress_score_s"],
        "n_eligible": n_elig, "n_scored": n_scored, "not_scored": r.index[~scored].tolist(),
        "decile_sizes": {int(k): int(v) for k, v in dec_counts.items()},
        "factor_coverage": {c: round(float(z[c].notna().mean()), 3) for c in FACTORS},
        "top_decile": top.index.tolist(), "bottom_decile": bot.index.tolist(),
        "top_decile_sector_mix": top["sector"].value_counts().to_dict(),
        "bottom_decile_sector_mix": bot["sector"].value_counts().to_dict(),
        "median_coverage": round(float(r.loc[scored, "coverage"].median()), 3),
    })
    print(f"as_of={man['as_of']} scored={n_scored}/{n_elig} | top10: {top.index[:10].tolist()} | "
          f"bottom10: {bot.sort_values('rank', ascending=False).index[:10].tolist()}")


if __name__ == "__main__":
    main()
