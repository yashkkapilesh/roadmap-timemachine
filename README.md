# roadmap-timemachine

roadmap-timemachine snapshots your roadmap into git every week and tells you how much it really
changed: items added, removed, re-prioritised and slipped, zombie items nobody touches, and how
often each quarter's plan thrashed. It is for product leaders and product ops who are tired of
"the roadmap is stable" being a feeling.

[![CI](https://github.com/yashkkapilesh/roadmap-timemachine/actions/workflows/ci.yml/badge.svg)](https://github.com/yashkkapilesh/roadmap-timemachine/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![roadmap stability: 85%](https://img.shields.io/badge/roadmap%20stability-85%25-yellow)](examples/output/roadmap.md)

![Share card: Our Q4 roadmap changed 35 times, with a Marey chart of every roadmap item's target date over 91 days](examples/output/roadmap.svg)

![The HTML report: the finding, five key figures and the Marey chart on a dark departure board](docs/report.png)

## What's New

- **v0.1.0 (2026-12-05)**: first release. Snapshot command, churn report, Marey chart, static
  timeline site with a page per snapshot, SVG share card, stability badge, Linear adapter,
  GitHub Action cron, Agent Skill, optional BYOK commentary. See [CHANGELOG](CHANGELOG.md).

## Why

Roadmaps change every week, and nobody keeps the old versions. So when someone asks "how often
did the Q4 plan change?" or "how long has SSO been two weeks away?", the honest answer is a
shrug. roadmap-timemachine keeps the old versions for you (one small JSON file per snapshot,
committed to git) and turns them into numbers:

> **Our Q4 roadmap changed 35 times.** 16 of 30 items slipped, by a median of 35 days.
> 5 items are zombies. 60% of the first plan held.

## Quickstart

```bash
pipx install roadmap-timemachine     # or: pip install roadmap-timemachine (Python 3.10+, zero dependencies)
roadmap-timemachine --demo           # keyless demo on a bundled 91-day, 14-snapshot series

roadmap-timemachine snapshot roadmap-export.csv            # writes snapshots/2026-12-05.json
roadmap-timemachine report snapshots/ --out-dir roadmap-report
open roadmap-report/index.html
```

Already have old exports? If the date is in the file name (`roadmap-2026-10-01.csv`), point
`report` at the folder and you get the history immediately.

From source:

```bash
git clone https://github.com/yashkkapilesh/roadmap-timemachine && cd roadmap-timemachine
pip install -e .
roadmap-timemachine report examples/snapshots --name "Taskline roadmap" --out-dir site
# or without installing:
PYTHONPATH=src python -m roadmap_timemachine --demo
```

## Sample output

Real output of `roadmap-timemachine --demo` (full run in
[examples/output/roadmap.txt](examples/output/roadmap.txt)):

```text
roadmap-timemachine  Taskline roadmap (example)  demo/snapshots

Our Q4 roadmap changed 35 times
Across 14 snapshots from 3 Sep to 3 Dec 2026, 5 items were added, 5 removed, 16
slipped by a median of 35 days and 10 priority changes landed.

  Plan changes               45      Median slip         35 days
  Added / removed         5 / 5      Zombie items              5
  Slipped / pulled in    24 / 1      First plan held         60%
  Re-prioritised             10      Stability               85%
  Items slipped        16 of 30

Departure board, worst delays

  Item     Title                          Planned     Now   Slip  Status
  RM-101   SSO with SAML for enterprise    15 Oct  31 Jan  +108d  Delayed
  RM-109   Public API v2                   15 Dec  31 Mar  +106d  Delayed
  RM-104   Audit log export                15 Nov  28 Feb  +105d  Delayed
  RM-120   Jira importer                   10 Dec  15 Feb   +67d  Delayed
  ...

Quarter thrash

  Quarter    Changes  Snapshots  Changes per snapshot
  Q4              35      10/13  ·▃▃█▅█▆·█▅▂█·
  Q1 2027         17      10/13  ▂▂·▂▃·▂▅▃▅▃▂·

Zombies (untouched 45+ days)

  RM-108   Offline mode                                111 days idle
  RM-107   Gantt timeline view                         110 days idle
  ...
```

And `roadmap-timemachine diff` between two weekly snapshots:

```text
19 Nov 2026 to 26 Nov 2026: 5 plan changes

  RM-101  SSO with SAML for enterprise: slipped 15 Dec 2026 to 31 Jan 2027 (+47d)
  RM-110  AI task summaries: slipped 1 Dec to 20 Dec (+19d)
  RM-112  Usage-based billing: shipped
  RM-119  Bulk edit: slipped 30 Nov to 12 Dec (+12d)
  RM-128  SOC 2 evidence automation: pulled in 20 Dec to 12 Dec (−8d)
  RM-128  SOC 2 evidence automation: re-prioritised P1 to P0
```

### Reading the Marey chart

The picture on every surface is a Marey chart, the timetable graph railways have used since the
1880s. Time of observation runs left to right, one tick per snapshot. The vertical axis is each
item's target date. A flat line is a date that held. A line that bends upwards is a date that
slipped; a line that climbs as fast as the dashed "due today" diagonal is never going to arrive.
Shipped items end in a dot where they meet the diagonal, removed items end in a red bar, and the
quarter that thrashed most is tinted.

The `--out-dir` site adds one page per snapshot: the roadmap as it was that day, with the chart
veiled after that date and lines coloured by what was known then.

![The roadmap on 15 Oct 2026: the chart veiled after that date](docs/snapshot-page.png)

Every run can also write the share card at the top of this page
([SVG](examples/output/roadmap.svg), 1200x630, fonts embedded, also in a
[light version](examples/output/roadmap-light.svg)) and a badge:

```markdown
![roadmap stability: 85%](https://img.shields.io/badge/roadmap%20stability-85%25-yellow)
```

## How it works

1. **Snapshot.** `snapshot` reads a CSV, TSV or JSON export and writes canonical JSON
   (`snapshots/YYYY-MM-DD.json`, items sorted by id, stable keys) so `git diff` on the folder
   reads like a changelog. Columns are matched loosely:

   | Field | Accepted column names (case and punctuation ignored) |
   |---|---|
   | id | id, key, issue key, identifier, ref, ticket, number |
   | title | title, name, summary, feature, item, initiative, epic, project |
   | status | status, state, stage, phase |
   | priority | priority, prio, importance (P0-P4, urgent/high/medium/low, 0-9) |
   | target date | target date, due date, ETA, end date, release date, ship date, launch date |
   | quarter | quarter, target quarter, timeframe (`Q4 2026`, `2026-Q4`, `Q1 FY27`) |
   | team, owner, updated, rank | team/squad/area, owner/assignee/lead, updated/modified, rank/order |

   Without an id column, a slug of the title is used. With only a quarter, the target date is
   the quarter's last day; with only a date, the quarter is derived from it.

2. **Diff** each snapshot against the previous one:

   | Change | Counts as plan churn | Rule |
   |---|---|---|
   | Added | yes | an id appears that the previous snapshot did not have |
   | Removed | yes | an open item disappears, or its status becomes cancelled; shipped items leaving the export do not count |
   | Slipped / pulled in | yes | the target date moved later / earlier |
   | Re-prioritised | yes | the priority changed, or the item moved `--rank-threshold` (3) or more places among the open items both snapshots share |
   | Renamed, status change, shipped | no | recorded in the log, not churn |

3. **Measure**:

   | Metric | Definition |
   |---|---|
   | Quarter thrash | plan changes that touched a target quarter; a slip from Q4 to Q1 counts for both. The headline uses the quarter with the most |
   | Items slipped, median slip | items whose latest target is later than their first, and by how many days |
   | Zombies | open items with no change and no `updated` date for `--zombie-days` (45) |
   | First plan held | open items in the first snapshot that shipped or are still open in the same quarter |
   | Stability | 100 minus the weekly share of open items whose plan changed (scaled to a 7-day cadence, so daily and weekly series compare). Badge: 95+ bright green, 90+ green, 85+ yellow, 75+ orange, else red |

Same snapshots, same numbers, every time. No model is involved unless you ask for one.

## CLI

```text
roadmap-timemachine snapshot EXPORT [--snapshots DIR] [--date YYYY-MM-DD] [--no-owners]
                    [--skip-unchanged] [--from file|linear] [--team KEY]
roadmap-timemachine report [PATHS...] [-f text|md|json|html|svg|badge] [-o FILE] [--out-dir DIR]
                    [--name NAME] [--zombie-days N] [--rank-threshold N] [--since DATE]
                    [--until DATE] [--fail-under N] [--max-thrash N] [--max-zombies N]
                    [--summary FILE] [--theme dark|light] [--redact] [--redact-names LIST]
                    [--llm] [--provider auto|anthropic|openai|ollama] [--model NAME] [--demo]
roadmap-timemachine diff OLD NEW [-f text|md]
```

- `report` is the default command, so `roadmap-timemachine snapshots/` works.
- `--out-dir` writes `index.html`, `at/<date>.html` for every snapshot, `roadmap.svg`,
  `roadmap-light.svg`, `roadmap.md`, `roadmap.json`, `roadmap.txt` and `badge.md`.
- Exit codes: `0` ok, `1` gate failed (`--fail-under`, `--max-thrash`, `--max-zombies`),
  `2` usage or input error.

## GitHub Action: a weekly snapshot cron

```yaml
# .github/workflows/roadmap-timemachine.yml
name: Roadmap time machine
on:
  schedule:
    - cron: "17 6 * * 1"   # Mondays
  workflow_dispatch:
permissions:
  contents: write          # to commit the new snapshot
jobs:
  snapshot:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683 # v4.2.2
      - uses: yashkkapilesh/roadmap-timemachine@v0.1.0   # pin to a commit SHA in production
        with:
          export: roadmap/export.csv   # or source: linear + LINEAR_API_KEY in env
          name: "Product roadmap"
          max-thrash: "20"
      - name: Commit the snapshot
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add snapshots
          git diff --cached --quiet || git commit -m "roadmap snapshot $(date -u +%F)"
          git push
```

Inputs: `mode` (`snapshot+report`, `snapshot`, `report`), `export`, `source`, `linear-team`,
`snapshots`, `out-dir`, `name`, `zombie-days`, `fail-under`, `max-thrash`, `python-version`.
Outputs: `stability`, `finding`. The report goes to the **job summary**; the site to
`roadmap-report/`. Full example: [examples/github-workflow.yml](examples/github-workflow.yml).

## Use it from your AI agent

The [Agent Skill](skill/roadmap-timemachine/SKILL.md) tells the agent to run the deterministic
CLI and then write commentary (repeat slippers, what displaced the thrash quarter, zombies to
commit or drop, one process change).

| Harness | Install |
|---|---|
| Claude Code | `cp -r skill/roadmap-timemachine ~/.claude/skills/` |
| Codex CLI | reference `skill/roadmap-timemachine/SKILL.md` from your `AGENTS.md` |
| Cursor | add `skill/roadmap-timemachine/SKILL.md` as a project rule (`.cursor/rules/roadmap-timemachine.md`) |
| Gemini CLI | reference `skill/roadmap-timemachine/SKILL.md` from your `GEMINI.md` |

Then ask: *"How much did our roadmap change this quarter? Use ./snapshots."*

## Why not Productboard / Aha! / Linear / Jira Product Discovery?

Roadmap tools show you the roadmap as it is now. Some keep an activity feed per item, but none
of them tell you that the Q4 plan changed 35 times, which items have slipped four times, or what
the whole roadmap looked like on 15 October. Spreadsheet archaeology across old exports can, for
an afternoon. roadmap-timemachine is a free, local, deterministic tool that works with any of
them through their CSV or JSON export: same snapshots, same numbers, and a git history you own.

## Privacy

- Runs entirely on your machine. No login, no telemetry, no network calls by default.
- The HTML report and site are self-contained, have no JavaScript and load nothing remote.
- Owners are stored in snapshots (drop them with `--no-owners`) but never shown in reports.
  `--redact` masks emails and phone numbers in titles; `--redact-names "Acme,Priya"` masks names.
- `snapshot --from linear` is opt-in: one read-only GraphQL query per 100 projects to
  `api.linear.app`, with `LINEAR_API_KEY` from the environment.
- `--llm` is opt-in. It sends **only** the aggregate metrics and the change-log lines (item id,
  item title, what changed and when; at most 80), never owners, teams or other columns, and
  prints what it is about to send. The model writes a short commentary and never changes a
  number. Keys come from environment variables and are never stored.

## Configuration

| Setting | How |
|---|---|
| Snapshot folder | `--snapshots snapshots` (snapshot) / positional paths (report) |
| Zombie threshold | `--zombie-days 45` |
| Rank sensitivity | `--rank-threshold 3` (0 counts priority changes only) |
| Window | `--since 2026-10-01 --until 2026-12-31` |
| Linear | `LINEAR_API_KEY`, `--from linear --team ENG` |
| LLM provider | `ANTHROPIC_API_KEY` (default model `claude-sonnet-5-5`), or `OPENAI_API_KEY` + `OPENAI_BASE_URL` + `--model`, or `OLLAMA_HOST` + `--model`; override the model with `ROADMAP_TIMEMACHINE_MODEL` |

## Roadmap

- Jira Product Discovery and Productboard API adapters (CSV exports already work)
- Slip reasons: read a "reason" column and group slips by it
- Per-team stability and a team comparison chart
- Now / Next / Later roadmaps without dates (horizon moves instead of date slips)
- PR comment mode for roadmap files kept in the repo

## Contributing

New export sources are mostly a one-line column alias, so they make great first PRs. See
[CONTRIBUTING.md](CONTRIBUTING.md), the [Code of Conduct](CODE_OF_CONDUCT.md) and
[SECURITY.md](SECURITY.md). To record a terminal demo, run `vhs docs/demo.tape`
([vhs](https://github.com/charmbracelet/vhs)).

## Part of the PM tools family

Free, local-first, deterministic tools for product people:

- [momtest-lint](https://github.com/yashkkapilesh/momtest-lint)
- [contradiction-miner](https://github.com/yashkkapilesh/contradiction-miner)
- [pulse](https://github.com/yashkkapilesh/pulse)
- [churn-autopsy](https://github.com/yashkkapilesh/churn-autopsy)
- [interview-copilot](https://github.com/yashkkapilesh/interview-copilot)
- [prdroast](https://github.com/yashkkapilesh/prdroast)
- [reqlint](https://github.com/yashkkapilesh/reqlint)
- [spec-bridge](https://github.com/yashkkapilesh/spec-bridge)
- [receipts](https://github.com/yashkkapilesh/receipts)
- [edge-oracle](https://github.com/yashkkapilesh/edge-oracle)
- [spec-drift](https://github.com/yashkkapilesh/spec-drift)
- [trace-graph](https://github.com/yashkkapilesh/trace-graph)
- [rice-calibrate](https://github.com/yashkkapilesh/rice-calibrate)
- [hippo-detector](https://github.com/yashkkapilesh/hippo-detector)
- [premortem](https://github.com/yashkkapilesh/premortem)
- [roadmap-timemachine](https://github.com/yashkkapilesh/roadmap-timemachine): **this repo**
- [statusd](https://github.com/yashkkapilesh/statusd)
- [decision-ledger](https://github.com/yashkkapilesh/decision-ledger)
- [meeting-receipt](https://github.com/yashkkapilesh/meeting-receipt)
- [alignment-radar](https://github.com/yashkkapilesh/alignment-radar)
- [exec-lens](https://github.com/yashkkapilesh/exec-lens)
- [ab-sanity](https://github.com/yashkkapilesh/ab-sanity)
- [track-audit](https://github.com/yashkkapilesh/track-audit)
- [metric-tree](https://github.com/yashkkapilesh/metric-tree)
- [launch-gate](https://github.com/yashkkapilesh/launch-gate)
- [post-launch-review](https://github.com/yashkkapilesh/post-launch-review)
- [screen2process](https://github.com/yashkkapilesh/screen2process)
- [uat-runner](https://github.com/yashkkapilesh/uat-runner)
- [rules-archaeologist](https://github.com/yashkkapilesh/rules-archaeologist)
- [change-impact](https://github.com/yashkkapilesh/change-impact)
- [pm-wrapped](https://github.com/yashkkapilesh/pm-wrapped)
- [pm-bench](https://github.com/yashkkapilesh/pm-bench)
- [product-sense-daily](https://github.com/yashkkapilesh/product-sense-daily)
- [pm-interview-gym](https://github.com/yashkkapilesh/pm-interview-gym)
- [product-md](https://github.com/yashkkapilesh/product-md)

If roadmap-timemachine settled a "the roadmap keeps changing" argument with numbers, a star helps
other product people find it.

## License

[MIT](LICENSE) © 2026 yashkkapilesh

The HTML report and share card embed two fonts under the SIL Open Font License 1.1:
Schibsted Grotesk and JetBrains Mono. Their licences ship next to the font files in
[src/roadmap_timemachine/assets/fonts/](src/roadmap_timemachine/assets/fonts/).
