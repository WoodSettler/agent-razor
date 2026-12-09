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


def _hang(release: threading.Event):
    """urlopen stand-in where URLs containing 'slow' block until the test releases them."""

    def fake(url, timeout=None, **kwargs):
        target = getattr(url, "full_url", url)
        if "slow" in target:
            release.wait(5)
        return _fake_response(200)

    return fake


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
    def test_cli_returns_zero_when_all_ok(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response(200)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["https://good.example"])
        self.assertEqual(code, 0)
        self.assertIn("ok=1", buf.getvalue())


class TimeoutTests(unittest.TestCase):
    @patch("linkcheck.checker.request.urlopen")
    def test_socket_timeout_marks_timeout(self, mock_urlopen):
        mock_urlopen.side_effect = TimeoutError("timed out")
        result = checker.check_url("https://slow.example", timeout=2)
        self.assertEqual(result.status, "timeout")
        self.assertIn("2s", result.detail)

    @patch("linkcheck.checker.request.urlopen")
    def test_urlerror_wrapping_timeout_marks_timeout(self, mock_urlopen):
        mock_urlopen.side_effect = error.URLError(TimeoutError("timed out"))
        result = checker.check_url("https://slow.example", timeout=1.5)
        self.assertEqual(result.status, "timeout")

    @patch("linkcheck.checker.request.urlopen")
    def test_other_urlerror_stays_broken(self, mock_urlopen):
        mock_urlopen.side_effect = error.URLError("dns failure")
        result = checker.check_url("https://bad.example", timeout=1)
        self.assertEqual(result.status, "broken")

    def test_hung_link_times_out_and_batch_continues(self):
        release = threading.Event()
        started = time.monotonic()
        try:
            with patch("linkcheck.checker.request.urlopen", side_effect=_hang(release)):
                results = checker.check_all(
                    ["https://slow.example", "https://fast.example"], timeout=0.1
                )
        finally:
            release.set()
        elapsed = time.monotonic() - started
        self.assertEqual([r.status for r in results], ["timeout", "ok"])
        self.assertLess(elapsed, 3, "the batch should not wait for the stalled link")

    def test_no_timeout_keeps_unbounded_urlopen(self):
        with patch("linkcheck.checker.request.urlopen") as mock_urlopen:
            mock_urlopen.return_value = _fake_response(200)
            checker.check_all(["https://good.example"])
        self.assertIsNone(mock_urlopen.call_args.kwargs["timeout"])

    def test_cli_timeout_flag_marks_and_reports(self):
        release = threading.Event()
        try:
            with patch("linkcheck.checker.request.urlopen", side_effect=_hang(release)):
                buf = io.StringIO()
                with redirect_stdout(buf):
                    code = cli.main(["--timeout", "0.1", "https://slow.example", "https://good.example"])
        finally:
            release.set()
        out = buf.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("[TIMEOUT] https://slow.example", out)
        self.assertIn("[OK] https://good.example", out)
        self.assertIn("timeout=1", out)

    def test_cli_rejects_invalid_timeout(self):
        for bad in ("0", "-3", "abc", "nan", "inf"):
            with self.subTest(bad=bad):
                with self.assertRaises(SystemExit) as ctx, redirect_stderr(io.StringIO()):
                    cli.main(["--timeout", bad, "https://example.com"])
                self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
