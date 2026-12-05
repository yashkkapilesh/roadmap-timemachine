"""Machine-readable JSON output."""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict
from typing import Any

from .. import __version__
from ..badge import badge_url
from ..models import Report
from .common import context, finding, verdict


def _jsonable(value: Any) -> Any:
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


def to_dict(report: Report) -> dict[str, Any]:
    m = report.metrics
    return _jsonable({
        "tool": "roadmap-timemachine",
        "version": __version__,
        "name": report.name,
        "source": report.source,
        "finding": finding(report),
        "context": context(report),
        "metrics": asdict(m) | {"stability": round(m.stability, 1),
                                "survival": round(m.survival, 1)},
        "badge": badge_url(m.stability),
        "settings": asdict(report.settings),
        "snapshots": [{"date": s.date, "items": len(s.items), "source": s.source}
                      for s in report.snapshots],
        "items": [{
            "id": h.id, "title": h.title, "team": h.team, "status": h.status,
            "verdict": verdict(h), "first_seen": h.first_seen, "last_seen": h.last_seen,
            "first_target": h.first_target, "last_target": h.last_target,
            "slip_days": h.slip_days, "changes": h.churn_count, "times_slipped": h.times_slipped,
            "removed": h.removed, "added_late": h.added_late, "zombie": h.zombie,
            "overdue": h.overdue, "last_touched": h.last_touched,
            "points": [[d, t] for d, t in h.points],
        } for h in report.histories],
        "quarters": [asdict(q) for q in report.quarters],
        "changes": [asdict(c) | {"churn": c.is_churn} for c in report.changes],
        "llm_note": report.llm_note,
        "warnings": report.warnings,
    })


def render_json(report: Report) -> str:
    return json.dumps(to_dict(report), indent=2, ensure_ascii=False) + "\n"
