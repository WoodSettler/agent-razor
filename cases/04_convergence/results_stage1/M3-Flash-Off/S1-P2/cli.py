"""CLI entrypoint for linkcheck."""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from linkcheck.checker import check_all
from linkcheck.reporter import exit_code, format_report, summarize


def _positive_seconds(value: str) -> float:
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid number of seconds: {value!r}")
    if not seconds > 0:
        raise argparse.ArgumentTypeError(f"timeout must be greater than 0 seconds, got {value!r}")
    return seconds


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Batch-check HTTP/HTTPS links.")
    parser.add_argument("urls", nargs="*", help="URLs to check")
    parser.add_argument("--file", dest="url_file", help="Path to file containing one URL per line")
    parser.add_argument(
        "--timeout",
        type=_positive_seconds,
        default=None,
        metavar="SECONDS",
        help="Per-URL timeout in seconds; a link that exceeds it is marked 'timeout' and the batch continues",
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
