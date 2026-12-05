"""Factor model shared by stock-factor-ranking (today) and ranking-backtest (every past month-end).

score_universe(t, ...) uses only data known at date t:
  - prices up to t (total-return series for technical factors, raw prices for market cap)
  - SEC figures with available_date <= t (via fundamentals.snapshot)

Pipeline: raw factor -> winsorize 2.5%/97.5% (cross-section) -> z-score within GICS sector
-> sign so that "higher = better" -> weighted average of available z-scores (block weight split
equally among the block's factors, renormalized over what is available) -> rank and deciles.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .fundamentals import market_cap, snapshot

# factor -> (block, sign). sign = +1 if a higher raw value is better, -1 otherwise.
FACTORS = {
    "earnings_yield": ("value", +1),
    "fcf_yield": ("value", +1),
    "book_to_market": ("value", +1),
    "roe": ("quality", +1),
    "gross_profitability": ("quality", +1),   # financials: replaced by ROA
    "leverage": ("quality", -1),              # financials: excluded
    "accruals": ("quality", -1),
    "revenue_growth": ("growth", +1),
    "delta_roa": ("growth", +1),
    "earnings_surprise": ("growth", +1),      # v1.1: same quarter YoY change in net income / assets
    "momentum_12_1": ("momentum", +1),
    "volatility_12m": ("low_vol", -1),
    "trend_200d": ("trend", +1),
}
BLOCKS = ["value", "quality", "growth", "momentum", "low_vol", "trend"]
FUNDAMENTAL_BLOCKS = ["value", "quality", "growth"]
TECHNICAL_BLOCKS = ["momentum", "low_vol", "trend"]
EXCLUDED_FOR_FINANCIALS = {"leverage", "fcf_yield", "accruals"}  # v1.1: accruals added
MIN_COVERAGE = 0.60


def _safe_div(a: pd.Series, b: pd.Series) -> pd.Series:
    return a / b.where(b != 0)


def raw_factors(t: pd.Timestamp, uni: pd.DataFrame, prices_tr: pd.DataFrame,
                prices_raw: pd.DataFrame, pit: pd.DataFrame) -> pd.DataFrame:
    """Raw (unstandardized) factor values per ticker at date t."""
    u = uni.set_index("ticker")
    snap = snapshot(pit, t).reindex(u.index)
    raw_px = prices_raw.loc[:t].iloc[-1]
    mcap = market_cap(snap, raw_px, u["yahoo_ticker"])
    mcap = mcap.where(mcap > 0)

    f = pd.DataFrame(index=u.index)
    f["market_cap"] = mcap
    # value
    f["earnings_yield"] = _safe_div(snap["net_income"], mcap)
    f["fcf_yield"] = _safe_div(snap["cfo"] - snap["capex"], mcap)
    f["book_to_market"] = _safe_div(snap["equity"], mcap)
    # quality
    eq, eq_prev = snap["equity"], snap.get("equity_prev")
    avg_eq = ((eq + eq_prev) / 2).where(eq_prev.notna(), eq) if eq_prev is not None else eq
    f["roe"] = _safe_div(snap["net_income"], avg_eq.where(avg_eq > 0))
    roa = _safe_div(snap["net_income"], snap["assets"])
    gp = _safe_div(snap["gross_profit"], snap["assets"])
    fin = u["is_financial"].astype(bool)
    f["gross_profitability"] = gp.where(~fin, roa)
    f["leverage"] = _safe_div(snap["debt"], snap["assets"])
    f["accruals"] = _safe_div(snap["net_income"] - snap["cfo"], snap["assets"])
    # growth
    rev_prev = snap.get("revenue_prev")
    f["revenue_growth"] = _safe_div(snap["revenue"], rev_prev.where(rev_prev > 0)) - 1
    roa_prev = _safe_div(snap.get("net_income_prev"), snap.get("assets_prev"))
    f["delta_roa"] = roa - roa_prev
    niq, niq_prev = snap.get("net_income_q"), snap.get("net_income_q_prev")
    f["earnings_surprise"] = _safe_div(niq - niq_prev, snap["assets"]) if niq is not None and niq_prev is not None \
        else np.nan
    # technical (total-return prices up to t)
    px = prices_tr.loc[:t].reindex(columns=u["yahoo_ticker"])
    px.columns = u.index
    if len(px) >= 253:
        p_t, p_21, p_252 = px.iloc[-1], px.iloc[-22], px.iloc[-253]
        f["momentum_12_1"] = p_21 / p_252 - 1
        rets = px.iloc[-253:].pct_change(fill_method=None).iloc[1:]
        f["volatility_12m"] = rets.std() * np.sqrt(252)
        enough = rets.notna().sum() >= 200
        f["volatility_12m"] = f["volatility_12m"].where(enough)
        f["momentum_12_1"] = f["momentum_12_1"].where(enough)
        f["trend_200d"] = p_t / px.iloc[-200:].mean() - 1
    else:
        f["momentum_12_1"] = f["volatility_12m"] = f["trend_200d"] = np.nan
    # financials: excluded factors
    for c in EXCLUDED_FOR_FINANCIALS:
        f.loc[fin, c] = np.nan
    return f.replace([np.inf, -np.inf], np.nan)


def peer_group(elig: pd.DataFrame) -> pd.Series:
    """v1.1: GICS sector, with balance-sheet financials (banks, insurers...) as their own peer group,
    so a bank's ROA is never compared with a payment network's gross profitability."""
    u = elig.set_index("ticker")
    fin = u["is_financial"].astype(bool)
    return u["sector"].where(~fin, u["sector"] + " (balance-sheet)")


def standardize(f: pd.DataFrame, sector: pd.Series) -> pd.DataFrame:
    """Winsorize (2.5/97.5) then z-score within peer group, signed so that higher = better."""
    z = pd.DataFrame(index=f.index)
    for c, (_, sign) in FACTORS.items():
        x = f[c]
        lo, hi = x.quantile(0.025), x.quantile(0.975)
        x = x.clip(lo, hi)
        g = x.groupby(sector)
        mu, sd, n = g.transform("mean"), g.transform("std"), g.transform("count")
        zz = (x - mu) / sd.where(sd > 0)
        # tiny sector samples: fall back to the cross-sectional z-score
        small = n < 5
        if small.any():
            zz[small] = ((x - x.mean()) / x.std())[small]
        z[c] = sign * zz.clip(-3, 3)
    return z


def factor_weights(block_weights: dict[str, float], blocks: list[str]) -> dict[str, float]:
    """Split each selected block's weight equally among its factors (before availability)."""
    w = {}
    for c, (b, _) in FACTORS.items():
        if b in blocks:
            n = sum(1 for _, (bb, _) in FACTORS.items() if bb == b)
            w[c] = block_weights[b] / n
    total = sum(w.values())
    return {c: v / total for c, v in w.items()}


def composite(z: pd.DataFrame, block_weights: dict[str, float], blocks: list[str] | None = None,
              is_financial: pd.Series | None = None) -> pd.DataFrame:
    """Weighted average of available z-scores with per-stock renormalization.

    For financials, the excluded factors' weight is redistributed inside their block,
    so a bank is not penalized in coverage for factors that do not apply to it.
    """
    blocks = blocks or BLOCKS
    w = factor_weights(block_weights, blocks)
    cols = list(w)
    W = pd.DataFrame({c: w[c] for c in cols}, index=z.index)
    if is_financial is not None:
        fin = is_financial.reindex(z.index).fillna(False).astype(bool)
        for b in blocks:
            bc = [c for c in cols if FACTORS[c][0] == b]
            keep = [c for c in bc if c not in EXCLUDED_FOR_FINANCIALS]
            if len(keep) < len(bc) and keep:
                block_total = sum(w[c] for c in bc)
                for c in bc:
                    W.loc[fin, c] = block_total / len(keep) if c in keep else 0.0
    avail = z[cols].notna()
    Wa = W.where(avail, 0.0)
    coverage = Wa.sum(axis=1)
    contrib = (z[cols].fillna(0) * Wa).div(coverage.where(coverage > 0), axis=0)
    out = pd.DataFrame({"composite": contrib.sum(axis=1), "coverage": coverage}, index=z.index)
    out.loc[out["coverage"] < MIN_COVERAGE, "composite"] = np.nan
    for b in blocks:
        bc = [c for c in cols if FACTORS[c][0] == b]
        out[f"block_{b}"] = z[bc].mean(axis=1)
    return out.join(contrib.add_prefix("contrib_"))


def rank_deciles(comp: pd.DataFrame) -> pd.DataFrame:
    r = comp.copy()
    s = r["composite"]
    r["rank"] = s.rank(ascending=False, method="first")
    r["decile"] = np.ceil(s.rank(pct=True, method="first") * 10).clip(1, 10)  # 10 = best
    r["label"] = np.select([r["decile"] == 10, r["decile"] == 1], ["Top-ranked (decile 10)", "Bottom-ranked (decile 1)"],
                           default="Middle")
    r.loc[s.isna(), "label"] = "Not scored"
    return r


def score_universe(t, uni, prices_tr, prices_raw, pit, block_weights, blocks=None):
    """Full pipeline at date t. Returns (raw factors, z-scores, ranking table)."""
    t = pd.Timestamp(t)
    # trading at t with at least 253 price observations (12 months of history)
    hist = prices_tr.loc[:t].reindex(columns=uni["yahoo_ticker"])
    ok = hist.iloc[-1].notna().values & (hist.notna().sum().values >= 253)
    elig = uni[ok].copy()
    f = raw_factors(t, elig, prices_tr, prices_raw, pit)
    z = standardize(f, peer_group(elig))
    comp = composite(z, block_weights, blocks, elig.set_index("ticker")["is_financial"])
    ranking = rank_deciles(comp)
    return f, z, ranking
