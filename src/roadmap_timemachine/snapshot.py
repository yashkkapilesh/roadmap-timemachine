"""Write canonical snapshot files into a git-tracked ``snapshots/`` folder.

A snapshot is sorted, pretty-printed JSON with one item per line group, so ``git diff`` on the
folder reads like a changelog of the roadmap. Writing the same roadmap twice on the same day is
a no-op.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from .load import SNAPSHOT_FORMAT
from .models import Item, Snapshot


def item_to_dict(item: Item, owners: bool = True) -> dict[str, Any]:
    d: dict[str, Any] = {
        "id": item.id,
        "title": item.title,
        "status": item.status,
        "priority": item.priority,
        "target": item.target.isoformat() if item.target else None,
        "quarter": item.quarter or None,
        "team": item.team or None,
        "rank": item.rank,
        "updated": item.updated.isoformat() if item.updated else None,
    }
    if owners:
        d["owner"] = item.owner or None
    return d


def to_json(snap: Snapshot, owners: bool = True) -> str:
    """Canonical JSON: stable key order, items sorted by id, trailing newline."""
    doc = {
        "format": SNAPSHOT_FORMAT,
        "date": snap.date.isoformat(),
        "source": snap.source,
        "items": [item_to_dict(i, owners) for i in sorted(snap.items, key=lambda i: i.id)],
    }
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def snapshot_path(folder: str | Path, day: dt.date) -> Path:
    return Path(folder) / f"{day.isoformat()}.json"


def write_snapshot(snap: Snapshot, folder: str | Path, owners: bool = True,
                   skip_unchanged: bool = False) -> tuple[Path, str]:
    """Write ``folder/YYYY-MM-DD.json``. Returns (path, "created" | "updated" | "unchanged").

    With ``skip_unchanged`` the file is not written when the plan is identical to the latest
    earlier snapshot in the folder (status "same-as-previous").
    """
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    path = snapshot_path(root, snap.date)
    text = to_json(snap, owners)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return path, "unchanged"
    if skip_unchanged:
        earlier = sorted(p for p in root.glob("*.json") if p.stem < snap.date.isoformat())
        if earlier:
            prev = json.loads(earlier[-1].read_text(encoding="utf-8"))
            if prev.get("items") == json.loads(text)["items"]:
                return path, "same-as-previous"
    status = "updated" if path.exists() else "created"
    path.write_text(text, encoding="utf-8")
    return path, status
