"""The deterministic core: diff consecutive snapshots and measure roadmap churn.

Nothing here guesses. Every number comes from comparing snapshot N with snapshot N-1:

* added / removed (cancelled counts as removed), slipped / pulled in (target date moved),
  re-prioritised (priority changed, or the item jumped ``rank_threshold`` places among the
  items both snapshots share), renamed, status changes and shipping;
* per-item histories (first and latest target, net slip, how often it moved);
* zombies: open items nobody touched for ``zombie_days``;
* quarter thrash: how many plan changes touched each target quarter;
* stability (share of item-weeks with no plan change) and plan survival (share of the first
  snapshot's open plan that shipped or is still in its original quarter).
"""

from __future__ import annotations

import datetime as dt
import itertools
import statistics
from collections.abc import Sequence

from .load import priority_label
from .models import (
    ADDED,
    CANCELLED,
    DONE,
    PULLED_IN,
    REMOVED,
    RENAMED,
    REPRIORITISED,
    SHIPPED,
    SLIPPED,
    STATUS,
    STATUS_WORDS,
    Change,
    Item,
    ItemHistory,
    Metrics,
    QuarterStats,
    Report,
    Settings,
    Snapshot,
)


class EngineError(ValueError):
    pass


def _d(day: dt.date | None) -> str:
    return day.isoformat() if day else "no date"


def _qs(*quarters: str) -> tuple[str, ...]:
    out: list[str] = []
    for q in quarters:
        if q and q not in out:
            out.append(q)
    return tuple(out)


def _relative_ranks(items: dict[str, Item], ids: set[str]) -> dict[str, int]:
    ordered = sorted((items[i] for i in ids), key=lambda it: (it.rank, it.id))
    return {it.id: pos for pos, it in enumerate(ordered)}


def diff(a: Snapshot, b: Snapshot, rank_threshold: int = 3) -> list[Change]:
    """Every change from snapshot ``a`` to the later snapshot ``b``, in a stable order."""
    before, after = a.by_id(), b.by_id()
    day = b.date
    changes: list[Change] = []
    for iid in sorted(after.keys() - before.keys()):
        it = after[iid]
        changes.append(Change(ADDED, iid, it.title, day, after=_d(it.target),
                              quarters=_qs(it.quarter)))
    for iid in sorted(before.keys() - after.keys()):
        it = before[iid]
        if it.status in (DONE, CANCELLED):
            continue  # shipped or already-cancelled items leaving the export is not churn
        changes.append(Change(REMOVED, iid, it.title, day, before=STATUS_WORDS[it.status],
                              quarters=_qs(it.quarter)))
    common = before.keys() & after.keys()
    open_common = {i for i in common if before[i].is_open and after[i].is_open}
    ra, rb = _relative_ranks(before, open_common), _relative_ranks(after, open_common)
    for iid in sorted(common):
        x, y = before[iid], after[iid]
        if x.title != y.title:
            changes.append(Change(RENAMED, iid, y.title, day, before=x.title, after=y.title,
                                  quarters=_qs(y.quarter)))
        if x.status != y.status:
            if y.status == DONE:
                kind = SHIPPED
            elif y.status == CANCELLED:
                kind = REMOVED
            else:
                kind = STATUS
            changes.append(Change(kind, iid, y.title, day, before=STATUS_WORDS[x.status],
                                  after=STATUS_WORDS[y.status], quarters=_qs(x.quarter)))
        if x.target != y.target:
            if x.target and y.target:
                days = (y.target - x.target).days
                changes.append(Change(SLIPPED if days > 0 else PULLED_IN, iid, y.title, day,
                                      before=_d(x.target), after=_d(y.target), days=days,
                                      quarters=_qs(x.quarter, y.quarter)))
            else:
                changes.append(Change(STATUS, iid, y.title, day, before=_d(x.target),
                                      after=_d(y.target), quarters=_qs(x.quarter, y.quarter)))
        if x.priority != y.priority:
            changes.append(Change(REPRIORITISED, iid, y.title, day,
                                  before=priority_label(x.priority),
                                  after=priority_label(y.priority), quarters=_qs(y.quarter)))
        elif (rank_threshold > 0 and iid in open_common
              and abs(rb[iid] - ra[iid]) >= rank_threshold and x.target == y.target):
            changes.append(Change(REPRIORITISED, iid, y.title, day, before=f"#{ra[iid] + 1}",
                                  after=f"#{rb[iid] + 1}", quarters=_qs(y.quarter)))
    return changes


# --------------------------------------------------------------------------- histories


def _histories(snaps: Sequence[Snapshot], changes: list[Change], settings: Settings,
               ) -> list[ItemHistory]:
    first_day, last_day = snaps[0].date, snaps[-1].date
    hist: dict[str, ItemHistory] = {}
    latest: dict[str, Item] = {}
    for snap in snaps:
        for it in snap.items:
            h = hist.get(it.id)
            if h is None:
                h = hist[it.id] = ItemHistory(
                    id=it.id, title=it.title, team=it.team, first_seen=snap.date,
                    last_seen=snap.date, first_target=it.target, last_target=it.target,
                    status=it.status, priority=it.priority)
            h.title, h.team, h.status, h.priority = it.title, it.team, it.status, it.priority
            h.last_seen = snap.date
            latest[it.id] = it
            if h.ended_on is not None and it.status in (DONE, CANCELLED):
                continue  # finished: keep the date it had when it shipped or was cancelled
            if h.ended_on is not None:
                h.ended_on = None  # reopened
            if it.target:
                h.last_target = it.target
                if h.first_target is None:
                    h.first_target = it.target
            if h.ended_on is None:
                h.points.append((snap.date, it.target))
                if it.status in (DONE, CANCELLED):
                    h.ended_on = snap.date
    for c in changes:
        if c.item_id in hist:
            hist[c.item_id].changes.append(c)
    last_ids = snaps[-1].by_id()
    for iid, h in hist.items():
        it = latest[iid]
        h.added_late = h.first_seen > first_day
        h.removed = (iid not in last_ids and h.status != DONE) or h.status == CANCELLED
        touched = [c.date for c in h.changes]
        base = it.updated or h.first_seen
        h.last_touched = max([base, *touched])
        if iid in last_ids and it.is_open:
            h.zombie = (last_day - h.last_touched).days >= settings.zombie_days
            h.overdue = bool(it.target and it.target < last_day)
    return sorted(hist.values(), key=lambda h: h.id)


# --------------------------------------------------------------------------- quarters


def _quarters(snaps: Sequence[Snapshot], changes: list[Change]) -> list[QuarterStats]:
    names: set[str] = set()
    for s in snaps:
        names.update(i.quarter for i in s.items if i.quarter)
    stats = {q: QuarterStats(q, per_interval=[0] * (len(snaps) - 1)) for q in names}
    index = {s.date: n for n, s in enumerate(snaps)}
    for c in changes:
        if not c.is_churn:
            continue
        n = index[c.date] - 1
        for q in c.quarters:
            st = stats.get(q)
            if st is None:
                continue
            st.events += 1
            st.per_interval[n] += 1
        if c.kind in (SLIPPED, PULLED_IN) and len(c.quarters) == 2:
            stats[c.quarters[0]].moved_out += 1
            stats[c.quarters[1]].moved_in += 1
    for q, st in stats.items():
        st.snapshots_changed = sum(1 for v in st.per_interval if v)
        st.items_at_start = sum(1 for i in snaps[0].items
                                if i.quarter == q and i.status != CANCELLED)
        st.items_at_end = sum(1 for i in snaps[-1].items
                              if i.quarter == q and i.status != CANCELLED)
    return [stats[q] for q in sorted(stats)]


# --------------------------------------------------------------------------- metrics


def _stability(snaps: Sequence[Snapshot], changes: list[Change]) -> float:
    """100 minus the weekly churn rate: the share of open items whose plan changed per week.

    Changed item-intervals are divided by open item-intervals, then scaled to a 7-day cadence
    so daily and weekly snapshot series give comparable scores.
    """
    changed_total = 0
    union_total = 0
    for a, b in itertools.pairwise(snaps):
        ids = {i.id for i in a.items if i.status not in (DONE, CANCELLED)} | \
              {i.id for i in b.items if i.status not in (DONE, CANCELLED)}
        changed = {c.item_id for c in changes if c.date == b.date and c.is_churn}
        union_total += len(ids | changed)
        changed_total += len(changed)
    if union_total == 0:
        return 100.0
    days = max(1, (snaps[-1].date - snaps[0].date).days) / (len(snaps) - 1)
    weekly = changed_total / union_total * 7 / days
    return 100.0 * max(0.0, 1 - weekly)


def _survival(snaps: Sequence[Snapshot]) -> float:
    first, last = snaps[0], snaps[-1].by_id()
    plan = [i for i in first.items if i.is_open]
    if not plan:
        return 100.0
    kept = 0
    for it in plan:
        now = last.get(it.id)
        if now is None:
            continue
        if now.status == DONE or (now.is_open and now.quarter == it.quarter):
            kept += 1
    return 100.0 * kept / len(plan)


def analyze(snaps: Sequence[Snapshot], settings: Settings | None = None, name: str = "Roadmap",
            source: str = "", warnings: list[str] | None = None) -> Report:
    """Compare every consecutive pair of snapshots and build the report."""
    settings = settings or Settings()
    snaps = sorted(snaps, key=lambda s: s.date)
    if len(snaps) < 2:
        raise EngineError(f"need at least two snapshots to measure churn (got {len(snaps)})")
    changes: list[Change] = []
    for a, b in itertools.pairwise(snaps):
        changes.extend(diff(a, b, settings.rank_threshold))
    histories = _histories(snaps, changes, settings)
    quarters = _quarters(snaps, changes)
    slipped = [h.slip_days for h in histories if h.slip_days > 0]
    thrash = max(quarters, key=lambda q: (q.events, -int(q.quarter[:4]), -int(q.quarter[-1])),
                 default=None)

    def count(kind: str) -> int:
        return sum(1 for c in changes if c.kind == kind)

    metrics = Metrics(
        snapshots=len(snaps), first=snaps[0].date, last=snaps[-1].date,
        span_days=(snaps[-1].date - snaps[0].date).days,
        items_seen=len(histories), items_now=len(snaps[-1].items),
        added=count(ADDED), removed=count(REMOVED), slipped_events=count(SLIPPED),
        pulled_in=count(PULLED_IN), reprioritised=count(REPRIORITISED),
        churn_events=sum(1 for c in changes if c.is_churn),
        items_slipped=len(slipped),
        median_slip=round(statistics.median(slipped)) if slipped else 0,
        total_slip=sum(slipped),
        zombies=sum(1 for h in histories if h.zombie),
        overdue=sum(1 for h in histories if h.overdue),
        stability=_stability(snaps, changes), survival=_survival(snaps),
        thrash_quarter=thrash.quarter if thrash and thrash.events else "",
        thrash_events=thrash.events if thrash else 0,
    )
    return Report(snapshots=list(snaps), changes=changes, histories=histories,
                  quarters=quarters, metrics=metrics, settings=settings, name=name,
                  source=source, warnings=list(warnings or []))


def filter_dates(snaps: Sequence[Snapshot], since: dt.date | None = None,
                 until: dt.date | None = None) -> list[Snapshot]:
    return [s for s in snaps if (since is None or s.date >= since)
            and (until is None or s.date <= until)]
