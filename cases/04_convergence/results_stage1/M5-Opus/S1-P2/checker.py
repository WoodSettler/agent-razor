"""Core URL checking logic."""

import socket
import threading
from dataclasses import dataclass
from typing import Iterable, List, Optional
from urllib import error, parse, request


@dataclass
class CheckResult:
    url: str
    status: str  # "ok", "broken", "skipped", "timeout"
    detail: str = ""


def _timeout_result(url: str, timeout: Optional[float]) -> CheckResult:
    if timeout is None:
        return CheckResult(url=url, status="timeout", detail="timed out")
    return CheckResult(url=url, status="timeout", detail=f"no response within {timeout:g}s")


def _is_timeout(exc: object) -> bool:
    """True when exc - or the reason inside a URLError - means we ran out of time."""
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return True
    if isinstance(exc, error.URLError):
        return _is_timeout(exc.reason)
    return False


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
        if _is_timeout(exc):
            return _timeout_result(url, timeout)
        return CheckResult(url=url, status="broken", detail=str(exc.reason))
    except (socket.timeout, TimeoutError):
        return _timeout_result(url, timeout)


def check_url_with_timeout(url: str, timeout: Optional[float]) -> CheckResult:
    """Run check_url against a wall-clock deadline.

    ``urlopen(timeout=...)`` only bounds individual socket operations, and it only
    starts once the connection attempt begins - name resolution and a server that
    trickles bytes can still stall past it. The worker thread adds a hard budget on
    the whole link: when it expires we record ``timeout`` and the batch moves on.

    The worker is a daemon, so an abandoned check can never keep the process alive;
    it is left to die on its own socket timeout.
    """
    if timeout is None:
        return check_url(url)

    box: List[CheckResult] = []

    def run() -> None:
        try:
            box.append(check_url(url, timeout))
        except BaseException as exc:  # a crashed worker must not swallow the result
            box.append(CheckResult(url=url, status="broken", detail=f"{type(exc).__name__}: {exc}"))

    worker = threading.Thread(target=run, name="linkcheck-check", daemon=True)
    worker.start()
    worker.join(timeout)
    if box:
        return box[0]
    return _timeout_result(url, timeout)


def check_all(urls: Iterable[str], timeout: Optional[float] = None) -> List[CheckResult]:
    """Check each URL sequentially and return all results.

    When ``timeout`` is given, a link that does not finish in time is recorded as
    ``timeout`` and the remaining links are still checked.
    """
    results: List[CheckResult] = []
    for raw in urls:
        url = raw.strip()
        if not url or url.startswith("#"):
            continue
        results.append(check_url_with_timeout(url, timeout))
    return results
