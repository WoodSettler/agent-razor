"""Unit tests for linkcheck."""

import io
import socket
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


def _urlopen_router(stuck_url: str, delay: float):
    """Fake urlopen: hangs on ``stuck_url``, answers everything else with 200."""

    def _dispatch(req, timeout=None):
        if getattr(req, "full_url", req) == stuck_url:
            time.sleep(delay)
        return _fake_response(200)

    return _dispatch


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
            checker.CheckResult("https://slow.example", "timeout", "cancelled after 1s"),
        ]
        summary = reporter.summarize(results)
        self.assertEqual(summary, {"ok": 1, "broken": 1, "timeout": 1, "skipped": 0})
        self.assertEqual(reporter.exit_code(summary), 1)

    @patch("linkcheck.checker.request.urlopen")
    def test_cli_returns_zero_when_all_ok(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response(200)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["https://good.example"])
        self.assertEqual(code, 0)
        self.assertIn("ok=1", buf.getvalue())


class TimeoutTests(unittest.TestCase):
    @patch("linkcheck.checker.request.urlopen")
    def test_stuck_link_is_marked_timeout_and_batch_continues(self, mock_urlopen):
        mock_urlopen.side_effect = _urlopen_router("https://stuck.example", delay=0.6)
        started = time.monotonic()
        results = checker.check_all(
            ["https://stuck.example", "https://good.example"], timeout=0.1
        )
        elapsed = time.monotonic() - started

        self.assertEqual([r.status for r in results], ["timeout", "ok"])
        self.assertEqual(results[1].url, "https://good.example")
        self.assertIn("0.1s", results[0].detail)
        # The stuck probe must be abandoned, not awaited to completion.
        self.assertLess(elapsed, 0.5)

    @patch("linkcheck.checker.request.urlopen")
    def test_socket_timeout_maps_to_timeout_status(self, mock_urlopen):
        mock_urlopen.side_effect = TimeoutError("timed out")
        result = checker.check_url("https://slow.example", timeout=5)
        self.assertEqual(result.status, "timeout")
        self.assertIn("timed out", result.detail)

    @patch("linkcheck.checker.request.urlopen")
    def test_wrapped_socket_timeout_maps_to_timeout_status(self, mock_urlopen):
        mock_urlopen.side_effect = error.URLError(socket.timeout("timed out"))
        result = checker.check_url("https://slow.example", timeout=5)
        self.assertEqual(result.status, "timeout")

    @patch("linkcheck.checker.request.urlopen")
    def test_timeout_is_passed_to_urlopen(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response(200)
        checker.check_url("https://good.example", timeout=2.5)
        _, kwargs = mock_urlopen.call_args
        self.assertEqual(kwargs.get("timeout"), 2.5)

    @patch("linkcheck.checker.request.urlopen")
    def test_no_timeout_keeps_original_call_shape(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response(200)
        checker.check_url("https://good.example")
        _, kwargs = mock_urlopen.call_args
        self.assertNotIn("timeout", kwargs)

    def test_rejects_non_positive_timeout(self):
        for bad in (0, -1.5):
            with self.assertRaises(ValueError):
                checker.check_url("https://good.example", timeout=bad)

    @patch("linkcheck.checker.request.urlopen")
    def test_cli_timeout_flag_marks_and_reports(self, mock_urlopen):
        mock_urlopen.side_effect = _urlopen_router("https://stuck.example", delay=0.6)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["--timeout", "0.1", "https://stuck.example"])
        output = buf.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("[TIMEOUT] https://stuck.example", output)
        self.assertIn("timeout=1", output)

    @patch("linkcheck.checker.request.urlopen")
    def test_cli_keeps_checking_after_one_timeout(self, mock_urlopen):
        mock_urlopen.side_effect = _urlopen_router("https://stuck.example", delay=0.6)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(
                ["--timeout", "0.1", "https://stuck.example", "https://good.example"]
            )
        output = buf.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("[OK] https://good.example", output)
        self.assertIn("total=2", output)

    def test_cli_rejects_invalid_timeout(self):
        for value in ("0", "-3", "abc", "nan", "inf"):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                cli.main(["--timeout", value, "https://example.com"])


if __name__ == "__main__":
    unittest.main()
