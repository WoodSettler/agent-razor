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
    if timeout is None:
        return "timed out"
    return f"timed out after {timeout:g}s"


def check_url(url: str, timeout: Optional[float] = None) -> CheckResult:
    """Check a single URL and classify it as ok, broken, timeout, or skipped."""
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
        if isinstance(exc.reason, socket.timeout):
            return CheckResult(url=url, status="timeout", detail=_timeout_detail(timeout))
        return CheckResult(url=url, status="broken", detail=str(exc.reason))
    except socket.timeout:
        return CheckResult(url=url, status="timeout", detail=_timeout_detail(timeout))


def check_all(urls: Iterable[str], timeout: Optional[float] = None) -> List[CheckResult]:
    """Check each URL sequentially and return all results.

    ``timeout`` is the per-request timeout in seconds; a URL exceeding it is
    marked "timeout" instead of hanging the whole batch.
    """
    results: List[CheckResult] = []
    for raw in urls:
        url = raw.strip()
        if not url or url.startswith("#"):
            continue
        results.append(check_url(url, timeout=timeout))
    return results
