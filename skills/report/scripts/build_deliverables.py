"""report: build the portfolio-manager outputs from the computed files.

Usage:
    python build_deliverables.py --run runs/<as_of>            # before verification
    python build_deliverables.py --run runs/<as_of> --finalize # after verify (adds the status)

Writes key_figures.json (single source of truth: every figure shown anywhere comes from it),
sp500_outlook_<as_of>.xlsx, pm_memo.md and dashboard.html.
"""
from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from sp500fp.factors import FACTORS  # noqa: E402
from sp500fp.io import now_utc, read_json, write_json  # noqa: E402

DISCLAIMER = ("Not investment advice. This tool ranks stocks on historical data and pre-registered factors; "
              "it presents findings and trade-offs, not recommendations to buy or sell any security.")
TEMPLATE = Path(__file__).resolve().parent / "dashboard_template.html"
CHARTJS = Path(__file__).resolve().parents[1] / "assets" / "chart.umd.min.js"


def pct(x, d=1):
    return "n/a" if x is None or pd.isna(x) else f"{x * 100:+.{d}f}%"


def pct0(x, d=1):
    return "n/a" if x is None or pd.isna(x) else f"{x * 100:.{d}f}%"


def load(run: Path) -> dict:
    j = lambda n: read_json(run / n) if (run / n).exists() else None  # noqa: E731
    return {"manifest": j("data_manifest.json"), "macro": j("macro_stress.json"),
            "ranking_summary": j("ranking_summary.json"), "backtest": j("backtest_summary.json"),
            "news": j("news_brief.json"), "verification": j("verification_report.json"),
            "ranking": pd.read_csv(run / "ranking.csv", index_col=0),
            "factors": pd.read_csv(run / "factors.csv", index_col=0),
            "yearly": pd.read_csv(run / "backtest_yearly.csv") if (run / "backtest_yearly.csv").exists() else None,
            "fic": pd.read_csv(run / "backtest_factor_ic.csv") if (run / "backtest_factor_ic.csv").exists() else None,
            "stress_hist": pd.read_csv(run / "macro_stress_history.csv")}


def reliability_sentence(a: dict) -> str:
    """v1.1 (D26): led by the rank IC and its Newey-West t, the top-minus-bottom spread and the top decile vs RSP."""
    ic, t, spread, rsp = a["ic"], a["ic_t_nw"], a["spread"], a["excess_top_vs_rsp"]
    if ic > 0 and t >= 2 and spread > 0 and rsp > 0:
        return "Over the backtest, higher-ranked stocks did better, with statistical significance."
    if ic > 0 and spread > 0:
        return ("Over the backtest, higher-ranked stocks did somewhat better, but the evidence is not statistically "
                "significant. Treat the ranking as a structured screen, not as a forecast.")
    return ("Over the backtest, the model did NOT show a reliable edge: higher-ranked stocks did not reliably do better "
            "than lower-ranked ones. Treat the ranking as a structured screen, not as a forecast.")


PLUGIN_ROOT = Path(__file__).resolve().parents[3]
VERSION_FILES = [("v1.0 (pre-registered)", "docs/results/v1.0/backtest_summary.json",
                  "current members already in the index"),
                 ("v1.1 model, v1.0 universe", "docs/results/v1.1-model-on-v1.0-universe/backtest_summary.json",
                  "current members already in the index")]
VKEYS = ["ic", "ic_t_nw", "spread", "spread_t_nw", "excess_top_vs_spy", "excess_top_vs_rsp", "hit_top", "base_rate"]


def versions_table(bt: dict) -> list[dict]:
    """Archived results of earlier versions next to this run (D: v1.0 numbers are never replaced)."""
    rows = []
    for label, rel, uni in VERSION_FILES:
        f = PLUGIN_ROOT / rel
        if f.exists():
            v = json.loads(f.read_text())["variants"]["A_full"]
            if "ic_t_nw" not in v:
                continue
            rows.append({"label": label, "universe": uni, **{k: v[k] for k in VKEYS}})
    a = bt["variants"]["A_full"]
    rows.append({"label": "v1.1 (this run)", "universe": "index members at each date (change log)"
                 if bt.get("universe_mode") == "historical_membership" else "current members already in the index",
                 **{k: a[k] for k in VKEYS}})
    return rows


def universe_caveat(bt: dict | None) -> str:
    """Survivorship caveat that matches the universe the backtest actually used (D35)."""
    if bt and bt.get("universe_mode") == "historical_membership":
        cov = bt.get("removed_names_coverage") or {}
        used, removed = cov.get("used_in_backtest"), cov.get("removed_since_2015")
        part = (f"{used} of the {removed} companies removed since 2015 are included"
                if used is not None and removed else "companies removed since 2015 are included only")
        return ("Backtest universe = S&P 500 members at each formation date, rebuilt from the Wikipedia change log; "
                f"{part} (those with Yahoo prices and SEC filings before removal), so some survivorship bias remains.")
    return ("Backtest universe = current S&P 500 members that were already in the index at each date; companies "
            "removed since then are missing (residual survivorship bias).")


def is_forecast(bt: dict | None) -> bool:
    """D31: call names 'expected outperformers' only if the 12-month IC is significant (t >= 2)."""
    return bool(bt) and bt["variants"]["A_full"]["ic"] > 0 and bt["variants"]["A_full"]["ic_t_nw"] >= 2


def key_figures(d: dict) -> dict:
    m, mac, rs, bt, r = d["manifest"], d["macro"], d["ranking_summary"], d["backtest"], d["ranking"]
    cols = ["name", "sector", "rank", "decile", "composite", "coverage", "market_cap", "top_positive_drivers",
            "top_negative_drivers"]
    top = r[r["decile"] == 10].sort_values("rank")[cols]
    bot = r[r["decile"] == 1].sort_values("rank", ascending=False)[cols]
    rec = lambda df: [{"ticker": t, **{k: (None if pd.isna(v) else v) for k, v in row.items()}}  # noqa: E731
                      for t, row in df.round(4).iterrows()]
    kf = {
        "generated_at_utc": now_utc(), "as_of": m["as_of"], "mode": m.get("mode"),
        "question": "Which S&P 500 stocks will outperform and underperform SPY over the next 12 months?",
        "definition": "Outperform = 12-month forward total return above SPY's total return over the same window.",
        "data": {"data_repo": m["data_repo"], "data_commit_sha": m["data_commit_sha"],
                 "last_price_date": m["last_price_date"], "companies": m["universe"]["companies_after_share_class_dedup"],
                 "eligible": m["universe"]["eligible"], "price_crosscheck": m.get("price_crosscheck")},
        "macro": {"stress_score_s": mac["stress_score_s"], "signals": mac["signals"], "inputs": mac["inputs"],
                  "weights_applied": mac["weights_applied"], "macro_in_score": mac.get("macro_in_score", True), "fred_mcp_check_ok":
                      all(v.get("ok") for v in mac["mcp_crosscheck"].values()) if isinstance(mac["mcp_crosscheck"], dict)
                      and "status" not in mac["mcp_crosscheck"] else None},
        "ranking": {"n_scored": rs["n_scored"], "n_eligible": rs["n_eligible"], "not_scored": rs["not_scored"],
                    "median_coverage": rs["median_coverage"], "decile_sizes": rs["decile_sizes"],
                    "top_decile": rec(top), "bottom_decile": rec(bot),
                    "top_decile_sector_mix": rs["top_decile_sector_mix"],
                    "bottom_decile_sector_mix": rs["bottom_decile_sector_mix"]},
        "backtest": None, "news": None, "verification": None,
        "caveats": [
            universe_caveat(bt),
            "Deciles are equal-weighted while SPY is cap-weighted; RSP (equal-weight S&P 500) isolates the size effect.",
            "Fundamentals are point-in-time from SEC filings; some companies have stale or missing filings "
            f"({len(m.get('revenue_period_older_than_200d', []))} with revenue older than 200 days, "
            f"{len(m.get('shares_missing', []))} without a usable share count).",
            "Sector news is qualitative context (model judgment, not backtested) and never changes a score.",
        ],
        "disclaimer": DISCLAIMER,
        "n_factors": int(len(FACTORS)),
    }
    if bt:
        a = bt["variants"]["A_full"]
        kf["backtest"] = {"period": bt["period"], "variants": bt["variants"],
                          "factor_ic_diagnostic": bt.get("factor_ic_diagnostic"),
                          "horizons": bt.get("horizons_variant_A_vs_RSP"), "macro_rule": bt.get("macro_rule"),
                          "universe_mode": bt.get("universe_mode"), "removed_names_used": bt.get("removed_names_used"),
                          "removed_names_coverage": bt.get("removed_names_coverage"),
                          "versions": versions_table(bt),
                          "reliability_sentence": reliability_sentence(a)}
    if d["news"]:
        n = d["news"]
        kf["news"] = {"window": n["window"], "label": n["label"], "n_accepted": n["n_items_accepted"],
                      "n_rejected": n["n_items_rejected"],
                      "sectors": {s: {k: v[k] for k in ("n_items", "net_tone", "tone_label", "flagged_ranked_names", "items")}
                                  for s, v in n["sectors"].items()}}
    if d["verification"]:
        v = d["verification"]
        kf["verification"] = {"status": v["status"], "counts": v["counts"],
                              "issues": [c for c in v["checks"] if c["status"] != "PASS"]}
    return kf


def build_excel(d: dict, kf: dict, path: Path) -> None:
    r, f = d["ranking"], d["factors"]
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        about = pd.DataFrame({"Item": ["Question", "Definition", "As-of date", "Data commit", "Macro stress s",
                                       "Stocks scored", "Backtest reading", "Verification", "Disclaimer"],
                              "Value": [kf["question"], kf["definition"], kf["as_of"], kf["data"]["data_commit_sha"][:7],
                                        kf["macro"]["stress_score_s"], f"{kf['ranking']['n_scored']}/{kf['ranking']['n_eligible']}",
                                        kf["backtest"]["reliability_sentence"] if kf["backtest"] else "unavailable",
                                        kf["verification"]["status"] if kf["verification"] else "pending",
                                        kf["disclaimer"]]})
        about.to_excel(xw, sheet_name="About", index=False)
        cols = ["name", "sector", "rank", "decile", "label", "composite", "coverage", "market_cap",
                "block_value", "block_quality", "block_growth", "block_momentum", "block_low_vol", "block_trend",
                "top_positive_drivers", "top_negative_drivers"]
        r[cols].to_excel(xw, sheet_name="Ranking")
        r[r["decile"] == 10][cols].to_excel(xw, sheet_name="Top decile")
        r[r["decile"] == 1].sort_values("rank", ascending=False)[cols].to_excel(xw, sheet_name="Bottom decile")
        f.to_excel(xw, sheet_name="Factors (raw + z)")
        if kf["backtest"]:
            pd.DataFrame(kf["backtest"]["variants"]).T.to_excel(xw, sheet_name="Backtest summary")
            d["yearly"].to_excel(xw, sheet_name="Backtest by year", index=False)
            if kf["backtest"].get("horizons"):
                pd.DataFrame(kf["backtest"]["horizons"]).T.rename_axis("horizon_vs_RSP").to_excel(xw, sheet_name="Horizons")
        pd.DataFrame([{"signal": k, "on": v} for k, v in kf["macro"]["signals"].items()] +
                     [{"signal": f"weight_{k}", "on": v} for k, v in kf["macro"]["weights_applied"].items()]) \
            .to_excel(xw, sheet_name="Macro", index=False)
        d["stress_hist"].to_excel(xw, sheet_name="Macro history", index=False)
        if kf["news"]:
            rows = [{"sector": s, "tone": v["tone_label"], **{k: i.get(k) for k in
                     ("date", "headline", "source", "url", "twelve_data_id", "impact", "rationale")}}
                    for s, v in kf["news"]["sectors"].items() for i in v["items"]]
            pd.DataFrame(rows).to_excel(xw, sheet_name="Sector news", index=False)
        if kf["verification"]:
            pd.DataFrame(d["verification"]["checks"]).to_excel(xw, sheet_name="Verification", index=False)
        for ws in xw.book.worksheets:
            ws.freeze_panes = "B2"
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col[:60])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)


def build_memo(kf: dict) -> str:
    mac, rk, bt = kf["macro"], kf["ranking"], kf["backtest"]
    L = []
    L.append(f"# S&P 500 12-month outlook vs SPY - PM memo ({kf['as_of']})\n")
    if kf["verification"]:
        v = kf["verification"]
        L.append(f"**Verification: {v['status']}** ({v['counts'].get('PASS', 0)} pass, {v['counts'].get('WARN', 0)} warn, "
                 f"{v['counts'].get('FAIL', 0)} fail)\n")
    L.append(f"*{kf['disclaimer']}*\n")
    L.append("## Bottom line\n")
    L.append(f"- {rk['n_scored']} of {rk['n_eligible']} eligible S&P 500 stocks were ranked on {kf['n_factors']} point-in-time factors "
             f"(70% fundamental, 30% technical), compared within peer groups (sector; banks and insurers apart).")
    L.append(f"- Macro stress score s = {mac['stress_score_s']} (curve inverted: {mac['signals']['curve_inverted']}, "
             f"credit stress: {mac['signals']['credit_stress']}, Sahm rule: {mac['signals']['sahm_rule']}), "
             + (f"so the weights are {'normal' if mac['stress_score_s'] == 0 else 'tilted toward quality and low volatility'}."
                if mac.get("macro_in_score", True) else
                "shown as context only: the backtest did not support adjusting the weights with it, so the ranking "
                "uses the normal weights."))
    if bt:
        a = bt["variants"]["A_full"]
        L.append(f"- How much to trust it: {bt['reliability_sentence']} (IC {a['ic']:+.3f} (t {a['ic_t_nw']:+.1f}), "
                 f"spread {pct(a['spread'])}/yr, top decile vs RSP {pct(a['excess_top_vs_rsp'])}/yr, "
                 f"hit rate vs RSP {pct0(a['hit_top_rsp'])} vs base rate {pct0(a['base_rate_rsp'])}, "
                 f"{bt['period']['first_formation']} to {bt['period']['last_formation']}).")
    fc = is_forecast(bt)
    L.append(f"\n## {'Expected outperformers' if fc else 'Top-ranked names'} (decile 10, first 15)\n")
    L.append("| Rank | Ticker | Company | Sector | Score | Main drivers |\n|---|---|---|---|---|---|")
    for x in rk["top_decile"][:15]:
        L.append(f"| {int(x['rank'])} | {x['ticker']} | {x['name']} | {x['sector']} | {x['composite']:+.2f} | {x['top_positive_drivers']} |")
    L.append(f"\n## {'Expected underperformers' if fc else 'Bottom-ranked names'} (decile 1, last 15)\n")
    L.append("| Rank | Ticker | Company | Sector | Score | Main drags |\n|---|---|---|---|---|---|")
    for x in rk["bottom_decile"][:15]:
        L.append(f"| {int(x['rank'])} | {x['ticker']} | {x['name']} | {x['sector']} | {x['composite']:+.2f} | {x['top_negative_drivers']} |")
    L.append("\nFull lists (about 50 names each) and every factor value: see the Excel file.\n")
    if bt:
        L.append("## Backtest (model v1.1; block weights pre-registered in v1.0, never tuned)\n")
        L.append("| Variant | Hit top | Base rate | Lift (t) | Spread D10-D1 | IC | Top vs SPY | Top vs RSP |\n|---|---|---|---|---|---|---|---|")
        names = {"A_full": "A full model", "B_fundamental_only": "B fundamentals only",
                 "C_technical_only": "C technical only", "D_no_macro": "D no macro overlay", "D_with_macro": "D with macro overlay"}
        for k, v in bt["variants"].items():
            L.append(f"| {names[k]} | {pct0(v['hit_top'])} | {pct0(v['base_rate'])} | {pct(v['lift_top'])} ({v['lift_top_t_nw']:+.1f}) | "
                     f"{pct(v['spread'])} | {v['ic']:+.3f} | {pct(v['excess_top_vs_spy'])} | {pct(v['excess_top_vs_rsp'])} |")
        L.append("")
        if bt.get("versions"):
            L.append("### Model versions side by side (full model A)\n")
            L.append("| Version | Universe | IC (t) | Spread D10-D1 (t) | Top vs SPY | Top vs RSP |\n|---|---|---|---|---|---|")
            for v in bt["versions"]:
                L.append(f"| {v['label']} | {v['universe']} | {v['ic']:+.3f} ({v['ic_t_nw']:+.1f}) | {pct(v['spread'])} "
                         f"({v['spread_t_nw']:+.1f}) | {pct(v['excess_top_vs_spy'])} | {pct(v['excess_top_vs_rsp'])} |")
            L.append("\nv1.0 is the pre-registered model and is never overwritten; the middle row isolates the model "
                     "changes from the universe change.\n")
        if bt.get("horizons"):
            h = bt["horizons"]
            L.append("Same ranking at other horizons (vs RSP, diagnostic): " + "; ".join(
                f"{k}: IC {h[k]['mean_ic']:+.3f} (t {h[k]['ic_t_nw']:+.1f})" for k in ("1m", "3m", "12m") if k in h) + ".\n")
    if not kf["news"]:
        L.append("*News brief not requested for this run (use --with-news).*\n")
    if kf["news"]:
        n = kf["news"]
        L.append("## > Brief note to take into account - sector news\n")
        L.append(f"> *{n['label']}* Window {n['window']['start']} to {n['window']['end']}; "
                 f"{n['n_accepted']} items accepted, {n['n_rejected']} rejected by validation.\n>")
        for s, v in n["sectors"].items():
            if not v["items"]:
                continue
            flag = f" Ranked names mentioned: {', '.join(v['flagged_ranked_names'])}." if v["flagged_ranked_names"] else ""
            L.append(f"> **{s}: {v['tone_label']}** ({v['n_items']} items).{flag}")
            for i in v["items"]:
                ref = i.get("url") or f"Twelve Data release {i.get('twelve_data_id')}"
                L.append(f"> - {i['date']} - {i['source']}: \"{i['headline']}\" (impact {i['impact']:+d}) - {i['rationale']} [{ref}]")
            L.append(">")
        L.append("")
    L.append("## Caveats\n")
    L += [f"- {c}" for c in kf["caveats"]]
    if kf["verification"] and kf["verification"]["issues"]:
        L.append("\n## Verification notes\n")
        L += [f"- **{c['status']}** {c['check']}: {c['detail']}" for c in kf["verification"]["issues"]]
    L.append(f"\nData: {kf['data']['data_repo']} @ {kf['data']['data_commit_sha'][:7]} (Wikipedia, Yahoo Finance, SEC EDGAR, "
             "FRED) + FRED and Twelve Data MCP connectors. Built by the sp500-outlook plugin (Team 3, JCU).")
    return "\n".join(L) + "\n"


def build_dashboard(d: dict, kf: dict, path: Path) -> None:
    payload = {
        "kf": kf,
        "yearly": d["yearly"][d["yearly"]["variant"] == "A_full"][["formation_year", "excess_top_vs_spy", "spread"]]
                  .round(4).to_dict("records") if d["yearly"] is not None else [],
        "stress": d["stress_hist"][["date", "s"]].to_dict("records"),
        "fic": ({c: round(float(d["fic"][c].mean()), 4) for c in d["fic"].columns if c != "date"}
                if d["fic"] is not None else {}),
    }
    page = TEMPLATE.read_text().replace("__PAYLOAD__", json.dumps(payload, default=str).replace("</", "<\\/"))
    page = page.replace("__CHARTJS__", CHARTJS.read_text().replace("</script", "<\\/script"))
    page = page.replace("__TITLE__", html.escape(f"S&P 500 12-month outlook vs SPY - {kf['as_of']}"))
    path.write_text(page)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--finalize", action="store_true")
    a = ap.parse_args()
    run = Path(a.run)
    d = load(run)
    if not a.finalize:
        d["verification"] = None
    kf = key_figures(d)
    write_json(run / "key_figures.json", kf)
    xlsx = run / f"sp500_outlook_{kf['as_of']}.xlsx"
    build_excel(d, kf, xlsx)
    (run / "pm_memo.md").write_text(build_memo(kf))
    build_dashboard(d, kf, run / "dashboard.html")
    status = kf["verification"]["status"] if kf["verification"] else "pending verification"
    print(f"deliverables built ({status}): key_figures.json, {xlsx.name}, pm_memo.md, dashboard.html")


if __name__ == "__main__":
    main()
