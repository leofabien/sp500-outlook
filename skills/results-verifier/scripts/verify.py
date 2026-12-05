"""results-verifier: independent checks of every output before anything is shown to the user.

Usage:
    python verify.py --run runs/<as_of>

Re-computes what it checks from the files (it does not call the ranking or backtest code), and writes
verification_report.json + verification_report.md. Overall status: FAIL if any check fails, WARN if
any check warns, PASS otherwise. A FAIL means the deliverables must not be published.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "lib"))
from sp500fp.io import now_utc, read_json, write_json  # noqa: E402
from sp500fp.weights import W_NORMAL, W_STRESS  # noqa: E402  (pre-registered constants only)

CHECKS: list[dict] = []
BLOCK_OF = {"earnings_yield": "value", "fcf_yield": "value", "book_to_market": "value", "roe": "quality",
            "gross_profitability": "quality", "leverage": "quality", "accruals": "quality",
            "revenue_growth": "growth", "delta_roa": "growth", "earnings_surprise": "growth", "momentum_12_1": "momentum",
            "volatility_12m": "low_vol", "trend_200d": "trend"}
FIN_EXCLUDED = {"leverage", "fcf_yield", "accruals"}
CACHE = Path("cache")


def add(area: str, check: str, status: str, detail: str) -> None:
    CHECKS.append({"area": area, "check": check, "status": status, "detail": detail})


def safe(area: str, check: str):
    """Decorator: a check that crashes is reported as FAIL instead of stopping the verifier."""
    def deco(fn):
        def run(*a, **k):
            try:
                fn(*a, **k)
            except Exception as exc:  # noqa: BLE001
                add(area, check, "FAIL", f"check could not run: {exc!r}")
        return run
    return deco


# ---------------------------------------------------------------- data
@safe("data", "freshness and provenance")
def check_data(run: Path, man: dict) -> None:
    sha = man.get("data_commit_sha", "")
    add("data", "data commit recorded", "PASS" if re.fullmatch(r"[0-9a-f]{40}", sha) else "FAIL",
        f"data commit {sha[:7] or 'missing'} ({man.get('data_repo')})")
    if man.get("mode") == "latest":
        age = (pd.Timestamp(date.today()) - pd.Timestamp(man["last_price_date"])).days
        st = "PASS" if age <= 4 else "WARN" if age <= 7 else "FAIL"
        add("data", "price data freshness", st, f"last price date {man['last_price_date']} ({age} calendar days old)")
    else:
        add("data", "price data freshness", "PASS", f"historical run as of {man['as_of']}")
    cov = man["coverage"]
    worst = min(cov.values())
    add("data", "coverage", "PASS" if worst >= 0.95 else "WARN" if worst >= 0.90 else "FAIL",
        f"prices {cov['prices']:.1%}, fundamentals {cov['fundamentals']:.1%}")
    xc = man.get("price_crosscheck")
    if xc is None:
        add("data", "Yahoo vs Twelve Data price cross-check", "WARN", "cross-check not run")
    else:
        st = {"PASS": "PASS", "WARN": "WARN"}.get(xc.get("status"), "WARN")
        add("data", "Yahoo vs Twelve Data price cross-check", st,
            f"{xc.get('status')}: median gap {xc.get('median_abs_diff_pct')}% on {xc.get('n')} tickers"
            if "n" in xc else f"{xc.get('status')}: {xc.get('reason')}")
    stale = man.get("revenue_period_older_than_200d", [])
    add("data", "fundamentals freshness", "PASS" if len(stale) <= 50 else "WARN",
        f"{len(stale)} companies with latest revenue period older than 200 days; "
        f"{len(man.get('shares_missing', []))} without a usable share count")


@safe("data", "total-return series and SPY vs FRED S&P 500")
def check_prices(run: Path, man: dict) -> None:
    tr = pd.read_parquet(run / "prices_tr.parquet", columns=["SPY"])
    raw = pd.read_parquet(run / "prices_raw.parquet", columns=["SPY"])
    t1 = tr.index.max()
    t0 = tr.index[tr.index <= t1 - pd.Timedelta(days=365)].max()
    tr_ret = tr.loc[t1, "SPY"] / tr.loc[t0, "SPY"] - 1
    px_ret = raw.loc[t1, "SPY"] / raw.loc[t0, "SPY"] - 1
    gap_div = tr_ret - px_ret
    add("data", "SPY total return includes dividends", "PASS" if 0.002 < gap_div < 0.04 else "FAIL",
        f"SPY 12m total return {tr_ret:.2%} vs price return {px_ret:.2%} (dividend effect {gap_div:+.2%})")
    fred = pd.read_csv(CACHE / man["data_commit_sha"] / "fred_daily.csv", index_col=0, parse_dates=True)["SP500"].dropna()
    f1 = fred.index[fred.index <= t1].max()
    f0 = fred.index[fred.index <= f1 - pd.Timedelta(days=365)].max()
    idx_ret = fred.loc[f1] / fred.loc[f0] - 1
    s1, s0 = raw["SPY"].asof(f1), raw["SPY"].asof(f0)
    spy_ret = s1 / s0 - 1
    gap = abs(spy_ret - idx_ret)
    add("data", "SPY vs S&P 500 index (FRED)", "PASS" if gap <= 0.005 else "WARN" if gap <= 0.015 else "FAIL",
        f"price return {f0.date()} to {f1.date()}: SPY {spy_ret:.2%} vs index {idx_ret:.2%} (gap {gap:.2%}, "
        "SPY fee ~0.09%/yr)")


# ---------------------------------------------------------------- macro
@safe("macro", "stress score recomputation")
def check_macro(run: Path, man: dict) -> dict:
    mac = read_json(run / "macro_stress.json")
    add("macro", "same run date", "PASS" if mac["as_of"] == man["as_of"] else "FAIL",
        f"macro as_of {mac['as_of']} vs data {man['as_of']}")
    i = mac["inputs"]
    sig = {"curve_inverted": int(i["t10y3m_21d_avg"] < 0),
           "credit_stress": int(i["baa10y_21d_avg"] > i["baa10y_threshold_mean_plus_1sd_36m"]),
           "sahm_rule": int(i["sahm_value"] >= 0.5)}
    s = sum(sig.values()) / 3
    w = {k: (1 - s) * W_NORMAL[k] + s * W_STRESS[k] for k in W_NORMAL}
    if mac.get("macro_in_score") is False:  # D29: macro is context only, the ranking uses the normal weights
        w = dict(W_NORMAL)
    ok = sig == mac["signals"] and abs(s - mac["stress_score_s"]) < 1e-3 and \
        all(abs(w[k] - mac["weights_applied"][k]) < 1e-6 for k in w)
    add("macro", "signals, s and weights recomputed", "PASS" if ok else "FAIL",
        f"recomputed s = {s:.3f}, signals {sig}; weights sum {sum(mac['weights_applied'].values()):.6f}")
    xc = mac.get("mcp_crosscheck", {})
    if isinstance(xc, dict) and "status" not in xc:
        bad = [k for k, v in xc.items() if not v.get("ok")]
        add("macro", "FRED history vs FRED MCP connector", "FAIL" if bad else "PASS",
            "max gap " + ", ".join(f"{k} {v['max_diff']}" for k, v in xc.items()) + (f"; mismatch {bad}" if bad else ""))
    else:
        add("macro", "FRED history vs FRED MCP connector", "WARN" if man.get("mode") == "latest" else "PASS",
            str(xc.get("reason", "skipped")))
    return mac


# ---------------------------------------------------------------- ranking
@safe("ranking", "integrity and independent recomputation")
def check_ranking(run: Path, man: dict, mac: dict) -> None:
    r = pd.read_csv(run / "ranking.csv", index_col=0)
    f = pd.read_csv(run / "factors.csv", index_col=0)
    sc = r[r["composite"].notna()]
    n = len(sc)
    ranks_ok = sorted(sc["rank"].astype(int)) == list(range(1, n + 1))
    sizes = sc["decile"].value_counts()
    sizes_ok = len(sizes) == 10 and sizes.max() - sizes.min() <= 1
    order_ok = (sc.sort_values("rank")["composite"].diff().dropna() <= 1e-12).all()
    lab = np.select([sc["decile"] == 10, sc["decile"] == 1], ["Top-ranked (decile 10)", "Bottom-ranked (decile 1)"], "Middle")
    labels_ok = (lab == sc["label"]).all()
    add("ranking", "ranks, deciles and labels consistent", "PASS" if ranks_ok and sizes_ok and order_ok and labels_ok else "FAIL",
        f"{n} scored, ranks 1..{n} unique={ranks_ok}, decile sizes {sizes.min()}-{sizes.max()}, "
        f"scores decreasing with rank={order_ok}, labels match deciles={labels_ok}")
    # independent recomputation of the composite from the stored z-scores and the weights
    w = mac["weights_applied"]
    nfac = {b: sum(1 for x in BLOCK_OF.values() if x == b) for b in w}
    rng = np.random.default_rng(7)
    sample = list(rng.choice(sc.index, size=min(25, n), replace=False)) + sc.index[:3].tolist() + sc.index[-3:].tolist()
    errs = []
    for t in dict.fromkeys(sample):
        fin = bool(f.loc[t, "is_financial"])
        num = den = 0.0
        for fac, b in BLOCK_OF.items():
            if fin and fac in FIN_EXCLUDED:
                continue
            nb = nfac[b] - (sum(1 for x in FIN_EXCLUDED if BLOCK_OF[x] == b) if fin else 0)
            z = f.loc[t, f"z_{fac}"]
            if pd.notna(z):
                num += w[b] / nb * z
                den += w[b] / nb
        errs.append(abs(num / den - r.loc[t, "composite"]))
    add("ranking", "composite scores recomputed independently", "PASS" if max(errs) < 1e-4 else "FAIL",
        f"{len(errs)} stocks recomputed from stored z-scores and weights; max difference {max(errs):.2e}")
    zc = [c for c in f.columns if c.startswith("z_")]
    worst, cells = 0.0, 0
    for c in zc:
        g = f.groupby("peer_group" if "peer_group" in f.columns else "sector")[c].agg(["mean", "count"])
        g = g[g["count"] >= 5]  # smaller cells use the cross-sectional z-score by design
        cells += len(g)
        worst = max(worst, float(g["mean"].abs().max()))
    add("ranking", "sector neutrality of z-scores", "PASS" if worst < 0.15 else "WARN",
        f"largest |mean z| within a peer group = {worst:.3f} over {cells} peer-group x factor cells with >= 5 stocks "
        "(winsorizing and the +/-3 cap move it slightly off 0)")
    mc = sc["market_cap"].dropna()
    add("ranking", "plausible market caps", "PASS" if mc.min() > 5e8 and mc.max() < 2e13 else "FAIL",
        f"from ${mc.min() / 1e9:.1f}B to ${mc.max() / 1e9:,.0f}B ({len(mc)} stocks)")
    pit = pd.read_parquet(run / "fundamentals_pit.parquet", columns=["filed", "available_date"])
    as_of = pd.Timestamp(man["as_of"])
    filed_ok = (pit["filed"] <= as_of).all()
    lag_ok = (pit["available_date"] > pit["filed"]).all()
    pending = int((pit["available_date"] > as_of).sum())
    add("ranking", "no look-ahead in fundamentals", "PASS" if filed_ok and lag_ok else "FAIL",
        f"all facts filed on or before {man['as_of']}={filed_ok}; every fact usable only after its filing day={lag_ok}; "
        f"{pending} facts filed on the last day are not yet usable and are excluded by the snapshot rule")


# ---------------------------------------------------------------- backtest
@safe("backtest", "consistency")
def check_backtest(run: Path, man: dict) -> None:
    if not (run / "backtest_summary.json").exists():
        add("backtest", "backtest available", "WARN", "no backtest in this run")
        return
    bs = read_json(run / "backtest_summary.json")
    m = pd.read_csv(run / "backtest_monthly.csv", parse_dates=["date", "fwd_end"])
    a = m[m["variant"] == "A_full"]
    add("backtest", "enough formation dates", "PASS" if len(a) >= 100 else "FAIL", f"{len(a)} formation dates per variant")
    la = (m["fwd_end"] <= pd.Timestamp(man["last_price_date"])).all() and (m["fwd_end"] > m["date"]).all()
    add("backtest", "forward windows inside the data", "PASS" if la else "FAIL",
        f"last forward end {m['fwd_end'].max().date()} <= last price {man['last_price_date']}")
    sp = (m["spread"] - (m["ret_top"] - m["ret_bottom"])).abs().max()
    rng_ok = m[["hit_top", "hit_bottom", "base_rate"]].stack().between(0, 1).all()
    mean_ok = abs(a["spread"].mean() - bs["variants"]["A_full"]["spread"]) < 1e-4 and \
        abs(a["hit_top"].mean() - bs["variants"]["A_full"]["hit_top"]) < 1e-4
    add("backtest", "metrics tie out", "PASS" if sp < 5e-6 and rng_ok and mean_ok else "FAIL",
        f"spread = top - bottom (max error {sp:.1e}); rates within [0,1]={rng_ok}; summary = mean of monthly={mean_ok}")
    same = bs.get("data_commit_sha") == man["data_commit_sha"]
    add("backtest", "backtest matches this data commit", "PASS" if same else "WARN",
        f"backtest built on {str(bs.get('data_commit_sha'))[:7]}, run uses {man['data_commit_sha'][:7]}")


# ---------------------------------------------------------------- news
@safe("news", "validity")
def check_news(run: Path, man: dict) -> None:
    p = run / "news_brief.json"
    if not p.exists():
        if not man.get("news_requested"):
            add("news", "sector news brief", "PASS", "not requested for this run (--with-news not set)")
        else:
            add("news", "sector news brief", "FAIL", "requested with --with-news but news_brief.json is missing")
        return
    nb = read_json(p)
    s0, s1 = pd.Timestamp(nb["window"]["start"]), pd.Timestamp(nb["window"]["end"]) + pd.Timedelta(days=1)
    items = [i for v in nb["sectors"].values() for i in v["items"]]
    bad = [i["headline"][:40] for i in items if not (s0 <= pd.Timestamp(i["date"]) <= s1)
           or not (str(i.get("url", "")).startswith("https://") or i.get("twelve_data_id"))]
    add("news", "every item dated in window with evidence", "PASS" if not bad else "FAIL",
        f"{len(items)} items checked" + (f"; invalid: {bad}" if bad else ""))
    covered = sum(1 for v in nb["sectors"].values() if v["n_items"] >= 2)
    add("news", "sector coverage", "PASS" if covered >= 6 else "WARN",
        f"{covered}/11 sectors with at least 2 valid items; {nb['n_items_rejected']} items rejected by validation")
    add("news", "labeled as qualitative", "PASS" if "not backtested" in nb.get("label", "") else "FAIL", nb.get("label", "missing"))


# ---------------------------------------------------------------- deliverables
def numbers_in(obj) -> list[float]:
    out = []
    if isinstance(obj, dict):
        for v in obj.values():
            out += numbers_in(v)
    elif isinstance(obj, list):
        for v in obj:
            out += numbers_in(v)
    elif isinstance(obj, bool):
        out.append(float(obj))
    elif isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, str):
        out += [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.?\d*", obj) if x.replace(",", "").replace(".", "").isdigit()]
    return out


@safe("deliverables", "figures trace to key_figures.json")
def check_deliverables(run: Path, man: dict) -> None:
    kf = read_json(run / "key_figures.json")
    r = pd.read_csv(run / "ranking.csv", index_col=0)
    top_ok = [x["ticker"] for x in kf["ranking"]["top_decile"]] == r[r["decile"] == 10].sort_values("rank").index.tolist()
    bot_ok = sorted(x["ticker"] for x in kf["ranking"]["bottom_decile"]) == sorted(r[r["decile"] == 1].index)
    bt_ok = True
    if kf.get("backtest"):
        bs = read_json(run / "backtest_summary.json")
        bt_ok = kf["backtest"]["variants"] == bs["variants"]
    add("deliverables", "key_figures.json matches the computed files", "PASS" if top_ok and bot_ok and bt_ok else "FAIL",
        f"top decile list identical={top_ok}, bottom decile identical={bot_ok}, backtest identical={bt_ok}")

    memo = (run / "pm_memo.md").read_text()
    allowed = numbers_in(kf) + [12, 1, 70, 30, 15, 200, 10, 50, 500, 3, 8, 2, 0]
    allowed = np.array(allowed)
    untraced = []
    for tok in re.findall(r"(?<![\w.])[-+]?\d[\d,]*\.?\d*%?", memo):
        is_pct = tok.endswith("%")
        x = float(tok.rstrip("%").replace(",", "").replace("+", ""))
        dec = len(tok.rstrip("%").split(".")[1]) if "." in tok else 0
        tol = 0.5 * 10 ** -dec + 1e-9
        cands = [abs(x)] + ([abs(x) / 100] if is_pct else [])
        tols = [tol] + ([tol / 100] if is_pct else [])
        if not any((np.abs(np.abs(allowed) - c) <= t).any() for c, t in zip(cands, tols)):
            untraced.append(tok)
    add("deliverables", "every memo figure traces to key_figures.json", "PASS" if not untraced else "FAIL",
        f"{len(re.findall(r'(?<![\w.])[-+]?\d[\d,]*\.?\d*%?', memo))} numbers checked" + (f"; untraced: {untraced[:10]}" if untraced else ""))

    # targeted: the key figures of the memo, re-read and compared one by one
    mism = []
    if kf.get("backtest"):
        a = kf["backtest"]["variants"]["A_full"]
        mm = re.search(r"IC ([+-][\d.]+) \(t ([+-][\d.]+)\), spread ([+-][\d.]+)%/yr, top decile vs RSP ([+-][\d.]+)%/yr, "
                       r"hit rate vs RSP ([\d.]+)% vs base rate ([\d.]+)%", memo)
        if not mm:
            mism.append("reliability line not found")
        else:
            want = [f"{a['ic']:+.3f}", f"{a['ic_t_nw']:+.1f}", f"{a['spread'] * 100:+.1f}", f"{a['excess_top_vs_rsp'] * 100:+.1f}",
                    f"{a['hit_top_rsp'] * 100:.1f}", f"{a['base_rate_rsp'] * 100:.1f}"]
            mism += [f"bottom line {g} vs {w}" for g, w in zip(mm.groups(), want) if g != w]
        names = {"A full model": "A_full", "B fundamentals only": "B_fundamental_only",
                 "C technical only": "C_technical_only", "D no macro overlay": "D_no_macro", "D with macro overlay": "D_with_macro"}
        for row in re.findall(r"^\| ([ABCD] [^|]+) \| ([\d.]+)% \| ([\d.]+)% \| ([+-][\d.]+)% \(([+-][\d.]+)\) \| ([+-][\d.]+)% \| ([+-][\d.]+) \|", memo, re.M):
            v = kf["backtest"]["variants"][names[row[0].strip()]]
            want = [f"{v['hit_top'] * 100:.1f}", f"{v['base_rate'] * 100:.1f}", f"{v['lift_top'] * 100:+.1f}",
                    f"{v['lift_top_t_nw']:+.1f}", f"{v['spread'] * 100:+.1f}", f"{v['ic']:+.3f}"]
            mism += [f"{row[0].strip()} {g} vs {w}" for g, w in zip(row[1:], want) if g != w]
    by_t = {x["ticker"]: x for x in kf["ranking"]["top_decile"] + kf["ranking"]["bottom_decile"]}
    rows = re.findall(r"^\| (\d+) \| ([A-Z.]+) \| [^|]+ \| [^|]+ \| ([+-][\d.]+) \|", memo, re.M)
    for rk_, t, sc_ in rows:
        x = by_t.get(t)
        if x is None or int(x["rank"]) != int(rk_) or f"{x['composite']:+.2f}" != sc_:
            mism.append(f"{t} rank/score {rk_}/{sc_}")
    add("deliverables", "key memo figures match key_figures.json", "PASS" if not mism and rows else "FAIL",
        f"{len(rows)} ranked rows + reliability line + backtest table compared" + (f"; mismatches: {mism[:6]}" if mism else ""))

    page = (run / "dashboard.html").read_text()
    mt = re.search(r"const DATA = (\{.*?\});\n", page, re.S)
    emb = json.loads(mt.group(1).replace("<\\/", "</")) if mt else {}
    same = {k: v for k, v in emb.get("kf", {}).items() if k not in ("generated_at_utc", "verification")} == \
           {k: v for k, v in kf.items() if k not in ("generated_at_utc", "verification")}
    add("deliverables", "dashboard data = key_figures.json", "PASS" if same else "FAIL",
        "figures embedded in the dashboard are identical to key_figures.json" if same else "dashboard payload differs")

    disc = kf["disclaimer"]
    xls = next(run.glob("sp500_future_perf_*.xlsx"), None)
    about = pd.read_excel(xls, sheet_name="About") if xls else pd.DataFrame()
    has = disc in memo and "Not investment advice" in page and (about["Value"] == disc).any()
    add("deliverables", "disclaimer present", "PASS" if has else "FAIL", "memo, dashboard and Excel 'About' sheet")

    def advice_words(text: str) -> list[str]:
        text = text.replace(disc, "")
        return re.findall(r"\b(strong buy|buy|sell|overweight|underweight)\b", text, re.I)
    memo_wo_news = "\n".join(l for l in memo.splitlines() if not l.startswith("> -"))
    hits = advice_words(memo_wo_news) + advice_words(re.sub(r"<[^>]+>", " ", page.split("const DATA")[0]))
    news_hits = advice_words("\n".join(l for l in memo.splitlines() if l.startswith("> -")))
    add("deliverables", "no buy/sell language", "FAIL" if hits else "WARN" if news_hits else "PASS",
        f"model text: {hits or 'none'}; quoted news headlines: {news_hits or 'none'}")


@safe("security", "no secrets in files")
def check_secrets(run: Path) -> None:
    pat = re.compile(r"(api[_-]?key\s*[=:]\s*['\"]?[A-Za-z0-9]{16,}|\bsk-[A-Za-z0-9]{20,}|\bghp_[A-Za-z0-9]{20,}|"
                     r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f]))")
    files = [p for p in ROOT.rglob("*") if p.is_file() and p.suffix in {".py", ".md", ".json", ".html", ".txt", ".yml", ".yaml"}
             and "cache" not in p.parts and "runs" not in p.parts and ".git" not in p.parts]
    files += [p for p in run.iterdir() if p.suffix in {".json", ".md", ".csv", ".html"}]
    found = []
    for p in files:
        txt = p.read_text(errors="ignore")
        if p.name == "dashboard.html":  # skip the embedded Chart.js library
            txt = txt.split("const DATA")[1] if "const DATA" in txt else txt
        for mm in pat.finditer(txt):
            found.append(f"{p.name}: {mm.group(0)[:12]}...")
    add("security", "no API key or token in plugin or outputs", "PASS" if not found else "FAIL",
        f"{len(files)} files scanned" + (f"; suspicious: {found[:5]}" if found else ""))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--cache", default="cache")
    args = ap.parse_args()
    global CACHE
    CACHE = Path(args.cache)
    run = Path(args.run)
    man = read_json(run / "data_manifest.json")
    check_data(run, man)
    check_prices(run, man)
    mac = read_json(run / "macro_stress.json")
    check_macro(run, man)
    check_ranking(run, man, mac)
    check_backtest(run, man)
    check_news(run, man)
    check_deliverables(run, man)
    check_secrets(run)

    counts = {s: sum(c["status"] == s for c in CHECKS) for s in ("PASS", "WARN", "FAIL")}
    status = "FAIL" if counts["FAIL"] else "WARN" if counts["WARN"] else "PASS"
    write_json(run / "verification_report.json", {"skill": "results-verifier", "generated_at_utc": now_utc(),
                                                   "as_of": man["as_of"], "status": status, "counts": counts, "checks": CHECKS})
    lines = [f"# Verification report - {man['as_of']}: **{status}**", "",
             f"{counts['PASS']} PASS · {counts['WARN']} WARN · {counts['FAIL']} FAIL", "",
             "| Area | Check | Status | Detail |", "|---|---|---|---|"]
    lines += [f"| {c['area']} | {c['check']} | {c['status']} | {c['detail']} |" for c in CHECKS]
    (run / "verification_report.md").write_text("\n".join(lines) + "\n")
    for c in CHECKS:
        print(f"[{c['status']}] {c['area']} - {c['check']}: {c['detail']}")
    print(f"\nOVERALL: {status} {counts}")


if __name__ == "__main__":
    main()
