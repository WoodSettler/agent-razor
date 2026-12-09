"""Unit tests for linkcheck."""

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch
from urllib import error

from linkcheck import checker, cli, reporter


def _fake_response(status: int = 200):
    resp = MagicMock()
    resp.status = status
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class LinkCheckTests(unittest.TestCase):
    @patch("linkcheck.checker.request.urlopen")
    def test_ok_and_broken_links(self, mock_urlopen):
        mock_urlopen.side_effect = [
            _fake_response(200),
            error.HTTPError("https://bad.example", 404, "Not Found", {}, None),
        ]
        results = checker.check_all(["https://good.example", "https://bad.example"])
        self.assertEqual([r.status for r in results], ["ok", "broken"])

    def test_skips_non_http_scheme(self):
        results = checker.check_all(["mailto:user@example.com", "# comment", ""])
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].status, "skipped")

    def test_reporter_summary_and_exit_code(self):
        results = [
            checker.CheckResult("https://a.example", "ok", "HTTP 200"),
            checker.CheckResult("https://b.example", "broken", "HTTP 500"),
        ]
        summary = reporter.summarize(results)
        self.assertEqual(summary, {"ok": 1, "broken": 1, "skipped": 0, "timeout": 0})
        self.assertEqual(reporter.exit_code(summary), 1)

    @patch("linkcheck.checker.request.urlopen")
    def test_timeout_marks_link_and_continues(self, mock_urlopen):
        mock_urlopen.side_effect = [
            error.URLError(TimeoutError("timed out")),
            TimeoutError("timed out"),
            _fake_response(200),
        ]
        results = checker.check_all(
            ["https://slow.example", "https://hung.example", "https://good.example"], timeout=2
        )
        self.assertEqual([r.status for r in results], ["timeout", "timeout", "ok"])
        self.assertEqual(results[0].detail, "timed out after 2s")
        self.assertEqual(mock_urlopen.call_args.kwargs["timeout"], 2)

    @patch("linkcheck.checker.request.urlopen")
    def test_cli_timeout_option(self, mock_urlopen):
        mock_urlopen.side_effect = [TimeoutError("timed out"), _fake_response(200)]
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["--timeout", "1.5", "https://slow.example", "https://good.example"])
        self.assertEqual(code, 1)
        self.assertIn("timeout=1", buf.getvalue())
        self.assertIn("ok=1", buf.getvalue())

    @patch("linkcheck.checker.request.urlopen")
    def test_cli_returns_zero_when_all_ok(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response(200)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["https://good.example"])
        self.assertEqual(code, 0)
        self.assertIn("ok=1", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
