"""When no page could be read at all, fetch_page must say so plainly.

A dropped connection, a timeout or a certificate failure returns nothing to
measure. The result must not keep the optimistic default
(has_ssr_content=True) and must carry a plain warning, so an audit cannot
report content findings for a page nobody read.

Run with:  python -m unittest tests.test_fetch_page_no_page_read
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import requests  # noqa: E402

import fetch_page as fp  # noqa: E402

REAL_HTML = (
    "<html><head><title>Example Bakery</title></head><body><main>"
    + "<p>" + " ".join(["bread"] * 300) + "</p>"
    + "</main></body></html>"
)


def _resp(html, status=200):
    r = MagicMock()
    r.status_code = status
    r.text = html
    r.content = html.encode("utf-8")
    r.headers = {"Content-Type": "text/html"}
    r.history = []
    r.url = "https://example.com/"
    return r


class TestNoPageRead(unittest.TestCase):
    def _assert_nothing_measured(self, result, expected_error_fragment):
        self.assertIsNone(
            result["has_ssr_content"],
            "has_ssr_content must be None when no page was read, not the optimistic default",
        )
        self.assertFalse(result["content_measured"])
        self.assertIsInstance(result["warning"], str)
        self.assertIn("no page was read", result["warning"].lower())
        self.assertTrue(
            any(expected_error_fragment in e for e in result["errors"]),
            "the original error line must still be reported: %r" % result["errors"],
        )
        self.assertEqual(result["word_count"], 0)

    def test_connection_error(self):
        with patch("fetch_page.requests.get",
                   side_effect=requests.exceptions.ConnectionError("refused")):
            result = fp.fetch_page("https://example.com/")
        self._assert_nothing_measured(result, "Connection error")

    def test_certificate_error(self):
        # requests raises SSLError (a ConnectionError) for a bad certificate.
        with patch("fetch_page.requests.get",
                   side_effect=requests.exceptions.SSLError("hostname mismatch")):
            result = fp.fetch_page("https://example.com/")
        self._assert_nothing_measured(result, "Connection error")

    def test_timeout(self):
        with patch("fetch_page.requests.get",
                   side_effect=requests.exceptions.Timeout("slow")):
            result = fp.fetch_page("https://example.com/")
        self._assert_nothing_measured(result, "Timeout")

    def test_unexpected_error_before_any_page(self):
        with patch("fetch_page.requests.get", side_effect=ValueError("boom")):
            result = fp.fetch_page("https://example.com/")
        self._assert_nothing_measured(result, "Unexpected error")

    def test_unsupported_scheme(self):
        result = fp.fetch_page("ftp://example.com/file")
        self._assert_nothing_measured(result, "Unsupported URL scheme")

    def test_control_a_real_page_is_still_measured(self):
        # The fix must not blank out a page that WAS read.
        with patch("fetch_page.requests.get", return_value=_resp(REAL_HTML)):
            result = fp.fetch_page("https://example.com/")
        self.assertTrue(result["content_measured"])
        self.assertIs(result["has_ssr_content"], True)
        self.assertIsNone(result["warning"])
        self.assertGreater(result["word_count"], 200)


if __name__ == "__main__":
    unittest.main()
