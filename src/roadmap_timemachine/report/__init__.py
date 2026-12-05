"""Renderers: text, Markdown, JSON, HTML, SVG card and badge."""

from __future__ import annotations

from ..badge import badge_markdown
from ..models import Report
from .card import render_svg
from .html import render_html, render_snapshot_page
from .jsonout import render_json
from .markdown import render_markdown
from .text import render_text

FORMATS = ("text", "md", "json", "html", "svg", "badge")

__all__ = ["FORMATS", "render", "render_snapshot_page"]


def render(report: Report, fmt: str, color: bool = False, theme: str = "dark") -> str:
    if fmt == "text":
        return render_text(report, color=color)
    if fmt == "md":
        return render_markdown(report)
    if fmt == "json":
        return render_json(report)
    if fmt == "html":
        return render_html(report)
    if fmt == "svg":
        return render_svg(report, theme=theme)
    if fmt == "badge":
        return badge_markdown(report.metrics.stability) + "\n"
    raise ValueError(f"unknown format: {fmt}")
