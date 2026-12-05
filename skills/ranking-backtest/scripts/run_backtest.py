"""ranking-backtest: test the exact ranking model on every month-end from Jan 2015 to the last date
with a complete 12-month forward window.

Usage:
    python run_backtest.py --run runs/<as_of> [--force]

At each formation date t the model is rebuilt with data known at t only (same code as
stock-factor-ranking: lib/sp500fp/factors.py). The forward return is the total return from the
close of t to the close 252 trading days later; excess = stock return - SPY return.

Variants (pre-registered, weights never tuned on results):
    A full model (macro-adjusted weights)      B fundamentals only (value, quality, growth)
    C technical only (momentum, low vol, trend) D full model with fixed normal weights (no macro)

Writes backtest_monthly.csv, backtest_yearly.csv, backtest_summary.json (+ cache/backtest/<key>/).
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "lib"))
from sp500fp.factors import (BLOCKS, FACTORS, FUNDAMENTAL_BLOCKS, TECHNICAL_BLOCKS, composite,  # noqa: E402
                             rank_deciles, raw_factors, standardize)
from sp500fp.io import gate, now_utc, read_json, write_json  # noqa: E402
from sp500fp.weights import W_NORMAL, blend  # noqa: E402

HORIZON = 252
START = "2015-01-01"
VARIANTS = {
    "A_full": {"blocks": BLOCKS, "macro": True},
    "B_fundamental_only": {"blocks": FUNDAMENTAL_BLOCKS, "macro": True},
    "C_technical_only": {"blocks": TECHNICAL_BLOCKS, "macro": True},
    "D_no_macro": {"blocks": BLOCKS, "macro": False},
}
CODE_FILES = ["lib/sp500fp/factors.py", "lib/sp500fp/fundamentals.py", "lib/sp500fp/weights.py",
              "skills/ranking-backtest/scripts/run_backtest.py"]


def newey_west_t(x: pd.Series, lags: int = 11) -> float:
    """t-statistic of the mean with Newey-West (Bartlett) standard errors (overlapping windows)."""
    x = x.dropna().values
    n = len(x)
    if n < lags + 2:
        return float("nan")
    e = x - x.mean()
    var = e @ e / n
    for k in range(1, lags + 1):
        var += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / np.sqrt(var / n))


def formation_dates(px: pd.DataFrame) -> list[pd.Timestamp]:
    idx = px.index
    last_ok = idx[len(idx) - 1 - HORIZON]
    me = pd.Series(idx, index=idx).loc[START:last_ok].groupby(idx[(idx >= START) & (idx <= last_ok)].to_period("M")).max()
    return list(me.values)


def cache_key(sha: str, dates: list) -> str:
    h = hashlib.sha256(sha.encode())
    for f in CODE_FILES:
        h.update((ROOT / f).read_bytes())
    h.update(str([str(pd.Timestamp(d).date()) for d in dates]).encode())
    return h.hexdigest()[:16]


def metrics(rank: pd.DataFrame, excess: pd.Series, fwd: pd.Series, spy: float, rsp: float) -> dict:
    d = rank[["composite", "decile"]].join(excess.rename("excess")).join(fwd.rename("ret")).dropna()
    top, bot = d[d["decile"] == 10], d[d["decile"] == 1]
    base = float((d["excess"] > 0).mean())
    hit_top = float((top["excess"] > 0).mean())
    hit_bot = float((bot["excess"] < 0).mean())
    return {
        "n": int(len(d)), "base_rate": base,
        "hit_top": hit_top, "lift_top": hit_top - base,
        "hit_bottom": hit_bot, "lift_bottom": hit_bot - (1 - base),
        "ret_top": float(top["ret"].mean()), "ret_bottom": float(bot["ret"].mean()),
        "ret_universe_ew": float(d["ret"].mean()), "ret_spy": spy, "ret_rsp": rsp,
        "spread": float(top["ret"].mean() - bot["ret"].mean()),
        "excess_top_vs_spy": float(top["ret"].mean() - spy),
        "excess_top_vs_rsp": float(top["ret"].mean() - rsp),
        "ic": float(spearmanr(d["composite"], d["excess"]).statistic),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    run = Path(a.run)
    man = read_json(run / "data_manifest.json")
    tr = pd.read_parquet(run / "prices_tr.parquet")
    dates = formation_dates(tr)
    gate(len(dates) >= 100, f"only {len(dates)} formation dates available")
    key = cache_key(man["data_commit_sha"], dates)
    cdir = Path("cache") / "backtest" / key
    outs = ["backtest_monthly.csv", "backtest_yearly.csv", "backtest_summary.json", "backtest_factor_ic.csv"]
    if not a.force and all((cdir / o).exists() for o in outs):
        for o in outs:
            shutil.copy(cdir / o, run / o)
        print(f"backtest loaded from cache {key} ({len(dates)} formation dates)")
        return

    uni = pd.read_csv(run / "universe.csv")
    raw = pd.read_parquet(run / "prices_raw.parquet")
    pit = pd.read_parquet(run / "fundamentals_pit.parquet")
    hist = pd.read_csv(run / "macro_stress_history.csv", parse_dates=["date"])
    hist["month"] = hist["date"].dt.to_period("M")
    s_by_month = hist.groupby("month")["s"].last()
    u = uni.set_index("ticker")

    rows, max_avail_seen, fic = [], [], []
    for t in dates:
        t = pd.Timestamp(t)
        i = tr.index.get_loc(t)
        t_fwd = tr.index[i + HORIZON]
        h = tr.loc[:t].reindex(columns=uni["yahoo_ticker"])
        ok = h.iloc[-1].notna().values & (h.notna().sum().values >= 253)
        member = (pd.to_datetime(uni["date_added"], errors="coerce") <= t).values  # in the index at t
        elig = uni[ok & member]
        f = raw_factors(t, elig, tr, raw, pit)
        z = standardize(f, elig.set_index("ticker")["sector"])
        p0 = tr.loc[t, elig["yahoo_ticker"]].values
        p1 = tr.loc[t_fwd, elig["yahoo_ticker"]].values
        fwd = pd.Series(p1 / p0 - 1, index=elig["ticker"].values)
        spy = float(tr.loc[t_fwd, "SPY"] / tr.loc[t, "SPY"] - 1)
        rsp = float(tr.loc[t_fwd, "RSP"] / tr.loc[t, "RSP"] - 1)
        excess = fwd - spy
        s = float(s_by_month.get(t.to_period("M"), 0.0))
        max_avail_seen.append((t, pit.loc[pit["available_date"] <= t, "available_date"].max()))
        ic_row = {"date": t.date()}
        for c in FACTORS:  # diagnostic only: single-factor rank IC (never used to set weights)
            dd = pd.concat([z[c], excess], axis=1).dropna()
            ic_row[c] = float(spearmanr(dd.iloc[:, 0], dd.iloc[:, 1]).statistic) if len(dd) > 30 else np.nan
        fic.append(ic_row)
        for name, v in VARIANTS.items():
            w = blend(s) if v["macro"] else W_NORMAL
            comp = composite(z, w, v["blocks"], u.loc[elig["ticker"], "is_financial"])
            rk = rank_deciles(comp)
            rows.append({"date": t.date(), "fwd_end": t_fwd.date(), "variant": name, "stress_s": s,
                         **metrics(rk, excess, fwd, spy, rsp)})

    m = pd.DataFrame(rows)
    gate(all(ma <= t for t, ma in max_avail_seen), "look-ahead detected: a SEC figure was used before its availability date")
    m.to_csv(run / "backtest_monthly.csv", index=False, float_format="%.6f")
    fic = pd.DataFrame(fic)
    fic.to_csv(run / "backtest_factor_ic.csv", index=False, float_format="%.6f")

    m["date"] = pd.to_datetime(m["date"])
    yearly = m[m["date"].dt.month == 12].copy()
    yearly["formation_year"] = yearly["date"].dt.year
    ycols = ["formation_year", "variant", "date", "fwd_end", "n", "base_rate", "hit_top", "lift_top", "hit_bottom",
             "ret_top", "ret_bottom", "ret_spy", "spread", "excess_top_vs_spy", "excess_top_vs_rsp", "ic", "stress_s"]
    yearly[ycols].to_csv(run / "backtest_yearly.csv", index=False, float_format="%.6f")

    summary = {}
    for name, g in m.groupby("variant"):
        yv = yearly[yearly["variant"] == name]
        summary[name] = {
            "n_formations": int(len(g)),
            "avg_stocks": round(float(g["n"].mean()), 1),
            "base_rate": round(float(g["base_rate"].mean()), 4),
            "hit_top": round(float(g["hit_top"].mean()), 4),
            "lift_top": round(float(g["lift_top"].mean()), 4), "lift_top_t_nw": round(newey_west_t(g["lift_top"]), 2),
            "hit_bottom": round(float(g["hit_bottom"].mean()), 4),
            "lift_bottom": round(float(g["lift_bottom"].mean()), 4),
            "spread": round(float(g["spread"].mean()), 4), "spread_t_nw": round(newey_west_t(g["spread"]), 2),
            "excess_top_vs_spy": round(float(g["excess_top_vs_spy"].mean()), 4),
            "excess_top_vs_spy_t_nw": round(newey_west_t(g["excess_top_vs_spy"]), 2),
            "excess_top_vs_rsp": round(float(g["excess_top_vs_rsp"].mean()), 4),
            "ic": round(float(g["ic"].mean()), 4), "ic_t_nw": round(newey_west_t(g["ic"]), 2),
            "share_months_spread_positive": round(float((g["spread"] > 0).mean()), 3),
            "years_spread_positive": f"{int((yv['spread'] > 0).sum())}/{len(yv)}",
            "years_top_beats_spy": f"{int((yv['excess_top_vs_spy'] > 0).sum())}/{len(yv)}",
        }
    write_json(run / "backtest_summary.json", {
        "skill": "ranking-backtest", "generated_at_utc": now_utc(), "as_of": man["as_of"],
        "data_commit_sha": man["data_commit_sha"], "cache_key": key,
        "period": {"first_formation": str(m["date"].min().date()), "last_formation": str(m["date"].max().date()),
                   "last_forward_end": str(pd.to_datetime(m["fwd_end"]).max().date()), "horizon_trading_days": HORIZON},
        "variants": summary,
        "factor_ic_diagnostic": {c: {"mean_ic": round(float(fic[c].mean()), 4), "t_nw": round(newey_west_t(fic[c]), 2)}
                                 for c in FACTORS},
        "notes": ["Weights pre-registered; no parameter estimated on the data.",
                  "Monthly 12-month windows overlap: t-stats use Newey-West with 11 lags.",
                  "Universe at each date = current S&P 500 members that were already in the index at that "
                  "date (date_added <= t). This removes future index additions (a strong bias against the "
                  "model) but still omits companies removed since then (residual survivorship bias).",
                  "Equal-weighted deciles vs cap-weighted SPY: RSP (equal-weight S&P 500) isolates the size effect."],
    })
    cdir.mkdir(parents=True, exist_ok=True)
    for o in outs:
        shutil.copy(run / o, cdir / o)
    for name, v in summary.items():
        print(name, {k: v[k] for k in ["hit_top", "base_rate", "lift_top", "lift_top_t_nw", "spread", "spread_t_nw",
                                        "excess_top_vs_spy", "excess_top_vs_rsp", "ic", "ic_t_nw", "years_spread_positive"]})


if __name__ == "__main__":
    main()
