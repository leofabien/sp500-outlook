"""sector-news-brief (step 2): validate the collected news items and build the sector brief.

Usage:
    python build_brief.py --run runs/<as_of>

Reads news_request.json and news_items.json (list of items collected by Claude). Every item must
have a sector from the request, a headline, a source, a publication date inside the 30-day window,
an https link and an impact in {-1, 0, +1}. Invalid items are rejected and listed, never fixed.
Writes news_brief.json. The brief is context only: it never changes any score or rank.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from sp500fp.io import now_utc, read_json, write_json  # noqa: E402

LABEL = "Qualitative context - model judgment, not backtested. Does not change any score or rank."


def validate(item: dict, req: dict) -> str | None:
    for k in ("sector", "headline", "source", "date", "impact", "rationale"):
        if item.get(k) in (None, ""):
            return f"missing {k}"
    if item["sector"] not in req["sectors"]:
        return f"unknown sector {item['sector']}"
    # evidence: a web link, or the id of a Twelve Data press release (MCP connector)
    if not str(item.get("url", "")).startswith("https://") and not item.get("twelve_data_id"):
        return "no https url and no twelve_data_id"
    try:
        d = pd.Timestamp(item["date"])
    except Exception:
        return "unreadable date"
    if not (pd.Timestamp(req["window"]["start"]) <= d <= pd.Timestamp(req["window"]["end"]) + pd.Timedelta(days=1)):
        return f"date {d.date()} outside the 30-day window"
    if item["impact"] not in (-1, 0, 1):
        return "impact must be -1, 0 or +1"
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    run = Path(ap.parse_args().run)
    req = read_json(run / "news_request.json")
    items = read_json(run / "news_items.json")
    items = items["items"] if isinstance(items, dict) else items

    accepted, rejected = [], []
    seen = set()
    for it in items:
        err = validate(it, req)
        key = (it.get("url") or it.get("twelve_data_id"), it.get("sector"))
        if not err and key in seen:
            err = "duplicate"
        (rejected if err else accepted).append({**it, **({"rejected_reason": err} if err else {})})
        seen.add(key)

    sectors = {}
    for sec, info in req["sectors"].items():
        its = sorted([i for i in accepted if i["sector"] == sec], key=lambda i: i["date"], reverse=True)
        its = its[: req["max_items_per_sector"]]
        watch = sorted({t for i in its for t in i.get("tickers", [])
                        if t in info["top_decile_names"] + info["bottom_decile_names"]})
        net = round(sum(i["impact"] for i in its) / len(its), 2) if its else None
        sectors[sec] = {
            "n_items": len(its),
            "net_tone": net,
            "tone_label": ("insufficient evidence" if len(its) < 2 else
                           "positive" if net > 0.25 else "negative" if net < -0.25 else "mixed / neutral"),
            "flagged_ranked_names": watch,
            "items": its,
        }
    write_json(run / "news_brief.json", {
        "skill": "sector-news-brief", "generated_at_utc": now_utc(), "as_of": req["as_of"],
        "window": req["window"], "label": LABEL,
        "n_items_accepted": len(accepted), "n_items_rejected": len(rejected),
        "rejected": rejected, "sectors": sectors,
    })
    print(f"accepted {len(accepted)} | rejected {len(rejected)} | "
          + ", ".join(f"{s}: {v['tone_label']} ({v['n_items']})" for s, v in sectors.items()))


if __name__ == "__main__":
    main()
