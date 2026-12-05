"""market-data-prep: download the pinned data snapshot and build clean, point-in-time inputs.

Usage:
    python prep_data.py [--as-of YYYY-MM-DD|latest] [--runs runs] [--sha <commit>] [--cache cache]

Writes to runs/<as_of>/:
    universe.csv, prices_tr.parquet, prices_raw.parquet, fundamentals_pit.parquet,
    crosscheck_request.json, data_manifest.json
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from sp500fp.fundamentals import build_pit, snapshot  # noqa: E402
from sp500fp.io import DATA_REPO, RAW_URL, gate, now_utc, read_json, run_dir, write_json  # noqa: E402
from sp500fp.universe import is_balance_sheet_financial, sector_from_sic  # noqa: E402

FILES = ["manifest.json", "constituents.csv", "prices_adjclose.csv.gz", "prices_close.csv.gz",
         "splits.csv", "fundamentals_long.csv.gz"]
PREFERRED_CLASS = {"GOOGL", "FOXA", "NWSA"}  # one share class per company
BALANCE_SHEET_FINANCIALS = {  # sub-industries where leverage / FCF are not meaningful
    "Diversified Banks", "Regional Banks", "Asset Management & Custody Banks",
    "Investment Banking & Brokerage", "Consumer Finance", "Property & Casualty Insurance",
    "Life & Health Insurance", "Multi-line Insurance", "Reinsurance", "Multi-Sector Holdings",
}
OPTIONAL_FILES = ["constituent_changes.csv", "removed_metadata.csv", "prices_removed_adjclose.csv.gz",
                  "prices_removed_close.csv.gz", "splits_removed.csv", "fundamentals_removed_long.csv.gz"]
CROSSCHECK = ["SPY", "AAPL", "MSFT", "JPM", "XOM", "JNJ", "PG", "NVDA"]


def latest_sha() -> str:
    out = subprocess.run(["git", "ls-remote", f"https://github.com/{DATA_REPO}", "refs/heads/main"],
                         capture_output=True, text=True, timeout=60)
    gate(out.returncode == 0 and out.stdout.strip() != "", f"cannot reach GitHub repo {DATA_REPO}")
    return out.stdout.split()[0]


def download(sha: str, cache: Path) -> Path:
    d = cache / sha
    d.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        target = d / name
        if not target.exists():
            urllib.request.urlretrieve(RAW_URL.format(repo=DATA_REPO, sha=sha, name=name), target)
    for name in OPTIONAL_FILES:  # v1.1 survivorship files: optional, the backtest falls back without them
        target = d / name
        if not target.exists():
            try:
                urllib.request.urlretrieve(RAW_URL.format(repo=DATA_REPO, sha=sha, name=name), target)
            except Exception:
                pass
    return d


def removed_universe(src: Path) -> pd.DataFrame | None:
    """Companies removed from the index since 2014 that have prices and SEC data (v1.1)."""
    if not all((src / f).exists() for f in OPTIONAL_FILES):
        return None
    meta = pd.read_csv(src / "removed_metadata.csv", dtype={"cik": str})
    meta = meta[meta["has_prices"] & meta["has_fundamentals"]].copy()
    meta["sector"] = meta["sic"].map(sector_from_sic)
    meta = meta[meta["sector"].notna()]
    meta["sub_industry"] = meta["sic_description"]
    meta["is_financial"] = meta["sic"].map(is_balance_sheet_financial)
    meta["date_added"] = None
    return meta[["ticker", "name", "sector", "sub_industry", "cik", "yahoo_ticker", "is_financial", "date_added",
                 "removal_date"]]


def build_universe(cons: pd.DataFrame) -> pd.DataFrame:
    cons = cons.copy()
    cons["cik"] = cons["cik"].astype(str).str.zfill(10)
    dup = cons["cik"].duplicated(keep=False)
    keep = ~dup | cons["ticker"].isin(PREFERRED_CLASS)
    # if a duplicated CIK has no preferred class, keep its first ticker alphabetically
    orphan = cons[dup].groupby("cik").filter(lambda g: not g["ticker"].isin(PREFERRED_CLASS).any())
    keep |= cons.index.isin(orphan.sort_values("ticker").drop_duplicates("cik").index)
    u = cons[keep].copy()
    u["is_financial"] = u["sub_industry"].isin(BALANCE_SHEET_FINANCIALS)
    return u.sort_values("ticker").reset_index(drop=True)


def raw_prices(close: pd.DataFrame, splits: pd.DataFrame) -> pd.DataFrame:
    """Undo later splits: raw(t) = split-adjusted close(t) x product of split ratios after t."""
    raw = close.copy()
    for t, g in splits.groupby("ticker"):
        if t not in raw.columns:
            continue
        factor = pd.Series(1.0, index=raw.index)
        for d, r in zip(pd.to_datetime(g["date"]), g["ratio"]):
            if r and r > 0:
                factor[raw.index < d] *= r
        raw[t] = raw[t] * factor
    return raw


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--as-of", default="latest")
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--sha", default=None)
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--with-news", action="store_true", help="the run will build the sector news brief")
    a = ap.parse_args()

    sha = a.sha or latest_sha()
    src = download(sha, Path(a.cache))
    manifest = read_json(src / "manifest.json")

    adj = pd.read_csv(src / "prices_adjclose.csv.gz", index_col=0, parse_dates=True)
    close = pd.read_csv(src / "prices_close.csv.gz", index_col=0, parse_dates=True)
    last_price_date = adj.index.max()
    as_of = last_price_date if a.as_of == "latest" else pd.Timestamp(a.as_of)
    gate(as_of <= last_price_date, f"as-of {as_of.date()} is after the last price date {last_price_date.date()}")
    as_of = adj.index[adj.index <= as_of].max()  # snap to the last trading day
    out = run_dir(str(as_of.date()), a.runs)

    # --- universe
    uni = build_universe(pd.read_csv(src / "constituents.csv"))
    tickers = uni["yahoo_ticker"].tolist()

    # --- prices (nothing after as_of)
    adj, close = adj.loc[:as_of], close.loc[:as_of]
    splits = pd.read_csv(src / "splits.csv")
    removed = removed_universe(src)
    if removed is not None:  # v1.1: add removed companies' prices (backtest only; never ranked today)
        adj_r = pd.read_csv(src / "prices_removed_adjclose.csv.gz", index_col=0, parse_dates=True).loc[:as_of]
        close_r = pd.read_csv(src / "prices_removed_close.csv.gz", index_col=0, parse_dates=True).loc[:as_of]
        new = [c for c in adj_r.columns if c not in adj.columns and c in set(removed["yahoo_ticker"])]
        adj = adj.join(adj_r[new], how="left")
        close = close.join(close_r[new], how="left")
        splits = pd.concat([splits, pd.read_csv(src / "splits_removed.csv")], ignore_index=True)
        removed = removed[removed["yahoo_ticker"].isin(new)]
    raw = raw_prices(close, splits)
    removed_dropped = {}
    adj.to_parquet(out / "prices_tr.parquet")
    raw.to_parquet(out / "prices_raw.parquet")
    have = [t for t in tickers if t in adj.columns and adj[t].loc[:as_of].notna().sum() > 0]
    coverage_px = len(have) / len(tickers)
    gate(coverage_px >= 0.90, f"price coverage {coverage_px:.0%} < 90%")
    gate(adj[["SPY", "RSP"]].loc[as_of].notna().all(), "benchmark SPY/RSP price missing at as-of date")

    # --- fundamentals (nothing filed after as_of)
    facts = pd.read_csv(src / "fundamentals_long.csv.gz", dtype={"cik": str})
    if removed is not None:
        fr = pd.read_csv(src / "fundamentals_removed_long.csv.gz", dtype={"cik": str})
        # Ticker-reuse guard: a removed company is kept only if its prices AND its SEC filings cover the year
        # before its removal date (a recycled ticker now used by another company fails this test).
        keep = []
        for _, m in removed.iterrows():
            rd = pd.Timestamp(m["removal_date"])
            n_px = adj.loc[rd - pd.Timedelta(days=400):rd, m["yahoo_ticker"]].notna().sum()
            ends = pd.to_datetime(fr.loc[fr["ticker"] == m["ticker"], "end"], errors="coerce")
            has_sec = ((ends >= rd - pd.Timedelta(days=550)) & (ends <= rd)).any()
            if rd < pd.Timestamp("2015-01-01"):
                removed_dropped[m["ticker"]] = "removed before the first formation date"
            elif n_px < 200:
                removed_dropped[m["ticker"]] = f"only {int(n_px)} prices in the year before removal (ticker reuse?)"
            elif not has_sec:
                removed_dropped[m["ticker"]] = "no SEC filing in the 18 months before removal (ticker reuse?)"
            else:
                keep.append(m["ticker"])
        removed = removed[removed["ticker"].isin(keep)]
        facts = pd.concat([facts, fr[fr["ticker"].isin(removed["ticker"])]], ignore_index=True)
    keep_t = set(uni["ticker"]) | (set(removed["ticker"]) if removed is not None else set())
    facts = facts[facts["ticker"].isin(keep_t) & (pd.to_datetime(facts["filed"]) <= as_of)]
    pit = build_pit(facts)
    pit.to_parquet(out / "fundamentals_pit.parquet", index=False)
    with_fund = set(pit.loc[pit["item"].isin(["revenue", "assets"]), "ticker"]) & set(uni["ticker"])
    coverage_f = len(with_fund) / len(uni)
    gate(coverage_f >= 0.90, f"fundamentals coverage {coverage_f:.0%} < 90%")

    # --- fundamentals freshness at as_of (reported, never hidden)
    snap = snapshot(pit, as_of)
    snap = snap.reindex(uni["ticker"])
    rev_age = (as_of - snap["revenue_end"]).dt.days
    item_cov = {k: round(float(snap[k].notna().mean()), 3) for k in
                ["revenue", "net_income", "cfo", "gross_profit", "assets", "equity", "debt", "shares"]}

    # --- eligibility at as_of
    n_obs = adj.reindex(columns=uni["yahoo_ticker"]).notna().sum()
    uni["n_price_obs"] = uni["yahoo_ticker"].map(n_obs).fillna(0).astype(int)
    uni["has_fundamentals"] = uni["ticker"].isin(with_fund)
    uni["eligible"] = (uni["n_price_obs"] >= 252) & uni["has_fundamentals"]
    uni.to_csv(out / "universe.csv", index=False)
    removed_cov = None
    if removed is not None:  # v1.1 universe for the backtest: current + removed members, with the change log
        full = pd.concat([uni.drop(columns=["n_price_obs", "has_fundamentals", "eligible"]), removed],
                         ignore_index=True)
        full.to_csv(out / "universe_full.csv", index=False)
        chg = pd.read_csv(src / "constituent_changes.csv")
        chg.to_csv(out / "constituent_changes.csv", index=False)
        meta = pd.read_csv(src / "removed_metadata.csv")
        post15 = meta[pd.to_datetime(meta["removal_date"]) >= "2015-01-01"]
        removed_cov = {"removed_since_2015": int(len(post15)),
                       "with_prices": int(post15["has_prices"].sum()),
                       "dropped_by_reuse_guard": {k: v for k, v in removed_dropped.items() if "before the first" not in v},
                       "used_in_backtest": int(len(removed)),
                       "share_used": round(len(removed) / max(len(post15), 1), 3),
                       "n_changes": int(len(chg))}

    # --- request for the Twelve Data spot-check (done by Claude through the MCP connector)
    write_json(out / "crosscheck_request.json", {
        "date": str(as_of.date()),
        "tickers": CROSSCHECK,
        "yahoo_close": {t: round(float(close.loc[as_of, t]), 4) for t in CROSSCHECK if t in close.columns},
        "instruction": "Fetch each ticker's daily close for `date` from Twelve Data and save "
                       "twelve_data_quotes.json as {ticker: close}.",
    })

    price_age = (pd.Timestamp.today().normalize() - last_price_date).days
    write_json(out / "data_manifest.json", {
        "skill": "market-data-prep",
        "generated_at_utc": now_utc(),
        "as_of": str(as_of.date()),
        "mode": "latest" if a.as_of == "latest" else "historical",
        "data_repo": f"https://github.com/{DATA_REPO}",
        "data_commit_sha": sha,
        "source_refresh_utc": manifest.get("last_updated_utc"),
        "last_price_date": str(last_price_date.date()),
        "price_age_days": price_age,
        "universe": {"constituents": int(len(pd.read_csv(src / "constituents.csv"))),
                     "companies_after_share_class_dedup": int(len(uni)),
                     "eligible": int(uni["eligible"].sum()),
                     "financials_special_treatment": int(uni["is_financial"].sum())},
        "coverage": {"prices": round(coverage_px, 4), "fundamentals": round(coverage_f, 4)},
        "missing_prices": sorted(set(tickers) - set(have)),
        "missing_fundamentals": sorted(set(uni["ticker"]) - with_fund),
        "ineligible": uni.loc[~uni["eligible"], "ticker"].tolist(),
        "pit_rows": int(len(pit)),
        "fundamentals_item_coverage": item_cov,
        "revenue_period_older_than_200d": sorted(rev_age[rev_age > 200].index.tolist()),
        "revenue_missing_or_stale_18m": sorted(rev_age[rev_age.isna()].index.tolist()),
        "shares_missing": sorted(snap.index[snap["shares"].isna()].tolist()),
        "news_requested": bool(a.with_news),
        "removed_coverage": removed_cov,
        "survivorship_note": ("Backtest universe rebuilt from the Wikipedia change log; removed companies without "
                              "Yahoo prices or SEC data are missing (see removed_coverage)." if removed_cov else
                              "Universe = current members already in the index at each date (change log unavailable)."),
    })
    print(f"as_of={as_of.date()} sha={sha[:7]} companies={len(uni)} eligible={int(uni['eligible'].sum())} "
          f"price_cov={coverage_px:.1%} fund_cov={coverage_f:.1%} pit_rows={len(pit)} -> {out}")


if __name__ == "__main__":
    main()
