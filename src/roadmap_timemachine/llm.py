"""Optional bring-your-own-key commentary (``--llm``). Never runs by default.

What is sent: the finding, the aggregate metrics, the per-quarter change counts and the change
log lines (item id, item title, what changed and when; at most 80 lines). Owners, teams and any
other column are never sent. The model only writes a short commentary; it never changes a
number, a status or the stability score.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable

from .models import CHURN_KINDS, Report
from .net import NetError, Transport, http_post
from .report.common import change_sentence, finding

DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5-5"
MAX_LINES = 80
MODEL_ENV = "ROADMAP_TIMEMACHINE_MODEL"

SYSTEM = (
    "You are a product operations analyst. You get churn statistics computed from snapshots "
    "of a product roadmap and the log of plan changes. Write 3 to 5 plain sentences for a "
    "product leader: what pattern the changes show (for example repeated slips of the same "
    "items, late additions displacing planned work, a quarter that was never stable), and one "
    "concrete process suggestion. Do not invent numbers; only use the ones given. Do not blame "
    "people. Reply with the sentences only."
)


class LLMError(RuntimeError):
    pass


def detect_provider(explicit: str | None = None) -> str | None:
    if explicit and explicit != "auto":
        return explicit
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    if os.environ.get("OLLAMA_HOST"):
        return "ollama"
    return None


def build_prompt(report: Report) -> str:
    m = report.metrics
    lines = [f"{c.date.isoformat()} {c.item_id} {c.title}: {change_sentence(c)}"
             for c in report.changes if c.kind in CHURN_KINDS][:MAX_LINES]
    stats = {
        "finding": finding(report), "snapshots": m.snapshots, "span_days": m.span_days,
        "plan_changes": m.churn_events, "added": m.added, "removed": m.removed,
        "slips": m.slipped_events, "items_slipped": m.items_slipped,
        "median_slip_days": m.median_slip, "reprioritised": m.reprioritised,
        "zombies": m.zombies, "first_plan_held_pct": round(m.survival),
        "stability_pct": round(m.stability),
        "quarters": {q.quarter: q.events for q in report.quarters if q.events},
    }
    return ("Statistics:\n" + json.dumps(stats, indent=1) + "\n\nChange log:\n"
            + "\n".join(lines))


def request(provider: str, model: str | None, prompt: str,
            transport: Transport | None = None) -> tuple[str, str]:
    post = transport or http_post
    try:
        if provider == "anthropic":
            key = os.environ.get("ANTHROPIC_API_KEY")
            if not key:
                raise LLMError("ANTHROPIC_API_KEY is not set")
            model = model or os.environ.get(MODEL_ENV) or DEFAULT_ANTHROPIC_MODEL
            resp = post("https://api.anthropic.com/v1/messages",
                        {"x-api-key": key, "anthropic-version": "2023-06-01"},
                        {"model": model, "max_tokens": 600, "system": SYSTEM,
                         "messages": [{"role": "user", "content": prompt}]})
            text = "".join(b.get("text", "") for b in resp.get("content", [])
                           if isinstance(b, dict))
            return text.strip(), model
        if provider == "openai":
            key = os.environ.get("OPENAI_API_KEY")
            if not key:
                raise LLMError("OPENAI_API_KEY is not set")
            model = model or os.environ.get(MODEL_ENV) or os.environ.get("OPENAI_MODEL")
            if not model:
                raise LLMError(f"set --model, {MODEL_ENV} or OPENAI_MODEL for the openai provider")
            base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
            resp = post(f"{base}/chat/completions", {"authorization": f"Bearer {key}"},
                        {"model": model, "temperature": 0,
                         "messages": [{"role": "system", "content": SYSTEM},
                                      {"role": "user", "content": prompt}]})
            return str(resp["choices"][0]["message"]["content"]).strip(), model
        if provider == "ollama":
            host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
            if "://" not in host:
                host = "http://" + host
            model = model or os.environ.get(MODEL_ENV) or os.environ.get("OLLAMA_MODEL")
            if not model:
                raise LLMError(f"set --model, {MODEL_ENV} or OLLAMA_MODEL for the ollama provider")
            resp = post(f"{host}/api/chat", {},
                        {"model": model, "stream": False, "options": {"temperature": 0},
                         "messages": [{"role": "system", "content": SYSTEM},
                                      {"role": "user", "content": prompt}]})
            return str(resp["message"]["content"]).strip(), model
    except NetError as exc:
        raise LLMError(str(exc)) from None
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"unexpected response shape: {exc}") from None
    raise LLMError(f"unknown provider: {provider}")


def apply_llm(report: Report, provider: str | None = None, model: str | None = None,
              transport: Transport | None = None,
              notify: Callable[[str], None] | None = None) -> None:
    provider = detect_provider(provider)
    if not provider:
        raise LLMError("--llm needs ANTHROPIC_API_KEY, OPENAI_API_KEY or OLLAMA_HOST")
    prompt = build_prompt(report)
    say = notify or (lambda msg: print(msg, file=sys.stderr))
    lines = sum(1 for c in report.changes if c.kind in CHURN_KINDS)
    say(f"roadmap-timemachine: sending aggregate metrics and {min(lines, MAX_LINES)} change-log "
        f"lines (item ids and titles only, no owners or other columns) to {provider}.")
    text, used = request(provider, model, prompt, transport)
    report.llm_note = " ".join(text.split())[:1500] + f" ({provider}, {used}; numbers above are " \
                                                       "computed without the model)"
