"""Words, colours, fonts and text fitting shared by every renderer.

Everything here is pure and deterministic: the same report always produces the same finding,
the same context sentence and the same fitted lines.
"""

from __future__ import annotations

import base64
import datetime as dt
from functools import lru_cache
from importlib import resources

from ..models import (
    ADDED,
    KIND_WORDS,
    PULLED_IN,
    REMOVED,
    RENAMED,
    REPRIORITISED,
    SHIPPED,
    SLIPPED,
    STATUS,
    Change,
    ItemHistory,
    Report,
)

TOOL = "roadmap-timemachine"
REPO = "github.com/yashkkapilesh/roadmap-timemachine"

# Departure-board ground and amber (signature), plus the light-mode equivalents.
BOARD = "#121212"
AMBER = "#FFB000"
AMBER_DIM = "#6E5420"  # stable lines on the board
AMBER_TEXT_LIGHT = "#8A5300"  # amber text on white (AA)
AMBER_LINE_LIGHT = "#C27C00"  # amber lines on white
INK = "#111111"
INK_2 = "#555555"
PAPER = "#FFFFFF"
BOARD_INK = "#F2F2F2"
BOARD_INK_2 = "#B3B3B3"
BOARD_RULE = "#2E2E2E"
RED = "#FF5A4E"  # removed, on the board
RED_LIGHT = "#C42B1C"

SANS = ('"Schibsted Grotesk", ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, '
        'sans-serif')
MONO = '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace'

# Average advance widths in em, used to fit text without a layout engine.
SANS_EM = {400: 0.50, 500: 0.52, 600: 0.54, 700: 0.55, 800: 0.56, 900: 0.58}
MONO_EM = 0.6

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


# --------------------------------------------------------------------------- dates


def short_date(day: dt.date | None, year: bool = False) -> str:
    if day is None:
        return "no date"
    text = f"{day.day} {_MONTHS[day.month - 1]}"
    return f"{text} {day.year}" if year else text


def date_range(a: dt.date, b: dt.date) -> str:
    if a.year == b.year:
        return f"{short_date(a)} to {short_date(b, True)}"
    return f"{short_date(a, True)} to {short_date(b, True)}"


def quarter_label(q: str, ref_year: int | None = None) -> str:
    """'2026-Q4' -> 'Q4' when it is in ``ref_year``, else 'Q4 2026'."""
    if not q or "-Q" not in q:
        return q or "no quarter"
    year, num = q.split("-Q")
    return f"Q{num}" if ref_year is not None and int(year) == ref_year else f"Q{num} {year}"


def signed_days(days: int) -> str:
    if days == 0:
        return "0d"
    return f"+{days}d" if days > 0 else f"−{abs(days)}d"


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


# --------------------------------------------------------------------------- words


def finding(report: Report) -> str:
    """The report's main finding, used as the title of every surface."""
    m = report.metrics
    if m.thrash_events >= 6 and m.thrash_quarter:
        return (f"Our {quarter_label(m.thrash_quarter, m.last.year)} roadmap changed "
                f"{m.thrash_events} times")
    if m.items_slipped >= 3 and m.items_slipped * 4 >= m.items_seen:
        return f"{m.items_slipped} of {m.items_seen} items slipped"
    if m.zombies >= 3:
        return f"{m.zombies} roadmap items are zombies"
    if m.churn_events == 0:
        return "The roadmap did not change"
    return f"The roadmap held steady: {plural(m.churn_events, 'change')}"


def hero(report: Report) -> str:
    """The number set large on the card (matches the finding)."""
    m = report.metrics
    if m.thrash_events >= 6 and m.thrash_quarter:
        return str(m.thrash_events)
    if m.items_slipped >= 3 and m.items_slipped * 4 >= m.items_seen:
        return str(m.items_slipped)
    if m.zombies >= 3:
        return str(m.zombies)
    return f"{round(m.stability)}%"


def hero_label(report: Report) -> str:
    m = report.metrics
    if m.thrash_events >= 6 and m.thrash_quarter:
        return (f"changes to the {quarter_label(m.thrash_quarter, m.last.year)} plan in "
                f"{m.span_days} days")
    if m.items_slipped >= 3 and m.items_slipped * 4 >= m.items_seen:
        return f"of {m.items_seen} items slipped"
    if m.zombies >= 3:
        return "open items nobody touched"
    return "stability"


def context(report: Report) -> str:
    """One plain sentence of context under the finding."""
    m = report.metrics
    lead = (f"Across {m.snapshots} snapshots from {date_range(m.first, m.last)}, ")
    if m.churn_events == 0:
        return lead + "no item was added, removed, re-prioritised or moved."
    parts = []
    if m.added:
        parts.append(f"{plural(m.added, 'item')} {'was' if m.added == 1 else 'were'} added")
    if m.removed:
        parts.append(f"{m.removed} removed")
    if m.items_slipped:
        parts.append(f"{m.items_slipped} slipped by a median of {plural(m.median_slip, 'day')}")
    if m.reprioritised:
        parts.append(f"{m.reprioritised} priority {'change' if m.reprioritised == 1 else 'changes'}"
                     " landed")
    if not parts:
        parts.append(f"{plural(m.pulled_in, 'date')} moved earlier")
    body = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return lead + body + "."


def change_sentence(c: Change) -> str:
    """'slipped 15 Oct to 31 Oct (+16d)' and friends, without the item name."""
    if c.kind == ADDED:
        return f"added, due {pretty(c.after)}"
    if c.kind == REMOVED:
        if c.after:
            return f"cancelled (was {c.before.lower()})"
        return f"dropped from the roadmap (was {c.before.lower()})"
    if c.kind in (SLIPPED, PULLED_IN):
        same = c.before[:4] == c.after[:4]
        return (f"{KIND_WORDS[c.kind]} {pretty(c.before, not same)} to {pretty(c.after, not same)} "
                f"({signed_days(c.days)})")
    if c.kind == REPRIORITISED:
        return f"re-prioritised {c.before} to {c.after}"
    if c.kind == RENAMED:
        return f"renamed from “{c.before}”"
    if c.kind == SHIPPED:
        return "shipped"
    if c.kind == STATUS:
        if c.before == "no date":
            return f"dated {pretty(c.after)}"
        if c.after == "no date":
            return f"lost its date (was {pretty(c.before)})"
        return f"moved from {c.before.lower()} to {c.after.lower()}"
    return c.kind


def pretty(value: str, year: bool = True) -> str:
    """ISO date strings become '15 Oct 2026'; anything else is returned unchanged."""
    try:
        return short_date(dt.date.fromisoformat(value), year)
    except ValueError:
        return value


def verdict(h: ItemHistory) -> str:
    """Departure-board status word for an item."""
    if h.status == "done":
        return "Shipped late" if h.slip_days > 0 else "Shipped"
    if h.removed:
        return "Cancelled"
    if h.zombie:
        return "Zombie"
    if h.slip_days > 0:
        return "Delayed"
    if h.slip_days < 0:
        return "Early"
    return "On time"


def zombie_fix(h: ItemHistory) -> str:
    if h.overdue:
        return "Its date has passed. Re-plan it with a real date or remove it."
    return "Commit an owner and a date this cycle, or move it to a parking lot."


def top_slippers(report: Report, n: int = 5) -> list[ItemHistory]:
    items = [h for h in report.histories if h.slip_days > 0]
    items.sort(key=lambda h: (-h.slip_days, -h.times_slipped, h.id))
    return items[:n]


# --------------------------------------------------------------------------- text fitting


def truncate(text: str, max_chars: int) -> str:
    """Collapse whitespace and cut to ``max_chars`` with an ellipsis."""
    text = " ".join(str(text).split())
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text
    if max_chars == 1:
        return "…"
    return text[: max_chars - 1].rstrip() + "…"


def chars_for(width: float, size: float, weight: int = 400, mono: bool = False) -> int:
    em = MONO_EM if mono else SANS_EM.get(weight, 0.55)
    return max(1, int(width // (size * em)))


def text_width(text: str, size: float, weight: int = 400, mono: bool = False) -> float:
    em = MONO_EM if mono else SANS_EM.get(weight, 0.55)
    return len(text) * size * em


def wrap(text: str, max_chars: int, max_lines: int) -> list[str]:
    """Greedy word wrap into at most ``max_lines`` lines; overflow ends in an ellipsis."""
    lines: list[str] = []
    cur = ""
    for word in str(text).split():
        cand = f"{cur} {word}" if cur else word
        if len(cand) <= max_chars:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        cur = word if len(word) <= max_chars else truncate(word, max_chars)
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = [*lines[: max_lines - 1], truncate(" ".join(lines[max_lines - 1:]), max_chars)]
    return lines or [""]


def fit_headline(text: str, width: float, sizes: tuple[int, ...], max_lines: int,
                 weight: int = 800) -> tuple[int, list[str]]:
    """Largest size at which ``text`` fits in ``max_lines`` lines of ``width`` px."""
    for size in sizes:
        lines = wrap(text, chars_for(width, size, weight), max_lines + 1)
        if len(lines) <= max_lines and not lines[-1].endswith("…"):
            return size, lines
    size = sizes[-1]
    return size, wrap(text, chars_for(width, size, weight), max_lines)


# --------------------------------------------------------------------------- fonts


@lru_cache(maxsize=4)
def _font_b64(name: str) -> str:
    data = resources.files("roadmap_timemachine").joinpath("assets", "fonts", name).read_bytes()
    return base64.b64encode(data).decode("ascii")


def font_face_css(mono: bool = True) -> str:
    """``@font-face`` rules with the bundled OFL fonts embedded as data URIs."""
    css = ("@font-face{font-family:\"Schibsted Grotesk\";font-style:normal;"
           "font-weight:400 900;font-display:swap;src:url(data:font/woff2;base64,"
           f"{_font_b64('schibsted-grotesk.woff2')}) format(\"woff2\")}}")
    if mono:
        css += ("@font-face{font-family:\"JetBrains Mono\";font-style:normal;"
                "font-weight:400 700;font-display:swap;src:url(data:font/woff2;base64,"
                f"{_font_b64('jetbrains-mono.woff2')}) format(\"woff2\")}}")
    return css
