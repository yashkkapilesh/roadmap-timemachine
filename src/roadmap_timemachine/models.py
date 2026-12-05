"""Plain data types shared by the loader, the engine and the renderers."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

# Normalised statuses.
PLANNED = "planned"
IN_PROGRESS = "in_progress"
DONE = "done"
CANCELLED = "cancelled"
STATUSES = (PLANNED, IN_PROGRESS, DONE, CANCELLED)
OPEN = (PLANNED, IN_PROGRESS)
STATUS_WORDS = {PLANNED: "Planned", IN_PROGRESS: "In progress", DONE: "Shipped",
                CANCELLED: "Cancelled"}

# Change kinds between two snapshots. The first five are plan churn.
ADDED = "added"
REMOVED = "removed"
SLIPPED = "slipped"
PULLED_IN = "pulled_in"
REPRIORITISED = "reprioritised"
RENAMED = "renamed"
STATUS = "status"
SHIPPED = "shipped"
CHURN_KINDS = (ADDED, REMOVED, SLIPPED, PULLED_IN, REPRIORITISED)
KIND_WORDS = {ADDED: "added", REMOVED: "removed", SLIPPED: "slipped", PULLED_IN: "pulled in",
              REPRIORITISED: "re-prioritised", RENAMED: "renamed", STATUS: "status",
              SHIPPED: "shipped"}


@dataclass(frozen=True)
class Item:
    """One roadmap item as it looked in one snapshot."""

    id: str
    title: str
    status: str = PLANNED
    priority: int | None = None  # 0 = most urgent
    target: dt.date | None = None
    quarter: str = ""  # "2026-Q4"
    team: str = ""
    owner: str = ""
    updated: dt.date | None = None
    rank: int = 0  # position in the export, 0-based

    @property
    def is_open(self) -> bool:
        return self.status in OPEN

    def plan_key(self) -> tuple[Any, ...]:
        """Fields that define the plan (rank excluded: it moves when others change)."""
        return (self.title, self.status, self.priority, self.target, self.quarter, self.team)


@dataclass
class Snapshot:
    date: dt.date
    items: list[Item]
    source: str = ""

    def by_id(self) -> dict[str, Item]:
        return {i.id: i for i in self.items}


@dataclass(frozen=True)
class Change:
    """One change to one item between two consecutive snapshots."""

    kind: str
    item_id: str
    title: str
    date: dt.date  # date of the snapshot where the change was first seen
    before: str = ""
    after: str = ""
    days: int = 0  # date moves: positive = later
    quarters: tuple[str, ...] = ()  # quarters this change touched

    @property
    def is_churn(self) -> bool:
        return self.kind in CHURN_KINDS


@dataclass
class ItemHistory:
    """Everything the engine learned about one item across all snapshots."""

    id: str
    title: str
    team: str
    first_seen: dt.date
    last_seen: dt.date
    first_target: dt.date | None
    last_target: dt.date | None
    status: str
    priority: int | None
    points: list[tuple[dt.date, dt.date | None]] = field(default_factory=list)
    changes: list[Change] = field(default_factory=list)
    removed: bool = False  # disappeared before the last snapshot while not shipped
    added_late: bool = False  # first seen after the first snapshot
    last_touched: dt.date | None = None
    ended_on: dt.date | None = None  # first snapshot where it showed as shipped or cancelled
    zombie: bool = False
    overdue: bool = False

    @property
    def slip_days(self) -> int:
        if self.first_target and self.last_target:
            return (self.last_target - self.first_target).days
        return 0

    @property
    def churn_count(self) -> int:
        return sum(1 for c in self.changes if c.is_churn)

    @property
    def times_slipped(self) -> int:
        return sum(1 for c in self.changes if c.kind == SLIPPED)


@dataclass
class QuarterStats:
    quarter: str
    events: int = 0
    snapshots_changed: int = 0
    items_at_start: int = 0
    items_at_end: int = 0
    per_interval: list[int] = field(default_factory=list)
    moved_out: int = 0
    moved_in: int = 0


@dataclass
class Metrics:
    snapshots: int
    first: dt.date
    last: dt.date
    span_days: int
    items_seen: int
    items_now: int
    added: int
    removed: int
    slipped_events: int
    pulled_in: int
    reprioritised: int
    churn_events: int
    items_slipped: int
    median_slip: int
    total_slip: int
    zombies: int
    overdue: int
    stability: float  # 0-100: 100 minus the weekly share of open items whose plan changed
    survival: float  # 0-100: share of the first plan still in the same quarter or shipped
    thrash_quarter: str
    thrash_events: int


@dataclass
class Settings:
    zombie_days: int = 45
    rank_threshold: int = 3
    redacted: bool = False


@dataclass
class Report:
    snapshots: list[Snapshot]
    changes: list[Change]
    histories: list[ItemHistory]
    quarters: list[QuarterStats]
    metrics: Metrics
    settings: Settings
    name: str = "Roadmap"
    source: str = ""
    llm_note: str = ""
    warnings: list[str] = field(default_factory=list)

    def changes_on(self, day: dt.date) -> list[Change]:
        return [c for c in self.changes if c.date == day]
