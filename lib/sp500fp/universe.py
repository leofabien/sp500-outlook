"""v1.1: S&P 500 membership at a past date, rebuilt by walking the Wikipedia change log backwards."""
from __future__ import annotations

import pandas as pd


def members_at(current: set[str], changes: pd.DataFrame, t: pd.Timestamp) -> set[str]:
    """Undo every change dated after t: remove what was added, put back what was removed."""
    m = set(current)
    later = changes[pd.to_datetime(changes["effective_date"]) > t].sort_values("effective_date", ascending=False)
    for _, c in later.iterrows():
        if pd.notna(c.get("added_ticker")):
            m.discard(str(c["added_ticker"]).strip())
        if pd.notna(c.get("removed_ticker")):
            m.add(str(c["removed_ticker"]).strip())
    return m


SIC_TO_SECTOR = [  # coarse SIC -> GICS sector map for removed companies (approximation, documented)
    ((100, 999), "Consumer Staples"), ((1000, 1099), "Materials"), ((1200, 1399), "Energy"),
    ((1400, 1499), "Materials"), ((1500, 1799), "Industrials"), ((2000, 2199), "Consumer Staples"),
    ((2200, 2399), "Consumer Discretionary"), ((2400, 2699), "Materials"), ((2700, 2799), "Communication Services"),
    ((2830, 2836), "Health Care"), ((2840, 2844), "Consumer Staples"), ((2800, 2899), "Materials"),
    ((2900, 2999), "Energy"), ((3000, 3399), "Materials"), ((3570, 3579), "Information Technology"),
    ((3600, 3629), "Industrials"), ((3630, 3639), "Consumer Discretionary"), ((3640, 3699), "Information Technology"),
    ((3710, 3716), "Consumer Discretionary"), ((3840, 3851), "Health Care"), ((3800, 3899), "Information Technology"),
    ((3400, 3799), "Industrials"), ((3900, 3999), "Consumer Discretionary"), ((4000, 4799), "Industrials"),
    ((4800, 4899), "Communication Services"), ((4900, 4999), "Utilities"), ((5120, 5129), "Health Care"),
    ((5000, 5199), "Industrials"), ((5400, 5499), "Consumer Staples"), ((5912, 5912), "Consumer Staples"),
    ((5200, 5999), "Consumer Discretionary"), ((6798, 6798), "Real Estate"), ((6500, 6599), "Real Estate"),
    ((6000, 6799), "Financials"), ((7370, 7379), "Information Technology"), ((7800, 7899), "Communication Services"),
    ((7300, 7399), "Industrials"), ((7000, 7999), "Consumer Discretionary"), ((8000, 8099), "Health Care"),
    ((8700, 8799), "Industrials"), ((8000, 8999), "Industrials"),
]


def sector_from_sic(sic) -> str | None:
    try:
        x = int(sic)
    except (TypeError, ValueError):
        return None
    for (lo, hi), sec in SIC_TO_SECTOR:  # first match wins (specific ranges listed first)
        if lo <= x <= hi:
            return sec
    return None


def is_balance_sheet_financial(sic) -> bool:
    try:
        x = int(sic)
    except (TypeError, ValueError):
        return False
    return 6000 <= x <= 6411 and not (6099 <= x <= 6099)  # banks, credit, brokers, insurers
