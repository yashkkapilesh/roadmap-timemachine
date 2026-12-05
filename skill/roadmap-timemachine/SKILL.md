---
name: roadmap-timemachine
description: Measures roadmap churn from snapshots of a roadmap export. Finds items added, removed, re-prioritised and slipped, zombie items nobody touched, and how often each quarter's plan changed ("Our Q3 roadmap changed 14 times"), then draws it as a Marey chart. Use when asked how stable a roadmap is, how much it changed, which items keep slipping, what the roadmap looked like on a past date, to snapshot a roadmap for tracking, to find zombie or stale roadmap items, or to add a roadmap stability badge.
---

# roadmap-timemachine: churn analytics for roadmaps

The numbers come from a deterministic CLI. Do not count changes yourself: run the tool, then add
your commentary on top.

## 1. Run the CLI (deterministic, local, no API key)

```bash
pip install roadmap-timemachine      # stdlib only; or: pipx install roadmap-timemachine

# save today's roadmap (CSV/TSV/JSON export from any roadmap tool) into snapshots/
roadmap-timemachine snapshot path/to/roadmap-export.csv

# measure churn across every snapshot in the folder
roadmap-timemachine report snapshots/ -f json -o /tmp/churn.json
roadmap-timemachine report snapshots/ --out-dir roadmap-report   # HTML timeline site, card, badge
```

- Only one snapshot so far? Churn needs two. Old exports with a date in the file name
  (`roadmap-2026-10-01.csv`) can be passed directly: `roadmap-timemachine report exports/`.
- Want to see it work first? `roadmap-timemachine --demo`.
- Exit code 1 only happens with `--fail-under`, `--max-thrash` or `--max-zombies` (CI gate).

## 2. Read the JSON

`finding`, `metrics` (churn_events, added, removed, slipped_events, items_slipped,
median_slip, zombies, stability, survival, thrash_quarter, thrash_events), `items[]`
(slip_days, verdict, zombie, points = target date per snapshot), `quarters[]`
(events per quarter, per_interval) and `changes[]` (kind, item, before, after, date).

## 3. Write the commentary (your value-add)

Lead with the finding and the stability badge line. Then:

1. **Repeat slippers**: items with `times_slipped >= 2`. Name the pattern (a date that moves
   every two weeks is an estimate problem, not a priority problem).
2. **Quarter thrash**: which weeks the thrash quarter changed most (`per_interval`) and what
   moved in or out. Late additions (`added_late`) that displaced planned work are the story.
3. **Zombies**: list them and recommend commit-or-drop for each.
4. **One process change**, e.g. a weekly roadmap freeze window, slip reasons in the changelog,
   or a parking lot for zombie items.

Rules: describe what changed, never blame people or name owners. Never change the CLI's numbers.

## Fallback if the CLI is not installed and cannot be installed

Say clearly that the result is a manual estimate. For two exports A (older) and B (newer),
match rows by id (or title): added = in B only; removed = open in A, missing or cancelled in B;
slipped = target date later in B; re-prioritised = priority changed. A zombie is an open item
whose fields did not change for 45+ days. Count changes per target quarter. Print a table:
`id | title | A target | B target | change`.
