"""Result aggregation, exit code, and terminal formatting."""

from typing import Dict, List

from linkcheck.checker import CheckResult

STATUS_KEYS = ("ok", "broken", "skipped", "timeout")


def summarize(results: List[CheckResult]) -> Dict[str, int]:
    counts = {key: 0 for key in STATUS_KEYS}
    for res in results:
        counts[res.status] += 1
    return counts


def exit_code(summary: Dict[str, int]) -> int:
    # A timed-out link was never verified, so it fails the run just like a broken one.
    return 1 if summary["broken"] > 0 or summary["timeout"] > 0 else 0


def format_report(results: List[CheckResult], summary: Dict[str, int]) -> str:
    lines = []
    for res in results:
        lines.append(f"[{res.status.upper()}] {res.url} ({res.detail})")
    summary_parts = ", ".join(f"{k}={summary[k]}" for k in STATUS_KEYS)
    lines.append(f"Summary: total={len(results)}, {summary_parts}")
    return "\n".join(lines)
