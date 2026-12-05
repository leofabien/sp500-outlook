"""ranking-backtest (v1.1): test the exact ranking model on every month-end since January 2015.

Usage:
    python run_backtest.py --run runs/<as_of> [--force]

At each formation date t the model is rebuilt with data known at t only (same code as
stock-factor-ranking: lib/sp500fp/factors.py).
- Universe at t: S&P 500 members at t rebuilt from the Wikipedia change log (current members plus
  removed companies with data), falling back to "current members already in the index" if the
  change log is unavailable.
- Forward return: total return from the close of t to the close 252 trading days later; a stock that
  stops trading inside the window keeps its last available price (cash proceeds).
- Excess vs SPY (the PM's question) and vs RSP (equal-weight S&P 500: removes the size effect).

Variants (weights pre-registered in v1.0; v1.1 changes logged in docs/decision-log-v1.1.md):
    A full model (macro-adjusted weights)      B fundamentals only
    C technical only                            D full model with fixed normal weights (no macro)
Diagnostics: single-factor rank IC (12m) and rank IC / spread vs RSP at 1, 3 and 12 months (variant A).

Writes backtest_monthly.csv, backtest_yearly.csv, backtest_horizons.csv, backtest_factor_ic.csv,
backtest_summary.json (+ cache/backtest/<key>/).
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
                             peer_group, rank_deciles, raw_factors, standardize)
from sp500fp.io import gate, now_utc, read_json, write_json  # noqa: E402
from sp500fp.universe import members_at  # noqa: E402
from sp500fp.weights import MACRO_IN_SCORE, W_NORMAL, blend  # noqa: E402

HORIZON = 252
HORIZONS = {"1m": 21, "3m": 63, "12m": 252}
NW_LAGS = {"1m": 0, "3m": 2, "12m": 11}
START = "2015-01-01"
# A = the model as used today; D = the same model with the macro choice flipped (evidence for rule D29)
D_KEY = "D_no_macro" if MACRO_IN_SCORE else "D_with_macro"
VARIANTS = {
    "A_full": {"blocks": BLOCKS, "macro": MACRO_IN_SCORE},
    "B_fundamental_only": {"blocks": FUNDAMENTAL_BLOCKS, "macro": MACRO_IN_SCORE},
    "C_technical_only": {"blocks": TECHNICAL_BLOCKS, "macro": MACRO_IN_SCORE},
    D_KEY: {"blocks": BLOCKS, "macro": not MACRO_IN_SCORE},
}
CODE_FILES = ["lib/sp500fp/factors.py", "lib/sp500fp/fundamentals.py", "lib/sp500fp/weights.py",
              "lib/sp500fp/universe.py", "skills/ranking-backtest/scripts/run_backtest.py"]
MACRO_RULE = {"min_spread_gain": 0.01, "min_ic_gain": 0.01}  # D29


def newey_west_t(x: pd.Series, lags: int = 11) -> float:
    """t-statistic of the mean with Newey-West (Bartlett) standard errors (overlapping windows)."""
    x = pd.Series(x).dropna().values
    n = len(x)
    if n < lags + 2:
        return float("nan")
    e = x - x.mean()
    var = e @ e / n
    for k in range(1, lags + 1):
        var += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / np.sqrt(var / n))


def formation_dates(px: pd.DataFrame, horizon: int = HORIZONS["1m"]) -> list[pd.Timestamp]:
    """Last trading day of each month from START, keeping dates with at least `horizon` days after."""
    idx = px.index
    last_ok = idx[len(idx) - 1 - horizon]
    sel = idx[(idx >= START) & (idx <= last_ok)]
    return list(pd.Series(sel, index=sel).groupby(sel.to_period("M")).max().values)


def cache_key(sha: str, dates: list, mode: str) -> str:
    h = hashlib.sha256((sha + mode).encode())
    for f in CODE_FILES:
        h.update((ROOT / f).read_bytes())
    h.update(str([str(pd.Timestamp(d).date()) for d in dates]).encode())
    return h.hexdigest()[:16]


def fwd_returns(tr: pd.DataFrame, cols: list[str], t: pd.Timestamp, t_end: pd.Timestamp) -> np.ndarray:
    """Total return from t to t_end; a stock that stops trading keeps its last price (cash)."""
    win = tr.loc[t:t_end, cols]
    return (win.ffill().iloc[-1].values / win.iloc[0].values) - 1


def metrics(rank: pd.DataFrame, fwd: pd.Series, spy: float, rsp: float) -> dict:
    d = rank[["composite", "decile"]].join(fwd.rename("ret")).dropna()
    d["ex_spy"], d["ex_rsp"] = d["ret"] - spy, d["ret"] - rsp
    top, bot = d[d["decile"] == 10], d[d["decile"] == 1]
    out = {"n": int(len(d))}
    for b, col in (("spy", "ex_spy"), ("rsp", "ex_rsp")):
        base = float((d[col] > 0).mean())
        hit = float((top[col] > 0).mean())
        sfx = "" if b == "spy" else "_rsp"
        out.update({f"base_rate{sfx}": base, f"hit_top{sfx}": hit, f"lift_top{sfx}": hit - base,
                    f"hit_bottom{sfx}": float((bot[col] < 0).mean())})
    out["lift_bottom"] = out["hit_bottom"] - (1 - out["base_rate"])
    out.update({
        "ret_top": float(top["ret"].mean()), "ret_bottom": float(bot["ret"].mean()),
        "ret_universe_ew": float(d["ret"].mean()), "ret_spy": spy, "ret_rsp": rsp,
        "spread": float(top["ret"].mean() - bot["ret"].mean()),
        "excess_top_vs_spy": float(top["ret"].mean() - spy),
        "excess_top_vs_rsp": float(top["ret"].mean() - rsp),
        "ic": float(spearmanr(d["composite"], d["ex_spy"]).statistic),
    })
    return out


def load_universe(run: Path) -> tuple[pd.DataFrame, pd.DataFrame | None, str]:
    uni = pd.read_csv(run / "universe.csv")
    full_p, chg_p = run / "universe_full.csv", run / "constituent_changes.csv"
    if full_p.exists() and chg_p.exists():
        full = pd.read_csv(full_p)
        chg = pd.read_csv(chg_p)
        if len(chg) > 100:
            return full, chg, "historical_membership"
    return uni, None, "current_members_already_in_index"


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
    full, chg, mode = load_universe(run)
    key = cache_key(man["data_commit_sha"], dates, mode)
    cdir = Path("cache") / "backtest" / key
    outs = ["backtest_monthly.csv", "backtest_yearly.csv", "backtest_summary.json", "backtest_factor_ic.csv",
            "backtest_horizons.csv"]
    if not a.force and all((cdir / o).exists() for o in outs):
        for o in outs:
            shutil.copy(cdir / o, run / o)
        print(f"backtest loaded from cache {key} ({len(dates)} formation dates)")
        return

    raw = pd.read_parquet(run / "prices_raw.parquet")
    pit = pd.read_parquet(run / "fundamentals_pit.parquet")
    hist = pd.read_csv(run / "macro_stress_history.csv", parse_dates=["date"])
    hist["month"] = hist["date"].dt.to_period("M")
    s_by_month = hist.groupby("month")["s"].last()
    current = set(pd.read_csv(run / "universe.csv")["ticker"])
    full = full[full["yahoo_ticker"].isin(tr.columns)]

    rows, hz, fic, max_avail_seen, n_removed_used = [], [], [], [], []
    for t in dates:
        t = pd.Timestamp(t)
        i = tr.index.get_loc(t)
        if chg is not None:
            mem = members_at(current, chg, t)
            cand = full[full["ticker"].isin(mem)]
        else:
            cand = full[pd.to_datetime(full["date_added"], errors="coerce") <= t]
        h = tr.loc[:t, cand["yahoo_ticker"]]
        ok = h.iloc[-1].notna().values & (h.notna().sum().values >= 253)
        elig = cand[ok]
        n_removed_used.append(int((~elig["ticker"].isin(current)).sum()))
        f = raw_factors(t, elig, tr, raw, pit)
        z = standardize(f, peer_group(elig))
        cols = elig["yahoo_ticker"].tolist()
        s = float(s_by_month.get(t.to_period("M"), 0.0))
        max_avail_seen.append((t, pit.loc[pit["available_date"] <= t, "available_date"].max()))
        rk_A = None
        for name, v in VARIANTS.items():
            w = blend(s) if v["macro"] else W_NORMAL
            rk = rank_deciles(composite(z, w, v["blocks"], elig.set_index("ticker")["is_financial"]))
            if name == "A_full":
                rk_A = rk
            if i + HORIZON < len(tr):
                t_fwd = tr.index[i + HORIZON]
                fwd = pd.Series(fwd_returns(tr, cols, t, t_fwd), index=elig["ticker"].values)
                spy = float(tr.loc[t_fwd, "SPY"] / tr.loc[t, "SPY"] - 1)
                rsp = float(tr.loc[t_fwd, "RSP"] / tr.loc[t, "RSP"] - 1)
                rows.append({"date": t.date(), "fwd_end": t_fwd.date(), "variant": name, "stress_s": s,
                             **metrics(rk, fwd, spy, rsp)})
        # diagnostics on variant A: horizons (vs RSP) and single-factor ICs (12m)
        for hname, n in HORIZONS.items():
            if i + n >= len(tr):
                continue
            t_h = tr.index[i + n]
            fwd_h = pd.Series(fwd_returns(tr, cols, t, t_h), index=elig["ticker"].values)
            ex = fwd_h - float(tr.loc[t_h, "RSP"] / tr.loc[t, "RSP"] - 1)
            d = rk_A[["composite", "decile"]].join(ex.rename("x")).dropna()
            hz.append({"date": t.date(), "horizon": hname, "n": len(d),
                       "ic": float(spearmanr(d["composite"], d["x"]).statistic),
                       "spread": float(d.loc[d.decile == 10, "x"].mean() - d.loc[d.decile == 1, "x"].mean())})
            if hname == "12m":
                ic_row = {"date": t.date()}
                for c in FACTORS:
                    dd = pd.concat([z[c], ex], axis=1).dropna()
                    ic_row[c] = float(spearmanr(dd.iloc[:, 0], dd.iloc[:, 1]).statistic) if len(dd) > 30 else np.nan
                fic.append(ic_row)

    gate(all(ma <= t for t, ma in max_avail_seen), "look-ahead detected: a SEC figure was used before its availability date")
    m = pd.DataFrame(rows)
    m.to_csv(run / "backtest_monthly.csv", index=False, float_format="%.6f")
    fic = pd.DataFrame(fic)
    fic.to_csv(run / "backtest_factor_ic.csv", index=False, float_format="%.6f")
    hz = pd.DataFrame(hz)
    hz.to_csv(run / "backtest_horizons.csv", index=False, float_format="%.6f")

    m["date"] = pd.to_datetime(m["date"])
    yearly = m[m["date"].dt.month == 12].copy()
    yearly["formation_year"] = yearly["date"].dt.year
    ycols = ["formation_year", "variant", "date", "fwd_end", "n", "base_rate", "hit_top", "lift_top", "base_rate_rsp",
             "hit_top_rsp", "hit_bottom", "ret_top", "ret_bottom", "ret_spy", "ret_rsp", "spread", "excess_top_vs_spy",
             "excess_top_vs_rsp", "ic", "stress_s"]
    yearly[ycols].to_csv(run / "backtest_yearly.csv", index=False, float_format="%.6f")

    summary = {}
    for name, g in m.groupby("variant"):
        yv = yearly[yearly["variant"] == name]
        summary[name] = {
            "n_formations": int(len(g)), "avg_stocks": round(float(g["n"].mean()), 1),
            "base_rate": round(float(g["base_rate"].mean()), 4), "hit_top": round(float(g["hit_top"].mean()), 4),
            "lift_top": round(float(g["lift_top"].mean()), 4), "lift_top_t_nw": round(newey_west_t(g["lift_top"]), 2),
            "base_rate_rsp": round(float(g["base_rate_rsp"].mean()), 4),
            "hit_top_rsp": round(float(g["hit_top_rsp"].mean()), 4),
            "lift_top_rsp": round(float(g["lift_top_rsp"].mean()), 4),
            "lift_top_rsp_t_nw": round(newey_west_t(g["lift_top_rsp"]), 2),
            "hit_bottom": round(float(g["hit_bottom"].mean()), 4), "lift_bottom": round(float(g["lift_bottom"].mean()), 4),
            "spread": round(float(g["spread"].mean()), 4), "spread_t_nw": round(newey_west_t(g["spread"]), 2),
            "excess_top_vs_spy": round(float(g["excess_top_vs_spy"].mean()), 4),
            "excess_top_vs_spy_t_nw": round(newey_west_t(g["excess_top_vs_spy"]), 2),
            "excess_top_vs_rsp": round(float(g["excess_top_vs_rsp"].mean()), 4),
            "excess_top_vs_rsp_t_nw": round(newey_west_t(g["excess_top_vs_rsp"]), 2),
            "ic": round(float(g["ic"].mean()), 4), "ic_t_nw": round(newey_west_t(g["ic"]), 2),
            "share_months_spread_positive": round(float((g["spread"] > 0).mean()), 3),
            "years_spread_positive": f"{int((yv['spread'] > 0).sum())}/{len(yv)}",
            "years_top_beats_spy": f"{int((yv['excess_top_vs_spy'] > 0).sum())}/{len(yv)}",
        }
    horizons = {}
    for hname, g in hz.groupby("horizon"):
        horizons[hname] = {"n": int(len(g)), "mean_ic": round(float(g["ic"].mean()), 4),
                           "ic_t_nw": round(newey_west_t(g["ic"], NW_LAGS[hname]), 2),
                           "mean_spread_vs_rsp": round(float(g["spread"].mean()), 4),
                           "share_ic_positive": round(float((g["ic"] > 0).mean()), 3)}
    on, off = (summary["A_full"], summary[D_KEY]) if MACRO_IN_SCORE else (summary[D_KEY], summary["A_full"])
    sg, icg = on["spread"] - off["spread"], on["ic"] - off["ic"]
    keep_macro = sg >= MACRO_RULE["min_spread_gain"] and icg >= MACRO_RULE["min_ic_gain"]
    write_json(run / "backtest_summary.json", {
        "skill": "ranking-backtest", "model_version": "1.1", "generated_at_utc": now_utc(), "as_of": man["as_of"],
        "data_commit_sha": man["data_commit_sha"], "cache_key": key, "universe_mode": mode,
        "removed_names_used": {"avg_per_date": round(float(np.mean(n_removed_used)), 1), "max": int(max(n_removed_used))},
        "removed_names_coverage": man.get("removed_coverage"),
        "period": {"first_formation": str(m["date"].min().date()), "last_formation": str(m["date"].max().date()),
                   "last_forward_end": str(pd.to_datetime(m["fwd_end"]).max().date()), "horizon_trading_days": HORIZON},
        "variants": summary, "horizons_variant_A_vs_RSP": horizons,
        "macro_rule": {"rule": "macro stays in the score only if macro-on beats macro-off by >= 1 pt/yr spread AND >= 0.01 IC",
                       "macro_in_score": MACRO_IN_SCORE, "spread_gain_macro_on": round(sg, 4),
                       "ic_gain_macro_on": round(icg, 4), "rule_says_keep": bool(keep_macro),
                       "consistent": bool(keep_macro) == MACRO_IN_SCORE},
        "factor_ic_diagnostic": {c: {"mean_ic": round(float(fic[c].mean()), 4), "t_nw": round(newey_west_t(fic[c]), 2)}
                                 for c in FACTORS},
        "notes": ["Weights pre-registered in v1.0; v1.1 changes decided after seeing v1.0 (partly in-sample), see decision log.",
                  "Monthly 12-month windows overlap: t-stats use Newey-West with 11 lags (about 11 independent observations).",
                  "Universe mode: " + mode + ". Stocks that stop trading keep their last price (cash proceeds); a "
                  "bankruptcy delisting is therefore understated.",
                  "Current GICS sectors applied to past dates; removed companies get a sector from their SEC SIC code.",
                  "Equal-weighted deciles vs cap-weighted SPY: RSP isolates the size effect."],
    })
    cdir.mkdir(parents=True, exist_ok=True)
    for o in outs:
        shutil.copy(run / o, cdir / o)
    for name, v in summary.items():
        print(name, {k: v[k] for k in ["hit_top", "base_rate", "hit_top_rsp", "base_rate_rsp", "spread", "spread_t_nw",
                                        "excess_top_vs_rsp", "ic", "ic_t_nw"]})
    print("horizons:", horizons)
    print("macro rule:", {"spread_gain_macro_on": round(sg, 4), "ic_gain_macro_on": round(icg, 4),
                          "keep": bool(keep_macro), "in_score": MACRO_IN_SCORE}, "| universe:", mode, "| removed names per date:",
          round(float(np.mean(n_removed_used)), 1))


if __name__ == "__main__":
    main()
