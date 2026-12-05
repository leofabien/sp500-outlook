"""Point-in-time fundamentals from SEC XBRL facts.

Input: the long table written by the data repo (one row per reported fact, with its filing date).
Output: one row per (ticker, item, period_end) with
    value            the figure (TTM for flows, level for balance-sheet items)
    value_prev_year  the same item one year earlier (for growth / change factors)
    available_date   first business day AFTER the filing date: the figure may be used from then on.

Key rules (the reason this module exists):
- First-reported value wins. A period is often re-reported later as a comparative; we keep the
  earliest filing, so the backtest only sees what was actually known at the time.
- Several XBRL concepts can describe the same item (companies switched names over the years);
  per period we take the earliest-filed value across aliases, ties broken by alias priority.
- Flows are converted to trailing twelve months (TTM): the fiscal-year value at year ends, and the
  sum of the last four discrete quarters otherwise. Missing quarters are derived by differencing
  cumulative periods with the same start (FY - 9M, 9M - H1, H1 - Q1, stub years after a merger).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from pandas.tseries.offsets import BDay

FLOW_ITEMS = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
                "RevenuesNetOfInterestExpense"],
    "gross_profit": ["GrossProfit"],
    "cost_of_revenue": ["CostOfRevenue", "CostOfGoodsAndServicesSold"],
    # D35: some filers (e.g. BKNG) tag 10-K/10-Q net income only as "available to common"; last in priority
    "net_income": ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
    "shares_diluted": ["WeightedAverageNumberOfDilutedSharesOutstanding"],
}
STOCK_ITEMS = {
    "assets": ["Assets"],
    "liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "lt_debt": ["LongTermDebt"],
    "lt_debt_noncurrent": ["LongTermDebtNoncurrent"],
    "lt_debt_current": ["LongTermDebtCurrent"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "shares_cover": ["EntityCommonStockSharesOutstanding", "CommonStockSharesOutstanding"],
}


def _pick_first_reported(df: pd.DataFrame, aliases: list[str], keys: list[str]) -> pd.DataFrame:
    """Per period (keys), keep the earliest-filed fact across aliases (priority breaks ties)."""
    x = df[df["concept"].isin(aliases)].copy()
    if x.empty:
        return x
    x["prio"] = x["concept"].map({c: i for i, c in enumerate(aliases)})
    x = x.sort_values(["filed", "prio"])
    return x.drop_duplicates(keys, keep="first")


def _quarters(flow: pd.DataFrame) -> pd.DataFrame:
    """Discrete quarterly values (ticker, end, value, filed) incl. derived Q4."""
    q = flow[flow["dur"].between(80, 100)][["ticker", "start", "end", "value", "filed"]]
    # D35: a quarter = longer cumulative period minus a shorter one with the same start (within 7 days)
    # whose end is 80-100 days earlier: FY - 9M (Q4), 9M - H1, H1 - Q1, and stub years after a merger
    # or fiscal-year change (e.g. 8 Aug-31 Dec minus 8 Aug-30 Sep). Filed = the later of the two filings.
    cum = flow[flow["dur"].between(110, 380)]
    short = flow[flow["dur"].between(20, 290)]
    m = cum.merge(short, on="ticker", suffixes=("", "_s"))
    m = m[(m["start"] - m["start_s"]).abs().dt.days <= 7]
    m = m[(m["end"] - m["end_s"]).dt.days.between(80, 100)]
    derived = pd.DataFrame({
        "ticker": m["ticker"], "start": m["end_s"] + pd.Timedelta(days=1), "end": m["end"],
        "value": m["value"] - m["value_s"], "filed": m[["filed", "filed_s"]].max(axis=1),
    })
    # reported quarters win over derived ones filed the same day
    allq = pd.concat([q.assign(src=0), derived.assign(src=1)], ignore_index=True) \
        .sort_values(["filed", "src"], kind="stable").drop(columns="src")
    # a quarter ending within 7 days of another is the same quarter
    allq["end_key"] = allq["end"].dt.to_period("M")
    return allq.drop_duplicates(["ticker", "end_key"], keep="first").drop(columns="end_key")


def _ttm(flow: pd.DataFrame) -> pd.DataFrame:
    """TTM series: fiscal-year facts + rolling sum of 4 consecutive quarters."""
    fy = flow[flow["dur"].between(350, 380)][["ticker", "end", "value", "filed"]].copy()
    q = _quarters(flow).sort_values(["ticker", "end"])
    rows = []
    for t, g in q.groupby("ticker"):
        g = g.reset_index(drop=True)
        for i in range(3, len(g)):
            w = g.iloc[i - 3:i + 1]
            span = (w["end"].iloc[-1] - w["end"].iloc[0]).days
            if 255 <= span <= 290:  # four consecutive quarters
                rows.append((t, w["end"].iloc[-1], w["value"].sum(), w["filed"].max()))
    qt = pd.DataFrame(rows, columns=["ticker", "end", "value", "filed"])
    out = pd.concat([fy.assign(src=0), qt.assign(src=1)], ignore_index=True)
    out["end"] = pd.to_datetime(out["end"])
    out["filed"] = pd.to_datetime(out["filed"])
    out["end_key"] = out["end"].dt.to_period("M")
    out = out.sort_values(["src", "filed"]).drop_duplicates(["ticker", "end_key"], keep="first")
    return out.drop(columns=["end_key", "src"])


def _add_prev_year(df: pd.DataFrame) -> pd.DataFrame:
    """Attach the value of the period ending ~1 year earlier (330-400 days)."""
    df = df.sort_values(["ticker", "item", "end"]).reset_index(drop=True)
    prev = df[["ticker", "item", "end", "value", "filed"]].rename(
        columns={"end": "end_prev", "value": "value_prev_year", "filed": "filed_prev"})
    m = df.merge(prev, on=["ticker", "item"])
    gap = (m["end"] - m["end_prev"]).dt.days
    m = m[gap.between(330, 400)].copy()
    m["gap_err"] = (gap[gap.between(330, 400)] - 365).abs()
    m = m.sort_values("gap_err").drop_duplicates(["ticker", "item", "end"], keep="first")
    df = df.merge(m[["ticker", "item", "end", "value_prev_year"]], on=["ticker", "item", "end"], how="left")
    return df


def build_pit(facts: pd.DataFrame) -> pd.DataFrame:
    f = facts.copy()
    for c in ("start", "end", "filed"):
        f[c] = pd.to_datetime(f[c], errors="coerce")
    f = f.dropna(subset=["end", "filed", "value"])
    f["dur"] = (f["end"] - f["start"]).dt.days

    parts = []
    for item, aliases in FLOW_ITEMS.items():
        flow = _pick_first_reported(f[f["dur"].notna()], aliases, ["ticker", "start", "end"])
        if flow.empty:
            continue
        if item == "shares_diluted":  # average share count: keep the latest quarter, no summing
            s = flow[flow["dur"].between(80, 100)][["ticker", "end", "value", "filed"]]
        else:
            s = _ttm(flow)
        parts.append(s.assign(item=item))
        if item == "net_income":  # v1.1: discrete quarters too (earnings surprise = same quarter YoY)
            q = _quarters(flow)[["ticker", "end", "value", "filed"]]
            parts.append(q.assign(item="net_income_q"))
    for item, aliases in STOCK_ITEMS.items():
        inst = _pick_first_reported(f[f["dur"].isna()], aliases, ["ticker", "end"])
        if inst.empty:
            continue
        parts.append(inst[["ticker", "end", "value", "filed"]].assign(item=item))

    pit = pd.concat(parts, ignore_index=True)
    pit = _add_prev_year(pit)
    pit["available_date"] = (pit["filed"] + BDay(1)).dt.normalize()
    pit = pit.rename(columns={"end": "period_end"})
    return pit[["ticker", "item", "period_end", "value", "value_prev_year", "filed", "available_date"]] \
        .sort_values(["ticker", "item", "available_date"]).reset_index(drop=True)


MAX_STALENESS_DAYS = 548  # a figure whose period ended > 18 months before as_of is not used


def snapshot(pit: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Latest known value of every item per ticker at date `as_of` (wide table, one row per ticker).

    Only rows with available_date <= as_of are used: this is the no-look-ahead guarantee.
    Figures older than MAX_STALENESS_DAYS (by period end) are dropped as stale.
    Columns: <item>, <item>_prev, <item>_end (period end of the figure used), plus derived
    gross_profit (revenue - cost of revenue when not reported), debt and shares.
    """
    known = pit[(pit["available_date"] <= as_of)
                & ((as_of - pit["period_end"]).dt.days <= MAX_STALENESS_DAYS)]
    latest = known.sort_values(["period_end", "available_date"]).groupby(["ticker", "item"]).tail(1)
    wide = latest.pivot(index="ticker", columns="item", values="value")
    prev = latest.pivot(index="ticker", columns="item", values="value_prev_year").add_suffix("_prev")
    ends = latest.pivot(index="ticker", columns="item", values="period_end").add_suffix("_end")
    out = pd.concat([wide, prev, ends], axis=1)
    # derived items
    if "gross_profit" not in out:
        out["gross_profit"] = np.nan
    if {"revenue", "cost_of_revenue"} <= set(out.columns):
        gp = out["revenue"] - out["cost_of_revenue"]
        out["gross_profit"] = out["gross_profit"].fillna(gp)
    debt = out.get("lt_debt")
    alt = out.get("lt_debt_noncurrent", pd.Series(np.nan, index=out.index)).add(
        out.get("lt_debt_current", pd.Series(0.0, index=out.index)).fillna(0), fill_value=np.nan)
    out["debt"] = debt.fillna(alt) if debt is not None else alt
    # shares: some filers tag counts at the wrong scale or for one share class only.
    # 1) a count below 10 million shares is implausible for an S&P 500 company -> rejected;
    # 2) diluted average (whole company, quarterly) is preferred; the cover-page count is the fallback.
    dil = out.get("shares_diluted", pd.Series(np.nan, index=out.index))
    cov = out.get("shares_cover", pd.Series(np.nan, index=out.index))
    dil = dil.where(dil >= 1e7)
    cov = cov.where(cov >= 1e7)
    out["shares"] = dil.fillna(cov)
    out["shares_source"] = np.where(dil.notna(), "diluted", np.where(cov.notna(), "cover", "missing"))
    return out


def market_cap(snap: pd.DataFrame, raw_price: pd.Series, yahoo_of: pd.Series) -> pd.Series:
    """Point-in-time market cap = shares known at the date x raw (unadjusted) price at the date."""
    px = raw_price.reindex(yahoo_of.reindex(snap.index).values).values
    return pd.Series(snap["shares"].values * px, index=snap.index)
