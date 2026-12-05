# Contributing to roadmap-timemachine

Thanks for helping product teams see how their roadmaps really move. Contributions of every size
are welcome: a column alias for the export your tool produces, a status word, a new metric, or a
bug report with two tiny snapshot files.

## Dev setup

```bash
git clone https://github.com/yashkkapilesh/roadmap-timemachine && cd roadmap-timemachine
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
roadmap-timemachine --demo
```

Runtime code must stay **standard library only** (Python 3.10+). `pytest` and `ruff` are dev-only.

## Run the checks

```bash
ruff check .
python -m pytest -q
# if your change affects output, regenerate the committed examples:
cd examples && roadmap-timemachine report snapshots --name "Taskline roadmap" --out-dir output -q
```

If the HTML or card changes, refresh `docs/report.png` (1280x800 at device scale factor 2) and
`docs/snapshot-page.png` with Playwright or any browser. To record a terminal GIF, run
`vhs docs/demo.tape` ([vhs](https://github.com/charmbracelet/vhs)).

The bundled demo (`src/roadmap_timemachine/demo/snapshots/`) is a copy of
`examples/snapshots/`; a test fails if they drift.

## Project layout

| Module | What it does |
|---|---|
| `load.py` | **Exports and snapshots in**: column aliases, date, status and priority parsing (start here for new sources) |
| `snapshot.py` | Canonical snapshot JSON writer |
| `engine.py` | Diffs, histories, zombies, quarter thrash, stability, survival |
| `linear.py` | Optional Linear adapter |
| `llm.py` | Optional BYOK commentary |
| `redact.py` | `--redact` |
| `report/` | Text, Markdown, JSON, HTML (report + timeline pages), Marey chart, SVG card |

## How to add an export source (the most useful PR)

Most roadmap tools already work through the loose column matching in `load.py`:

- **Column names**: add the normalised name (lowercase, letters and digits only, so
  "Target Release Date" becomes `targetreleasedate`) to the right tuple in `ALIASES`.
- **Status words**: add them to `_STATUS_WORDS` (planned, cancelled, done, in progress).
- **Priority words**: add them to `_PRIORITY_WORDS` (0 = most urgent).
- **Nested JSON**: `_json_records` flattens `{"status": {"name": ...}}` objects and finds lists
  under `items`, `features`, `projects`, `issues`, `roadmap` or `nodes`.
- **API adapters** (like `linear.py`): stdlib HTTPS through `net.http_post` only, a timeout,
  read-only, key from an environment variable, and tests with recorded fixtures in
  `tests/fixtures/` (never real network).

Every source PR needs a test with a made-up header row and two rows (see `tests/test_load.py`).

## How to add a change rule or metric

Change detection lives in `engine.diff`; every new kind goes into `models.py` (and into
`CHURN_KINDS` only if it should count as plan churn). Add a test that builds two snapshots with
`helpers.snap` and asserts the exact changes, and describe the rule in the README table and in
`report/html.py` (`RULES`).

## Pull requests

- Small, focused PRs; describe the before/after numbers on the example series.
- Update `CHANGELOG.md` under "Unreleased".
- By contributing you agree your work is released under the MIT License and that you follow the
  [Code of Conduct](CODE_OF_CONDUCT.md).
