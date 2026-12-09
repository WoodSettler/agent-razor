"""Unit tests for linkcheck."""

import io
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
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
            checker.CheckResult("https://c.example", "timeout", "no response within 3s"),
        ]
        summary = reporter.summarize(results)
        self.assertEqual(summary, {"ok": 1, "broken": 1, "skipped": 0, "timeout": 1})
        self.assertEqual(reporter.exit_code(summary), 1)
        self.assertEqual(reporter.exit_code({"ok": 2, "broken": 0, "skipped": 0, "timeout": 0}), 0)

    @patch("linkcheck.checker.request.urlopen")
    def test_socket_timeout_is_reported_as_timeout(self, mock_urlopen):
        mock_urlopen.side_effect = [TimeoutError("timed out"), error.URLError(TimeoutError("timed out"))]
        results = checker.check_all(["https://a.example", "https://b.example"], timeout=2)
        self.assertEqual([r.status for r in results], ["timeout", "timeout"])
        self.assertIn("2s", results[0].detail)

    @patch("linkcheck.checker.request.urlopen")
    def test_hung_link_times_out_and_batch_continues(self, mock_urlopen):
        release = threading.Event()
        calls = []

        def fake_urlopen(*args, **kwargs):
            calls.append(kwargs.get("timeout"))
            if len(calls) == 1:
                release.wait(5)  # stuck far longer than the deadline
            return _fake_response(200)

        mock_urlopen.side_effect = fake_urlopen
        try:
            started = time.monotonic()
            results = checker.check_all(["https://hung.example", "https://ok.example"], timeout=0.2)
            elapsed = time.monotonic() - started
        finally:
            release.set()

        self.assertEqual([r.status for r in results], ["timeout", "ok"])
        self.assertLess(elapsed, 3)
        self.assertEqual(calls, [0.2, 0.2])  # deadline handed to the socket as well

    @patch("linkcheck.checker.request.urlopen")
    def test_cli_returns_zero_when_all_ok(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response(200)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["https://good.example"])
        self.assertEqual(code, 0)
        self.assertIn("ok=1", buf.getvalue())

    @patch("linkcheck.checker.request.urlopen")
    def test_cli_timeout_flag_marks_link_and_returns_failure(self, mock_urlopen):
        release = threading.Event()
        calls = []

        def fake_urlopen(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                release.wait(5)  # only the first link hangs
            return _fake_response(200)

        mock_urlopen.side_effect = fake_urlopen
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                code = cli.main(["--timeout", "0.2", "https://hung.example", "https://ok.example"])
        finally:
            release.set()

        output = buf.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("[TIMEOUT] https://hung.example", output)
        self.assertIn("[OK] https://ok.example", output)
        self.assertIn("timeout=1", output)

    def test_cli_rejects_bad_timeout(self):
        for value in ("0", "-3", "abc", "inf"):
            with self.subTest(value=value):
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    cli.main(["--timeout", value, "https://good.example"])


if __name__ == "__main__":
    unittest.main()
