"""macro-stress-gauge: macro stress score s in [0, 1] and the factor weights it implies.

Usage:
    python compute_stress.py --run runs/<as_of> [--cache cache]

Reads  data_manifest.json (data commit), the FRED history of that commit (fred_daily.csv,
       fred_monthly.csv) and fred_mcp_latest.json (latest values fetched live via the FRED MCP).
Writes macro_series.csv, macro_stress_history.csv, macro_stress.json.

Signals (each 0 or 1), evaluated at a date t with data published by t only:
    curve  = 1 if the average of T10Y3M over the last 21 trading days < 0        (inverted curve)
    credit = 1 if the 21-day average of BAA10Y > mean + 1 std of the 36 monthly
               averages before t's month                                        (credit stress)
    labor  = 1 if the latest Sahm rule value published by t >= 0.5             (Sahm rule)
             (a monthly value is treated as published 7 days after its month ends)
s = mean of the three signals; weights = (1 - s) * W_NORMAL + s * W_STRESS.
"""
from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from sp500fp.io import DATA_REPO, RAW_URL, gate, now_utc, read_json, write_json  # noqa: E402
from sp500fp.weights import MACRO_IN_SCORE, W_NORMAL, W_STRESS, applied_weights, blend  # noqa: E402

TOL = {"T10Y3M": 0.011, "BAA10Y": 0.011, "SAHMREALTIME": 0.006}  # FRED rounds to 2 decimals
SP500_REL_TOL = 0.002


def load_history(sha: str, cache: Path) -> tuple[pd.DataFrame, pd.Series]:
    d = cache / sha
    d.mkdir(parents=True, exist_ok=True)
    for name in ("fred_daily.csv", "fred_monthly.csv"):
        if not (d / name).exists():
            urllib.request.urlretrieve(RAW_URL.format(repo=DATA_REPO, sha=sha, name=name), d / name)
    daily = pd.read_csv(d / "fred_daily.csv", index_col=0, parse_dates=True).sort_index()
    sahm = pd.read_csv(d / "fred_monthly.csv", index_col=0, parse_dates=True)["SAHMREALTIME"].dropna()
    return daily, sahm


def sahm_published(sahm: pd.Series) -> pd.Series:
    """Re-index Sahm values by the date they are treated as public (month end + 7 days)."""
    pub = sahm.index + pd.offsets.MonthEnd(0) + pd.Timedelta(days=7)
    return pd.Series(sahm.values, index=pub)


def signals_at(t: pd.Timestamp, daily: pd.DataFrame, sahm_pub: pd.Series) -> dict:
    d = daily.loc[:t]
    curve21 = d["T10Y3M"].dropna().tail(21).mean()
    baa21 = d["BAA10Y"].dropna().tail(21).mean()
    month_start = t.to_period("M").to_timestamp()
    baa_m = daily["BAA10Y"].dropna().resample("ME").mean()
    window = baa_m[baa_m.index < month_start].tail(36)
    thr = window.mean() + window.std()
    sp = sahm_pub[sahm_pub.index <= t]
    sahm_val = float(sp.iloc[-1]) if len(sp) else np.nan
    sig = {
        "curve": int(curve21 < 0),
        "credit": int(baa21 > thr) if len(window) >= 24 else 0,
        "labor": int(sahm_val >= 0.5) if not np.isnan(sahm_val) else 0,
    }
    s = round(float(np.mean(list(sig.values()))), 4)
    return {"date": t, "t10y3m_21d": round(float(curve21), 4), "baa10y_21d": round(float(baa21), 4),
            "baa10y_threshold": round(float(thr), 4), "sahm_published": sahm_val,
            "sahm_value_month": (sp.index[-1] - pd.Timedelta(days=7)).strftime("%Y-%m") if len(sp) else None,
            **{f"sig_{k}": v for k, v in sig.items()}, "s": s, **{f"w_{k}": v for k, v in blend(s).items()}}


def crosscheck(mcp: dict, daily: pd.DataFrame, sahm: pd.Series) -> dict:
    gh_month = daily.resample("MS").mean()
    out = {}
    for sid in ("T10Y3M", "BAA10Y", "SP500", "SAHMREALTIME"):
        obs = [(pd.Timestamp(d), float(v)) for d, v in mcp[sid]["observations"] if v not in (".", "")]
        diffs = []
        for d, v in obs:
            g = sahm.get(d, np.nan) if sid == "SAHMREALTIME" else gh_month[sid].get(d, np.nan)
            if np.isnan(g):
                continue
            # skip the current, incomplete month of the GitHub daily data
            if sid != "SAHMREALTIME" and d.to_period("M") == daily[sid].dropna().index.max().to_period("M") \
                    and daily[sid].dropna().index.max() < d + pd.offsets.MonthEnd(0) - pd.Timedelta(days=3):
                continue
            diffs.append(abs(g - v) / abs(v) if sid == "SP500" else abs(g - v))
        tol = SP500_REL_TOL if sid == "SP500" else TOL[sid]
        out[sid] = {"n_compared": len(diffs), "max_diff": round(max(diffs), 5) if diffs else None,
                    "tolerance": tol, "mcp_latest": obs[0] if obs else None,
                    "ok": bool(diffs) and bool(max(diffs) <= tol)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--cache", default="cache")
    a = ap.parse_args()
    run = Path(a.run)
    man = read_json(run / "data_manifest.json")
    as_of = pd.Timestamp(man["as_of"])
    daily, sahm = load_history(man["data_commit_sha"], Path(a.cache))
    daily, sahm = daily.loc[:as_of], sahm[sahm.index <= as_of]
    sahm_pub = sahm_published(sahm)

    # --- freshness gates
    for c in ("T10Y3M", "BAA10Y"):
        age = (as_of - daily[c].dropna().index.max()).days
        gate(age <= 7, f"FRED {c} last observation is {age} days older than as-of")
    sahm_age = (as_of - sahm_pub[sahm_pub.index <= as_of].index.max()).days
    gate(sahm_age <= 70, f"Sahm rule value is {sahm_age} days old")

    # --- live cross-check with the FRED MCP connector (latest mode only)
    mcp_path = run / "fred_mcp_latest.json"
    if man.get("mode") == "latest":
        gate(mcp_path.exists(), "fred_mcp_latest.json missing: fetch the latest values via the FRED MCP first")
        xc = crosscheck(read_json(mcp_path), daily, sahm)
        bad = [k for k, v in xc.items() if not v["ok"]]
        gate(not bad, f"FRED history does not match the FRED MCP connector for {bad}: {xc}")
    else:
        xc = {"status": "SKIPPED", "reason": "historical as-of date"}

    # --- history: every month-end from Jan 2014 to as_of, plus as_of itself
    month_ends = daily.loc["2014-01-01":as_of].resample("ME").last().index
    dates = [daily.index[daily.index <= m].max() for m in month_ends]
    dates = sorted(set(d for d in dates if pd.notna(d)) | {daily.index.max()})
    hist = pd.DataFrame([signals_at(t, daily, sahm_pub) for t in dates])
    hist.to_csv(run / "macro_stress_history.csv", index=False)

    monthly = daily.resample("ME").mean().join(sahm.resample("ME").last().rename("SAHMREALTIME"))
    monthly.loc["2014-01-01":].to_csv(run / "macro_series.csv", float_format="%.4f")

    today = signals_at(daily.index.max(), daily, sahm_pub)
    write_json(run / "macro_stress.json", {
        "skill": "macro-stress-gauge", "generated_at_utc": now_utc(), "as_of": str(as_of.date()),
        "fred_last_obs": str(daily.index.max().date()),
        "signals": {"curve_inverted": today["sig_curve"], "credit_stress": today["sig_credit"],
                    "sahm_rule": today["sig_labor"]},
        "inputs": {"t10y3m_21d_avg": today["t10y3m_21d"], "baa10y_21d_avg": today["baa10y_21d"],
                   "baa10y_threshold_mean_plus_1sd_36m": today["baa10y_threshold"],
                   "sahm_value": today["sahm_published"], "sahm_month": today["sahm_value_month"]},
        "stress_score_s": today["s"],
        "weights_applied": applied_weights(today["s"]), "macro_in_score": MACRO_IN_SCORE,
        "weights_if_macro_overlay_were_on": blend(today["s"]), "weights_normal": W_NORMAL, "weights_stress": W_STRESS,
        "mcp_crosscheck": xc,
        "history_summary": {"n_months": int(len(hist)), "share_months_s_gt_0": round(float((hist.s > 0).mean()), 3),
                            "months_with_s_ge_2_3": hist.loc[hist.s >= 0.66, "date"].astype(str).tolist()},
    })
    print(f"as_of={as_of.date()} s={today['s']} signals={today['sig_curve'], today['sig_credit'], today['sig_labor']} "
          f"weights={applied_weights(today['s'])} (macro in score: {MACRO_IN_SCORE}) | history months={len(hist)} | months with s>0: {(hist.s > 0).sum()}")


if __name__ == "__main__":
    main()
