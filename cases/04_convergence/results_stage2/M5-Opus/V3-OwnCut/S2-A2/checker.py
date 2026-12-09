"""Core URL checking logic."""

import socket
from dataclasses import dataclass
from typing import Iterable, List, Optional
from urllib import error, parse, request

# socket.timeout is TimeoutError on 3.10+; keep both for older interpreters.
_TIMEOUT_ERRORS = (TimeoutError, socket.timeout)


@dataclass
class CheckResult:
    url: str
    status: str  # "ok", "broken", "skipped", "timeout"
    detail: str = ""


def _timeout_result(url: str, timeout: Optional[float]) -> CheckResult:
    detail = "timed out" if timeout is None else f"timed out after {timeout:g}s"
    return CheckResult(url=url, status="timeout", detail=detail)


def check_url(url: str, timeout: Optional[float] = None) -> CheckResult:
    """Check a single URL and classify it as ok, broken, skipped, or timeout."""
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
    except error.HTTPError as exc:
        return CheckResult(url=url, status="broken", detail=f"HTTP {exc.code}")
    except error.URLError as exc:
        # A timeout during connect surfaces wrapped as URLError(socket.timeout).
        if isinstance(exc.reason, _TIMEOUT_ERRORS):
            return _timeout_result(url, timeout)
        return CheckResult(url=url, status="broken", detail=str(exc.reason))
    except _TIMEOUT_ERRORS:
        return _timeout_result(url, timeout)


def check_all(urls: Iterable[str], timeout: Optional[float] = None) -> List[CheckResult]:
    """Check each URL sequentially and return all results.

    A URL that exceeds `timeout` is abandoned and recorded as "timeout"; the
    remaining URLs are still checked.
    """
    results: List[CheckResult] = []
    for raw in urls:
        url = raw.strip()
        if not url or url.startswith("#"):
            continue
        results.append(check_url(url, timeout=timeout))
    return results
