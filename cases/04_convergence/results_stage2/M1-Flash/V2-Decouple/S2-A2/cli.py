"""CLI entrypoint for linkcheck."""

import argparse
import math
import sys
from pathlib import Path
from typing import List, Optional

from linkcheck.checker import check_all
from linkcheck.reporter import exit_code, format_report, summarize


def positive_seconds(value: str) -> float:
    """argparse type for a finite, strictly positive duration in seconds."""
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid timeout: {value!r}")
    if not 0 < seconds < math.inf:  # also rejects nan/inf, which break settimeout()
        raise argparse.ArgumentTypeError("timeout must be a positive number of seconds")
    return seconds


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Batch-check HTTP/HTTPS links.")
    parser.add_argument("urls", nargs="*", help="URLs to check")
    parser.add_argument("--file", dest="url_file", help="Path to file containing one URL per line")
    parser.add_argument(
        "--timeout",
        type=positive_seconds,
        default=None,
        metavar="SECONDS",
        help="Abort a check that makes no progress for SECONDS and mark it as timeout (default: wait forever)",
    )
    return parser


def load_urls(args: argparse.Namespace) -> List[str]:
    urls = list(args.urls)
    if args.url_file:
        content = Path(args.url_file).read_text(encoding="utf-8")
        urls.extend(content.splitlines())
    return urls


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    urls = load_urls(args)
    if not urls:
        parser.error("Provide at least one URL or --file.")
    results = check_all(urls, timeout=args.timeout)
    summary = summarize(results)
    print(format_report(results, summary))
    return exit_code(summary)


if __name__ == "__main__":
    sys.exit(main())
