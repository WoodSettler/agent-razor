"""Core URL checking logic."""

import socket
from dataclasses import dataclass
from typing import Iterable, List, Optional
from urllib import error, parse, request


@dataclass
class CheckResult:
    url: str
    status: str  # "ok", "broken", "timeout", "skipped"
    detail: str = ""


def _timeout_detail(timeout: Optional[float]) -> str:
    return f"timeout after {timeout}s" if timeout is not None else "timeout"


def check_url(url: str, timeout: Optional[float] = None) -> CheckResult:
    """Check a single URL and classify it as ok, broken, timeout, or skipped.

    ``timeout`` (seconds) bounds the connection and read. A timed-out request is
    cancelled and reported as ``timeout`` rather than raising.
    """
    parsed = parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return CheckResult(url=url, status="skipped", detail=f"unsupported scheme: {parsed.scheme or 'none'}")

    req = request.Request(url, method="HEAD")
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            code = getattr(resp, "status", 200)
            if 200 <= code < 400:
                return CheckResult(url=url, status="ok", detail=f"HTTP {code}")
            return CheckResult(url=url, status="broken", detail=f"HTTP {code}")
    except socket.timeout:
        return CheckResult(url=url, status="timeout", detail=_timeout_detail(timeout))
    except error.HTTPError as exc:
        return CheckResult(url=url, status="broken", detail=f"HTTP {exc.code}")
    except error.URLError as exc:
        if isinstance(exc.reason, socket.timeout):
            return CheckResult(url=url, status="timeout", detail=_timeout_detail(timeout))
        return CheckResult(url=url, status="broken", detail=str(exc.reason))


def check_all(urls: Iterable[str], timeout: Optional[float] = None) -> List[CheckResult]:
    """Check each URL sequentially and return all results.

    A per-URL timeout cancels only that check and lets the rest continue.
    """
    results: List[CheckResult] = []
    for raw in urls:
        url = raw.strip()
        if not url or url.startswith("#"):
            continue
        results.append(check_url(url, timeout=timeout))
    return results
