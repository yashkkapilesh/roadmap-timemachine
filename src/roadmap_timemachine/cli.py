"""Command-line interface.

    roadmap-timemachine snapshot roadmap.csv              # save today's roadmap to snapshots/
    roadmap-timemachine report snapshots/ --out-dir site  # churn report + timeline site
    roadmap-timemachine diff snapshots/a.json snapshots/b.json
    roadmap-timemachine --demo                            # keyless demo, bundled 91-day series
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path

from . import __version__
from .badge import badge_markdown
from .engine import EngineError, analyze, diff, filter_dates
from .load import InputError, load_export, load_series, parse_date
from .models import CHURN_KINDS, Report, Settings, Snapshot
from .net import NetError
from .redact import parse_names, redact_snapshots
from .report import FORMATS, render, render_snapshot_page
from .report.common import change_sentence, finding, plural, short_date
from .report.html import render_html
from .report.markdown import render_markdown
from .snapshot import write_snapshot

PROG = "roadmap-timemachine"
DEMO_DIR = Path(__file__).parent / "demo" / "snapshots"
COMMANDS = ("report", "snapshot", "diff")

EPILOG = f"""examples:
  {PROG} --demo                                  keyless demo on a bundled 91-day series
  {PROG} snapshot exports/roadmap.csv            save today's roadmap into snapshots/
  {PROG} snapshot --from linear --team ENG       snapshot Linear projects (LINEAR_API_KEY)
  {PROG} report snapshots/ --out-dir site        HTML timeline site, card, badge, JSON, Markdown
  {PROG} report snapshots/ -f md >> "$GITHUB_STEP_SUMMARY"
  {PROG} report snapshots/ --max-thrash 10       CI gate: exit 1 if a quarter changed > 10 times
  {PROG} diff snapshots/2026-11-26.json snapshots/2026-12-03.json

exit codes: 0 ok, 1 gate failed (--fail-under, --max-thrash, --max-zombies),
            2 usage or input error
"""


def _date(value: str) -> dt.date:
    day = parse_date(value)
    if day is None:
        raise argparse.ArgumentTypeError(f"not a date: {value!r} (use YYYY-MM-DD)")
    return day


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=PROG,
        description="Churn analytics for roadmaps: snapshot a roadmap export into a git-tracked "
                    "folder, then measure what changed between snapshots (added, removed, "
                    "re-prioritised, slipped, zombie items, quarter thrash) and draw it as a "
                    "Marey chart. Deterministic, local, stdlib-only.",
        epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"{PROG} {__version__}")
    sub = p.add_subparsers(dest="command", metavar="{report,snapshot,diff}")

    r = sub.add_parser("report", help="measure churn across snapshots (default command)",
                       epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    r.add_argument("paths", nargs="*", default=[],
                   help="snapshot folder(s) or files (.json snapshots, .csv/.tsv/.json exports "
                        "with YYYY-MM-DD in the name); default: snapshots/")
    r.add_argument("-f", "--format", choices=FORMATS, default="text", help="stdout format")
    r.add_argument("-o", "--output", metavar="FILE", help="write the --format output to FILE")
    r.add_argument("--out-dir", metavar="DIR",
                   help="write the static timeline site (index.html + at/<date>.html), the SVG "
                        "card, badge, Markdown and JSON")
    r.add_argument("--summary", metavar="FILE",
                   help="append the Markdown report to FILE (e.g. $GITHUB_STEP_SUMMARY)")
    r.add_argument("--name", default="", help="roadmap name shown in reports (default: Roadmap)")
    r.add_argument("--zombie-days", type=int, default=45, metavar="N",
                   help="open items untouched this many days are zombies (default 45)")
    r.add_argument("--rank-threshold", type=int, default=3, metavar="N",
                   help="count a move of N+ places as re-prioritised; 0 disables (default 3)")
    r.add_argument("--since", type=_date, metavar="DATE", help="ignore snapshots before DATE")
    r.add_argument("--until", type=_date, metavar="DATE", help="ignore snapshots after DATE")
    r.add_argument("--fail-under", type=float, metavar="N",
                   help="exit 1 if stability is below N (0-100)")
    r.add_argument("--max-thrash", type=int, metavar="N",
                   help="exit 1 if any quarter's plan changed more than N times")
    r.add_argument("--max-zombies", type=int, metavar="N", help="exit 1 if more than N zombies")
    r.add_argument("--theme", choices=("dark", "light"), default="dark",
                   help="SVG card theme for -f svg (default dark; --out-dir writes both)")
    r.add_argument("--redact", action="store_true",
                   help="mask emails and phone numbers in titles and drop owners")
    r.add_argument("--redact-names", metavar="LIST", default="",
                   help="comma-separated names to mask in titles (implies --redact)")
    r.add_argument("--llm", action="store_true",
                   help="optional BYOK commentary (sends metrics and change-log titles only)")
    r.add_argument("--provider", choices=("auto", "anthropic", "openai", "ollama"),
                   default="auto", help="LLM provider (default: from env vars)")
    r.add_argument("--model", help="LLM model name (or env ROADMAP_TIMEMACHINE_MODEL)")
    r.add_argument("--demo", action="store_true",
                   help="run on the bundled 91-day example series (no key, no network)")
    r.add_argument("--no-color", action="store_true", help="disable ANSI colours")
    r.add_argument("-q", "--quiet", action="store_true", help="only print errors and gate result")

    s = sub.add_parser("snapshot", help="save a roadmap export as snapshots/YYYY-MM-DD.json")
    s.add_argument("export", nargs="?", help="roadmap export (.csv, .tsv or .json)")
    s.add_argument("--from", dest="source", choices=("file", "linear"), default="file",
                   help="read EXPORT (default) or Linear projects via LINEAR_API_KEY")
    s.add_argument("--team", help="Linear team key to keep (with --from linear)")
    s.add_argument("--snapshots", default="snapshots", metavar="DIR",
                   help="snapshot folder (default: snapshots)")
    s.add_argument("--date", type=_date, help="snapshot date (default: today, UTC)")
    s.add_argument("--no-owners", action="store_true", help="do not store the owner column")
    s.add_argument("--skip-unchanged", action="store_true",
                   help="do not write a file when nothing changed since the previous snapshot")
    s.add_argument("-q", "--quiet", action="store_true")

    d = sub.add_parser("diff", help="show the changes between two snapshots or exports")
    d.add_argument("old")
    d.add_argument("new")
    d.add_argument("--rank-threshold", type=int, default=3, metavar="N")
    d.add_argument("-f", "--format", choices=("text", "md"), default="text")
    return p


def _err(msg: str) -> int:
    print(f"{PROG}: error: {msg}", file=sys.stderr)
    return 2


def _write(path: str | Path, text: str) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _display(path: str) -> str:
    p = Path(path)
    if DEMO_DIR in (p, *p.parents):
        return "demo/snapshots"
    try:
        rel = os.path.relpath(p)
    except ValueError:
        return p.as_posix()
    return Path(rel).as_posix() if not rel.startswith("..") else p.as_posix()


def write_site(report: Report, out_dir: str | Path) -> list[Path]:
    """index.html, at/<date>.html for every snapshot, card (dark and light), badge, md, json."""
    root = Path(out_dir)
    files = {
        "index.html": render_html(report, site=True),
        "roadmap.svg": render(report, "svg", theme="dark"),
        "roadmap-light.svg": render(report, "svg", theme="light"),
        "roadmap.md": render_markdown(report),
        "roadmap.json": render(report, "json"),
        "roadmap.txt": render(report, "text"),
        "badge.md": badge_markdown(report.metrics.stability) + "\n",
    }
    for i, s in enumerate(report.snapshots):
        files[f"at/{s.date.isoformat()}.html"] = render_snapshot_page(report, i)
    written = []
    for name, text in files.items():
        _write(root / name, text)
        written.append(root / name)
    return written


def _gate(report: Report, args: argparse.Namespace) -> list[str]:
    m = report.metrics
    fails = []
    if args.fail_under is not None and m.stability < args.fail_under:
        fails.append(f"stability {m.stability:.0f}% < {args.fail_under:g}%")
    if args.max_thrash is not None:
        for q in report.quarters:
            if q.events > args.max_thrash:
                fails.append(f"{q.quarter} changed {q.events} times > {args.max_thrash}")
    if args.max_zombies is not None and m.zombies > args.max_zombies:
        fails.append(f"{m.zombies} zombies > {args.max_zombies}")
    return fails


def cmd_report(args: argparse.Namespace) -> int:
    warnings: list[str] = []
    if args.demo:
        paths = [str(DEMO_DIR)]
        name = args.name or "Taskline roadmap (example)"
    else:
        paths = args.paths or ["snapshots"]
        name = args.name or "Roadmap"
    if args.zombie_days < 1:
        return _err("--zombie-days must be at least 1")
    try:
        snaps = filter_dates(load_series(paths, warnings), args.since, args.until)
        if args.redact or args.redact_names:
            snaps = redact_snapshots(snaps, parse_names(args.redact_names))
        source = ", ".join(_display(p) for p in paths)
        report = analyze(snaps, Settings(args.zombie_days, args.rank_threshold,
                                         bool(args.redact or args.redact_names)),
                         name=name, source=source, warnings=warnings)
    except (InputError, EngineError, OSError) as exc:
        return _err(str(exc))
    if args.llm:
        from .llm import LLMError, apply_llm
        try:
            apply_llm(report, args.provider, args.model)
        except LLMError as exc:
            return _err(str(exc))
    color = (not args.no_color and not os.environ.get("NO_COLOR") and args.format == "text"
             and not args.output and sys.stdout.isatty())
    text = render(report, args.format, color=color, theme=args.theme)
    if args.output:
        _write(args.output, text)
    elif not args.quiet:
        sys.stdout.write(text)
    if args.out_dir:
        written = write_site(report, args.out_dir)
        if not args.quiet:
            print(f"{PROG}: wrote {len(written)} files to {args.out_dir} "
                  f"(open {Path(args.out_dir) / 'index.html'})", file=sys.stderr)
    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as fh:
            fh.write(render_markdown(report))
    fails = _gate(report, args)
    for f in fails:
        print(f"{PROG}: gate failed: {f}", file=sys.stderr)
    if args.quiet and not fails:
        print(f"{PROG}: {finding(report)}", file=sys.stderr)
    return 1 if fails else 0


def cmd_snapshot(args: argparse.Namespace) -> int:
    day = args.date or dt.datetime.now(dt.timezone.utc).date()
    warnings: list[str] = []
    try:
        if args.source == "linear":
            from .linear import snapshot_from_linear
            if not args.quiet:
                print(f"{PROG}: reading projects from api.linear.app (read-only query)",
                      file=sys.stderr)
            snap = snapshot_from_linear(day, args.team, warnings=warnings)
        else:
            if not args.export:
                return _err("snapshot needs an EXPORT file (or --from linear)")
            snap = load_export(args.export, date=day, warnings=warnings)
            snap = Snapshot(snap.date, snap.items, Path(args.export).name)
        path, status = write_snapshot(snap, args.snapshots, owners=not args.no_owners,
                                      skip_unchanged=args.skip_unchanged)
    except (InputError, NetError, OSError) as exc:
        return _err(str(exc))
    for w in warnings:
        print(f"{PROG}: warning: {w}", file=sys.stderr)
    if not args.quiet:
        print(f"{PROG}: {status} {path} ({plural(len(snap.items), 'item')})")
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    try:
        a, b = load_export(args.old), load_export(args.new)
    except (InputError, OSError) as exc:
        return _err(str(exc))
    if b.date < a.date:
        a, b = b, a
    changes = diff(a, b, args.rank_threshold)
    churn = [c for c in changes if c.kind in CHURN_KINDS]
    md = args.format == "md"
    head = (f"{short_date(a.date, True)} to {short_date(b.date, True)}: "
            f"{plural(len(churn), 'plan change')}")
    out = [f"### {head}" if md else head, ""]
    for c in changes:
        line = f"{c.item_id}  {c.title}: {change_sentence(c)}"
        out.append(f"- `{c.item_id}` {c.title}: {change_sentence(c)}" if md else f"  {line}")
    if not changes:
        out.append("No changes.")
    print("\n".join(out))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or (argv[0] not in COMMANDS and argv[0] not in ("-h", "--help", "--version")):
        argv.insert(0, "report")
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    if args.command == "snapshot":
        return cmd_snapshot(args)
    if args.command == "diff":
        return cmd_diff(args)
    return cmd_report(args)
