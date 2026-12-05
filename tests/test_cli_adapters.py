"""CLI, the optional Linear and LLM adapters (recorded fixtures, never real network), redaction."""

import json

import pytest

from roadmap_timemachine import cli
from roadmap_timemachine.linear import fetch_projects, snapshot_from_linear
from roadmap_timemachine.llm import LLMError, apply_llm, build_prompt, detect_provider
from roadmap_timemachine.net import NetError, check_url
from roadmap_timemachine.redact import Redactor, redact_snapshots

from helpers import EXAMPLES, FIXTURES, ROOT, day, example, row, snap


def test_demo_runs_keyless(capsys, monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert cli.main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "Our Q4 roadmap changed 35 times" in out and "Taskline roadmap (example)" in out


def test_report_out_dir_writes_the_site(tmp_path, capsys):
    out = tmp_path / "site"
    assert cli.main(["report", str(EXAMPLES / "snapshots"), "--out-dir", str(out), "-q"]) == 0
    names = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    assert {"index.html", "roadmap.svg", "roadmap-light.svg", "roadmap.md", "roadmap.json",
            "badge.md", "roadmap.txt", "at/2026-09-03.html", "at/2026-12-03.html"} <= names


def test_gates_exit_codes(capsys):
    snaps = str(EXAMPLES / "snapshots")
    assert cli.main([snaps, "-q", "--max-thrash", "50"]) == 0
    assert cli.main([snaps, "-q", "--max-thrash", "10"]) == 1
    assert "gate failed" in capsys.readouterr().err
    assert cli.main([snaps, "-q", "--fail-under", "99"]) == 1
    assert cli.main([snaps, "-q", "--max-zombies", "4"]) == 1
    assert cli.main([snaps, "-q", "--max-zombies", "5"]) == 0


def test_usage_errors_exit_2(tmp_path, capsys):
    assert cli.main(["report", str(tmp_path)]) == 2  # no snapshots
    assert cli.main(["report", "--zombie-days", "0", "--demo"]) == 2
    assert cli.main(["snapshot"]) == 2
    assert cli.main(["report", "--since", "not-a-date"]) == 2
    assert "error" in capsys.readouterr().err


def test_snapshot_command_and_diff(tmp_path, capsys):
    folder = tmp_path / "snapshots"
    for name in ("roadmap-2026-11-26.csv", "roadmap-2026-12-03.csv"):
        date = name[8:18]
        assert cli.main(["snapshot", str(EXAMPLES / "exports" / name), "--snapshots",
                         str(folder), "--date", date]) == 0
    assert sorted(p.name for p in folder.iterdir()) == ["2026-11-26.json", "2026-12-03.json"]
    capsys.readouterr()
    assert cli.main(["diff", str(folder / "2026-11-26.json"), str(folder / "2026-12-03.json")]) == 0
    out = capsys.readouterr().out
    assert "26 Nov 2026 to 3 Dec 2026" in out and "RM-106" in out and "shipped" in out


def test_format_outputs_to_file(tmp_path):
    out = tmp_path / "r.json"
    assert cli.main(["--demo", "-f", "json", "-o", str(out)]) == 0
    assert json.loads(out.read_text())["metrics"]["snapshots"] == 14


def test_summary_appends_markdown(tmp_path):
    summary = tmp_path / "summary.md"
    summary.write_text("before\n")
    assert cli.main(["--demo", "-q", "--summary", str(summary)]) == 0
    assert summary.read_text().startswith("before\n## Our Q4 roadmap changed 35 times")


def test_demo_copy_matches_examples():
    demo = sorted((ROOT / "src/roadmap_timemachine/demo/snapshots").glob("*.json"))
    ex = sorted((EXAMPLES / "snapshots").glob("*.json"))
    assert [p.name for p in demo] == [p.name for p in ex]
    assert all(a.read_text() == b.read_text() for a, b in zip(demo, ex, strict=True))


# --------------------------------------------------------------------------- Linear


def _recorded(pages):
    calls = []

    def transport(url, headers, body):
        calls.append((url, headers, body))
        return json.loads((FIXTURES / pages[len(calls) - 1]).read_text())
    return transport, calls


def test_linear_adapter_pages_and_maps_fields(monkeypatch):
    monkeypatch.setenv("LINEAR_API_KEY", "lin_test_key")
    transport, calls = _recorded(["linear_page1.json", "linear_page2.json"])
    s = snapshot_from_linear(day("2026-12-03"), transport=transport)
    assert len(calls) == 2 and calls[1][2]["variables"] == {"after": "c1"}
    assert calls[0][0] == "https://api.linear.app/graphql"
    assert calls[0][1] == {"authorization": "lin_test_key"}
    items = {i.id: i for i in s.items}
    assert items["sso-saml"].priority == 0 and items["sso-saml"].status == "in_progress"
    assert items["sso-saml"].team == "Platform" and items["sso-saml"].owner == "Priya"
    assert items["dark-mode"].priority is None and items["dark-mode"].target is None
    assert items["billing"].status == "done"


def test_linear_team_filter_and_errors(monkeypatch):
    monkeypatch.setenv("LINEAR_API_KEY", "k")
    transport, _ = _recorded(["linear_page1.json", "linear_page2.json"])
    recs = fetch_projects("des", transport=transport)
    assert [r["id"] for r in recs] == ["dark-mode"]
    with pytest.raises(NetError, match="Linear API error"):
        fetch_projects(transport=lambda *a: {"errors": [{"message": "bad auth"}]})
    monkeypatch.delenv("LINEAR_API_KEY")
    with pytest.raises(NetError, match="LINEAR_API_KEY"):
        fetch_projects(transport=transport)


def test_https_only():
    check_url("https://api.linear.app/graphql")
    check_url("http://localhost:11434/api/chat")
    with pytest.raises(NetError):
        check_url("http://api.example.com/v1")


# --------------------------------------------------------------------------- LLM


def test_llm_sends_only_titles_and_metrics(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "OLLAMA_HOST"):
        monkeypatch.delenv(k, raising=False)
    assert detect_provider() is None
    r = example()
    with pytest.raises(LLMError):
        apply_llm(r)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    sent = {}

    def transport(url, headers, body):
        sent.update(url=url, body=body)
        return {"content": [{"type": "text", "text": "Q4 never settled."}]}
    notes = []
    apply_llm(r, transport=transport, notify=notes.append)
    prompt = sent["body"]["messages"][0]["content"]
    assert "RM-101" in prompt and "Priya" not in prompt and "Platform" not in prompt
    assert sent["body"]["model"] and "Q4 never settled." in r.llm_note
    assert "no owners" in notes[0]
    assert r.metrics.thrash_events == 35  # numbers untouched


def test_llm_prompt_is_capped():
    prompt = build_prompt(example())
    assert prompt.count("\n") < 130


# --------------------------------------------------------------------------- redaction


def test_redaction_masks_titles_and_drops_owners():
    r = Redactor(["Acme"])
    assert r.text("Acme asked: mail jo@acme.io or +1 415 555 0100") == \
        "[name] asked: mail [email] or [phone]"
    snaps = redact_snapshots([snap("2026-10-01", [row("A", title="Acme SSO", owner="Priya")])],
                             ["acme"])
    item = snaps[0].items[0]
    assert item.title == "[name] SSO" and item.owner == ""


def test_cli_redact_names(capsys, monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert cli.main(["--demo", "--redact-names", "SAML", "-f", "md"]) == 0
    out = capsys.readouterr().out
    assert "SAML" not in out and "[name]" in out
