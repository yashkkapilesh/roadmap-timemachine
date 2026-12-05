from __future__ import annotations

import datetime as dt
from pathlib import Path

from roadmap_timemachine.engine import analyze
from roadmap_timemachine.load import load_series, records_to_items
from roadmap_timemachine.models import Report, Settings, Snapshot

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def day(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def snap(date: str, rows: list[dict]) -> Snapshot:
    return Snapshot(day(date), records_to_items(rows))


def row(iid: str, title: str = "", target: str = "2026-10-15", status: str = "Planned",
        priority: str = "P1", **extra: str) -> dict:
    return {"id": iid, "title": title or f"Item {iid}", "target": target, "status": status,
            "priority": priority, **extra}


def run(*snaps: Snapshot, **settings: int) -> Report:
    return analyze(list(snaps), Settings(**settings))  # type: ignore[arg-type]


def example() -> Report:
    return analyze(load_series([EXAMPLES / "snapshots"]), name="Taskline roadmap")
