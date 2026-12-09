"""Core URL checking logic."""

import socket
import threading
from dataclasses import dataclass
from typing import Iterable, List, Optional
from urllib import error, parse, request

# socket.timeout is an alias of TimeoutError on modern Python; keep both so a
# timeout raised by any socket layer is recognised.
_TIMEOUT_ERRORS = (socket.timeout, TimeoutError)


@dataclass
class CheckResult:
    url: str
    status: str  # "ok", "broken", "skipped", "timeout"
    detail: str = ""


def check_url(url: str, timeout: Optional[float] = None) -> CheckResult:
    """Check a single URL and classify it as ok, broken, skipped, or timeout.

    ``timeout`` is a hard per-link deadline in seconds. It is enforced twice:
    as the socket timeout (so connect/read stalls abort promptly) and as a
    wall-clock join (so a server trickling bytes cannot stretch one link past
    the deadline). When the deadline is hit the check is abandoned and
    reported as ``timeout`` instead of hanging the batch.
    """
    parsed = parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return CheckResult(url=url, status="skipped", detail=f"unsupported scheme: {parsed.scheme or 'none'}")
    if timeout is None:
        return _probe(url)

    outcome: List[CheckResult] = []

    def run() -> None:
        try:
            outcome.append(_probe(url, timeout))
        except Exception as exc:  # never let one link abort the batch
            outcome.append(CheckResult(url=url, status="broken", detail=str(exc)))

    worker = threading.Thread(target=run, name="linkcheck-probe", daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        return CheckResult(url=url, status="timeout", detail=_timeout_detail(timeout))
    return outcome[0]


def _probe(url: str, timeout: Optional[float] = None) -> CheckResult:
    req = request.Request(url, method="HEAD")
    kwargs = {} if timeout is None else {"timeout": timeout}
    try:
        with request.urlopen(req, **kwargs) as resp:
            code = getattr(resp, "status", 200)
            if 200 <= code < 400:
                return CheckResult(url=url, status="ok", detail=f"HTTP {code}")
            return CheckResult(url=url, status="broken", detail=f"HTTP {code}")
    except error.HTTPError as exc:
        return CheckResult(url=url, status="broken", detail=f"HTTP {exc.code}")
    except error.URLError as exc:
        if isinstance(exc.reason, _TIMEOUT_ERRORS):
            return CheckResult(url=url, status="timeout", detail=_timeout_detail(timeout))
        return CheckResult(url=url, status="broken", detail=str(exc.reason))
    except _TIMEOUT_ERRORS:
        return CheckResult(url=url, status="timeout", detail=_timeout_detail(timeout))


def _timeout_detail(timeout: Optional[float]) -> str:
    if timeout is None:
        return "connection timed out"
    return f"no response within {timeout:g}s"


def check_all(urls: Iterable[str], timeout: Optional[float] = None) -> List[CheckResult]:
    """Check each URL sequentially and return all results.

    A link that exceeds ``timeout`` is recorded as ``timeout``; the batch then
    carries on with the remaining links.
    """
    results: List[CheckResult] = []
    for raw in urls:
        url = raw.strip()
        if not url or url.startswith("#"):
            continue
        results.append(check_url(url, timeout=timeout))
    return results
