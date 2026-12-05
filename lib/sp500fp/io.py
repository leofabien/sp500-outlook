"""Run folders, JSON helpers and the fail-fast gate used by every skill."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

DATA_REPO = "leofabien/sp500-data"
RAW_URL = "https://raw.githubusercontent.com/{repo}/{sha}/data/{name}"


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_dir(as_of: str, base: str | Path = "runs") -> Path:
    """All files of one run live in runs/<as_of>/ (as_of = 'YYYY-MM-DD')."""
    d = Path(base) / as_of
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_json(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, indent=2, default=str))


def read_json(path: Path) -> dict:
    return json.loads(Path(path).read_text())


class GateError(SystemExit):
    """Raised when a fail-fast gate is not met: the skill stops and explains why."""


def gate(condition: bool, message: str) -> None:
    if not condition:
        print(f"GATE FAILED: {message}", file=sys.stderr)
        raise GateError(1)
