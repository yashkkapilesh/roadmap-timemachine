"""Terminal output: the finding in bold, the key figures, the departure board, quarters and zombies.

Fits 80 columns, aligns every column and uses colour only when asked (``color=True``): the
headline number in amber, delays in amber and cancellations in red.
"""

from __future__ import annotations

import textwrap

from ..models import Report
from .common import (
    TOOL,
    context,
    finding,
    hero,
    quarter_label,
    short_date,
    signed_days,
    top_slippers,
    truncate,
    verdict,
)

WIDTH = 80
_AMBER = "38;5;214"
_RED = "31"
_BLOCKS = " ▁▂▃▄▅▆▇█"


def _wrap(text: str, width: int = WIDTH, indent: str = "") -> list[str]:
    return textwrap.wrap(" ".join(text.split()), width, initial_indent=indent,
                         subsequent_indent=indent, break_long_words=True) or [""]


def spark(values: list[int], peak: int | None = None) -> str:
    peak = max(values, default=0) if peak is None else peak
    if not peak:
        return "·" * len(values)
    return "".join(_BLOCKS[0 if v == 0 else max(1, round(8 * v / peak))] if v else "·"
                   for v in values)


def render_text(report: Report, color: bool = False, limit: int = 10) -> str:
    def sgr(code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if color else text

    m = report.metrics
    title = finding(report)
    big = hero(report)
    if color and big in title.split(" "):
        head = " ".join(sgr("1;" + _AMBER, w) if w == big else sgr("1", w)
                        for w in title.split(" "))
    else:
        head = sgr("1", title)
    src = f"  {report.source}" if report.source else ""
    top = f"{TOOL}  {report.name}{src}"
    lines = [top if len(top) <= WIDTH else top[: WIDTH - 1] + "…", "", head]
    lines.extend(_wrap(context(report)))
    lines.append("")
    figures = [
        ("Plan changes", str(m.churn_events)),
        ("Added / removed", f"{m.added} / {m.removed}"),
        ("Slipped / pulled in", f"{m.slipped_events} / {m.pulled_in}"),
        ("Re-prioritised", str(m.reprioritised)),
        ("Items slipped", f"{m.items_slipped} of {m.items_seen}"),
        ("Median slip", f"{m.median_slip} days"),
        ("Zombie items", str(m.zombies)),
        ("First plan held", f"{round(m.survival)}%"),
        ("Stability", f"{round(m.stability)}%"),
    ]
    half = (len(figures) + 1) // 2
    for i in range(half):
        left = figures[i]
        row = f"  {left[0]:<20}{left[1]:>9}"
        if i + half < len(figures):
            right = figures[i + half]
            row += f"      {right[0]:<18}{right[1]:>9}"
        lines.append(row)

    worst = top_slippers(report, limit)
    if worst:
        lines += ["", sgr("1", "Departure board, worst delays"), ""]
        lines.append(f"  {'Item':<9}{'Title':<30}{'Planned':>8}{'Now':>8}{'Slip':>7}  Status")
        for h in worst:
            word = verdict(h)
            status = sgr(_RED if word == "Cancelled" else _AMBER, word) if word in (
                "Delayed", "Cancelled", "Shipped late") else word
            lines.append(f"  {truncate(h.id, 8):<9}{truncate(h.title, 29):<30}"
                         f"{short_date(h.first_target):>8}{short_date(h.last_target):>8}"
                         f"{signed_days(h.slip_days):>7}  {status}")

    qs = [q for q in report.quarters if q.events]
    if qs:
        peak = max(v for q in qs for v in q.per_interval)
        lines += ["", sgr("1", "Quarter thrash"), ""]
        lines.append(f"  {'Quarter':<10}{'Changes':>8}{'Snapshots':>11}  Changes per snapshot")
        n = len(report.snapshots) - 1
        for q in qs:
            lines.append(f"  {quarter_label(q.quarter, m.last.year):<10}{q.events:>8}"
                         f"{f'{q.snapshots_changed}/{n}':>11}  "
                         f"{truncate(spark(q.per_interval, peak), 40)}")

    zs = [h for h in report.histories if h.zombie]
    if zs:
        lines += ["", sgr("1", f"Zombies (untouched {report.settings.zombie_days}+ days)"), ""]
        for h in sorted(zs, key=lambda h: (h.last_touched or m.first, h.id)):
            idle = (m.last - h.last_touched).days if h.last_touched else 0
            lines.append(f"  {truncate(h.id, 8):<9}{truncate(h.title, 40):<41}"
                         f"{f'{idle} days idle':>16}")
    if report.llm_note:
        lines += ["", sgr("1", "Model commentary")]
        lines.extend(_wrap(report.llm_note))
    for w in report.warnings[:5]:
        lines.extend(_wrap(f"warning: {w}"))
    lines += ["", "Add --out-dir site for the HTML timeline, share card, badge and JSON."]
    return "\n".join(lines) + "\n"
