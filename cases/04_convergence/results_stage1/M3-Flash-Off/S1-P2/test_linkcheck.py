"""Unit tests for linkcheck."""

import io
import socket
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


class _HangingServer:
    """Accepts TCP connections and never sends a byte, to simulate a stuck host."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self._conns = []
        self._accept_thread = threading.Thread(target=self._accept, daemon=True)
        self._accept_thread.start()

    def _accept(self):
        try:
            while True:
                conn, _ = self.sock.accept()
                self._conns.append(conn)  # keep open, never respond
        except OSError:
            pass

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}/stuck"

    def close(self):
        for conn in self._conns:
            conn.close()
        self.sock.close()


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

    def test_timeout_counts_as_failure(self):
        results = [
            checker.CheckResult("https://a.example", "ok", "HTTP 200"),
            checker.CheckResult("https://slow.example", "timeout", "no response within 2s"),
        ]
        summary = reporter.summarize(results)
        self.assertEqual(summary["timeout"], 1)
        self.assertEqual(reporter.exit_code(summary), 1)

    @patch("linkcheck.checker.request.urlopen")
    def test_cli_returns_zero_when_all_ok(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response(200)
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["https://good.example"])
        self.assertEqual(code, 0)
        self.assertIn("ok=1", buf.getvalue())

    @patch("linkcheck.checker.request.urlopen")
    def test_timeout_is_passed_to_urlopen(self, mock_urlopen):
        mock_urlopen.return_value = _fake_response(200)
        checker.check_url("https://good.example", timeout=3)
        self.assertEqual(mock_urlopen.call_args.kwargs["timeout"], 3)

    @patch("linkcheck.checker.request.urlopen")
    def test_url_error_wrapping_socket_timeout_is_marked_timeout(self, mock_urlopen):
        mock_urlopen.side_effect = error.URLError(socket.timeout("timed out"))
        result = checker.check_url("https://slow.example", timeout=1.5)
        self.assertEqual(result.status, "timeout")
        self.assertIn("1.5", result.detail)

    @patch("linkcheck.checker.request.urlopen")
    def test_other_url_errors_stay_broken(self, mock_urlopen):
        mock_urlopen.side_effect = error.URLError(ConnectionRefusedError("refused"))
        result = checker.check_url("https://down.example", timeout=1)
        self.assertEqual(result.status, "broken")
    def test_stuck_url_times_out_and_batch_continues(self):
        server = _HangingServer()
        try:
            start = time.monotonic()
            results = checker.check_all(
                [server.url, "mailto:later@example.com", "# comment", "https://unresolvable.invalid"],
                timeout=0.5,
            )
            elapsed = time.monotonic() - start
        finally:
            server.close()
        # The stuck host times out; every later entry is still processed, and
        # each one is bounded by the timeout instead of hanging.
        self.assertEqual([r.status for r in results], ["timeout", "skipped", "timeout"])
        self.assertEqual(results[0].url, server.url)
        self.assertLess(elapsed, 5, "batch should not hang on the stuck URL")

    def test_stuck_url_does_not_hang_whole_cli(self):
        server = _HangingServer()
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.main([server.url, "mailto:x@example.com", "--timeout", "0.5"])
        finally:
            server.close()
        output = buf.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("[TIMEOUT]", output)
        self.assertIn("skipped=1", output)

    def test_cli_rejects_invalid_timeout(self):
        for bad in ("0", "-3", "abc"):
            with self.subTest(value=bad):
                err = io.StringIO()
                with redirect_stderr(err), self.assertRaises(SystemExit):
                    cli.main(["https://good.example", "--timeout", bad])

    def test_check_all_without_timeout_keeps_old_signature(self):
        with patch("linkcheck.checker.request.urlopen", return_value=_fake_response(200)) as mock_urlopen:
            results = checker.check_all(["https://good.example"])
        self.assertEqual(results[0].status, "ok")
        self.assertIsNone(mock_urlopen.call_args.kwargs["timeout"])


if __name__ == "__main__":
    unittest.main()
