"""Core URL checking logic."""

import socket
from dataclasses import dataclass
from typing import Iterable, List, Optional
from urllib import error, parse, request

# Statuses a non-2xx/3xx response may resolve to.
BROKEN = "broken"
TIMEOUT = "timeout"


@dataclass
class CheckResult:
    url: str
    status: str  # "ok", "broken", "timeout", "skipped"
    detail: str = ""


def check_url(url: str, timeout: Optional[float] = None) -> CheckResult:
    """Check a single URL and classify it as ok, broken, timeout, or skipped.

    ``timeout`` is in seconds and applies to the whole request (connect plus
    response); ``None`` keeps the previous unbounded behaviour.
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
            return CheckResult(url=url, status=BROKEN, detail=f"HTTP {code}")
    except error.HTTPError as exc:
        return CheckResult(url=url, status=BROKEN, detail=f"HTTP {exc.code}")
    except error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            return CheckResult(url=url, status=TIMEOUT, detail=f"no response within {timeout}s")
        return CheckResult(url=url, status=BROKEN, detail=str(exc.reason))
    except (TimeoutError, socket.timeout):
        # The response headers arrived but reading the body (or a redirect
        # hop) exceeded the timeout.
        return CheckResult(url=url, status=TIMEOUT, detail=f"no response within {timeout}s")


def check_all(urls: Iterable[str], timeout: Optional[float] = None) -> List[CheckResult]:
    """Check each URL sequentially and return all results.

    A single URL that times out yields a ``timeout`` result and does not stop
    the rest of the batch.
    """
    results: List[CheckResult] = []
    for raw in urls:
        url = raw.strip()
        if not url or url.startswith("#"):
            continue
        results.append(check_url(url, timeout=timeout))
    return results
