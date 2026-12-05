"""The signature picture: a Marey chart (a railway timetable graph) of the roadmap.

Time of observation runs left to right (one tick per snapshot). The vertical axis is the
item's target date, later dates higher up. Every roadmap item is a line: flat while its date
holds, bending upwards when the date slips, ending in a red bar when it is removed and in a
filled dot when it ships. The dashed diagonal is "due today": a line that reaches it has
arrived, a line that keeps pace with it is never going to.

The same function draws the chart for the HTML report (wide and narrow variants) and for the
SVG share card, so every surface shows the same picture from the same data.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from html import escape

from ..load import quarter_end
from ..models import ItemHistory, Report
from .common import MONO, quarter_label, short_date, signed_days, top_slippers, truncate


@dataclass(frozen=True)
class Palette:
    ground: str
    band: str  # alternate quarter band
    rule: str
    ink: str
    ink_2: str
    stable: str
    slipped: str
    removed: str
    thrash: str  # tint for the thrash quarter band
    diagonal: str


BOARD_PALETTE = Palette(ground="#121212", band="#191919", rule="#333333", ink="#F2F2F2",
                        ink_2="#B3B3B3", stable="#5F5F5F", slipped="#FFB000", removed="#FF5A4E",
                        thrash="rgba(255,176,0,.09)", diagonal="#8C8C8C")
PAPER_PALETTE = Palette(ground="#FFFFFF", band="#F6F6F6", rule="#E4E4E4", ink="#111111",
                        ink_2="#555555", stable="#C4C4C4", slipped="#C27C00", removed="#C42B1C",
                        thrash="rgba(194,124,0,.10)", diagonal="#8C8C8C")


@dataclass(frozen=True)
class Layout:
    width: float
    height: float
    left: float = 72  # room for quarter labels
    right: float = 230  # room for line labels
    top: float = 24
    bottom: float = 40  # room for date labels
    labels: int = 5  # how many slipping lines get a name at the right
    label_chars: int = 26
    font: int = 13
    x_labels: bool = True
    quarter_labels: bool = True
    diagonal_label: bool = True
    stroke: float = 1.0  # multiplier for line widths
    pin_note: bool = True  # say so when far-off targets are pinned to the top edge


def _e(text: object) -> str:
    return escape(str(text), quote=True)


def _q_start(day: dt.date) -> dt.date:
    return dt.date(day.year, (day.month - 1) // 3 * 3 + 1, 1)


def _next_q(day: dt.date) -> dt.date:
    q = (day.month - 1) // 3 + 1
    return quarter_end(day.year, q) + dt.timedelta(days=1)


def _jitter(item_id: str) -> float:
    """Small stable vertical offset so lines sharing a date do not sit on top of each other."""
    return ((sum(map(ord, item_id)) * 7) % 9 - 4) * 1.1


MAX_QUARTERS = 6  # the y axis never spans more than this; later targets are clamped


class Scale:
    def __init__(self, report: Report, lay: Layout) -> None:
        snaps = report.snapshots
        self.x0, self.x1 = lay.left, lay.width - lay.right
        self.y0, self.y1 = lay.height - lay.bottom, lay.top  # y0 = bottom (earliest)
        self.d0, self.d1 = snaps[0].date, snaps[-1].date
        targets = [t for h in report.histories for _, t in h.points if t]
        lo = min([self.d0, *targets])
        hi = max([self.d1, *targets])
        # Pin far outliers (one item planned a year out) to the top edge instead of letting
        # them squash everything else: drop the highest latest target while it sits more than
        # a quarter of the remaining span above the next one, for at most 10% of the items.
        lasts = sorted({h.last_target for h in report.histories if h.last_target})
        for _ in range(max(0, len(report.histories) // 10)):
            if len(lasts) < 3:
                break
            top, nxt = lasts[-1], lasts[-2]
            if (top - nxt).days * 4 <= (nxt - lo).days or nxt < self.d1:
                break
            lasts.pop()
            hi = max(self.d1, nxt, *(t for t in targets if t <= nxt))
        cap = _q_start(lo)
        for _ in range(MAX_QUARTERS):
            cap = _next_q(cap)
        hi = min(hi, cap)
        self.clamped = max(targets, default=hi) > hi
        pad = dt.timedelta(days=max(3, round((hi - lo).days * 0.04)))
        self.t0, self.t1 = lo - pad, hi + pad

    def x(self, day: dt.date) -> float:
        span = max(1, (self.d1 - self.d0).days)
        return self.x0 + (self.x1 - self.x0) * (day - self.d0).days / span

    def y(self, day: dt.date) -> float:
        span = max(1, (self.t1 - self.t0).days)
        frac = (min(max(day, self.t0), self.t1) - self.t0).days / span
        return self.y0 - (self.y0 - self.y1) * frac

    def quarters(self) -> list[tuple[dt.date, dt.date]]:
        out = []
        q = _q_start(self.t0)
        while q < self.t1:
            nxt = _next_q(q)
            out.append((max(q, self.t0), min(nxt, self.t1)))
            q = nxt
        return out


def _segments(h: ItemHistory) -> list[list[tuple[dt.date, dt.date]]]:
    """Consecutive dated points (a missing date breaks the line)."""
    runs: list[list[tuple[dt.date, dt.date]]] = []
    cur: list[tuple[dt.date, dt.date]] = []
    for day, target in h.points:
        if target is None:
            if cur:
                runs.append(cur)
            cur = []
            continue
        cur.append((day, target))
    if cur:
        runs.append(cur)
    return runs


def _x_ticks(report: Report, sc: Scale, lay: Layout, pal: Palette,
             link: bool) -> list[str]:
    out = []
    snaps = report.snapshots
    n = len(snaps)
    every = max(1, -(-int(n * lay.font * 5.6) // max(1, int(sc.x1 - sc.x0))))
    last_x = sc.x(snaps[-1].date)
    for i, s in enumerate(snaps):
        x = sc.x(s.date)
        out.append(f'<line x1="{x:.1f}" y1="{sc.y0:.1f}" x2="{x:.1f}" y2="{sc.y0 + 6:.1f}" '
                   f'stroke="{pal.ink_2}" stroke-width="1"/>')
        if i == n - 1:
            show = lay.x_labels
        else:
            show = lay.x_labels and i % every == 0 and last_x - x >= lay.font * 6
        if not show:
            continue
        anchor = "start" if i == 0 else ("end" if i == n - 1 else "middle")
        text = (f'<text x="{x:.1f}" y="{sc.y0 + 8 + lay.font * 1.3:.1f}" font-size="{lay.font}" '
                f'fill="{pal.ink_2}" text-anchor="{anchor}">{_e(short_date(s.date))}</text>')
        if link:
            text = (f'<a href="at/{s.date.isoformat()}.html" aria-label="The roadmap on '
                    f'{_e(short_date(s.date, True))}">{text}</a>')
        out.append(text)
    return out


def _labels(report: Report, sc: Scale, lay: Layout, pal: Palette) -> list[str]:
    """Names for the worst slippers at the right edge, pushed apart so they never overlap."""
    if lay.labels <= 0:
        return []
    picks = top_slippers(report, lay.labels)
    rows: list[list] = []
    for h in picks:
        last_day, last_t = next((d, t) for d, t in reversed(h.points) if t)
        rows.append([sc.y(last_t) + _jitter(h.id), sc.x(last_day), sc.y(last_t) + _jitter(h.id), h])
    da, db = max(sc.d0, sc.t0), min(sc.d1, sc.t1)
    if lay.diagonal_label and da < db:
        rows.append([sc.y(db), sc.x(db), sc.y(db), None])
    rows.sort(key=lambda r: r[0])
    gap = lay.font * 1.35
    for i in range(1, len(rows)):
        rows[i][0] = max(rows[i][0], rows[i - 1][0] + gap)
    overflow = rows[-1][0] - (sc.y0 - 4) if rows else 0
    if overflow > 0:
        for r in rows:
            r[0] -= overflow
        for i in range(len(rows) - 2, -1, -1):
            rows[i][0] = min(rows[i][0], rows[i + 1][0] - gap)
    out = []
    lx = sc.x1 + 14
    for ly, px, py, h in rows:
        if h is None:
            out.append(f'<text x="{lx:.1f}" y="{ly + lay.font * 0.35:.1f}" font-size="{lay.font}" '
                       f'fill="{pal.ink_2}">due today</text>')
            continue
        name = truncate(h.title, lay.label_chars)
        out.append(f'<path d="M{px + 6:.1f} {py:.1f} L{lx - 4:.1f} {ly:.1f}" fill="none" '
                   f'stroke="{pal.ink_2}" stroke-width="0.75" stroke-dasharray="2 2"/>')
        out.append(f'<text x="{lx:.1f}" y="{ly + lay.font * 0.35:.1f}" font-size="{lay.font}" '
                   f'fill="{pal.ink}"><tspan font-family=\'{MONO}\' fill="{pal.slipped}" '
                   f'font-weight="700">{_e(signed_days(h.slip_days))}</tspan>'
                   f'<tspan dx="8">{_e(name)}</tspan></text>')
    return out


def chart(report: Report, lay: Layout, pal: Palette = BOARD_PALETTE, link: bool = False,
          cursor: dt.date | None = None) -> str:
    """SVG elements (no root) for the chart, sized to ``lay.width`` x ``lay.height``."""
    sc = Scale(report, lay)
    out: list[str] = [f'<rect width="{lay.width}" height="{lay.height}" fill="{pal.ground}"/>']
    thrash = report.metrics.thrash_quarter
    ref = report.metrics.last.year
    # Quarter bands, labels and rules.
    for _i, (qa, qb) in enumerate(sc.quarters()):
        ya, yb = sc.y(qa), sc.y(qb)
        qname = f"{qa.year}-Q{(qa.month - 1) // 3 + 1}"
        q_index = qa.year * 4 + (qa.month - 1) // 3
        if qname == thrash and report.metrics.thrash_events:
            fill = pal.thrash
        elif q_index % 2:
            fill = pal.band
        else:
            fill = ""
        if fill:
            out.append(f'<rect x="{sc.x0:.1f}" y="{yb:.1f}" width="{sc.x1 - sc.x0:.1f}" '
                       f'height="{ya - yb:.1f}" fill="{fill}"/>')
        out.append(f'<line x1="{sc.x0:.1f}" y1="{ya:.1f}" x2="{sc.x1:.1f}" y2="{ya:.1f}" '
                   f'stroke="{pal.rule}" stroke-width="1"/>')
        if lay.quarter_labels and ya - yb > lay.font * 1.6:
            weight = ' font-weight="700"' if qname == thrash else ""
            out.append(f'<text x="{sc.x0 - 12:.1f}" y="{(ya + yb) / 2 + lay.font * 0.35:.1f}" '
                       f'font-size="{lay.font}" fill="{pal.ink if qname == thrash else pal.ink_2}"'
                       f' text-anchor="end"{weight}>{_e(quarter_label(qname, ref))}</text>')
    if lay.quarter_labels and lay.top >= lay.font * 1.5:
        out.append(f'<text x="4" y="{sc.y1 - lay.font * 0.6:.1f}" font-size="{lay.font}" '
                   f'fill="{pal.ink_2}">Target date</text>')
    out.append(f'<line x1="{sc.x0:.1f}" y1="{sc.y1:.1f}" x2="{sc.x1:.1f}" y2="{sc.y1:.1f}" '
               f'stroke="{pal.rule}" stroke-width="1"/>')
    # The "due today" diagonal: target date = observation date.
    da, db = max(sc.d0, sc.t0), min(sc.d1, sc.t1)
    if da < db:
        out.append(f'<line x1="{sc.x(da):.1f}" y1="{sc.y(da):.1f}" x2="{sc.x(db):.1f}" '
                   f'y2="{sc.y(db):.1f}" stroke="{pal.diagonal}" stroke-width="1.25" '
                   'stroke-dasharray="5 5"/>')
        if lay.diagonal_label and lay.right < 120:
            out.append(f'<text x="{sc.x(db) - 4:.1f}" y="{sc.y(db) + lay.font * 1.4:.1f}" '
                       f'font-size="{lay.font}" fill="{pal.ink_2}" text-anchor="end">due today'
                       '</text>')
    # Lines: stable first, then slipping ones on top, worst last.
    hs = sorted(report.histories, key=lambda h: (h.slip_days > 0, h.slip_days, h.id))
    for h in hs:
        runs = _segments(h)
        if not runs:
            continue
        slipped = h.slip_days > 0
        if cursor is not None:  # colour by what was known on the cursor date
            known = [t for d, t in h.points if t and d <= cursor]
            slipped = bool(known) and known[-1] > known[0]
        color = pal.slipped if slipped else pal.stable
        width = (2.6 if slipped else 1.6) * lay.stroke
        j = _jitter(h.id)
        for run in runs:
            pts = " ".join(f"{sc.x(d):.1f},{sc.y(t) + j:.1f}" for d, t in run)
            if len(run) == 1:
                d, t = run[0]
                out.append(f'<circle cx="{sc.x(d):.1f}" cy="{sc.y(t) + j:.1f}" r="{2.2 * lay.stroke:.1f}" '
                           f'fill="{color}"/>')
            else:
                out.append(f'<polyline points="{pts}" fill="none" stroke="{color}" '
                           f'stroke-width="{width:.2f}" stroke-linejoin="round" '
                           'stroke-linecap="round"/>')
        fd, ft = runs[0][0]
        ld, lt = runs[-1][-1]
        r = 3.6 * lay.stroke
        if h.added_late:
            out.append(f'<circle cx="{sc.x(fd):.1f}" cy="{sc.y(ft) + j:.1f}" r="{r:.1f}" '
                       f'fill="{pal.ground}" stroke="{color}" stroke-width="{1.6 * lay.stroke:.1f}"/>')
        if h.status == "done":
            out.append(f'<circle cx="{sc.x(ld):.1f}" cy="{sc.y(lt) + j:.1f}" r="{r + 0.6:.1f}" '
                       f'fill="{color}"/>')
        elif h.removed:
            x, y = sc.x(ld), sc.y(lt) + j
            out.append(f'<line x1="{x:.1f}" y1="{y - 7 * lay.stroke:.1f}" x2="{x:.1f}" '
                       f'y2="{y + 7 * lay.stroke:.1f}" stroke="{pal.removed}" '
                       f'stroke-width="{2.6 * lay.stroke:.1f}" stroke-linecap="round"/>')
    if sc.clamped and lay.pin_note and lay.top >= lay.font * 1.6:
        out.append(f'<text x="{sc.x1:.1f}" y="{sc.y1 - 8:.1f}" font-size="{lay.font}" '
                   f'fill="{pal.ink_2}" text-anchor="end">later targets pinned to the top edge'
                   '</text>')
    if cursor is not None and sc.d0 <= cursor <= sc.d1:
        # Time-machine view: everything after the cursor date is veiled.
        cx = sc.x(cursor)
        out.append(f'<rect x="{cx:.1f}" y="{sc.y1:.1f}" width="{lay.width - cx:.1f}" '
                   f'height="{sc.y0 - sc.y1:.1f}" fill="{pal.ground}" fill-opacity=".78"/>')
        out.append(f'<line x1="{cx:.1f}" y1="{sc.y1 - 4:.1f}" x2="{cx:.1f}" y2="{sc.y0:.1f}" '
                   f'stroke="{pal.ink}" stroke-width="1.5"/>')
        if lay.right >= 120:
            out.append(f'<text x="{sc.x1 + 14:.1f}" y="{sc.y1 + lay.font:.1f}" '
                       f'font-size="{lay.font}" fill="{pal.ink_2}">Veiled: what happened '
                       f'<tspan x="{sc.x1 + 14:.1f}" dy="{lay.font * 1.4:.1f}">after '
                       f'{_e(short_date(cursor))}</tspan></text>')
    out.extend(_x_ticks(report, sc, lay, pal, link))
    if cursor is None:
        out.extend(_labels(report, sc, lay, pal))
    return "".join(out)


def aria_label(report: Report) -> str:
    m = report.metrics
    worst = top_slippers(report, 3)
    names = "; ".join(f"{h.title} {signed_days(h.slip_days)}" for h in worst)
    return (f"Marey chart of {m.items_seen} roadmap items over {m.snapshots} snapshots. "
            f"{m.items_slipped} lines bend upwards because their target date slipped"
            + (f"; the worst: {names}." if names else "."))
