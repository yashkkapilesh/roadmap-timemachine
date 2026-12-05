"""The deterministic churn engine."""

import pytest

from roadmap_timemachine.engine import EngineError, analyze, diff, filter_dates
from roadmap_timemachine.models import (
    ADDED,
    PULLED_IN,
    REMOVED,
    RENAMED,
    REPRIORITISED,
    SHIPPED,
    SLIPPED,
)
from roadmap_timemachine.report.common import context, finding, hero

from helpers import day, example, row, run, snap


def kinds(changes):
    return sorted((c.kind, c.item_id) for c in changes)


def test_added_removed_slipped_pulled_in_reprioritised_renamed():
    a = snap("2026-10-01", [row("A"), row("B"), row("C", target="2026-11-01"),
                            row("D", priority="P2"), row("E", title="Old")])
    b = snap("2026-10-08", [row("A", target="2026-10-29"), row("C", target="2026-10-20"),
                            row("D", priority="P0"), row("E", title="New"), row("F")])
    got = kinds(diff(a, b))
    assert got == sorted([(SLIPPED, "A"), (REMOVED, "B"), (PULLED_IN, "C"),
                          (REPRIORITISED, "D"), (RENAMED, "E"), (ADDED, "F")])
    slip = next(c for c in diff(a, b) if c.kind == SLIPPED)
    assert slip.days == 14 and slip.before == "2026-10-15" and slip.after == "2026-10-29"


def test_shipped_items_leaving_the_export_are_not_churn():
    a = snap("2026-10-01", [row("A", status="Shipped")])
    b = snap("2026-10-08", [])
    assert diff(a, b) == []


def test_cancelling_counts_as_removed_once():
    a = snap("2026-10-01", [row("A")])
    b = snap("2026-10-08", [row("A", status="Cancelled")])
    c = snap("2026-10-15", [])
    r = run(a, b, c)
    assert [ch.kind for ch in r.changes] == [REMOVED]
    assert r.metrics.removed == 1 and r.histories[0].removed


def test_shipping_is_progress_not_churn():
    r = run(snap("2026-10-01", [row("A")]), snap("2026-10-08", [row("A", status="Done")]))
    assert [c.kind for c in r.changes] == [SHIPPED]
    assert r.metrics.churn_events == 0 and r.histories[0].ended_on == day("2026-10-08")


def test_rank_moves_count_only_past_the_threshold():
    ids = list("ABCDEFG")
    a = snap("2026-10-01", [row(i) for i in ids])
    moved = ["B", "C", "D", "E", "A", "F", "G"]  # A drops 4 places, others move 1
    b = snap("2026-10-08", [row(i) for i in moved])
    assert kinds(diff(a, b, rank_threshold=3)) == [(REPRIORITISED, "A")]
    assert diff(a, b, rank_threshold=5) == []
    assert diff(a, b, rank_threshold=0) == []


def test_slip_crossing_a_quarter_touches_both_quarters():
    r = run(snap("2026-10-01", [row("A", target="2026-12-15")]),
            snap("2026-10-08", [row("A", target="2027-01-31")]))
    (c,) = r.changes
    assert c.quarters == ("2026-Q4", "2027-Q1")
    q = {s.quarter: s for s in r.quarters}
    assert q["2026-Q4"].events == 1 and q["2026-Q4"].moved_out == 1
    assert q["2027-Q1"].moved_in == 1


def test_zombies_use_updated_column_and_change_dates():
    a = snap("2026-09-01", [row("Z", updated="2026-08-01"), row("Y", updated="2026-08-01"),
                            row("W", updated="2026-10-20")])
    b = snap("2026-10-31", [row("Z", updated="2026-08-01"),
                            row("Y", target="2026-11-30", updated="2026-08-01"),
                            row("W", updated="2026-10-20")])
    r = run(a, b, zombie_days=45)
    z = {h.id: h for h in r.histories}
    assert z["Z"].zombie and not z["Y"].zombie and not z["W"].zombie
    assert z["Z"].overdue  # 15 Oct target, still open on 31 Oct
    assert r.metrics.zombies == 1 and r.metrics.overdue >= 1


def test_survival_and_stability():
    a = snap("2026-10-01", [row("A"), row("B"), row("C"), row("D")])
    b = snap("2026-10-08", [row("A", status="Shipped"), row("B", target="2027-02-01"),
                            row("C")])
    r = run(a, b)
    # A shipped and C held: 2 of 4. B slipped out of Q4 and D was removed.
    assert r.metrics.survival == 50.0
    # 2 of 4 open items changed in one weekly interval.
    assert r.metrics.stability == pytest.approx(50.0)


def test_stability_is_cadence_independent():
    rows = [row(i) for i in "ABCDEFGHIJ"]
    weekly = run(snap("2026-10-01", rows),
                 snap("2026-10-08", [*rows[:9], row("J", target="2026-12-01")]))
    biweekly = run(snap("2026-10-01", rows),
                   snap("2026-10-15", [*rows[:9], row("J", target="2026-12-01")]))
    assert biweekly.metrics.stability > weekly.metrics.stability


def test_needs_two_snapshots():
    with pytest.raises(EngineError):
        analyze([snap("2026-10-01", [row("A")])])


def test_filter_dates():
    s = [snap(d, [row("A")]) for d in ("2026-09-01", "2026-10-01", "2026-11-01")]
    assert [x.date.month for x in filter_dates(s, since=day("2026-09-15"))] == [10, 11]
    assert [x.date.month for x in filter_dates(s, until=day("2026-10-01"))] == [9, 10]


def test_example_series_numbers():
    r = example()
    m = r.metrics
    assert (m.snapshots, m.span_days, m.items_seen) == (14, 91, 30)
    assert m.thrash_quarter == "2026-Q4" and m.thrash_events == 35
    assert (m.added, m.removed, m.items_slipped, m.zombies) == (5, 5, 16, 5)
    worst = max(r.histories, key=lambda h: h.slip_days)
    assert worst.id == "RM-101" and worst.slip_days == 108 and worst.times_slipped == 4


def test_example_is_deterministic():
    a, b = example(), example()
    assert a.metrics == b.metrics and a.changes == b.changes


def test_finding_wording_variants():
    assert finding(example()) == "Our Q4 roadmap changed 35 times" and hero(example()) == "35"
    still = run(snap("2026-10-01", [row("A")]), snap("2026-10-08", [row("A")]))
    assert finding(still) == "The roadmap did not change"
    assert "no item was added" in context(still)
    rows = [row(i) for i in "ABCD"]
    slipped = run(snap("2026-10-01", rows),
                  snap("2026-10-08", [row(i, target="2026-10-20") for i in "ABC"] + [row("D")]))
    assert finding(slipped) == "3 of 4 items slipped" and hero(slipped) == "3"
    one = run(snap("2026-10-01", rows), snap("2026-10-08", [*rows[:3], row("D", priority="P3")]))
    assert finding(one) == "The roadmap held steady: 1 change"
