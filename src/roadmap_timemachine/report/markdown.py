"""Markdown for job summaries, PR comments and wikis."""

from __future__ import annotations

from ..badge import badge_markdown
from ..models import CHURN_KINDS, Report
from .common import (
    TOOL,
    change_sentence,
    context,
    finding,
    quarter_label,
    short_date,
    signed_days,
    top_slippers,
    verdict,
    zombie_fix,
)
from .text import spark


def _cell(text: object) -> str:
    """Escape a table cell (pipes, newlines, HTML-ish brackets)."""
    return (str(text).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")
            .replace("<", "&lt;").replace(">", "&gt;"))


def render_markdown(report: Report) -> str:
    m = report.metrics
    out = [f"## {_cell(finding(report))}", "", _cell(context(report)), "",
           badge_markdown(m.stability), "",
           "| Plan changes | Items slipped | Median slip | Zombies | First plan held | Stability |",
           "|---:|---:|---:|---:|---:|---:|",
           f"| {m.churn_events} | {m.items_slipped} of {m.items_seen} | {m.median_slip} days | "
           f"{m.zombies} | {round(m.survival)}% | {round(m.stability)}% |", ""]
    worst = top_slippers(report, 10)
    if worst:
        out += ["### Worst delays", "",
                "| Item | Title | First planned | Latest plan | Slip | Status |",
                "|---|---|---|---|---:|---|"]
        out += [f"| `{_cell(h.id)}` | {_cell(h.title)} | {short_date(h.first_target, True)} | "
                f"{short_date(h.last_target, True)} | {signed_days(h.slip_days)} | "
                f"{verdict(h)} |" for h in worst]
        out.append("")
    qs = [q for q in report.quarters if q.events]
    if qs:
        n = len(report.snapshots) - 1
        out += ["### Quarter thrash", "", "| Quarter | Plan changes | Snapshots that changed it | "
                "Per snapshot |", "|---|---:|---:|---|"]
        peak = max(v for q in qs for v in q.per_interval)
        out += [f"| {quarter_label(q.quarter, m.last.year)} | {q.events} | "
                f"{q.snapshots_changed} of {n} | `{spark(q.per_interval, peak)}` |" for q in qs]
        out.append("")
    zs = [h for h in report.histories if h.zombie]
    if zs:
        out += [f"### Zombies (untouched {report.settings.zombie_days}+ days)", ""]
        for h in zs:
            idle = (m.last - h.last_touched).days if h.last_touched else 0
            out.append(f"- `{_cell(h.id)}` {_cell(h.title)}: {idle} days idle. {zombie_fix(h)}")
        out.append("")
    out += ["<details><summary>Snapshot log</summary>", ""]
    for s in reversed(report.snapshots[1:]):
        changes = [c for c in report.changes_on(s.date) if c.kind in CHURN_KINDS]
        if not changes:
            continue
        out.append(f"**{short_date(s.date, True)}**")
        out += [f"- `{_cell(c.item_id)}` {_cell(c.title)}: {_cell(change_sentence(c))}"
                for c in changes]
        out.append("")
    out += ["</details>", ""]
    if report.llm_note:
        out += [f"_Model commentary:_ {_cell(report.llm_note)}", ""]
    out.append(f"<sub>Generated locally by {TOOL}. Same snapshots, same numbers.</sub>")
    return "\n".join(out) + "\n"
