"""sector-news-brief (step 1): prepare the research request for each GICS sector.

Usage:
    python prepare_news_request.py --run runs/<as_of>

Writes news_request.json: the 30-day window, and per sector the 2 largest companies (for Twelve Data
company news), the sector's top- and bottom-decile names (so news touching them can be flagged), and
suggested web-search queries.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from sp500fp.io import gate, now_utc, read_json, write_json  # noqa: E402

QUERY_HINTS = {
    "Health Care": "Medicare Medicaid drug pricing FDA policy",
    "Financials": "bank regulation capital rules Fed interest rates",
    "Information Technology": "semiconductor export controls AI chips tariffs",
    "Communication Services": "antitrust digital advertising streaming regulation",
    "Consumer Discretionary": "consumer spending retail tariffs autos",
    "Consumer Staples": "food beverage prices tariffs consumer demand",
    "Energy": "oil prices OPEC natural gas energy policy",
    "Industrials": "infrastructure spending defense budget tariffs manufacturing",
    "Materials": "commodity prices mining chemicals tariffs",
    "Real Estate": "REIT interest rates commercial real estate",
    "Utilities": "electricity demand data centers utility regulation",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    run = Path(ap.parse_args().run)
    man = read_json(run / "data_manifest.json")
    as_of = pd.Timestamp(man["as_of"])
    gate(man.get("mode") == "latest", "historical run: no point-in-time news archive, sector brief skipped")
    r = pd.read_csv(run / "ranking.csv", index_col=0)
    start = (as_of - pd.Timedelta(days=30)).date()

    sectors = {}
    for sec, g in r.groupby("sector"):
        sectors[sec] = {
            "largest_companies": g["market_cap"].dropna().nlargest(2).index.tolist(),
            "top_decile_names": g.index[g["decile"] == 10].tolist(),
            "bottom_decile_names": g.index[g["decile"] == 1].tolist(),
            "suggested_query": f"{sec} sector news {QUERY_HINTS.get(sec, '')} {as_of:%B %Y}",
        }
    write_json(run / "news_request.json", {
        "skill": "sector-news-brief", "generated_at_utc": now_utc(), "as_of": str(as_of.date()),
        "window": {"start": str(start), "end": str(as_of.date())},
        "max_items_per_sector": 4, "sectors": sectors,
        "item_schema": {"sector": "GICS sector name exactly as above", "headline": "title as published (short)",
                        "source": "publisher", "date": "YYYY-MM-DD (publication date)", "url": "https link",
                        "impact": "-1 negative / 0 neutral / +1 positive for the sector's 12-month outlook",
                        "rationale": "one sentence in your own words", "tickers": "S&P 500 tickers mentioned"},
    })
    print(f"news request: {len(sectors)} sectors, window {start} -> {as_of.date()}")


if __name__ == "__main__":
    main()
