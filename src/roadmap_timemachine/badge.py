"""shields.io badge helpers: 'roadmap stability: 86%'."""

from __future__ import annotations

from urllib.parse import quote


def color_for(score: float) -> str:
    if score >= 95:
        return "brightgreen"
    if score >= 90:
        return "green"
    if score >= 85:
        return "yellow"
    if score >= 75:
        return "orange"
    return "red"


def _esc(part: str) -> str:
    return quote(part.replace("-", "--").replace("_", "__"), safe="")


def badge_url(stability: float) -> str:
    value = f"{round(stability)}%"
    return (f"https://img.shields.io/badge/{_esc('roadmap stability')}-{_esc(value)}-"
            f"{color_for(stability)}")


def badge_markdown(stability: float, link: str = "") -> str:
    img = f"![roadmap stability: {round(stability)}%]({badge_url(stability)})"
    return f"[{img}]({link})" if link else img
