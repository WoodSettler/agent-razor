"""Core URL checking logic."""

import socket
import threading
from dataclasses import dataclass
from typing import Iterable, List, Optional
from urllib import error, parse, request

# socket.timeout is an alias of TimeoutError on modern Python, but both are kept
# so the code also works on interpreters where they still differ.
_TIMEOUT_ERRORS = (TimeoutError, socket.timeout)


@dataclass
class CheckResult:
    url: str
    status: str  # "ok", "broken", "timeout", "skipped"
    detail: str = ""


def _format_seconds(seconds: float) -> str:
    return f"{seconds:g}s"


def _is_timeout_error(exc: object) -> bool:
    if isinstance(exc, _TIMEOUT_ERRORS):
        return True
    return "timed out" in str(exc).lower()


def _probe(url: str, timeout: Optional[float]) -> CheckResult:
    """Perform the actual request for a single URL."""
    parsed = parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return CheckResult(url=url, status="skipped", detail=f"unsupported scheme: {parsed.scheme or 'none'}")

    req = request.Request(url, method="HEAD")
    limit = "" if timeout is None else f" after {_format_seconds(timeout)}"
    try:
        if timeout is None:
            resp_ctx = request.urlopen(req)
        else:
            # Cooperative layer: the socket itself gives up after `timeout` seconds.
            resp_ctx = request.urlopen(req, timeout=timeout)
        with resp_ctx as resp:
            code = getattr(resp, "status", 200)
            if 200 <= code < 400:
                return CheckResult(url=url, status="ok", detail=f"HTTP {code}")
            return CheckResult(url=url, status="broken", detail=f"HTTP {code}")
    except error.HTTPError as exc:
        return CheckResult(url=url, status="broken", detail=f"HTTP {exc.code}")
    except error.URLError as exc:
        if _is_timeout_error(exc.reason):
            return CheckResult(url=url, status="timeout", detail=f"request timed out{limit}")
        return CheckResult(url=url, status="broken", detail=str(exc.reason))
    except _TIMEOUT_ERRORS:
        return CheckResult(url=url, status="timeout", detail=f"request timed out{limit}")


def check_url(url: str, timeout: Optional[float] = None) -> CheckResult:
    """Check a single URL and classify it as ok, broken, timeout, or skipped.

    ``timeout`` is a wall-clock budget in seconds. The socket timeout passed to
    ``urlopen`` cannot cover a link that blocks elsewhere (DNS resolution, a
    proxy, a stalled response), so the probe also runs on a daemon thread that
    is abandoned once the budget is exhausted. Abandoning it lets the batch move
    on to the next URL instead of hanging on this one.
    """
    if timeout is None:
        return _probe(url, None)
    if timeout <= 0:
        raise ValueError("timeout must be greater than 0 seconds")

    outcome: dict = {}
    finished = threading.Event()

    def worker() -> None:
        try:
            outcome["result"] = _probe(url, timeout)
        except BaseException as exc:  # re-raised in the calling thread below
            outcome["error"] = exc
        finally:
            finished.set()

    thread = threading.Thread(target=worker, name="linkcheck-probe", daemon=True)
    thread.start()
    if not finished.wait(timeout):
        return CheckResult(
            url=url,
            status="timeout",
            detail=f"cancelled after {_format_seconds(timeout)}",
        )
    if "error" in outcome:
        raise outcome["error"]
    return outcome["result"]


def check_all(urls: Iterable[str], timeout: Optional[float] = None) -> List[CheckResult]:
    """Check each URL sequentially and return all results.

    A URL that exceeds ``timeout`` is recorded as ``timeout`` and the remaining
    URLs are still checked.
    """
    results: List[CheckResult] = []
    for raw in urls:
        url = raw.strip()
        if not url or url.startswith("#"):
            continue
        results.append(check_url(url, timeout=timeout))
    return results
