"""SVG share card (1200x630): the finding on the left, the Marey chart on the right.

Self-contained: the bundled OFL fonts are embedded as data URIs, there are no external
images, and every string from the input is escaped and fitted with an ellipsis.
"""

from __future__ import annotations

from html import escape

from ..models import Report
from .common import (
    AMBER,
    AMBER_TEXT_LIGHT,
    BOARD,
    BOARD_INK,
    BOARD_INK_2,
    BOARD_RULE,
    INK,
    INK_2,
    PAPER,
    REPO,
    SANS,
    TOOL,
    chars_for,
    date_range,
    finding,
    fit_headline,
    font_face_css,
    hero,
    truncate,
)
from .marey import BOARD_PALETTE, PAPER_PALETTE, Layout, chart

W, H, M = 1200, 630, 64
LEFT_W = 500
CHART_X, CHART_Y, CHART_W, CHART_H = 596, 40, 604, 486


def _e(text: object) -> str:
    return escape(str(text), quote=True)


def figures(report: Report) -> list[tuple[str, str]]:
    m = report.metrics
    return [
        (str(m.items_slipped), "items slipped"),
        (f"{m.median_slip}d", "median slip"),
        (str(m.zombies), "zombies"),
    ]


def render_svg(report: Report, theme: str = "dark") -> str:
    dark = theme != "light"
    ground, ink, ink_2, rule = ((BOARD, BOARD_INK, BOARD_INK_2, BOARD_RULE) if dark
                                else (PAPER, INK, INK_2, "#E4E4E4"))
    accent = AMBER if dark else AMBER_TEXT_LIGHT
    m = report.metrics
    title = finding(report)
    size, lines = fit_headline(title, LEFT_W, (60, 56, 52), 2)
    if lines[-1].endswith("…"):
        size, lines = fit_headline(title, LEFT_W, (52, 48), 3)
    meta = truncate(f"{report.name}, {date_range(m.first, m.last)}", chars_for(LEFT_W, 24, 700))
    head_y = 196 + size
    big = hero(report)
    headline = "".join(
        f'<text x="{M}" y="{head_y + i * (size + 6)}" font-size="{size}" font-weight="800" '
        f'fill="{ink}" letter-spacing="-1">{_mark(line, big, accent)}</text>'
        for i, line in enumerate(lines))
    step = 168
    figs = "".join(
        f'<text x="{M + i * step}" y="478" font-size="48" font-weight="800" fill="{accent}" '
        f'letter-spacing="-0.5" style="font-variant-numeric:tabular-nums">{_e(v)}</text>'
        f'<text x="{M + i * step}" y="506" font-size="20" fill="{ink_2}">{_e(lab)}</text>'
        for i, (v, lab) in enumerate(figures(report)))
    rules = "".join(f'<line x1="{M + i * step - 22}" y1="436" x2="{M + i * step - 22}" y2="512" '
                    f'stroke="{rule}" stroke-width="1.5"/>' for i in (1, 2))
    lay = Layout(width=CHART_W, height=CHART_H, left=78, right=36, top=36, bottom=40, labels=0,
                 font=16, diagonal_label=False, stroke=1.25, pin_note=False)
    pic = chart(report, lay, BOARD_PALETTE if dark else PAPER_PALETTE)
    label = f"{title}. {report.name}, {date_range(m.first, m.last)}"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{_e(label)}">
<title>{_e(label)}</title>
<style>{font_face_css(mono=True)}</style>
<rect width="{W}" height="{H}" fill="{ground}"/>
<g font-family='{SANS}'>
<text x="{M}" y="100" font-size="24" font-weight="700" fill="{ink}">{_e(meta)}</text>
<text x="{M}" y="132" font-size="20" fill="{ink_2}">{_e(truncate(_sub(report), chars_for(LEFT_W, 20)))}</text>
{headline}
{rules}
{figs}
<svg x="{CHART_X}" y="{CHART_Y}" width="{CHART_W}" height="{CHART_H}" viewBox="0 0 {CHART_W} {CHART_H}" overflow="hidden">{pic}</svg>
<text x="{M}" y="{H - M + 20}" font-size="20" fill="{ink}"><tspan font-weight="700">{TOOL}</tspan><tspan dx="16" fill="{ink_2}">Part of the PM tools family</tspan><tspan dx="16" fill="{ink_2}">{REPO}</tspan></text>
</g>
</svg>
"""


def _mark(line: str, token: str, color: str) -> str:
    """Escape ``line`` and set the hero number in the accent colour."""
    words = line.split(" ")
    return " ".join(f'<tspan fill="{color}">{_e(w)}</tspan>' if w == token else _e(w)
                    for w in words)


def _sub(report: Report) -> str:
    m = report.metrics
    return f"{m.snapshots} snapshots, {m.items_seen} items, {m.churn_events} plan changes"
