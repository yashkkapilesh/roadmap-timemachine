"""Read roadmap exports (CSV or JSON) and snapshot files into :class:`Snapshot` objects.

Every input is treated as untrusted: files are size-capped, nothing is executed, and only a
known set of columns is read. Column names are matched loosely ("Target date", "due_date",
"ETA" all mean the target date) so exports from most roadmap tools work unchanged.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .models import CANCELLED, DONE, IN_PROGRESS, PLANNED, Item, Snapshot

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ITEMS = 5000
MAX_SNAPSHOTS = 1000
MAX_FIELD = 300  # characters kept per text field
SNAPSHOT_FORMAT = "roadmap-timemachine/snapshot@1"
EXPORT_EXTS = {".csv", ".tsv", ".json"}


class InputError(ValueError):
    """Raised for unreadable or unsupported input."""


# Loose column-name aliases, compared after lowercasing and removing non-alphanumerics.
ALIASES: dict[str, tuple[str, ...]] = {
    "id": ("id", "key", "issuekey", "identifier", "ref", "itemid", "ticket", "number",
           "featureid", "issueid"),
    "title": ("title", "name", "summary", "feature", "featurename", "item", "initiative",
              "epic", "project", "projectname"),
    "status": ("status", "state", "stage", "phase", "projectstatus"),
    "priority": ("priority", "prio", "importance"),
    "target": ("targetdate", "target", "due", "duedate", "eta", "end", "enddate",
               "releasedate", "deliverydate", "shipdate", "launchdate", "plannedend",
               "plannedenddate", "targetend"),
    "quarter": ("quarter", "targetquarter", "timeframe", "plannedquarter"),
    "team": ("team", "squad", "group", "area", "component", "teamname"),
    "owner": ("owner", "assignee", "lead", "pm", "dri", "projectlead"),
    "updated": ("updated", "updatedat", "lastupdated", "modified", "lastmodified", "changed"),
    "rank": ("rank", "order", "position", "sortorder"),
}

_STATUS_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (PLANNED, ("not started", "unstarted", "backlog", "to do", "todo", "planned")),
    (CANCELLED, ("cancel", "won't", "wont", "dropped", "abandon", "descoped", "rejected",
                 "killed", "archived", "declined")),
    (DONE, ("done", "shipped", "released", "complete", "launched", "live", "closed",
            "delivered", "resolved", "ga")),
    (IN_PROGRESS, ("progress", "started", "building", "doing", "development", "active",
                   "review", "testing", "beta", "now", "wip")),
)

_PRIORITY_WORDS = {
    "urgent": 0, "critical": 0, "highest": 0, "blocker": 0, "must": 0, "mustdo": 0,
    "high": 1, "should": 1, "major": 1,
    "medium": 2, "normal": 2, "could": 2, "moderate": 2,
    "low": 3, "minor": 3, "nicetohave": 3,
    "lowest": 4, "trivial": 4,
}
_NO_PRIORITY = {"", "none", "nopriority", "unset", "-", "n/a", "na"}

_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_ISO = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[T ].*)?$")
_YM = re.compile(r"^(\d{4})-(\d{1,2})$")
_NUMERIC = re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$")
_QUARTER = re.compile(r"^(?:(\d{4})\s*[- ]?\s*Q([1-4])|Q([1-4])\s*[- ]?\s*(?:FY)?(\d{2}|\d{4}))$",
                      re.IGNORECASE)
_WORDY = re.compile(r"^(?:(\d{1,2})\s+([a-z]{3,9})\.?,?\s+(\d{4})|([a-z]{3,9})\.?\s+(\d{1,2})"
                    r"(?:st|nd|rd|th)?,?\s+(\d{4}))$", re.IGNORECASE)
_FILE_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def _norm_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def clean(value: Any, limit: int = MAX_FIELD) -> str:
    """Collapse whitespace, drop control characters and cap the length."""
    text = "" if value is None else str(value)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", text)
    return " ".join(text.split())[:limit]


# --------------------------------------------------------------------------- field parsers


def quarter_end(year: int, q: int) -> dt.date:
    month = q * 3
    nxt = dt.date(year + (month == 12), month % 12 + 1, 1)
    return nxt - dt.timedelta(days=1)


def quarter_of(day: dt.date) -> str:
    return f"{day.year}-Q{(day.month - 1) // 3 + 1}"


def parse_quarter(text: str) -> str:
    """'Q4 2026', '2026-Q4', 'Q4 FY26' -> '2026-Q4' (FY taken as the calendar year)."""
    m = _QUARTER.match(clean(text))
    if not m:
        return ""
    if m.group(1):
        return f"{m.group(1)}-Q{m.group(2)}"
    year = m.group(4)
    year_i = int(year) + (2000 if len(year) == 2 else 0)
    return f"{year_i}-Q{m.group(3)}"


def parse_date(text: Any) -> dt.date | None:
    """Parse the date formats roadmap tools export. Quarters map to the quarter's last day.

    Numeric dates like 03/04/2026 are read month-first unless the first part is above 12.
    """
    s = clean(text, 64)
    if not s:
        return None
    try:
        m = _ISO.match(s)
        if m:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        m = _YM.match(s)
        if m:
            y, mo = int(m.group(1)), int(m.group(2))
            return dt.date(y + (mo == 12), mo % 12 + 1, 1) - dt.timedelta(days=1)
        m = _NUMERIC.match(s)
        if m:
            a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return dt.date(y, b, a) if a > 12 else dt.date(y, a, b)
        q = parse_quarter(s)
        if q:
            return quarter_end(int(q[:4]), int(q[-1]))
        m = _WORDY.match(s)
        if m:
            if m.group(1):
                day, mon, year = m.group(1), m.group(2), m.group(3)
            else:
                mon, day, year = m.group(4), m.group(5), m.group(6)
            month = _MONTHS.get(mon[:3].lower())
            if month:
                return dt.date(int(year), month, int(day))
    except ValueError:
        return None
    return None


def parse_status(text: Any) -> str:
    s = clean(text, 64).lower()
    if not s:
        return PLANNED
    words = set(re.findall(r"[a-z']+", s))
    for status, keys in _STATUS_WORDS:
        for k in keys:
            if (k in words) if len(k) <= 4 else (k in s):
                return status
    return PLANNED


def parse_priority(text: Any) -> int | None:
    if isinstance(text, bool):
        return None
    if isinstance(text, int):
        return text if 0 <= text <= 9 else None
    s = clean(text, 32).lower()
    if s in _NO_PRIORITY:
        return None
    m = re.fullmatch(r"p\s*([0-9])", s)
    if m:
        return int(m.group(1))
    if s.isdigit() and len(s) == 1:
        return int(s)
    key = re.sub(r"[^a-z]", "", s)
    if key in _PRIORITY_WORDS:
        return _PRIORITY_WORDS[key]
    for word, value in _PRIORITY_WORDS.items():
        if re.search(rf"\b{word}\b", s):
            return value
    return None


def priority_label(p: int | None) -> str:
    return "none" if p is None else f"P{p}"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "item"


# --------------------------------------------------------------------------- records


def _columns(header: Iterable[str]) -> dict[str, str]:
    """Map our field names to the export's column names (first alias wins)."""
    norm = {_norm_key(h): h for h in header if h is not None}
    out: dict[str, str] = {}
    for fname, aliases in ALIASES.items():
        for a in aliases:
            if a in norm and norm[a] not in out.values():
                out[fname] = norm[a]
                break
    return out


def records_to_items(records: list[dict[str, Any]], warnings: list[str] | None = None,
                     ) -> list[Item]:
    """Turn export rows into items. Rows without a title are skipped."""
    if len(records) > MAX_ITEMS:
        raise InputError(f"too many items ({len(records)} > {MAX_ITEMS})")
    if not records:
        return []
    header: list[str] = []
    for r in records:
        for k in r:
            if k not in header:
                header.append(k)
    cols = _columns(header)
    if "title" not in cols and "id" not in cols:
        raise InputError("no title or id column found (looked for Title, Name, Summary, "
                         "Key, ID ...)")
    items: list[Item] = []
    seen: dict[str, int] = {}
    for idx, rec in enumerate(records):
        def get(f: str, rec: dict[str, Any] = rec) -> Any:
            return rec.get(cols[f]) if f in cols else None

        title = clean(get("title")) or clean(get("id"))
        if not title:
            continue
        iid = clean(get("id"), 64) or slug(title)
        if iid in seen:
            seen[iid] += 1
            if warnings is not None:
                warnings.append(f"duplicate id {iid}; kept the first row")
            continue
        seen[iid] = 1
        target = parse_date(get("target"))
        quarter = parse_quarter(clean(get("quarter"), 32)) if "quarter" in cols else ""
        if not quarter and target:
            quarter = quarter_of(target)
        if quarter and not target:
            target = quarter_end(int(quarter[:4]), int(quarter[-1]))
        raw_rank = get("rank")
        try:
            rank = int(float(raw_rank)) if raw_rank not in (None, "") else idx
        except (TypeError, ValueError):
            rank = idx
        items.append(Item(
            id=iid, title=title, status=parse_status(get("status")),
            priority=parse_priority(get("priority")), target=target, quarter=quarter,
            team=clean(get("team"), 80), owner=clean(get("owner"), 80),
            updated=parse_date(get("updated")), rank=rank))
    # Ranks become dense 0..n-1 in export order (ties keep row order).
    order = sorted(range(len(items)), key=lambda i: (items[i].rank, i))
    ranked = [None] * len(items)
    for pos, i in enumerate(order):
        it = items[i]
        ranked[i] = Item(it.id, it.title, it.status, it.priority, it.target, it.quarter,
                         it.team, it.owner, it.updated, pos)
    return [r for r in ranked if r is not None]


def _read_text(path: Path) -> str:
    if not path.is_file():
        raise InputError(f"not a file: {path}")
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise InputError(f"{path} is too large ({size} bytes > {MAX_FILE_BYTES})")
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InputError(f"{path} is not UTF-8 text") from exc


def parse_csv(text: str, delimiter: str | None = None) -> list[dict[str, Any]]:
    if delimiter is None:
        first = text.split("\n", 1)[0]
        delimiter = "\t" if first.count("\t") > first.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    rows = []
    for i, row in enumerate(reader):
        if i >= MAX_ITEMS + 1:
            raise InputError(f"too many rows (> {MAX_ITEMS})")
        rows.append({k: v for k, v in row.items() if k is not None})
    return rows


def _json_records(data: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Accept a list of objects, {"items": [...]}, or a Linear-style {"data": {...nodes}}."""
    meta: dict[str, Any] = {}
    if isinstance(data, dict):
        meta = {k: v for k, v in data.items() if k != "items" and not isinstance(v, (list, dict))}
        for key in ("items", "features", "projects", "issues", "roadmap", "nodes"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
            if isinstance(data.get(key), dict) and isinstance(data[key].get("nodes"), list):
                data = data[key]["nodes"]
                break
        else:
            if isinstance(data.get("data"), dict):
                return _json_records(data["data"])[0], meta
    if not isinstance(data, list):
        raise InputError("JSON must be a list of items or an object with an 'items' list")
    recs = []
    for d in data:
        if isinstance(d, dict):
            flat: dict[str, Any] = {}
            for k, v in d.items():
                if isinstance(v, dict):  # {"status": {"name": "Started"}}, {"lead": {"name":..}}
                    v = v.get("name") or v.get("key") or v.get("title") or ""
                if isinstance(v, (list, tuple)):
                    continue
                flat[str(k)] = v
            recs.append(flat)
    return recs, meta


def date_from_name(name: str) -> dt.date | None:
    m = _FILE_DATE.search(name)
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def load_export(path: str | Path, date: dt.date | None = None,
                warnings: list[str] | None = None) -> Snapshot:
    """Load one CSV/TSV/JSON export (or a snapshot file) as a snapshot."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext not in EXPORT_EXTS:
        raise InputError(f"unsupported file type {ext or '(none)'}: use .csv, .tsv or .json")
    text = _read_text(p)
    meta: dict[str, Any] = {}
    if ext == ".json":
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise InputError(f"{p} is not valid JSON: {exc}") from exc
        records, meta = _json_records(data)
    else:
        records = parse_csv(text, "\t" if ext == ".tsv" else None)
    day = (date or parse_date(meta.get("date") or meta.get("snapshot_date"))
           or date_from_name(p.name))
    if day is None:
        raise InputError(f"cannot tell the snapshot date of {p.name}: put YYYY-MM-DD in the "
                         "file name or pass --date")
    return Snapshot(date=day, items=records_to_items(records, warnings),
                    source=clean(meta.get("source") or p.name, 200))


def list_snapshot_files(paths: Iterable[str | Path]) -> list[Path]:
    """Expand folders into their snapshot/export files (sorted, hidden files skipped)."""
    out: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            out.extend(sorted(f for f in p.iterdir()
                              if f.is_file() and not f.name.startswith(".")
                              and f.suffix.lower() in EXPORT_EXTS and not f.is_symlink()))
        else:
            out.append(p)
    if len(out) > MAX_SNAPSHOTS:
        raise InputError(f"too many snapshot files ({len(out)} > {MAX_SNAPSHOTS})")
    return out


def load_series(paths: Iterable[str | Path], warnings: list[str] | None = None,
                ) -> list[Snapshot]:
    """Load every snapshot, sort by date and merge files that share a date (last wins)."""
    by_date: dict[dt.date, Snapshot] = {}
    for f in list_snapshot_files(paths):
        snap = load_export(f, warnings=warnings)
        if snap.date in by_date and warnings is not None:
            warnings.append(f"two snapshots for {snap.date}; using {f.name}")
        by_date[snap.date] = snap
    return [by_date[d] for d in sorted(by_date)]
