"""
Measurement guards for fetch_page.py.

A fetch that did not return the real page must never read like a clean page,
and a real page must never be thrown away as a "challenge" on a weak sign.
Each test below pins one rule. The tests make no network calls:
requests.get is always mocked.

Run with:  py -m unittest tests.test_fetch_page_measurement_guards
"""

import contextlib
import io
import json
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import requests  # noqa: E402

import fetch_page as fp  # noqa: E402

URL = "https://example.com/"
WORDS = " ".join(["word"] * 400)

REAL_PARAGRAPH = (
    "Our shop offers repairs and fittings for families across the region, "
    "with evening appointments, same week scheduling, and a friendly team "
    "that explains every option before any work begins. "
)


def _resp(html, status=200, headers=None):
    r = MagicMock()
    r.status_code = status
    r.text = html
    r.content = html.encode("utf-8")
    r.history = []
    r.headers = headers if headers is not None else {"Content-Type": "text/html"}
    r.url = URL
    return r


def _page(title, paragraph_count):
    return ("<html><head><title>%s</title></head><body><main><p>%s</p></main>"
            "</body></html>" % (title, " ".join(["word"] * paragraph_count)))


def _fetch(*responses):
    side = list(responses)
    with patch("fetch_page.requests.get", side_effect=side):
        return fp.fetch_page(URL)


def _assert_not_measured(tc, res, status_fragment):
    tc.assertFalse(res["content_measured"], res)
    tc.assertIsNone(res["has_ssr_content"])
    tc.assertIsInstance(res["warning"], str)
    tc.assertIn("no page was read", res["warning"].lower())
    tc.assertIn(status_fragment, res["warning"])
    tc.assertIsNone(res["title"], "nothing may be parsed from the body")
    tc.assertEqual(res["word_count"], 0)
    tc.assertEqual(res["meta_tags"], {})
    tc.assertFalse(res["robots_noindex_head"])


# ---------------------------------------------------------------------------
# F1: error statuses and empty bodies are never measured
# ---------------------------------------------------------------------------

BLOCK_PAGES = {
    "sucuri_403": (403, "<html><head><title>Website Firewall - Access Denied</title></head>"
                        "<body><h1>Access Denied - Website Firewall</h1><p>If you are the "
                        "site owner, please open a ticket.</p></body></html>"),
    "akamai_403": (403, "<HTML><HEAD><TITLE>Access Denied</TITLE></HEAD><BODY><H1>Access "
                        "Denied</H1>You don't have permission to access this on this "
                        "server. Reference #18.1</BODY></HTML>"),
    "datadome_403": (403, "<html><head><title>example.com</title></head><body><p>Please "
                          "enable JS and disable any ad blocker</p><script>var dd={}"
                          "</script></body></html>"),
    "perimeterx_403": (403, "<html><head><title>Access to this page has been denied"
                            "</title></head><body><div id='px-captcha'></div><p>Press & "
                            "Hold to confirm you are a human.</p></body></html>"),
    "aws_waf_405": (405, "<html><head><title>Human Verification</title></head><body>"
                         "<div id='captcha-container'></div><noscript>JavaScript is "
                         "disabled.</noscript></body></html>"),
    "rate_limit_429": (429, "<html><head><title>Too Many Requests</title></head><body>"
                            "Too many requests</body></html>"),
    "server_500": (500, "<html><head><title>500 Internal Server Error</title></head>"
                        "<body><h1>Internal Server Error</h1></body></html>"),
    "not_found_404": (404, "<html><head><title>Not found</title></head><body><h1>Page "
                           "not found</h1></body></html>"),
    "bare_403_empty": (403, ""),
    "long_403": (403, "<html><head><title>Members</title><meta name='robots' "
                      "content='noindex'></head><body><p>%s</p></body></html>" % WORDS),
}


class TestErrorStatusIsNotMeasured(unittest.TestCase):
    def test_every_error_status_is_not_measured(self):
        for name, (status, html) in BLOCK_PAGES.items():
            with self.subTest(name):
                res = _fetch(_resp(html, status, {"X-Test": "1"}))
                _assert_not_measured(self, res, "HTTP %d" % status)
                # Status code and headers are still recorded.
                self.assertEqual(res["status_code"], status)
                self.assertEqual(res["headers"].get("X-Test"), "1")

    def test_empty_200_body_is_not_measured(self):
        for html in ("", "   ", "<html><head></head><body></body></html>",
                     "<html><body><!-- nothing --><script>var a=1</script></body></html>"):
            with self.subTest(html=html):
                res = _fetch(_resp(html, 200))
                _assert_not_measured(self, res, "no visible text")
                self.assertEqual(res["status_code"], 200)

    def test_challenge_keeps_its_more_specific_warning(self):
        ch = _resp("<html><head><title>Just a moment...</title></head><body></body></html>",
                   403, {"cf-mitigated": "challenge"})
        res = _fetch(ch, ch, ch)
        self.assertTrue(res["bot_challenge"])
        self.assertIn("could not be read", res["warning"])
        self.assertNotIn("no page was read", res["warning"].lower())

    def test_control_real_200_page_is_measured(self):
        res = _fetch(_resp(_page("Shop", 300)))
        self.assertTrue(res["content_measured"])
        self.assertIs(res["has_ssr_content"], True)
        self.assertIsNone(res["warning"])
        self.assertEqual(res["title"], "Shop")

    def test_control_title_only_spa_shell_is_still_measured(self):
        # A client-rendered shell is a real page with a real finding (no SSR).
        html = ("<html><head><title>Client Side App</title></head><body>"
                "<div id='app'></div><script src='/b.js'></script></body></html>")
        res = _fetch(_resp(html))
        self.assertTrue(res["content_measured"])
        self.assertIs(res["has_ssr_content"], False)

    def test_all_challenged_sets_has_ssr_content_none(self):
        ch = _resp("<html><head><title>Just a moment...</title></head><body></body></html>",
                   403, {"cf-mitigated": "challenge"})
        res = _fetch(ch, ch, ch)
        self.assertIsNone(res["has_ssr_content"])


# ---------------------------------------------------------------------------
# F2: challenge detection must not throw away real pages
# ---------------------------------------------------------------------------

class TestChallengeFalsePositives(unittest.TestCase):
    def test_spa_shell_with_challenge_platform_script_is_not_a_challenge(self):
        html = ("<html><head><title>Acme App</title></head><body><div id='root'></div>"
                "<script src='/static/app.js'></script><script>(function(){var s="
                "document.createElement('script');s.src='/cdn-cgi/challenge-platform/"
                "scripts/jsd/main.js';document.body.appendChild(s)})()</script></body></html>")
        self.assertFalse(fp.looks_like_bot_challenge(200, {}, html)["is_challenge"])

    def test_long_page_with_challenge_platform_script_is_not_a_challenge(self):
        html = ("<html><head><title>Acme</title></head><body><p>%s</p><script src="
                "'/cdn-cgi/challenge-platform/scripts/jsd/main.js'></script></body></html>" % WORDS)
        self.assertFalse(fp.looks_like_bot_challenge(200, {}, html)["is_challenge"])

    def test_real_thin_noindex_nofollow_page_is_not_a_challenge(self):
        html = ("<html><head><title>Thanks</title><meta name='robots' content='noindex,nofollow'>"
                "</head><body><h1>Thank you</h1><p>We received your message.</p></body></html>")
        self.assertFalse(fp.looks_like_bot_challenge(200, {}, html)["is_challenge"])

    def test_real_coming_soon_page_saying_just_a_moment_is_not_a_challenge(self):
        html = ("<html><head><title>Bakery</title></head><body><h1>Just a moment while "
                "we bake the new site</h1></body></html>")
        self.assertFalse(fp.looks_like_bot_challenge(200, {}, html)["is_challenge"])

    def test_long_403_with_attention_required_is_not_a_challenge(self):
        html = ("<html><head><title>Members</title></head><body><p>attention required %s"
                "</p></body></html>" % WORDS)
        self.assertFalse(fp.looks_like_bot_challenge(403, {}, html)["is_challenge"])

    def test_phrase_only_in_script_or_comment_is_not_a_challenge(self):
        html = ("<html><head><title>Hello</title><!-- just a moment --></head><body>"
                "<p>Hi there</p><script>var m='checking your browser';</script></body></html>")
        self.assertFalse(fp.looks_like_bot_challenge(503, {}, html)["is_challenge"])
        html2 = ("<html><head><title>Hello</title></head><body><p>Hi there</p>"
                 "<!-- old banner: <b>just a moment</b> --></body></html>")
        self.assertFalse(fp.looks_like_bot_challenge(503, {}, html2)["is_challenge"])

    # --- the status rule still matters (kills "403/503 rule removed") -----
    def test_tiny_noindex_nofollow_on_403_is_a_challenge_but_not_on_200(self):
        html = ("<html><head><meta name='robots' content='noindex,nofollow'></head>"
                "<body><p>One moment</p></body></html>")
        self.assertTrue(fp.looks_like_bot_challenge(403, {}, html)["is_challenge"])
        self.assertFalse(fp.looks_like_bot_challenge(200, {}, html)["is_challenge"])

    def test_tiny_page_with_phrase_and_other_words_needs_the_status(self):
        html = ("<html><head><title>example.com</title></head><body><p>Checking your "
                "browser before accessing example.com. This process is automatic. Your "
                "browser will redirect shortly.</p></body></html>")
        self.assertTrue(fp.looks_like_bot_challenge(503, {}, html)["is_challenge"])
        self.assertFalse(fp.looks_like_bot_challenge(200, {}, html)["is_challenge"])

    def test_tiny_noindex_nofollow_with_challenge_header_is_a_challenge(self):
        html = ("<html><head><meta name='robots' content='noindex,nofollow'></head>"
                "<body><p>One moment</p></body></html>")
        self.assertTrue(fp.looks_like_bot_challenge(200, {"cf-mitigated": "challenge"},
                                                    html)["is_challenge"])

    def test_title_that_is_only_a_challenge_phrase_is_a_challenge(self):
        html = ("<html><head><title>Just a moment...</title></head><body><p>Hold on, "
                "your request is being looked at now</p></body></html>")
        self.assertTrue(fp.looks_like_bot_challenge(200, {}, html)["is_challenge"])


# ---------------------------------------------------------------------------
# F3: robots handling
# ---------------------------------------------------------------------------

class TestRobotsHandling(unittest.TestCase):
    def _real(self, head_extra="", body_extra="", headers=None):
        html = ("<html><head><title>T</title>%s</head><body><p>%s</p>%s</body></html>"
                % (head_extra, WORDS, body_extra))
        return _fetch(_resp(html, 200, headers))

    def test_noindex_inside_html_comment_is_ignored(self):
        res = self._real("<!-- <meta name='robots' content='noindex'> -->")
        self.assertTrue(res["content_measured"])
        self.assertFalse(res["robots_noindex_head"])
        self.assertFalse(res["robots_noindex_body_only"])

    def test_robots_none_means_noindex_nofollow(self):
        res = self._real("<meta name='robots' content='none'>")
        self.assertTrue(res["robots_noindex_head"])
        self.assertEqual(fp._directive_tokens("none"), {"noindex", "nofollow"})

    def test_x_robots_tag_header_noindex_is_reported(self):
        res = self._real(headers={"X-Robots-Tag": "noindex"})
        self.assertEqual(res["x_robots_tag"], "noindex")
        self.assertTrue(res["robots_noindex_header"])

    def test_x_robots_tag_header_none_and_bot_prefix(self):
        res = self._real(headers={"x-robots-tag": "googlebot: none"})
        self.assertTrue(res["robots_noindex_header"])
        self.assertTrue(fp.x_robots_noindex("googlebot:noindex"))
        self.assertFalse(fp.x_robots_noindex("unavailable_after: 25 Jun 2030 15:00:00 PST"))

    def test_x_robots_tag_header_index_is_not_noindex(self):
        res = self._real(headers={"X-Robots-Tag": "index, follow, max-snippet:-1"})
        self.assertEqual(res["x_robots_tag"], "index, follow, max-snippet:-1")
        self.assertFalse(res["robots_noindex_header"])

    def test_no_x_robots_tag_header(self):
        res = self._real(headers={"Content-Type": "text/html"})
        self.assertIsNone(res["x_robots_tag"])
        self.assertFalse(res["robots_noindex_header"])

    def test_body_noindex_note_does_not_assert_engine_behaviour(self):
        note = fp.BODY_NOINDEX_NOTE.lower()
        self.assertNotIn("does not de-index", note)
        self.assertNotIn("ignored by search engines", note)
        self.assertIn("not measured", note)
        self.assertIn("console", note)

    def test_body_only_flag_false_when_head_also_has_noindex(self):
        res = self._real("<meta name='robots' content='noindex'>",
                         "<div><meta name='robots' content='noindex'></div>")
        self.assertTrue(res["robots_noindex_head"])
        self.assertFalse(res["robots_noindex_body_only"])
        self.assertIsNone(res["robots_note"])

    def test_googlebot_meta_tag_is_read(self):
        res = self._real("<meta name='googlebot' content='noindex'>")
        self.assertTrue(res["robots_noindex_head"])


# ---------------------------------------------------------------------------
# F4 / F5: second user-agent check
# ---------------------------------------------------------------------------

class TestSecondCheck(unittest.TestCase):
    def _check(self, first, second):
        with patch("fetch_page.requests.get",
                   side_effect=second if isinstance(second, Exception) else None,
                   return_value=None if isinstance(second, Exception) else second):
            return fp.second_user_agent_check(URL, first)

    def test_two_empty_pages_are_never_confirmed(self):
        empty = "<html><head></head><body></body></html>"
        first = _fetch(_resp(empty))
        res = self._check(first, _resp(empty))
        self.assertEqual(res["outcome"], "could_not_verify")

    def test_two_404_pages_are_never_confirmed(self):
        nf = "<html><head><title>Not found</title></head><body>Not found</body></html>"
        first = _fetch(_resp(nf, 404))
        res = self._check(first, _resp(nf, 404))
        self.assertEqual(res["outcome"], "could_not_verify")

    def test_second_side_error_status_is_could_not_verify(self):
        html = _page("Shop", 300)
        first = _fetch(_resp(html))
        res = self._check(first, _resp(html, 404))
        self.assertEqual(res["outcome"], "could_not_verify")
        self.assertIn("HTTP 404", res["reason"])

    def test_second_side_empty_is_could_not_verify(self):
        first = _fetch(_resp(_page("Shop", 300)))
        res = self._check(first, _resp("<html><body></body></html>"))
        self.assertEqual(res["outcome"], "could_not_verify")
        self.assertIn("no visible text", res["reason"])

    def test_first_unmeasured_is_could_not_verify_with_true_reason(self):
        with patch("fetch_page.requests.get", side_effect=requests.exceptions.Timeout()):
            first = fp.fetch_page(URL)
        res = self._check(first, _resp(_page("T", 300)))
        self.assertEqual(res["outcome"], "could_not_verify")
        self.assertNotIn("challenged", res["reason"])
        self.assertIn("did not answer", res["reason"])

    def test_first_challenged_reason_says_challenged(self):
        ch = _resp("<html><head><title>Just a moment...</title></head><body></body></html>",
                   403, {"cf-mitigated": "challenge"})
        first = _fetch(ch, ch, ch)
        res = self._check(first, _resp(_page("T", 300)))
        self.assertEqual(res["outcome"], "could_not_verify")
        self.assertIn("challenge", res["reason"])

    def test_old_style_first_result_without_content_measured_is_not_trusted(self):
        first = {"title": "Shop", "text_content": WORDS, "fetched_as": "browser"}
        res = self._check(first, _resp(_page("Shop", 400)))
        self.assertEqual(res["outcome"], "could_not_verify")

    def test_first_side_without_body_text_is_could_not_verify(self):
        # Measured (it has visible nav text) but nothing left to compare.
        first = _fetch(_resp("<html><body><nav>Menu</nav></body></html>"))
        self.assertTrue(first["content_measured"])
        res = self._check(first, _resp(_page("Shop", 300)))
        self.assertEqual(res["outcome"], "could_not_verify")
        self.assertIn("first fetch had no visible body text", res["reason"])

    def test_title_alone_differing_gives_differs(self):
        first = _fetch(_resp(_page("Shop", 300)))
        res = self._check(first, _resp(_page("Other title", 300)))
        self.assertEqual(res["outcome"], "differs")

    def test_word_count_tolerance_is_ten_percent(self):
        first = _fetch(_resp(_page("Shop", 300)))
        self.assertEqual(self._check(first, _resp(_page("Shop", 290)))["outcome"], "confirmed")
        self.assertEqual(self._check(first, _resp(_page("Shop", 150)))["outcome"], "differs")

    def test_second_fetch_failure_reason(self):
        first = _fetch(_resp(_page("Shop", 300)))
        res = self._check(first, requests.exceptions.ConnectionError("refused"))
        self.assertEqual(res["outcome"], "could_not_verify")
        self.assertIn("second fetch", res["reason"])
        self.assertIn("failed", res["reason"])

    def test_check_carries_user_agent_note(self):
        first = _fetch(_resp(_page("Shop", 300)))
        res = self._check(first, _resp(_page("Shop", 300)))
        self.assertIn("not checked against the vendors' published values", res["note"])
        self.assertIn("a site can treat a real crawler differently", res["note"])


# ---------------------------------------------------------------------------
# F6 / F7: CLI modes
# ---------------------------------------------------------------------------

def _cli(argv, side_effect):
    buf = io.StringIO()
    with patch("fetch_page.requests.get", side_effect=side_effect), \
            contextlib.redirect_stdout(buf):
        code = fp.main(argv)
    return code, json.loads(buf.getvalue())


class TestCli(unittest.TestCase):
    def test_blocks_mode_refuses_a_challenged_page(self):
        ch = _resp("<html><head><title>Just a moment...</title></head><body>"
                   "<h2>Checking your browser</h2><p>wait</p></body></html>",
                   403, {"cf-mitigated": "challenge"})
        code, data = _cli(["fetch_page.py", URL, "blocks"], [ch, ch, ch])
        self.assertFalse(data["content_measured"])
        self.assertEqual(data["blocks"], [])
        self.assertIn("could not be read", data["warning"])
        self.assertIn("no content blocks were extracted", data["note"].lower())

    def test_blocks_mode_refuses_an_error_status(self):
        code, data = _cli(["fetch_page.py", URL, "blocks"],
                          [_resp(BLOCK_PAGES["akamai_403"][1], 403)])
        self.assertFalse(data["content_measured"])
        self.assertEqual(data["blocks"], [])
        self.assertIn("HTTP 403", data["warning"])

    def test_blocks_mode_refuses_after_timeout(self):
        code, data = _cli(["fetch_page.py", URL, "blocks"], requests.exceptions.Timeout())
        self.assertFalse(data["content_measured"])
        self.assertEqual(data["blocks"], [])

    def test_blocks_mode_control_real_page_gives_blocks(self):
        html = ("<html><head><title>T</title></head><body><h2>About</h2><p>%s</p>"
                "</body></html>" % (REAL_PARAGRAPH * 4))
        code, data = _cli(["fetch_page.py", URL, "blocks"], [_resp(html)])
        self.assertTrue(data["content_measured"])
        self.assertIsNone(data["warning"])
        self.assertEqual(data["blocks"][0]["heading"], "About")

    def test_verify_mode_exists_and_carries_note(self):
        html = _page("Shop", 300)
        code, data = _cli(["fetch_page.py", URL, "verify"], [_resp(html), _resp(html)])
        self.assertEqual(code, 0)
        self.assertEqual(data["second_user_agent_check"]["outcome"], "confirmed")
        self.assertIn("not checked against the vendors' published values",
                      data["user_agent_note"])

    def test_page_mode_reports_not_measured(self):
        code, data = _cli(["fetch_page.py", URL, "page"], [_resp("", 500)])
        self.assertFalse(data["content_measured"])
        self.assertIn("HTTP 500", data["warning"])

    def test_robots_mode_challenge_is_not_parsed(self):
        ch = _resp("<html><head><title>Just a moment...</title></head><body></body></html>",
                   403, {"cf-mitigated": "challenge"})
        code, data = _cli(["fetch_page.py", URL, "robots"], [ch])
        self.assertTrue(data["bot_challenge"])
        self.assertFalse(data["exists"])
        self.assertTrue(data["warning"])

    def test_robots_mode_200_challenge_page_is_not_parsed(self):
        ch = _resp("<html><head><title>Just a moment...</title></head><body></body></html>",
                   200, {"cf-mitigated": "challenge"})
        code, data = _cli(["fetch_page.py", URL, "robots"], [ch])
        self.assertTrue(data["bot_challenge"])
        self.assertFalse(data["exists"])
        self.assertEqual(data["ai_crawler_status"], {})

    def test_llms_mode_200_challenge_page_is_not_reported_as_existing(self):
        ch = _resp("<html><head><title>Just a moment...</title></head><body></body></html>",
                   200, {"cf-mitigated": "challenge"})
        code, data = _cli(["fetch_page.py", URL, "llms"], [ch, ch])
        self.assertFalse(data["llms_txt"]["exists"])
        self.assertTrue(data["llms_txt"]["challenged"])
        self.assertTrue(data["warning"])

    def test_sitemap_mode_reports_challenged_sitemaps(self):
        ch = _resp("<html><head><title>Just a moment...</title></head><body></body></html>",
                   403, {"cf-mitigated": "challenge"})
        code, data = _cli(["fetch_page.py", URL, "sitemap"], [ch, ch, ch])
        self.assertEqual(data["count"], 0)
        self.assertTrue(data["warning"])
        self.assertTrue(all(t["challenged"] for t in data["trail"]))

    def test_user_agent_note_is_defined(self):
        self.assertIn("a site can treat a real crawler differently", fp.CRAWLER_UA_NOTE)


# ---------------------------------------------------------------------------
# F8: block pages served with status 200 get a caution, not a silent pass
# ---------------------------------------------------------------------------

BLOCK_200_PAGES = {
    "incident_id_noindex": ("<html><head><META NAME=\"ROBOTS\" CONTENT=\"NOINDEX, NOFOLLOW\">"
                            "</head><body><iframe src=\"/_resource?x\">Request unsuccessful. "
                            "Incident ID: 1</iframe></body></html>"),
    "generic_captcha": ("<html><head><title>Security check</title></head><body><h1>Please "
                        "verify you are a human</h1><p>Access to this page has been denied "
                        "because we believe you are using automation tools to browse the "
                        "website.</p></body></html>"),
    "captcha_word_only": ("<html><head><title>Example</title></head><body><p>Solve the "
                          "captcha below to continue.</p></body></html>"),
    "noindex_only_thin": ("<html><head><title>Thanks</title><meta name='robots' "
                          "content='noindex'></head><body><h1>Thank you</h1><p>We received "
                          "your message.</p></body></html>"),
}


class TestPossibleBlockPage(unittest.TestCase):
    def test_thin_200_block_pages_get_a_caution(self):
        for name, html in BLOCK_200_PAGES.items():
            with self.subTest(name):
                res = _fetch(_resp(html, 200))
                self.assertIs(res["possible_block_page"], True, res)
                self.assertIsInstance(res["caution"], str)
                low = res["caution"].lower()
                self.assertIn("real browser", low)
                self.assertIn("noindex", low)
                self.assertIn("thin content", low)

    def test_caution_does_not_change_content_measured(self):
        res = _fetch(_resp(BLOCK_200_PAGES["incident_id_noindex"], 200))
        self.assertTrue(res["content_measured"])
        self.assertIsNone(res["warning"])

    def test_app_shell_and_coming_soon_page_get_no_caution(self):
        shell = ("<html><head><title>Client Side App</title></head><body>"
                 "<div id='app'></div><script src='/b.js'></script></body></html>")
        soon = ("<html><head><title>Example Studio</title></head><body><h1>Coming soon"
                "</h1><p>Our new site opens in the spring.</p></body></html>")
        for html in (shell, soon):
            with self.subTest(html=html[:40]):
                res = _fetch(_resp(html))
                self.assertTrue(res["content_measured"])
                self.assertIs(res["possible_block_page"], False)
                self.assertIsNone(res["caution"])

    def test_long_page_with_block_words_gets_no_caution(self):
        html = ("<html><head><title>Help</title><meta name='robots' content='noindex'></head>"
                "<body><p>access denied captcha %s</p></body></html>" % WORDS)
        res = _fetch(_resp(html))
        self.assertIs(res["possible_block_page"], False)
        self.assertIsNone(res["caution"])

    def test_recaptcha_mention_alone_is_not_block_wording(self):
        html = ("<html><head><title>Contact</title></head><body><p>This form is protected "
                "by reCAPTCHA.</p></body></html>")
        res = _fetch(_resp(html))
        self.assertIs(res["possible_block_page"], False)

    def test_unmeasured_results_carry_the_keys_as_false_and_none(self):
        res = _fetch(_resp("", 500))
        self.assertIs(res["possible_block_page"], False)
        self.assertIsNone(res["caution"])


class TestBingbotMeta(unittest.TestCase):
    def test_bingbot_meta_tag_is_read(self):
        html = ("<html><head><title>T</title><meta name='bingbot' content='noindex'></head>"
                "<body><p>%s</p></body></html>" % WORDS)
        res = _fetch(_resp(html))
        self.assertTrue(res["robots_noindex_head"])
        self.assertEqual(res["robots_meta_head"], ["noindex"])


class TestSecondCheckBlockPages(unittest.TestCase):
    def _check(self, first, second):
        with patch("fetch_page.requests.get", return_value=second):
            return fp.second_user_agent_check(URL, first)

    def test_two_200_block_pages_never_confirm(self):
        html = BLOCK_200_PAGES["generic_captcha"]
        first = _fetch(_resp(html))
        self.assertTrue(first["content_measured"])
        res = self._check(first, _resp(html))
        self.assertEqual(res["outcome"], "could_not_verify")
        self.assertIn("block page", res["reason"])

    def test_second_side_block_page_never_confirms(self):
        # The first result says nothing about block pages (an older result),
        # so only the second response's own check can stop the confirm.
        html = BLOCK_200_PAGES["generic_captcha"]
        first = {"content_measured": True, "fetched_as": "browser",
                 "title": "Security check",
                 "text_content": fp._title_and_text(html)[1]}
        res = self._check(first, _resp(html))
        self.assertEqual(res["outcome"], "could_not_verify")
        self.assertIn("block page", res["reason"])

    def test_second_side_challenge_never_confirms(self):
        # A measured first page and a 200 challenge page that look identical.
        html = "<html><head><title>Same</title></head><body><p>Same words here</p></body></html>"
        first = {"content_measured": True, "fetched_as": "browser", "title": "Same",
                 "text_content": "Same words here"}
        res = self._check(first, _resp(html, 200, {"cf-mitigated": "challenge"}))
        self.assertEqual(res["outcome"], "could_not_verify")
        self.assertTrue(res["second_challenged"])

    def test_control_two_real_pages_still_confirm(self):
        first = _fetch(_resp(_page("Shop", 300)))
        self.assertEqual(self._check(first, _resp(_page("Shop", 300)))["outcome"], "confirmed")


class TestAllChallengedParsesNothing(unittest.TestCase):
    def test_200_challenge_on_every_attempt_parses_nothing(self):
        ch = _resp("<html><head><title>Just a moment...</title><meta name='robots' "
                   "content='noindex,nofollow'><meta name='description' content='d'></head>"
                   "<body><p>Checking your browser</p></body></html>",
                   200, {"cf-mitigated": "challenge"})
        res = _fetch(ch, ch, ch)
        self.assertTrue(res["bot_challenge"])
        self.assertFalse(res["content_measured"])
        self.assertIsNone(res["title"])
        self.assertEqual(res["word_count"], 0)
        self.assertEqual(res["meta_tags"], {})
        self.assertFalse(res["robots_noindex_head"])
        self.assertEqual(len(res["errors"]), 1, res["errors"])


class TestCliModes(unittest.TestCase):
    def test_unknown_mode_prints_usage_and_fails(self):
        out, err = io.StringIO(), io.StringIO()
        with patch("fetch_page.requests.get") as get, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = fp.main(["fetch_page.py", URL, "no-such-mode"])
        self.assertNotEqual(code, 0)
        self.assertIn("no-such-mode", err.getvalue())
        self.assertIn("Usage:", err.getvalue())
        get.assert_not_called()

    def test_full_mode_sitemap_key_is_a_list_as_before(self):
        sm = _resp("<urlset><url><loc>https://example.com/a</loc></url></urlset>", 200)
        page = _resp(_page("Shop", 300))
        robots = _resp("User-agent: *\nAllow: /\n", 200)
        missing = _resp("", 404)
        code, data = _cli(["fetch_page.py", URL, "full"], [page, robots, missing, missing, sm])
        self.assertEqual(code, 0)
        self.assertEqual(data["sitemap"], ["https://example.com/a"])
        self.assertEqual(data["sitemap_check"]["count"], 1)
        self.assertIn("trail", data["sitemap_check"])

    def test_sitemap_mode_keeps_pages_and_count(self):
        sm = _resp("<urlset><url><loc>https://example.com/a</loc></url></urlset>", 200)
        code, data = _cli(["fetch_page.py", URL, "sitemap"], [sm])
        self.assertEqual(data["pages"], ["https://example.com/a"])
        self.assertEqual(data["count"], 1)


if __name__ == "__main__":
    unittest.main()
