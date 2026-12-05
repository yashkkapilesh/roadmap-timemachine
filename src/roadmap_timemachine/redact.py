"""``--redact``: mask emails, phone numbers and listed names in item titles; drop owners."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import replace

from .models import Snapshot

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{7,}\d(?!\w)")


class Redactor:
    def __init__(self, names: Iterable[str] = ()) -> None:
        cleaned = sorted({n.strip() for n in names if n.strip()}, key=len, reverse=True)
        self.names = re.compile(r"\b(" + "|".join(map(re.escape, cleaned)) + r")\b",
                                re.IGNORECASE) if cleaned else None

    def text(self, value: str) -> str:
        value = EMAIL.sub("[email]", value)
        value = PHONE.sub("[phone]", value)
        if self.names:
            value = self.names.sub("[name]", value)
        return value


def redact_snapshots(snaps: list[Snapshot], names: Iterable[str] = ()) -> list[Snapshot]:
    """Copies of ``snaps`` with redacted titles and teams and no owners."""
    r = Redactor(names)
    return [Snapshot(s.date, [replace(i, title=r.text(i.title), team=r.text(i.team), owner="")
                              for i in s.items], r.text(s.source)) for s in snaps]


def parse_names(value: str) -> list[str]:
    return [n for n in (p.strip() for p in value.split(",")) if n]
