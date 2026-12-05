"""Self-contained HTML report and timeline site (no JavaScript, strict CSP).

Layout: a departure-board band (always dark) holding the finding, the key figures and the
Marey chart; then, on the page ground (light or dark), the departure board of every item, the
quarter thrash table, the zombies, the snapshot-by-snapshot log, the method and the badge.

``render_html(report, site=True)`` links each snapshot to ``at/<date>.html``, a page written by
:func:`render_snapshot_page` that shows the roadmap as it was on that day.
"""

from __future__ import annotations

import datetime as dt
from html import escape

from .. import __version__
from ..badge import badge_markdown, badge_url
from ..load import priority_label
from ..models import (
    CHURN_KINDS,
    DONE,
    REMOVED,
    SHIPPED,
    SLIPPED,
    STATUS_WORDS,
    Change,
    ItemHistory,
    Report,
)
from .common import (
    AMBER,
    BOARD,
    MONO,
    REPO,
    SANS,
    TOOL,
    change_sentence,
    context,
    date_range,
    finding,
    font_face_css,
    hero,
    plural,
    quarter_label,
    short_date,
    signed_days,
    verdict,
)
from .marey import BOARD_PALETTE, Layout, aria_label, chart
from .presentation import enhance_report

CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:"
MAX_LOG_SNAPSHOTS = 400

PAGE = {
    "paper": "#FFFFFF", "ink": "#111111", "ink-2": "#555555", "rule": "#E4E4E4",
    "amber-text": "#8A5300", "red-text": "#B42318", "panel": "#FAFAFA", "focus": "#111111",
    "bar": "#C27C00",
}
PAGE_DARK = {
    "paper": "#121212", "ink": "#F2F2F2", "ink-2": "#B3B3B3", "rule": "#2E2E2E",
    "amber-text": "#FFB000", "red-text": "#FF8A80", "panel": "#1A1A1A", "focus": "#F2F2F2",
    "bar": "#FFB000",
}
BOARD_VARS = {
    "board": BOARD, "board-ink": "#F2F2F2", "board-ink-2": "#B3B3B3", "board-rule": "#333333",
    "amber": AMBER, "board-red": "#FF5A4E", "board-stable": "#5F5F5F",
}

# Chart variants: wide (desktop), medium (tablet) and narrow (phone). CSS shows one.
WIDE = Layout(width=1120, height=430, top=30, left=76, right=262, labels=6, label_chars=27, font=13)
MEDIUM = Layout(width=760, height=460, top=30, left=70, right=200, labels=5, label_chars=16, font=13)
NARROW = Layout(width=380, height=430, top=30, left=58, right=16, labels=0, font=12, stroke=0.9,
                diagonal_label=False)


def e(text: object) -> str:
    return escape(str(text), quote=True)


def _vars(tokens: dict[str, str]) -> str:
    return ";".join(f"--{k}:{v}" for k, v in tokens.items())


def _css() -> str:
    dark = _vars(PAGE_DARK)
    return font_face_css() + f"""
:root{{{_vars(PAGE)};{_vars(BOARD_VARS)};color-scheme:light}}
@media (prefers-color-scheme:dark){{:root:not([data-theme=light]){{{dark};color-scheme:dark}}}}
:root[data-theme=dark]{{{dark};color-scheme:dark}}
*,*::before,*::after{{box-sizing:border-box}}
html{{-webkit-text-size-adjust:100%;text-size-adjust:100%}}
body{{margin:0;background:var(--paper);color:var(--ink);font:400 16px/1.55 {SANS};
-webkit-font-smoothing:antialiased}}
a{{color:inherit;text-underline-offset:3px;text-decoration-thickness:1px}}
a:focus-visible{{outline:2px solid var(--focus);outline-offset:2px;border-radius:2px}}
.mono,code{{font-family:{MONO};font-size:13px}}
.wrap{{width:min(1120px,100% - 2*max(5vw,16px));margin-inline:auto}}
.skip{{position:absolute;left:-9999px}}.skip:focus{{left:16px;top:16px;background:var(--paper);
padding:8px 12px;z-index:9}}
h1,h2,h3{{margin:0}}
h2{{font-size:24px;line-height:1.25;letter-spacing:-.01em;font-weight:700}}
h3{{font-size:16px;line-height:1.4;font-weight:700}}
p{{margin:0}}
.small{{font-size:13px;line-height:1.5;color:var(--ink-2)}}
.num{{font-variant-numeric:tabular-nums}}

/* The departure board: always dark, amber is the signal colour. */
.board{{background:var(--board);color:var(--board-ink);padding:48px 0 40px;
border-bottom:1px solid var(--board-rule)}}
.board a:focus-visible{{outline-color:var(--board-ink)}}
.meta{{font-size:13px;color:var(--board-ink-2);overflow-wrap:anywhere;display:flex;flex-wrap:wrap;
gap:4px 16px;align-items:baseline}}
.meta nav{{display:flex;gap:16px;margin-left:auto}}
.meta nav a{{color:var(--board-ink);display:inline-block;padding:10px 0;min-height:44px}}
h1{{font-size:52px;line-height:1.05;letter-spacing:-.02em;font-weight:800;margin:12px 0 14px;
max-width:28ch;text-wrap:balance}}
h1 em{{font-style:normal;color:var(--amber)}}
.context{{max-width:66ch;color:var(--board-ink)}}
.figures{{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));margin:24px 0 0;padding:0}}
.figures div{{display:flex;flex-direction:column-reverse;justify-content:flex-end;min-width:0;
padding:0 24px;border-left:1px solid var(--board-rule)}}
.figures div:first-child{{padding-left:0;border-left:0}}
.figures dd{{margin:0;font-size:44px;line-height:1;font-weight:800;letter-spacing:-.02em;
font-variant-numeric:tabular-nums;color:var(--amber)}}
.figures dd small{{font-size:22px;font-weight:700;letter-spacing:0}}
.figures dt{{font-size:13px;color:var(--board-ink-2);margin-top:8px}}
.picture{{margin:28px 0 0}}
.picture>svg{{display:block;width:100%;height:auto}}
.picture .medium,.picture .narrow{{display:none}}
.legend{{list-style:none;margin:16px 0 0;padding:0;display:flex;flex-wrap:wrap;gap:8px 24px;
font-size:13px;color:var(--board-ink-2)}}
.legend li{{display:flex;align-items:center;gap:8px}}
.legend svg{{flex:0 0 auto;display:block;width:28px;height:16px}}

/* Details on the page ground. */
main section{{padding:64px 0 0}}
.lead{{max-width:70ch;margin-top:8px;color:var(--ink-2)}}
.scroll{{overflow-x:auto;margin-top:24px}}
table{{border-collapse:collapse;width:100%;font-size:13px;line-height:1.45}}
th,td{{text-align:left;padding:10px 16px 10px 0;border-bottom:1px solid var(--rule);
vertical-align:baseline}}
th{{font-weight:600;color:var(--ink-2);border-bottom-color:var(--ink);white-space:nowrap}}
td.num,th.num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
td.item{{font-size:16px;min-width:18ch}}
td.id{{font-family:{MONO};font-size:13px;color:var(--ink-2);white-space:nowrap}}
td.quiet{{color:var(--ink-2)}}
.track{{display:block;overflow:visible}}
.track polyline{{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}}
.tr-slip polyline{{stroke:var(--bar)}}.tr-slip circle{{fill:var(--bar)}}
.tr-held polyline{{stroke:var(--ink-2)}}.tr-held circle{{fill:var(--ink-2)}}
.track .tr-x{{stroke:var(--red-text);stroke-width:2.4;stroke-linecap:round}}
table.dep td{{vertical-align:middle;padding-block:8px}}
.fixline{{margin-top:16px;max-width:70ch;color:var(--ink-2)}}
.fixline b{{color:var(--ink);font-weight:600}}
td.date{{white-space:nowrap;font-variant-numeric:tabular-nums}}
.st{{font-weight:600;white-space:nowrap}}
.st-delayed,.st-shipped-late,.slip{{color:var(--amber-text)}}
.st-cancelled{{color:var(--red-text)}}
.st-zombie{{color:var(--ink)}}
.st-shipped,.st-on-time,.st-early{{color:var(--ink-2);font-weight:400}}
.slip{{font-weight:700}}
.spark{{display:block}}
.spark rect{{fill:var(--bar)}}
.spark .base{{fill:var(--rule)}}
.log{{list-style:none;margin:24px 0 0;padding:0}}
.log>li{{display:grid;grid-template-columns:160px minmax(0,1fr);column-gap:24px;padding:16px 0;
border-top:1px solid var(--rule)}}
.log>li:last-child{{border-bottom:1px solid var(--rule)}}
.log .when b{{display:block;font-weight:700}}
.log .when span{{font-size:13px;color:var(--ink-2)}}
.log ul{{list-style:none;margin:0;padding:0}}
.log ul li{{padding:2px 0;max-width:80ch}}
.log ul li .mono{{color:var(--ink-2);margin-right:8px}}
.log .quiet{{color:var(--ink-2)}}
.log .k-slipped,.log .k-pulled_in{{color:var(--amber-text);font-weight:600}}
.log .k-removed{{color:var(--red-text);font-weight:600}}
.log .k-added,.log .k-reprioritised{{font-weight:600}}
.rules{{margin-top:24px}}
.rules td:first-child{{font-weight:600;white-space:nowrap}}
.snippet{{display:block;margin-top:16px;padding:12px 16px;background:var(--panel);
border:1px solid var(--rule);overflow-x:auto;white-space:pre}}
.note{{margin-top:24px;max-width:70ch}}
.warn{{margin-top:16px;max-width:70ch;color:var(--ink-2);font-size:13px}}

footer{{margin-top:96px;padding:24px 0 48px;border-top:1px solid var(--rule)}}
.lockup{{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;align-items:baseline}}
.lockup b{{font-weight:700}}
.lockup a{{color:var(--ink-2)}}
footer .small{{margin-top:8px;max-width:70ch}}

@media (max-width:1000px){{
 .picture .wide{{display:none}}.picture .medium{{display:block}}
 .figures{{grid-template-columns:repeat(3,minmax(0,1fr));row-gap:24px}}
 .figures div:nth-child(4){{padding-left:0;border-left:0}}
}}
@media (max-width:620px){{
 .board{{padding:32px 0 32px}}
 h1{{font-size:44px}}
 .picture .medium{{display:none}}.picture .narrow{{display:block}}
 .figures{{grid-template-columns:repeat(3,minmax(0,1fr));row-gap:20px}}
 .figures div{{padding:0 12px}}
 .figures dd{{font-size:32px}}
 .figures dd small{{font-size:18px}}
 .log>li{{grid-template-columns:minmax(0,1fr);row-gap:4px}}
 .meta nav{{margin-left:0}}
}}
@media print{{.board{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
"""


# --------------------------------------------------------------------------- pieces


def _title_html(report: Report) -> str:
    """The finding with its number set in amber."""
    text, big = finding(report), hero(report)
    return " ".join(f"<em>{e(w)}</em>" if w == big else e(w) for w in text.split(" "))


def _figures(report: Report) -> str:
    m = report.metrics
    items = [
        (str(m.churn_events), "plan changes"),
        (str(m.items_slipped), f"of {m.items_seen} items slipped"),
        (f"{m.median_slip}<small>d</small>", "median slip"),
        (str(m.zombies), "zombie items"),
        (f"{round(m.survival)}<small>%</small>", "of the first plan held"),
    ]
    return '<dl class="figures">' + "".join(
        f"<div><dt>{label}</dt><dd>{value}</dd></div>" for value, label in items) + "</dl>"


def _svg(report: Report, lay: Layout, cls: str, link: bool, cursor: dt.date | None) -> str:
    return (f'<svg class="{cls}" viewBox="0 0 {lay.width:g} {lay.height:g}" '
            f'font-family=\'{SANS}\' role="img" aria-label="{e(aria_label(report))}">'
            f"{chart(report, lay, BOARD_PALETTE, link=link, cursor=cursor)}</svg>")


_GLYPHS = {
    "held": '<line x1="1" y1="8" x2="27" y2="8" stroke="var(--board-stable)" stroke-width="2"/>',
    "slipped": '<polyline points="1,13 10,13 18,4 27,4" fill="none" stroke="var(--amber)" '
               'stroke-width="2.5" stroke-linejoin="round"/>',
    "removed": '<line x1="1" y1="8" x2="20" y2="8" stroke="var(--board-stable)" stroke-width="2"/>'
               '<line x1="21" y1="2" x2="21" y2="14" stroke="var(--board-red)" stroke-width="2.6" '
               'stroke-linecap="round"/>',
    "shipped": '<line x1="1" y1="8" x2="20" y2="8" stroke="var(--board-stable)" stroke-width="2"/>'
               '<circle cx="22" cy="8" r="4.2" fill="var(--board-stable)"/>',
    "added": '<circle cx="6" cy="8" r="3.6" fill="none" stroke="var(--amber)" stroke-width="1.6"/>'
             '<line x1="10" y1="8" x2="27" y2="8" stroke="var(--amber)" stroke-width="2.5"/>',
    "today": '<line x1="1" y1="15" x2="27" y2="1" stroke="#8C8C8C" stroke-width="1.25" '
             'stroke-dasharray="4 4"/>',
}


def _legend() -> str:
    rows = [("held", "Date held"), ("slipped", "Date slipped"), ("removed", "Removed or cancelled"),
            ("shipped", "Shipped"), ("added", "Added after the first snapshot"),
            ("today", "Due today: lines below it are late")]
    return '<ul class="legend">' + "".join(
        f'<li><svg width="28" height="16" viewBox="0 0 28 16" aria-hidden="true">{_GLYPHS[k]}'
        f"</svg>{e(text)}</li>" for k, text in rows) + "</ul>"


def _picture(report: Report, link: bool, cursor: dt.date | None = None) -> str:
    return ('<figure class="picture">'
            + _svg(report, WIDE, "wide", link, cursor)
            + _svg(report, MEDIUM, "medium", link, cursor)
            + _svg(report, NARROW, "narrow", link, cursor)
            + f"<figcaption>{_legend()}</figcaption></figure>")


def _status_class(word: str) -> str:
    return "st st-" + word.lower().replace(" ", "-")


def _track(report: Report, h: ItemHistory) -> str:
    """A tiny Marey line for one item: its target date at every snapshot it appeared in."""
    w, ht = 120, 28
    snaps = report.snapshots
    d0, d1 = snaps[0].date, snaps[-1].date
    if h.first_target is None:
        return ""
    worst = max((abs((t - x.first_target).days) for x in report.histories if x.first_target
                 for _, t in x.points if t), default=0) or 1
    span_x = max(1, (d1 - d0).days)
    base = ht - 5.0
    first = h.first_target

    def pt(d: dt.date, t: dt.date) -> str:
        x = 3 + (w - 6) * (d - d0).days / span_x
        y = base - (ht - 10) * (t - first).days / worst
        return f"{x:.1f},{min(ht - 2.0, y):.1f}"

    pts = [pt(d, t) for d, t in h.points if t]
    if not pts:
        return ""
    cls = "tr-slip" if h.slip_days > 0 else "tr-held"
    end = pts[-1].split(",")
    mark = ""
    if h.status == DONE:
        mark = f'<circle cx="{end[0]}" cy="{end[1]}" r="3"/>'
    elif h.removed:
        mark = (f'<line class="tr-x" x1="{end[0]}" y1="{float(end[1]) - 5:.1f}" x2="{end[0]}" '
                f'y2="{float(end[1]) + 5:.1f}"/>')
    line = (f'<polyline points="{" ".join(pts)}"/>' if len(pts) > 1 else
            f'<circle cx="{end[0]}" cy="{end[1]}" r="2"/>')
    return (f'<svg class="track {cls}" width="{w}" height="{ht}" viewBox="0 0 {w} {ht}" '
            f'aria-hidden="true">{line}{mark}</svg>')


def _departures(report: Report) -> str:
    order = {"Delayed": 0, "Zombie": 1, "Shipped late": 2, "Cancelled": 3, "On time": 4,
             "Early": 5, "Shipped": 6}
    hs = sorted(report.histories, key=lambda h: (order.get(verdict(h), 9), -h.slip_days, h.id))
    rows = []
    for h in hs:
        word = verdict(h)
        slip = signed_days(h.slip_days) if h.slip_days else "0d"
        slip_cls = " slip" if h.slip_days > 0 else " quiet"
        rows.append(
            f'<tr><td class="id">{e(h.id)}</td><td class="item">{e(h.title)}</td>'
            f"<td>{e(h.team) or '&nbsp;'}</td>"
            f'<td class="date">{e(short_date(h.first_target, True))}</td>'
            f'<td class="date">{e(short_date(h.last_target, True))}</td>'
            f'<td class="num{slip_cls}">{e(slip)}</td>'
            f"<td>{_track(report, h)}</td>"
            f'<td><span class="{_status_class(word)}">{e(word)}</span></td></tr>')
    return ('<div class="scroll"><table class="dep"><thead><tr><th>Id</th><th>Item</th>'
            '<th>Team</th><th>First planned</th><th>Latest plan</th><th class="num">Slip</th>'
            '<th>Target over time</th><th>Status</th></tr></thead><tbody>'
            + "".join(rows) + "</tbody></table></div>")


def _spark(values: list[int], peak: int) -> str:
    w, h, gap = 9, 28, 3
    width = max(1, len(values)) * (w + gap)
    bars = []
    for i, v in enumerate(values):
        bh = 0 if peak == 0 else round(h * v / peak, 1)
        x = i * (w + gap)
        bars.append(f'<rect class="base" x="{x}" y="{h - 1}" width="{w}" height="1"/>')
        if bh:
            bars.append(f'<rect x="{x}" y="{h - bh}" width="{w}" height="{bh}"/>')
    return (f'<svg class="spark" width="{width}" height="{h}" viewBox="0 0 {width} {h}" '
            f'aria-hidden="true">{"".join(bars)}</svg>')


def _quarters(report: Report) -> str:
    qs = [q for q in report.quarters if q.events or q.items_at_start or q.items_at_end]
    if not qs:
        return '<p class="lead">No item had a target date, so there are no quarters to compare.</p>'
    peak = max((v for q in qs for v in q.per_interval), default=0)
    ref = report.metrics.last.year
    intervals = len(report.snapshots) - 1
    rows = []
    for q in qs:
        rows.append(
            f'<tr><td><b>{e(quarter_label(q.quarter, ref))}</b></td>'
            f'<td class="num">{q.events}</td>'
            f'<td class="num">{q.snapshots_changed} of {intervals}</td>'
            f'<td class="num">{q.moved_out}</td><td class="num">{q.moved_in}</td>'
            f'<td class="num">{q.items_at_start} to {q.items_at_end}</td>'
            f"<td>{_spark(q.per_interval, peak)}</td></tr>")
    return ('<div class="scroll"><table><thead><tr><th>Target quarter</th>'
            '<th class="num">Plan changes</th><th class="num">Snapshots that changed it</th>'
            '<th class="num">Slipped out</th><th class="num">Slipped in</th>'
            '<th class="num">Items then and now</th><th>Changes per snapshot</th></tr></thead>'
            "<tbody>" + "".join(rows) + "</tbody></table></div>")


def _zombies(report: Report) -> str:
    zs = sorted((h for h in report.histories if h.zombie),
                key=lambda h: (h.last_touched or report.metrics.first, h.id))
    if not zs:
        return (f'<p class="lead">No zombies: every open item changed in the last '
                f"{report.settings.zombie_days} days.</p>")
    last = report.metrics.last
    rows = []
    for h in zs:
        idle = (last - h.last_touched).days if h.last_touched else 0
        due = e(short_date(h.last_target, True))
        if h.overdue:
            due += ' <span class="st st-cancelled">date passed</span>'
        rows.append(
            f'<tr><td class="id">{e(h.id)}</td><td class="item">{e(h.title)}</td>'
            f"<td>{e(STATUS_WORDS.get(h.status, h.status))}</td><td class=\"date\">{due}</td>"
            f'<td class="date">{e(short_date(h.last_touched, True))}</td>'
            f'<td class="num"><b>{idle}</b></td></tr>')
    overdue = any(h.overdue for h in zs)
    fix = ("Give each one an owner and a date this cycle, or move it off the roadmap into a "
           "parking lot. A roadmap item nobody touches is a promise nobody is keeping.")
    if overdue:
        fix += " Items whose date has passed need a new date or a decision to drop them."
    return ('<div class="scroll"><table><thead><tr><th>Id</th><th>Item</th><th>Status</th>'
            '<th>Due</th><th>Last change</th><th class="num">Days idle</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            f'<p class="fixline"><b>Fix:</b> {e(fix)}</p>')


def _change_li(c: Change) -> str:
    return (f'<li><span class="mono">{e(c.item_id)}</span>{e(c.title)} '
            f'<span class="k-{e(c.kind)}">{e(change_sentence(c))}</span></li>')


def _summary(changes: list[Change]) -> str:
    counts: dict[str, int] = {}
    for c in changes:
        counts[c.kind] = counts.get(c.kind, 0) + 1
    words = {"added": "added", "removed": "removed", "slipped": "slipped",
             "pulled_in": "pulled in", "reprioritised": "re-prioritised", "shipped": "shipped"}
    parts = [f"{counts[k]} {w}" for k, w in words.items() if counts.get(k)]
    return ", ".join(parts) if parts else "no plan changes"


def _log(report: Report, link: bool) -> str:
    lis = []
    snaps = report.snapshots[-MAX_LOG_SNAPSHOTS:]
    for s in reversed(snaps):
        day = s.date
        changes = report.changes_on(day)
        shown = [c for c in changes if c.kind in (*CHURN_KINDS, SHIPPED)]
        label = e(short_date(day, True))
        when = f'<a href="at/{day.isoformat()}.html">{label}</a>' if link else label
        if s is report.snapshots[0]:
            body = (f'<p class="quiet">First snapshot: {plural(len(s.items), "item")} on the '
                    "roadmap.</p>")
        elif not shown:
            body = '<p class="quiet">Nothing moved.</p>'
        else:
            body = f'<ul>{"".join(_change_li(c) for c in shown)}</ul>'
        lis.append(f'<li><p class="when"><b>{when}</b><span>{plural(len(s.items), "item")}, '
                   f"{e(_summary(changes))}</span></p><div>{body}</div></li>")
    return f'<ol class="log">{"".join(lis)}</ol>'


RULES = (
    ("Added", "An id appears that the previous snapshot did not have."),
    ("Removed", "An open item disappears, or its status becomes cancelled. Shipped items "
                "leaving the export do not count."),
    ("Slipped / pulled in", "The target date moved later / earlier. Quarters are derived from "
                            "target dates when the export has none."),
    ("Re-prioritised", "The priority changed, or the item moved at least N places "
                       "(--rank-threshold, default 3) among the open items both snapshots share."),
    ("Zombie", "Open, and no change and no 'updated' date for --zombie-days (default 45)."),
    ("Quarter thrash", "Plan changes (the four above) that touched a target quarter. A slip "
                       "from Q4 to Q1 counts for both."),
    ("Stability", "100 minus the weekly share of open items whose plan changed. Badge colours: "
                  "95+ bright green, 90+ green, 85+ yellow, 75+ orange, else red."),
    ("First plan held", "Open items in the first snapshot that shipped or are still open in "
                        "the same quarter at the last snapshot."),
)


def _rules(report: Report) -> str:
    rows = "".join(f"<tr><td>{e(k)}</td><td>{e(v)}</td></tr>" for k, v in RULES)
    s = report.settings
    return (f'<div class="scroll rules"><table><tbody>{rows}</tbody></table></div>'
            f'<p class="note small">This run: zombie after {s.zombie_days} days, rank threshold '
            f"{s.rank_threshold}. Same snapshots, same numbers.</p>")


def _meta(report: Report) -> str:
    m = report.metrics
    src = f' from <span class="mono">{e(report.source)}</span>' if report.source else ""
    return (f"<span>{e(report.name)}: {plural(m.snapshots, 'snapshot')}{src}, "
            f"{e(date_range(m.first, m.last))}</span>")


def _head(title: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="light dark">
<title>{e(title)}</title>
<style>{_css()}</style>
</head>
<body>"""


def _footer(report: Report) -> str:
    return f"""<footer class="wrap">
<p class="lockup"><b>{TOOL}</b><span>Part of the PM tools family</span>
<a href="https://{REPO}">{REPO}</a></p>
<p class="small">Generated locally by {TOOL} {e(__version__)} from roadmap snapshots, with
deterministic rules: same snapshots, same numbers. This file has no JavaScript and loads nothing
from the network.</p>
</footer>
</body>
</html>
"""


@enhance_report
def render_html(report: Report, site: bool = False) -> str:
    m = report.metrics
    title = finding(report)
    llm = (f'<p class="note small"><b>Model commentary.</b> {e(report.llm_note)}</p>'
           if report.llm_note else "")
    warns = "".join(f'<p class="warn">{e(w)}</p>' for w in report.warnings[:10])
    zombies = m.zombies
    return _head(f"{title}: {report.name}") + f"""
<a class="skip" href="#board">Skip to the departure board</a>
<header class="board">
<div class="wrap">
<div class="meta">{_meta(report)}</div>
<h1>{_title_html(report)}</h1>
<p class="context">{e(context(report))}</p>
{_figures(report)}
{_picture(report, link=site)}
</div>
</header>
<main class="wrap">
{llm}
<section aria-labelledby="board">
<h2 id="board">Departure board</h2>
<p class="lead">Every item that appeared in any snapshot, worst delays first. First planned is the
target date when the item was first seen; latest plan is its date in the last snapshot it appeared
in. The small line is the item's own Marey line on the same scale for every row.</p>
{_departures(report)}
</section>
<section aria-labelledby="thrash">
<h2 id="thrash">Quarter thrash</h2>
<p class="lead">How often the plan for each target quarter changed between snapshots.</p>
{_quarters(report)}
</section>
<section aria-labelledby="zombies">
<h2 id="zombies">Zombies</h2>
<p class="lead">{plural(zombies, "open item")} nobody touched for {report.settings.zombie_days}
days or more. They hold a place on the roadmap without moving.</p>
{_zombies(report)}
</section>
<section aria-labelledby="log">
<h2 id="log">Snapshot log</h2>
<p class="lead">What changed at each snapshot, newest first.{" Open a date to see the roadmap as it was that day." if site else ""}</p>
{_log(report, link=site)}
</section>
<section aria-labelledby="method">
<h2 id="method">How the numbers work</h2>
{_rules(report)}
{warns}
</section>
<section aria-labelledby="badge">
<h2 id="badge">Badge</h2>
<p class="lead">Paste this at the top of the roadmap page so everyone sees how stable it is.</p>
<code class="snippet">{e(badge_markdown(m.stability))}</code>
<p class="small" style="margin-top:8px;overflow-wrap:anywhere">Image URL:
<span class="mono">{e(badge_url(m.stability))}</span></p>
</section>
</main>
{_footer(report)}"""


# --------------------------------------------------------------------------- time machine pages


def _board_at(report: Report, index: int) -> str:
    snap = report.snapshots[index]
    changes = {c.item_id: c for c in report.changes_on(snap.date)
               if c.kind in (*CHURN_KINDS, SHIPPED)} if index else {}
    items = sorted(snap.items, key=lambda i: (i.status == DONE, i.rank, i.id))
    rows = []
    for it in items:
        c = changes.get(it.id)
        note = (f'<span class="k-{e(c.kind)}">{e(change_sentence(c))}</span>' if c else "")
        word = STATUS_WORDS[it.status]
        rows.append(
            f'<tr><td class="id">{e(it.id)}</td><td class="item">{e(it.title)}</td>'
            f"<td>{e(it.team) or '&nbsp;'}</td><td>{e(priority_label(it.priority))}</td>"
            f'<td class="date">{e(short_date(it.target, True))}</td>'
            f'<td><span class="{_status_class(word)}">{e(word)}</span></td>'
            f'<td class="log">{note}</td></tr>')
    gone = [c for c in report.changes_on(snap.date) if c.kind == REMOVED
            and c.item_id not in snap.by_id()] if index else []
    for c in gone:
        rows.append(f'<tr><td class="id">{e(c.item_id)}</td><td class="item">'
                    f"<s>{e(c.title)}</s></td><td></td><td></td><td></td>"
                    f'<td><span class="st st-cancelled">Gone</span></td>'
                    f'<td class="log"><span class="k-removed">{e(change_sentence(c))}</span>'
                    "</td></tr>")
    return ('<div class="scroll"><table><thead><tr><th>Id</th><th>Item</th><th>Team</th><th>Priority</th>'
            "<th>Target</th><th>Status</th><th>Since the previous snapshot</th></tr></thead>"
            "<tbody>" + "".join(rows) + "</tbody></table></div>")


@enhance_report
def render_snapshot_page(report: Report, index: int) -> str:
    """``at/<date>.html``: the roadmap as it was on one snapshot date."""
    snap = report.snapshots[index]
    day = snap.date
    changes = report.changes_on(day) if index else []
    churn = [c for c in changes if c.is_churn]
    slipped = sum(1 for c in churn if c.kind == SLIPPED)
    if index == 0:
        title = f"The roadmap on {short_date(day, True)}"
        ctx = (f"The first snapshot: {plural(len(snap.items), 'item')}. Every later change is "
               "measured from here.")
    else:
        prev = report.snapshots[index - 1].date
        title = f"The roadmap on {short_date(day, True)}"
        ctx = (f"{plural(len(snap.items), 'item')}. Since {short_date(prev)}: "
               f"{_summary(changes)}.")
    nav = ['<a href="../index.html">Full report</a>']
    if index > 0:
        nav.insert(0, f'<a href="{report.snapshots[index - 1].date.isoformat()}.html">'
                      "Previous snapshot</a>")
    if index < len(report.snapshots) - 1:
        nav.append(f'<a href="{report.snapshots[index + 1].date.isoformat()}.html">'
                   "Next snapshot</a>")
    figs = [
        (str(len(snap.items)), "items"),
        (str(len(churn)), "plan changes"),
        (str(slipped), "slipped"),
        (str(sum(1 for i in snap.items if i.status == DONE)), "shipped so far"),
        (f"{index + 1}<small>/{len(report.snapshots)}</small>", "snapshot"),
    ]
    fig_html = '<dl class="figures">' + "".join(
        f"<div><dt>{lab}</dt><dd>{val}</dd></div>" for val, lab in figs) + "</dl>"
    return _head(f"{title}: {report.name}") + f"""
<a class="skip" href="#board">Skip to the roadmap</a>
<header class="board">
<div class="wrap">
<div class="meta">{_meta(report)}<nav aria-label="Snapshots">{"".join(nav)}</nav></div>
<h1>{e(title)}</h1>
<p class="context">{e(ctx)}</p>
{fig_html}
{_picture(report, link=False, cursor=day)}
</div>
</header>
<main class="wrap">
<section aria-labelledby="board">
<h2 id="board">The roadmap that day</h2>
<p class="lead">Items in export order, shipped items last. The chart above veils everything that
happened after {e(short_date(day, True))}.</p>
{_board_at(report, index)}
</section>
</main>
{_footer(report)}"""
