# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | Yes       |
| < 0.1   | No        |

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub private vulnerability reporting:
**Security → Report a vulnerability** on https://github.com/yashkkapilesh/roadmap-timemachine.

- Acknowledgement within **3 business days**.
- Triage and severity assessment within **7 days**.
- Fix or mitigation for high/critical issues targeted within **30 days**, followed by a
  coordinated disclosure and a CHANGELOG entry crediting the reporter (if desired).

## Scope

In scope: the `roadmap-timemachine` CLI and library (`src/roadmap_timemachine`), the generated
HTML/SVG/Markdown reports, the composite GitHub Action (`action.yml`), the example workflow and the
Agent Skill instructions.

Out of scope: vulnerabilities in Linear, LLM providers, GitHub-hosted runners, or in exports you
choose to process.

## Threat model (local-first)

- **Inputs are untrusted.** Exports and snapshot files may come from anyone. They are parsed as
  CSV or JSON only: no `eval`/`exec`, no `pickle`, no YAML, no shell. Files are capped at 5 MiB,
  5,000 items and 1,000 snapshots; text fields are cleaned of control characters and capped;
  hidden files and symlinks in snapshot folders are skipped.
- **Reports are XSS-safe.** All input-derived text is escaped in the HTML report, the timeline
  pages, the SVG card and Markdown tables. The HTML has no JavaScript and ships a strict
  Content-Security-Policy (`default-src 'none'; style-src 'unsafe-inline'; img-src data:;
  font-src data:`).
- **No network by default.** The only network code is opt-in: `snapshot --from linear`
  (read-only GraphQL to api.linear.app) and `report --llm`. Both require HTTPS (plain HTTP only
  for `localhost`, e.g. Ollama), use a 60-second timeout, read keys from environment variables
  and never write keys to disk, logs or reports. `--llm` sends metrics and change-log lines
  (item ids and titles) only, never owners or other columns.
- **GitHub Action.** Inputs reach the shell through environment variables (never interpolated
  into scripts), the action installs from its own checkout (no package download), and
  third-party actions are pinned by commit SHA. The example workflow needs `contents: write` only
  to commit the new snapshot.
