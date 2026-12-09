"""CLI entrypoint for linkcheck."""

import argparse
import math
import sys
from pathlib import Path
from typing import List, Optional

from linkcheck.checker import check_all
from linkcheck.reporter import exit_code, format_report, summarize


def positive_seconds(text: str) -> float:
    """argparse type for a strictly positive, finite number of seconds."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError(f"must be a positive number of seconds, got {text!r}")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Batch-check HTTP/HTTPS links.")
    parser.add_argument("urls", nargs="*", help="URLs to check")
    parser.add_argument("--file", dest="url_file", help="Path to file containing one URL per line")
    parser.add_argument(
        "--timeout",
        type=positive_seconds,
        default=None,
        metavar="SECONDS",
        help="give each link at most SECONDS seconds; on expiry mark it 'timeout' and continue "
        "with the remaining links (default: wait indefinitely)",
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
