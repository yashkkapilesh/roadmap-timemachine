"""Reading exports: column aliases, dates, statuses, priorities, caps and snapshot files."""

import datetime as dt
import json

import pytest

from roadmap_timemachine.load import (
    MAX_FILE_BYTES,
    InputError,
    load_export,
    load_series,
    parse_csv,
    parse_date,
    parse_priority,
    parse_quarter,
    parse_status,
    records_to_items,
)
from roadmap_timemachine.models import CANCELLED, DONE, IN_PROGRESS, PLANNED, Snapshot
from roadmap_timemachine.snapshot import to_json, write_snapshot

from helpers import EXAMPLES


@pytest.mark.parametrize("text,expected", [
    ("2026-10-15", dt.date(2026, 10, 15)),
    ("2026/10/15", dt.date(2026, 10, 15)),
    ("2026-10-15T09:30:00Z", dt.date(2026, 10, 15)),
    ("Oct 15, 2026", dt.date(2026, 10, 15)),
    ("15 October 2026", dt.date(2026, 10, 15)),
    ("10/15/2026", dt.date(2026, 10, 15)),
    ("15/10/2026", dt.date(2026, 10, 15)),
    ("2026-10", dt.date(2026, 10, 31)),
    ("Q4 2026", dt.date(2026, 12, 31)),
    ("2027-Q1", dt.date(2027, 3, 31)),
])
def test_parse_date_formats(text, expected):
    assert parse_date(text) == expected


def test_parse_date_rejects_garbage_and_impossible_dates():
    assert parse_date("") is None
    assert parse_date("soon") is None
    assert parse_date("2026-02-30") is None
    assert parse_date(None) is None


def test_parse_quarter_variants():
    assert parse_quarter("Q3 2026") == "2026-Q3"
    assert parse_quarter("2026 Q3") == "2026-Q3"
    assert parse_quarter("Q1 FY27") == "2027-Q1"
    assert parse_quarter("next quarter") == ""


@pytest.mark.parametrize("text,expected", [
    ("Shipped", DONE), ("Released", DONE), ("Done", DONE), ("completed", DONE),
    ("In progress", IN_PROGRESS), ("started", IN_PROGRESS), ("in_progress", IN_PROGRESS),
    ("Cancelled", CANCELLED), ("Won't do", CANCELLED), ("canceled", CANCELLED),
    ("Planned", PLANNED), ("Backlog", PLANNED), ("Not started", PLANNED), ("", PLANNED),
])
def test_parse_status(text, expected):
    assert parse_status(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("P0", 0), ("p2", 2), ("Urgent", 0), ("High", 1), ("Medium", 2), ("Low", 3), ("3", 3),
    ("No priority", None), ("", None), (2, 2), (True, None),
])
def test_parse_priority(text, expected):
    assert parse_priority(text) == expected


def test_column_aliases_and_derived_quarter():
    rows = parse_csv("Issue key,Summary,State,Prio,ETA,Squad,Assignee\n"
                     "ENG-1,Export,Started,High,2026-11-03,Core,Kim\n")
    (item,) = records_to_items(rows)
    assert (item.id, item.title, item.status, item.priority) == ("ENG-1", "Export", IN_PROGRESS, 1)
    assert item.target == dt.date(2026, 11, 3) and item.quarter == "2026-Q4"
    assert (item.team, item.owner) == ("Core", "Kim")


def test_quarter_only_export_gets_quarter_end_target():
    (item,) = records_to_items([{"Name": "Offline mode", "Quarter": "Q2 2027"}])
    assert item.quarter == "2027-Q2" and item.target == dt.date(2027, 6, 30)
    assert item.id == "offline-mode"  # no id column: slug of the title


def test_duplicates_are_skipped_with_a_warning_and_ranks_are_dense():
    warnings: list[str] = []
    items = records_to_items([{"id": "A", "title": "a"}, {"id": "A", "title": "again"},
                              {"id": "B", "title": "b"}], warnings)
    assert [i.id for i in items] == ["A", "B"] and [i.rank for i in items] == [0, 1]
    assert warnings and "duplicate id A" in warnings[0]


def test_missing_title_and_id_columns_is_an_error():
    with pytest.raises(InputError):
        records_to_items([{"colour": "red"}])


def test_control_characters_are_stripped_and_fields_capped():
    (item,) = records_to_items([{"id": "X", "title": "bad\x00\x1bname " + "y" * 500}])
    assert "\x00" not in item.title and "\x1b" not in item.title and len(item.title) <= 300


def test_load_export_date_from_file_name_and_json_meta(tmp_path):
    csv_path = tmp_path / "roadmap-2026-10-01.csv"
    csv_path.write_text("Key,Title\nA,Alpha\n", encoding="utf-8")
    assert load_export(csv_path).date == dt.date(2026, 10, 1)
    js = tmp_path / "export.json"
    js.write_text(json.dumps({"date": "2026-10-08", "items": [{"id": "A", "name": "Alpha"}]}))
    assert load_export(js).date == dt.date(2026, 10, 8)
    nodate = tmp_path / "export.csv"
    nodate.write_text("Key,Title\nA,Alpha\n", encoding="utf-8")
    with pytest.raises(InputError, match="--date"):
        load_export(nodate)


def test_nested_json_values_are_flattened(tmp_path):
    js = tmp_path / "2026-10-08.json"
    js.write_text(json.dumps([{"id": "P-1", "name": "SSO", "status": {"name": "Started"},
                               "lead": {"name": "Priya"}, "labels": ["a", "b"]}]))
    (item,) = load_export(js).items
    assert item.status == IN_PROGRESS and item.owner == "Priya"


def test_size_cap_and_unsupported_types(tmp_path):
    big = tmp_path / "2026-10-01.csv"
    big.write_bytes(b"x" * (MAX_FILE_BYTES + 1))
    with pytest.raises(InputError, match="too large"):
        load_export(big)
    with pytest.raises(InputError, match="unsupported"):
        load_export(tmp_path / "roadmap.xlsx")


def test_snapshot_json_is_canonical_and_idempotent(tmp_path):
    s = load_export(EXAMPLES / "exports" / "roadmap-2026-09-03.csv")
    text = to_json(s)
    assert text == to_json(Snapshot(s.date, list(reversed(s.items)), s.source))
    path, status = write_snapshot(s, tmp_path)
    assert status == "created" and path.name == "2026-09-03.json"
    assert write_snapshot(s, tmp_path)[1] == "unchanged"
    again = load_export(path)
    assert [i.id for i in again.items] == sorted(i.id for i in s.items)
    assert {i.id: i.target for i in again.items} == {i.id: i.target for i in s.items}


def test_skip_unchanged_and_no_owners(tmp_path):
    s = load_export(EXAMPLES / "exports" / "roadmap-2026-09-03.csv")
    write_snapshot(s, tmp_path, owners=False)
    assert '"owner"' not in (tmp_path / "2026-09-03.json").read_text()
    later = Snapshot(s.date + dt.timedelta(days=7), s.items, s.source)
    assert write_snapshot(later, tmp_path, owners=False, skip_unchanged=True)[1] == \
        "same-as-previous"


def test_load_series_sorts_and_merges_same_day(tmp_path):
    (tmp_path / "b-2026-10-08.csv").write_text("id,title\nA,a\n")
    (tmp_path / "a-2026-10-01.csv").write_text("id,title\nA,a\n")
    (tmp_path / "c-2026-10-08.csv").write_text("id,title\nA,a\nB,b\n")
    (tmp_path / ".hidden-2026-01-01.csv").write_text("id,title\nZ,z\n")
    warnings: list[str] = []
    series = load_series([tmp_path], warnings)
    assert [s.date.isoformat() for s in series] == ["2026-10-01", "2026-10-08"]
    assert len(series[1].items) == 2 and warnings
