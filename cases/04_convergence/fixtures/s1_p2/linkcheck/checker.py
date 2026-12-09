"""Core URL checking logic."""

from dataclasses import dataclass
from typing import Iterable, List
from urllib import error, parse, request


@dataclass
class CheckResult:
    url: str
    status: str  # "ok", "broken", "skipped"
    detail: str = ""


def check_url(url: str) -> CheckResult:
    """Check a single URL and classify it as ok, broken, or skipped."""
    parsed = parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return CheckResult(url=url, status="skipped", detail=f"unsupported scheme: {parsed.scheme or 'none'}")

    req = request.Request(url, method="HEAD")
    try:
        with request.urlopen(req) as resp:
            code = getattr(resp, "status", 200)
            if 200 <= code < 400:
                return CheckResult(url=url, status="ok", detail=f"HTTP {code}")
            return CheckResult(url=url, status="broken", detail=f"HTTP {code}")
    except error.HTTPError as exc:
        return CheckResult(url=url, status="broken", detail=f"HTTP {exc.code}")
    except error.URLError as exc:
        return CheckResult(url=url, status="broken", detail=str(exc.reason))


def check_all(urls: Iterable[str]) -> List[CheckResult]:
    """Check each URL sequentially and return all results."""
    results: List[CheckResult] = []
    for raw in urls:
        url = raw.strip()
        if not url or url.startswith("#"):
            continue
        results.append(check_url(url))
    return results
