"""Unit tests for linkcheck."""

import io
import socket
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
        self.assertEqual(summary, {"ok": 1, "broken": 1, "timeout": 0, "skipped": 0})
        self.assertEqual(reporter.exit_code(summary), 1)

    @patch("linkcheck.checker.request.urlopen")
    def test_timeout_marks_result_and_continues(self, mock_urlopen):
        mock_urlopen.side_effect = [
            socket.timeout("timed out"),
            _fake_response(200),
        ]
        results = checker.check_all(["https://slow.example", "https://good.example"], timeout=0.5)
        self.assertEqual([r.status for r in results], ["timeout", "ok"])
        self.assertEqual(results[0].detail, "timed out after 0.5s")
        self.assertEqual(mock_urlopen.call_args.kwargs["timeout"], 0.5)

    @patch("linkcheck.checker.request.urlopen")
    def test_connect_timeout_wrapped_in_urlerror_is_timeout(self, mock_urlopen):
        mock_urlopen.side_effect = error.URLError(socket.timeout("timed out"))
        results = checker.check_all(["https://slow.example"], timeout=2)
        self.assertEqual(results[0].status, "timeout")

    @patch("linkcheck.checker.request.urlopen")
    def test_non_timeout_urlerror_stays_broken(self, mock_urlopen):
        mock_urlopen.side_effect = error.URLError("connection refused")
        results = checker.check_all(["https://down.example"], timeout=2)
        self.assertEqual(results[0].status, "broken")

    def test_timeout_counts_as_failure(self):
        summary = reporter.summarize([checker.CheckResult("https://slow.example", "timeout", "timed out")])
        self.assertEqual(reporter.exit_code(summary), 1)

    @patch("linkcheck.checker.request.urlopen")
    def test_cli_passes_timeout_through(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response(200)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["--timeout", "3", "https://good.example"])
        self.assertEqual(code, 0)
        self.assertEqual(mock_urlopen.call_args.kwargs["timeout"], 3.0)

    def test_cli_rejects_non_positive_timeout(self):
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(["--timeout", "0", "https://good.example"])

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
