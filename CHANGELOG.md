# Changelog

## Unreleased

- Improve report navigation, keyboard focus, mobile controls, and print behavior while retaining the tool-specific visual system.

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-05

### Added
- `roadmap-timemachine snapshot`: saves a roadmap export (CSV, TSV or JSON from most roadmap
  tools, with loose column matching) as canonical, git-friendly `snapshots/YYYY-MM-DD.json`.
  `--skip-unchanged`, `--no-owners`, `--date`.
- Optional Linear adapter (`snapshot --from linear`, `LINEAR_API_KEY`, read-only GraphQL).
- `roadmap-timemachine report`: deterministic churn between consecutive snapshots: added,
  removed (cancelled counts), slipped and pulled-in dates, re-prioritised (priority or rank),
  renamed, shipped; per-item histories; zombie items; quarter thrash; stability score and
  first-plan survival.
- Outputs: terminal (80 columns, NO_COLOR), Markdown (job summary / PR comment), JSON, a
  self-contained HTML report with a Marey chart (no JavaScript, strict CSP, light and dark),
  a static timeline site with one "the roadmap on <date>" page per snapshot, a 1200x630 SVG
  share card (dark and light), and a shields.io stability badge.
- `roadmap-timemachine diff OLD NEW`.
- CI gates: `--fail-under`, `--max-thrash`, `--max-zombies`; `--summary` for GitHub job summaries.
- `--redact` / `--redact-names` for titles; owners are never shown in reports.
- Optional BYOK commentary (`--llm`) via Anthropic, OpenAI-compatible or Ollama endpoints; it
  never changes a number.
- Composite GitHub Action (`action.yml`) and a weekly cron example workflow.
- Agent Skill (`skill/roadmap-timemachine/SKILL.md`), keyless demo (`--demo`) and a realistic
  91-day, 14-snapshot example series with committed outputs.

[Unreleased]: https://github.com/yashkkapilesh/roadmap-timemachine/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/yashkkapilesh/roadmap-timemachine/releases/tag/v0.1.0
