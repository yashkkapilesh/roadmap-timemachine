"""The only network code: HTTPS POST with a timeout, used by the opt-in Linear and LLM adapters."""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

TIMEOUT = 60
MAX_RESPONSE = 5 * 1024 * 1024

Transport = Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]]


class NetError(RuntimeError):
    pass


def check_url(url: str) -> None:
    u = urlparse(url)
    local = u.hostname in ("localhost", "127.0.0.1", "::1")
    if u.scheme != "https" and not (u.scheme == "http" and local):
        raise NetError(f"refusing non-HTTPS endpoint: {url} (http is allowed for localhost only)")


def http_post(url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    check_url(url)
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",  # noqa: S310 (scheme checked)
                                 headers={"content-type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310
            return json.loads(resp.read(MAX_RESPONSE).decode("utf-8"))
    except Exception as exc:  # never echo headers (they carry keys)
        raise NetError(f"request to {urlparse(url).hostname} failed: {type(exc).__name__}: "
                       f"{exc}") from None
