"""Pre-registered factor weights (fixed before any backtest; never tuned on results).

W(s) = (1 - s) * W_NORMAL + s * W_STRESS, with s in [0, 1] the macro stress score.
Blocks are split equally among their factors inside stock-factor-ranking.
"""
from __future__ import annotations

W_NORMAL = {"value": 0.25, "quality": 0.30, "growth": 0.15, "momentum": 0.15, "low_vol": 0.10, "trend": 0.05}
W_STRESS = {"value": 0.20, "quality": 0.40, "growth": 0.10, "momentum": 0.05, "low_vol": 0.20, "trend": 0.05}

assert abs(sum(W_NORMAL.values()) - 1) < 1e-9 and abs(sum(W_STRESS.values()) - 1) < 1e-9


def blend(s: float) -> dict[str, float]:
    s = min(max(float(s), 0.0), 1.0)
    return {k: round((1 - s) * W_NORMAL[k] + s * W_STRESS[k], 6) for k in W_NORMAL}
