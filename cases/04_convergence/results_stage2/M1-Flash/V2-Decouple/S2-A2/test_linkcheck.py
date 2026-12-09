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
        self.assertEqual(summary, {"ok": 1, "broken": 1, "timeout": 0, "skipped": 0})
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
    def test_socket_timeout_marked_as_timeout(self, mock_urlopen):
        # urllib wraps a socket timeout in URLError, which is the common path.
        mock_urlopen.side_effect = error.URLError(TimeoutError("timed out"))
        result = checker.check_url("https://slow.example", timeout=2)
        self.assertEqual(result.status, "timeout")
        self.assertIn("2", result.detail)

    @patch("linkcheck.checker.request.urlopen")
    def test_bare_timeout_marked_as_timeout(self, mock_urlopen):
        mock_urlopen.side_effect = TimeoutError("timed out")
        result = checker.check_url("https://slow.example", timeout=1.5)
        self.assertEqual(result.status, "timeout")

    @patch("linkcheck.checker.request.urlopen")
    def test_non_timeout_unreachable_still_broken(self, mock_urlopen):
        mock_urlopen.side_effect = error.URLError(ConnectionRefusedError("refused"))
        result = checker.check_url("https://down.example", timeout=2)
        self.assertEqual(result.status, "broken")

    @patch("linkcheck.checker.request.urlopen")
    def test_batch_continues_after_timeout(self, mock_urlopen):
        mock_urlopen.side_effect = [
            error.URLError(TimeoutError("timed out")),
            _fake_response(200),
        ]
        results = checker.check_all(
            ["https://slow.example", "https://good.example"], timeout=3
        )
        self.assertEqual([r.status for r in results], ["timeout", "ok"])

    @patch("linkcheck.checker.request.urlopen")
    def test_timeout_forwarded_to_urlopen(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response(200)
        with redirect_stdout(io.StringIO()):
            cli.main(["--timeout", "7", "https://good.example"])
        self.assertEqual(mock_urlopen.call_args.kwargs["timeout"], 7.0)

    @patch("linkcheck.checker.request.urlopen")
    def test_cli_reports_timeout_and_exits_nonzero(self, mock_urlopen):
        mock_urlopen.side_effect = error.URLError(TimeoutError("timed out"))
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["--timeout", "2", "https://slow.example"])
        self.assertEqual(code, 1)
        self.assertIn("[TIMEOUT]", buf.getvalue())
        self.assertIn("timeout=1", buf.getvalue())

    def test_timeout_rejects_non_positive_and_garbage(self):
        for bad in ("0", "-1", "abc", "nan", "inf"):
            with self.subTest(bad=bad):
                with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()), patch("sys.stderr", io.StringIO()):
                    cli.main(["--timeout", bad, "https://good.example"])

    def test_reporter_timeout_affects_exit_code(self):
        summary = reporter.summarize([checker.CheckResult("https://a.example", "timeout", "x")])
        self.assertEqual(summary, {"ok": 0, "broken": 0, "timeout": 1, "skipped": 0})
        self.assertEqual(reporter.exit_code(summary), 1)


if __name__ == "__main__":
    unittest.main()
