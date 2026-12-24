"""
Tests for firewall "bot challenge" handling in fetch_page.py.

Many sites sit behind a firewall that answers an automated fetch with a
"checking your browser" interstitial instead of the real page. That page
usually carries HTTP 403/503, a `cf-mitigated` header, the words
"Just a moment", almost no text and a `noindex,nofollow` robots tag. If the
audit grades that page, it reports the real site as noindex, thin and broken.

These tests make no network calls: requests.get is always mocked.
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import fetch_page as fp  # noqa: E402


CHALLENGE_HTML = """<!DOCTYPE html>
<html lang="en-US"><head><title>Just a moment...</title>
<meta name="robots" content="noindex,nofollow">
<meta http-equiv="refresh" content="390">
</head><body><div class="main-wrapper"><h1>Just a moment...</h1>
<p>Checking your browser before accessing the site.</p></div>
<script>window._cf_chl_opt = {cType: 'managed'};</script>
</body></html>"""

REAL_PARAGRAPH = (
    "Our clinic offers general and cosmetic care for families across the "
    "region, with evening appointments, same week scheduling, and a friendly "
    "team that explains every option before any work begins. "
)

REAL_HTML = """<!DOCTYPE html>
<html><head><title>Example Clinic | Home</title>
<meta name="description" content="Example clinic home page">
<meta name="robots" content="index,follow">
</head><body><main><h1>Welcome to Example Clinic</h1>
<p>{body}</p></main></body></html>""".format(body=REAL_PARAGRAPH * 8)

LONG_ARTICLE_WITH_PHRASE = """<!DOCTYPE html>
<html><head><title>How to wait well</title></head><body><article>
<h1>Waiting rooms</h1>
<p>{body} When the receptionist says just a moment, she means it, and the
wait is short. {body}</p></article></body></html>""".format(body=REAL_PARAGRAPH * 6)

BODY_ONLY_NOINDEX_HTML = """<!DOCTYPE html>
<html><head><title>Example</title>
<meta name="robots" content="index,follow">
</head><body><p>{body}</p>
<div class="third-party-form"><meta name="robots" content="noindex"></div>
</body></html>""".format(body=REAL_PARAGRAPH * 4)

HEAD_NOINDEX_HTML = """<!DOCTYPE html>
<html><head><title>Example</title>
<meta name="robots" content="noindex">
</head><body><p>{body}</p></body></html>""".format(body=REAL_PARAGRAPH * 4)


def _resp(html, status=200, headers=None):
    r = MagicMock()
    r.status_code = status
    r.text = html
    r.history = []
    r.headers = headers or {}
    r.url = "https://example.com/"
    return r


def _challenge_resp():
    return _resp(CHALLENGE_HTML, status=403, headers={"cf-mitigated": "challenge"})


def _ua_of(call):
    return call.kwargs["headers"]["User-Agent"]


# ---------------------------------------------------------------------------
# looks_like_bot_challenge
# ---------------------------------------------------------------------------

class TestLooksLikeBotChallenge(unittest.TestCase):
    def test_classic_challenge_page_is_flagged(self):
        res = fp.looks_like_bot_challenge(403, {"cf-mitigated": "challenge"}, CHALLENGE_HTML)
        self.assertTrue(res["is_challenge"])
        self.assertTrue(res["signs"])

    def test_403_with_cf_mitigated_and_empty_body_is_flagged(self):
        res = fp.looks_like_bot_challenge(403, {"cf-mitigated": "challenge"}, "")
        self.assertTrue(res["is_challenge"])
        self.assertTrue(any("cf-mitigated" in s for s in res["signs"]))

    def test_header_name_is_case_insensitive(self):
        res = fp.looks_like_bot_challenge(503, {"CF-Mitigated": "challenge"}, "")
        self.assertTrue(res["is_challenge"])

    def test_phrase_on_503_is_flagged(self):
        res = fp.looks_like_bot_challenge(503, {}, "<html><body>Checking your browser</body></html>")
        self.assertTrue(res["is_challenge"])

    def test_phrase_is_case_insensitive(self):
        res = fp.looks_like_bot_challenge(200, {}, "<html><body>JUST A MOMENT</body></html>")
        self.assertTrue(res["is_challenge"])

    def test_tiny_noindex_nofollow_page_is_flagged_even_on_200(self):
        html = ('<html><head><meta name="robots" content="noindex, nofollow">'
                '</head><body>Please wait</body></html>')
        res = fp.looks_like_bot_challenge(200, {}, html)
        self.assertTrue(res["is_challenge"])

    def test_long_normal_article_containing_phrase_is_not_flagged(self):
        res = fp.looks_like_bot_challenge(200, {}, LONG_ARTICLE_WITH_PHRASE)
        self.assertFalse(res["is_challenge"])
        self.assertEqual(res["signs"], [])

    def test_normal_real_page_is_not_flagged(self):
        res = fp.looks_like_bot_challenge(200, {}, REAL_HTML)
        self.assertFalse(res["is_challenge"])

    def test_plain_403_without_marker_is_not_flagged(self):
        # A 403 alone is an access error, not proof of a challenge page.
        res = fp.looks_like_bot_challenge(403, {}, REAL_HTML)
        self.assertFalse(res["is_challenge"])


# ---------------------------------------------------------------------------
# fetch_page crawler retry
# ---------------------------------------------------------------------------

class TestFetchPageCrawlerRetry(unittest.TestCase):
    def test_first_attempt_real_makes_exactly_one_request(self):
        with patch("fetch_page.requests.get", return_value=_resp(REAL_HTML)) as g:
            res = fp.fetch_page("https://example.com/")
        self.assertEqual(g.call_count, 1)
        self.assertEqual(res["fetched_as"], "browser")
        self.assertEqual(len(res["ua_trail"]), 1)
        self.assertFalse(res["bot_challenge"])
        self.assertTrue(res["content_measured"])
        self.assertIsNone(res["warning"])

    def test_browser_challenged_claudebot_real(self):
        with patch("fetch_page.requests.get",
                   side_effect=[_challenge_resp(), _resp(REAL_HTML)]) as g:
            res = fp.fetch_page("https://example.com/")
        self.assertEqual(g.call_count, 2)
        self.assertIn("ClaudeBot", _ua_of(g.call_args_list[1]))
        self.assertEqual(res["fetched_as"], "ClaudeBot")
        self.assertEqual(len(res["ua_trail"]), 2)
        self.assertEqual(res["ua_trail"][0]["user_agent"], "browser")
        self.assertEqual(res["ua_trail"][0]["status_code"], 403)
        self.assertTrue(res["ua_trail"][0]["challenged"])
        self.assertEqual(res["ua_trail"][1]["user_agent"], "ClaudeBot")
        self.assertFalse(res["ua_trail"][1]["challenged"])
        self.assertFalse(res["bot_challenge"])
        self.assertTrue(res["content_measured"])
        # Content is the REAL page, not the challenge page.
        self.assertEqual(res["title"], "Example Clinic | Home")
        self.assertEqual(res["status_code"], 200)
        self.assertGreater(res["word_count"], 100)
        self.assertEqual(res["meta_tags"].get("robots"), "index,follow")

    def test_all_three_challenged(self):
        with patch("fetch_page.requests.get",
                   side_effect=[_challenge_resp(), _challenge_resp(), _challenge_resp()]) as g:
            res = fp.fetch_page("https://example.com/")
        self.assertEqual(g.call_count, 3)
        self.assertIn("PerplexityBot", _ua_of(g.call_args_list[2]))
        self.assertTrue(res["bot_challenge"])
        self.assertFalse(res["content_measured"])
        self.assertIsNone(res["fetched_as"])
        self.assertEqual([t["user_agent"] for t in res["ua_trail"]],
                         ["browser", "ClaudeBot", "PerplexityBot"])
        self.assertTrue(all(t["challenged"] for t in res["ua_trail"]))
        warning = res["warning"]
        self.assertTrue(warning)
        self.assertIn("could not be read", warning.lower())
        self.assertIn("scores must not be computed", warning.lower())
        self.assertIn(warning, res["errors"])
        # The challenge page must not leak into the measured fields.
        self.assertNotEqual(res["title"], "Just a moment...")
        self.assertNotIn("robots", res["meta_tags"])
        self.assertFalse(res["robots_noindex_head"])

    def test_wording_never_claims_a_crawler_is_blocked(self):
        with patch("fetch_page.requests.get",
                   side_effect=[_challenge_resp(), _challenge_resp(), _challenge_resp()]):
            res = fp.fetch_page("https://example.com/")
        text = " ".join([res["warning"]] + res["errors"]).lower()
        self.assertNotIn("is blocked", text)
        self.assertIn("spoofed-user-agent probe", text)
        self.assertIn("confirm in the firewall dashboard", text)

    def test_existing_keys_still_present(self):
        with patch("fetch_page.requests.get", return_value=_resp(REAL_HTML)):
            res = fp.fetch_page("https://example.com/")
        for key in ("url", "status_code", "redirect_chain", "headers", "meta_tags",
                    "title", "description", "canonical", "h1_tags",
                    "heading_structure", "word_count", "text_content",
                    "internal_links", "external_links", "images",
                    "structured_data", "has_ssr_content", "security_headers",
                    "errors"):
            self.assertIn(key, res)


# ---------------------------------------------------------------------------
# second user-agent verification
# ---------------------------------------------------------------------------

class TestSecondUserAgentCheck(unittest.TestCase):
    def _first(self, side_effect):
        with patch("fetch_page.requests.get", side_effect=side_effect):
            return fp.fetch_page("https://example.com/")

    def test_real_plus_real_agreeing_is_confirmed(self):
        first = self._first([_resp(REAL_HTML)])
        with patch("fetch_page.requests.get", return_value=_resp(REAL_HTML)) as g:
            res = fp.second_user_agent_check("https://example.com/", first)
        self.assertEqual(res["outcome"], "confirmed")
        self.assertEqual(g.call_count, 1)
        self.assertNotEqual(res["second_user_agent"], first["fetched_as"])

    def test_real_plus_different_real_page_differs(self):
        first = self._first([_resp(REAL_HTML)])
        other = REAL_HTML.replace("Example Clinic | Home", "Totally different page")
        other = other.replace(REAL_PARAGRAPH * 8, "Short page.")
        with patch("fetch_page.requests.get", return_value=_resp(other)):
            res = fp.second_user_agent_check("https://example.com/", first)
        self.assertEqual(res["outcome"], "differs")

    def test_real_plus_challenge_is_could_not_verify(self):
        first = self._first([_resp(REAL_HTML)])
        with patch("fetch_page.requests.get", return_value=_challenge_resp()):
            res = fp.second_user_agent_check("https://example.com/", first)
        self.assertEqual(res["outcome"], "could_not_verify")
        self.assertTrue(res["second_challenged"])

    def test_challenge_plus_challenge_is_never_confirmed(self):
        first = self._first([_challenge_resp(), _challenge_resp(), _challenge_resp()])
        with patch("fetch_page.requests.get", return_value=_challenge_resp()):
            res = fp.second_user_agent_check("https://example.com/", first)
        self.assertEqual(res["outcome"], "could_not_verify")
        self.assertNotEqual(res["outcome"], "confirmed")

    def test_second_user_agent_differs_from_first(self):
        # Content came from ClaudeBot: the check must not reuse ClaudeBot.
        first = self._first([_challenge_resp(), _resp(REAL_HTML)])
        self.assertEqual(first["fetched_as"], "ClaudeBot")
        with patch("fetch_page.requests.get", return_value=_resp(REAL_HTML)) as g:
            res = fp.second_user_agent_check("https://example.com/", first)
        self.assertNotEqual(res["second_user_agent"], "ClaudeBot")
        self.assertNotIn("ClaudeBot", _ua_of(g.call_args_list[0]))
        self.assertEqual(res["outcome"], "confirmed")

    def test_second_user_agent_differs_for_every_first_choice(self):
        for name in ("browser", "ClaudeBot", "PerplexityBot"):
            self.assertNotEqual(fp.pick_second_user_agent(name), name)


# ---------------------------------------------------------------------------
# robots meta placement
# ---------------------------------------------------------------------------

class TestRobotsMetaPlacement(unittest.TestCase):
    def test_body_only_noindex_is_body_level(self):
        res = fp.robots_meta_placement(BODY_ONLY_NOINDEX_HTML)
        self.assertFalse(res["robots_noindex_head"])
        self.assertTrue(res["robots_noindex_body_only"])
        self.assertIn("ignored", res["robots_note"].lower())

    def test_head_noindex_is_head_level(self):
        res = fp.robots_meta_placement(HEAD_NOINDEX_HTML)
        self.assertTrue(res["robots_noindex_head"])
        self.assertFalse(res["robots_noindex_body_only"])

    def test_no_head_close_tag_body_noindex_not_counted_as_head(self):
        html = ('<html><title>x</title><body><p>text</p>'
                '<meta name="robots" content="noindex"></body></html>')
        res = fp.robots_meta_placement(html)
        self.assertFalse(res["robots_noindex_head"])
        self.assertTrue(res["robots_noindex_body_only"])

    def test_fetch_page_reports_placement_keys(self):
        with patch("fetch_page.requests.get", return_value=_resp(BODY_ONLY_NOINDEX_HTML)):
            res = fp.fetch_page("https://example.com/")
        self.assertFalse(res["robots_noindex_head"])
        self.assertTrue(res["robots_noindex_body_only"])
        self.assertTrue(res["robots_note"])


if __name__ == "__main__":
    unittest.main()
