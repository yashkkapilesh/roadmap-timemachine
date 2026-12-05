"""Optional Linear adapter: snapshot Linear projects as roadmap items.

Opt-in only (``snapshot --from linear``). Reads ``LINEAR_API_KEY`` from the environment, sends
one read-only GraphQL query per page of 100 projects to ``https://api.linear.app/graphql`` and
never writes anything back. The key is never logged or stored.
"""

from __future__ import annotations

import datetime as dt
import os
from typing import Any

from .load import records_to_items
from .models import Snapshot
from .net import NetError, Transport, http_post

ENDPOINT = "https://api.linear.app/graphql"
MAX_PAGES = 20
QUERY = """query Roadmap($after: String) {
  projects(first: 100, after: $after) {
    nodes {
      id slugId name state priority targetDate updatedAt sortOrder
      lead { name }
      teams { nodes { key name } }
    }
    pageInfo { hasNextPage endCursor }
  }
}"""


def _record(node: dict[str, Any]) -> dict[str, Any]:
    teams = (node.get("teams") or {}).get("nodes") or []
    prio = node.get("priority")
    lead = node.get("lead")
    # Linear: 0 = no priority, 1 = urgent ... 4 = low. Ours: 0 = most urgent.
    prio_out = f"P{prio - 1}" if isinstance(prio, int) and 1 <= prio <= 5 else ""
    return {
        "id": node.get("slugId") or node.get("id") or "",
        "title": node.get("name") or "",
        "status": node.get("state") or "",
        "priority": prio_out,
        "target": node.get("targetDate") or "",
        "team": ", ".join(t.get("name", "") for t in teams if isinstance(t, dict)),
        "owner": lead.get("name", "") if isinstance(lead, dict) else "",
        "updated": (node.get("updatedAt") or "")[:10],
        "rank": node.get("sortOrder") if isinstance(node.get("sortOrder"), (int, float)) else "",
        "_teams": [t.get("key", "") for t in teams if isinstance(t, dict)],
    }


def fetch_projects(team: str | None = None, transport: Transport | None = None,
                   ) -> list[dict[str, Any]]:
    key = os.environ.get("LINEAR_API_KEY")
    if not key:
        raise NetError("LINEAR_API_KEY is not set")
    post = transport or http_post
    records: list[dict[str, Any]] = []
    after = None
    for _ in range(MAX_PAGES):
        resp = post(ENDPOINT, {"authorization": key}, {"query": QUERY,
                                                       "variables": {"after": after}})
        if resp.get("errors"):
            msg = "; ".join(str(e.get("message", "")) for e in resp["errors"]
                            if isinstance(e, dict))
            raise NetError(f"Linear API error: {msg[:300]}")
        page = ((resp.get("data") or {}).get("projects")) or {}
        for node in page.get("nodes") or []:
            if isinstance(node, dict):
                records.append(_record(node))
        info = page.get("pageInfo") or {}
        if not info.get("hasNextPage"):
            break
        after = info.get("endCursor")
    if team:
        records = [r for r in records if team.upper() in (k.upper() for k in r["_teams"])]
    for r in records:
        r.pop("_teams", None)
    return records


def snapshot_from_linear(day: dt.date, team: str | None = None,
                         transport: Transport | None = None,
                         warnings: list[str] | None = None) -> Snapshot:
    records = fetch_projects(team, transport)
    return Snapshot(date=day, items=records_to_items(records, warnings),
                    source=f"linear:{team}" if team else "linear")
