"""Rendering: text fitting, the Marey chart, the card, the HTML report, terminal and Markdown."""

import json
import re

from roadmap_timemachine.badge import badge_markdown, badge_url, color_for
from roadmap_timemachine.report import render, render_snapshot_page
from roadmap_timemachine.report.common import (
    change_sentence,
    fit_headline,
    quarter_label,
    signed_days,
    truncate,
    wrap,
)
from roadmap_timemachine.report.html import render_html
from roadmap_timemachine.report.marey import BOARD_PALETTE, Layout, Scale, chart

from helpers import example, row, run, snap

EMOJI = re.compile("[\U0001F000-\U0001FFFF☀-➿]")
NASTY = '<script>alert("x")</script> & co'


def nasty_report():
    a = snap("2026-10-01", [row("X1", title=NASTY), row("X2", title="Fine")])
    b = snap("2026-10-08", [row("X1", title=NASTY, target="2026-12-01"), row("X2")])
    return run(a, b)


def test_truncate_wrap_and_fit():
    assert truncate("short", 10) == "short"
    assert truncate("a  very   long title here", 10) == "a very lo…"
    lines = wrap("our roadmap changed many times this quarter", 14, 2)
    assert len(lines) == 2 and lines[-1].endswith("…") and all(len(x) <= 14 for x in lines)
    size, lines = fit_headline("Our Q4 roadmap changed 35 times", 500, (60, 56, 52), 2)
    assert size == 52 and len(lines) == 2 and not lines[-1].endswith("…")
    size, lines = fit_headline("word " * 50, 500, (60, 52), 2)
    assert size == 52 and lines[-1].endswith("…")


def test_small_word_helpers():
    assert quarter_label("2026-Q4", 2026) == "Q4"
    assert quarter_label("2027-Q1", 2026) == "Q1 2027"
    assert signed_days(5) == "+5d" and signed_days(-3) == "−3d" and signed_days(0) == "0d"
    r = example()
    sentences = {change_sentence(c) for c in r.changes}
    assert "slipped 15 Dec 2026 to 31 Jan 2027 (+47d)" in sentences
    assert "slipped 15 Oct to 31 Oct (+16d)" in sentences


def test_chart_scale_pins_outliers_and_maps_dates():
    r = example()
    lay = Layout(width=1000, height=400)
    sc = Scale(r, lay)
    assert sc.clamped  # RM-108 is planned for mid-2027
    assert sc.x(r.snapshots[0].date) == lay.left
    assert sc.x(r.snapshots[-1].date) == lay.width - lay.right
    assert sc.y(sc.t1) == lay.top and sc.y(sc.t0) == lay.height - lay.bottom


def test_chart_draws_every_item_and_names_the_worst():
    r = example()
    svg = chart(r, Layout(width=1120, height=480, labels=3), BOARD_PALETTE)
    assert svg.count("<polyline") >= 25
    assert "+108d" in svg and "SSO with SAML" in svg
    assert svg.count('stroke="#FF5A4E"') == 5  # one break per removed item
    linked = chart(r, Layout(width=1120, height=480), link=True)
    assert 'href="at/2026-09-03.html"' in linked


def test_chart_cursor_veils_the_future():
    r = example()
    svg = chart(r, Layout(width=1120, height=480), cursor=r.snapshots[6].date)
    assert 'fill-opacity=".78"' in svg and "Veiled" in svg and "+108d" not in svg


def test_svg_card_is_full_size_self_contained_and_escaped():
    r = nasty_report()
    r.name = 'Team <b>"Rocket"</b> roadmap & ' + "very long name " * 10
    svg = render(r, "svg")
    assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" '
                          'viewBox="0 0 1200 630"')
    assert '<rect width="1200" height="630" fill="#121212"/>' in svg
    assert "<b>" not in svg and "<script" not in svg and "&amp;" in svg and "…" in svg
    assert "data:font/woff2;base64," in svg
    assert "http://" not in svg.replace("http://www.w3.org/2000/svg", "")
    assert "github.com/yashkkapilesh/roadmap-timemachine" in svg
    light = render(r, "svg", theme="light")
    assert '<rect width="1200" height="630" fill="#FFFFFF"/>' in light
    assert not EMOJI.search(svg)


def test_card_marks_the_hero_number():
    svg = render(example(), "svg")
    assert '<tspan fill="#FFB000">35</tspan>' in svg


def test_html_report_is_safe_and_complete():
    html = render_html(nasty_report())
    assert "<script" not in html and "&lt;script&gt;" in html
    assert "default-src 'none'" in html and "font-src data:" in html
    assert "prefers-color-scheme:dark" in html and "[data-theme=dark]" in html
    assert "Part of the PM tools family" in html and "github.com/yashkkapilesh" in html
    assert not EMOJI.search(html)


def test_html_example_sections_and_site_links():
    r = example()
    html = render_html(r, site=True)
    for heading in ("Departure board", "Quarter thrash", "Zombies", "Snapshot log",
                    "How the numbers work", "Badge"):
        assert f">{heading}</h2>" in html
    assert "<em>35</em>" in html
    assert 'href="at/2026-10-15.html"' in html
    assert 'class="wide"' in html and 'class="narrow"' in html
    assert "href=\"at/" not in render_html(r)


def test_snapshot_page_navigation():
    r = example()
    first = render_snapshot_page(r, 0)
    assert "The roadmap on 3 Sep 2026" in first and "Previous snapshot" not in first
    mid = render_snapshot_page(r, 6)
    assert 'href="2026-10-08.html"' in mid and 'href="2026-10-22.html"' in mid
    assert 'href="../index.html"' in mid and "slipped" in mid
    last = render_snapshot_page(r, len(r.snapshots) - 1)
    assert "Next snapshot" not in last


def test_terminal_fits_80_columns_and_respects_color():
    r = example()
    plain = render(r, "text")
    assert "\033[" not in plain and all(len(x) <= 80 for x in plain.splitlines())
    assert plain.splitlines()[2] == "Our Q4 roadmap changed 35 times"
    assert "Zombies (untouched 45+ days)" in plain
    colored = render(r, "text", color=True)
    assert "\033[1;38;5;214m35\033[0m" in colored
    assert not EMOJI.search(plain)


def test_markdown_escapes_tables():
    md = render(nasty_report(), "md")
    assert "<script>" not in md and "&lt;script&gt;" in md
    assert md.startswith("## ")
    assert "| Plan changes |" in md


def test_json_round_trips():
    data = json.loads(render(example(), "json"))
    assert data["finding"] == "Our Q4 roadmap changed 35 times"
    assert data["metrics"]["thrash_events"] == 35 and len(data["items"]) == 30
    assert data["items"][0]["points"][0][0] == "2026-09-03"


def test_badge():
    assert color_for(96) == "brightgreen" and color_for(86) == "yellow" and color_for(10) == "red"
    assert badge_url(85.4) == "https://img.shields.io/badge/roadmap%20stability-85%25-yellow"
    assert badge_markdown(85).startswith("![roadmap stability: 85%](")
    assert render(example(), "badge").strip() == badge_markdown(example().metrics.stability)
