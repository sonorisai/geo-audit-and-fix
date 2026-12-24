#!/usr/bin/env python3
"""
Fetch and parse web pages for GEO analysis.
Extracts HTML, text content, meta tags, headers, and structured data.
"""

import sys
import json
import re
import html as html_lib
from urllib.parse import urljoin, urlparse

from page_encoding import with_page_encoding

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("ERROR: Required packages not installed. Run: pip install -r requirements.txt")
    sys.exit(1)

# Common AI crawler user agents for testing.
# These strings are inherited from the original table and were NOT checked
# against the vendors' published values. A fetch that sends one of them is a
# spoofed probe: firewalls verify real crawlers by IP address and reverse DNS,
# so a site can treat a real crawler differently from this probe.
CRAWLER_UA_NOTE = (
    "Crawler user-agent strings are inherited from the original table; "
    "strings not checked against the vendors' published values; a site can "
    "treat a real crawler differently (firewalls verify real crawlers by IP "
    "address, not by user-agent)."
)

AI_CRAWLERS = {
    "GPTBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2; +https://openai.com/gptbot)",
    "ClaudeBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; ClaudeBot/1.0; +https://www.anthropic.com/claude-bot)",
    "PerplexityBot": "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)",
    "GoogleBot": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "BingBot": "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
}

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate",
}

# ---------------------------------------------------------------------------
# Firewall "bot challenge" detection
# ---------------------------------------------------------------------------
# Many sites sit behind a firewall (Cloudflare and similar) that answers an
# automated fetch with a "checking your browser" interstitial instead of the
# real page. Grading that interstitial reports the real site as noindex, thin
# and broken. These helpers detect it so the audit never scores it.

# Phrases that appear on common challenge interstitials (matched lower-case).
# They are matched ONLY against the page title and visible text (comments,
# scripts and styles removed), never against raw HTML or script URLs: many
# real pages behind a firewall load a script from a "challenge-platform" path.
CHALLENGE_PHRASES = (
    "just a moment",
    "checking your browser",
    "checking if the site connection is secure",
    "verifying you are human",
    "attention required",
    "enable javascript and cookies to continue",
    "please wait",
)

# A "tiny" body has fewer visible words than this (script/style text excluded).
# Challenge pages carry a handful of words; real pages carry hundreds. A page
# with more visible words than this is never a challenge on a phrase alone.
CHALLENGE_TINY_BODY_WORDS = 50

# On a tiny page with a normal status, a phrase counts only when the title, or
# the whole visible text, is (almost) nothing but challenge phrases: at most
# this many other words. "Just a moment while we bake the new site" is a real
# page; "Just a moment..." alone is not.
CHALLENGE_PHRASE_ONLY_EXTRA_WORDS = 2

# Status codes firewalls typically use for a challenge response.
CHALLENGE_STATUS_CODES = (403, 503)

# Order in which fetch_page tries user-agents. Short name -> UA string.
FETCH_UA_SEQUENCE = (
    ("browser", DEFAULT_HEADERS["User-Agent"]),
    ("ClaudeBot", AI_CRAWLERS["ClaudeBot"]),
    ("PerplexityBot", AI_CRAWLERS["PerplexityBot"]),
)

SPOOFED_PROBE_NOTE = (
    "challenged on a spoofed-user-agent probe; confirm in the firewall dashboard"
)

BOT_CHALLENGE_WARNING = (
    "The site could not be read: every fetch attempt ({attempts}) received a "
    "firewall challenge page instead of the real page ({note}). The content "
    "was not measured, and scores must not be computed from this response."
)

NO_PAGE_READ_WARNING = (
    "No page was read ({reason}). Nothing about this page's content was "
    "measured, so do not report content, indexing or rendering findings for it. "
    "Report it as 'could not verify' and say why."
)


def _mark_no_page_read(result: dict, reason: str) -> None:
    """Record that the fetch returned nothing to measure.

    Without this, a dropped connection, a timeout or a certificate failure
    leaves the optimistic defaults in place (has_ssr_content=True, no
    warning) and reads like a clean page. Only applies when no real page was
    read; a page that WAS read keeps its measurements.
    """
    if result.get("content_measured"):
        return
    result["has_ssr_content"] = None
    if not result.get("not_measured_reason"):
        result["not_measured_reason"] = reason
    if not result.get("warning"):
        result["warning"] = NO_PAGE_READ_WARNING.format(reason=reason)


# A page that WAS read (success status, some visible text) can still be a
# firewall or bot-check page that some firewalls serve with status 200. Such a
# page is flagged `possible_block_page` (with a `caution`) when it has fewer
# visible words than this AND carries a robots noindex or block wording.
# 60 sits above the handful of words a block page carries and well below a
# real content page; a real short page with neither sign is never flagged.
BLOCK_PAGE_MAX_WORDS = 60

# Block or human-check wording, matched as whole words in the title and the
# visible text (lower-case). "just a moment" and "please wait" are left out on
# purpose: a real coming-soon page says them.
BLOCK_PAGE_PHRASES = (
    "captcha",
    "verify you are human",
    "verify you are a human",
    "verify that you are human",
    "verify that you are a human",
    "verifying you are human",
    "are you a robot",
    "not a robot",
    "access denied",
    "access to this page has been denied",
    "request unsuccessful",
    "request blocked",
    "you have been blocked",
    "incident id",
    "security check",
    "human verification",
    "unusual traffic",
    "checking your browser",
    "checking if the site connection is secure",
    "attention required",
    "enable javascript and cookies to continue",
)
_BLOCK_PAGE_RE = re.compile(
    r"\b(" + "|".join(re.escape(p) for p in BLOCK_PAGE_PHRASES) + r")\b")

BLOCK_PAGE_CAUTION = (
    "This page has very little visible text ({words} words) and {signs}. It may be "
    "a firewall or bot-check page served with a normal status, not the site's real "
    "page. Do not report its noindex or thin content as a site finding until the "
    "page is confirmed in a real browser."
)


def block_page_signs(html: str, headers=None) -> list:
    """Signs that a page that was read is really a block page; [] when none.

    Only a page with fewer than BLOCK_PAGE_MAX_WORDS visible words can carry
    signs. A sign is a robots noindex (meta tag or X-Robots-Tag header) or
    block / human-check wording in the title or visible text.
    """
    html = html or ""
    if _visible_word_count(html) >= BLOCK_PAGE_MAX_WORDS:
        return []
    signs = []
    hdrs = _lower_headers(headers)
    if (any("noindex" in _directive_tokens(v) for v in _robots_meta_values(html))
            or x_robots_noindex(hdrs.get("x-robots-tag"))):
        signs.append("a robots noindex")
    words = sorted(set(_BLOCK_PAGE_RE.findall(
        _title_text(html) + " " + _visible_text(html, keep_noscript=True))))
    if words:
        signs.append("block or human-check wording (" + ", ".join(words) + ")")
    return signs


def block_page_caution(html: str, signs: list) -> str:
    return BLOCK_PAGE_CAUTION.format(words=_visible_word_count(html),
                                     signs=" and ".join(signs))


BODY_NOINDEX_NOTE = (
    "A robots noindex was found only in the page body, not in <head> (it is "
    "often injected by a third-party embed such as a form or widget). Where "
    "the tag sits is what this tool reports. Whether a search engine treats a "
    "robots tag outside <head> as ignored or obeyed is not measured here: "
    "confirm the page's real index status in the search engine's own console "
    "(for example a URL inspection tool) before scoring it either way."
)

_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


def _strip_comments(html: str) -> str:
    return _COMMENT_RE.sub(" ", html or "")


def _visible_text(html: str, keep_noscript: bool = False) -> str:
    """Text a reader would see, lower-case: comments, scripts, styles and tags
    removed (noscript text kept only when asked), entities decoded."""
    tags = "script|style" if keep_noscript else "script|style|noscript"
    text = re.sub(r"<(%s)\b[^>]*>.*?</\1\s*>" % tags, " ", _strip_comments(html),
                  flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(html_lib.unescape(text).split()).lower()


def _visible_word_count(html: str) -> int:
    """Count words a reader would see: drop comments, script/style/noscript, tags."""
    return len(_visible_text(html).split())


def _title_text(html: str) -> str:
    m = re.search(r"<title\b[^>]*>(.*?)</title\s*>", _strip_comments(html), re.S | re.I)
    return " ".join(html_lib.unescape(m.group(1)).split()).lower() if m else ""


def _only_phrases(text: str) -> bool:
    """True when `text` holds a challenge phrase and almost nothing else."""
    if not any(p in text for p in CHALLENGE_PHRASES):
        return False
    rest = text
    for p in CHALLENGE_PHRASES:
        rest = rest.replace(p, " ")
    rest_words = re.findall(r"[a-z0-9]+", rest)
    return len(rest_words) <= CHALLENGE_PHRASE_ONLY_EXTRA_WORDS


def _lower_headers(headers) -> dict:
    try:
        return {str(k).lower(): str(v) for k, v in dict(headers or {}).items()}
    except Exception:
        return {}


def split_head_body(html: str):
    """Return (head, body) parts of raw HTML.

    Splits at `</head>` when present; otherwise at the `<body` start tag. With
    neither, the whole document is treated as head. Without the `<body>`
    fallback a page missing `</head>` would have every body-level tag counted
    as a head tag.
    """
    html = html or ""
    m = re.search(r"</head\s*>", html, re.I)
    if m:
        return html[:m.end()], html[m.end():]
    m = re.search(r"<body\b", html, re.I)
    if m:
        return html[:m.start()], html[m.start():]
    return html, ""


_META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.I)
_ATTR_RE = re.compile(
    r"""([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))"""
)


def _robots_meta_values(fragment: str) -> list:
    """Content values of <meta name="robots"> / googlebot / bingbot tags in a fragment."""
    values = []
    for tag in _META_TAG_RE.findall(_strip_comments(fragment)):
        attrs = {}
        for name, v1, v2, v3 in _ATTR_RE.findall(tag):
            attrs[name.lower()] = v1 or v2 or v3
        if attrs.get("name", "").strip().lower() in ("robots", "googlebot", "bingbot"):
            values.append(attrs.get("content", ""))
    return values


def _directive_tokens(content: str) -> set:
    """Robots directives as lower-case tokens. `none` means noindex,nofollow."""
    tokens = {t.strip().lower() for t in re.split(r"[,\s]+", content or "") if t.strip()}
    if "none" in tokens:
        tokens.discard("none")
        tokens |= {"noindex", "nofollow"}
    return tokens


# X-Robots-Tag directives that carry their own "name: value" colon; any other
# "name:" prefix is a crawler name (e.g. "googlebot: noindex").
_XROBOTS_VALUE_DIRECTIVES = ("unavailable_after", "max-snippet",
                             "max-image-preview", "max-video-preview")


def x_robots_noindex(value) -> bool:
    """True when an X-Robots-Tag header value carries noindex (or none)."""
    tokens = set()
    for part in str(value or "").split(","):
        part = part.strip().lower()
        m = re.match(r"^([a-z0-9_.-]+)\s*:\s*(.*)$", part)
        if m and m.group(1) not in _XROBOTS_VALUE_DIRECTIVES:
            part = m.group(2)
        tokens |= _directive_tokens(part)
    return "noindex" in tokens


def robots_meta_placement(html: str) -> dict:
    """Report where a robots `noindex` sits: in <head> or only in the body.

    HTML comments are removed first: a tag inside a comment is not a tag.
    """
    head, body = split_head_body(_strip_comments(html))
    head_vals = _robots_meta_values(head)
    body_vals = _robots_meta_values(body)
    head_noindex = any("noindex" in _directive_tokens(v) for v in head_vals)
    body_noindex = any("noindex" in _directive_tokens(v) for v in body_vals)
    body_only = body_noindex and not head_noindex
    return {
        "robots_meta_head": head_vals,
        "robots_meta_body": body_vals,
        "robots_noindex_head": head_noindex,
        "robots_noindex_body_only": body_only,
        "robots_note": BODY_NOINDEX_NOTE if body_only else None,
    }


def looks_like_bot_challenge(status_code, headers, html) -> dict:
    """Decide whether a response is a firewall challenge page.

    Returns {"is_challenge": bool, "signs": [str, ...]}. Signs:
      - a `cf-mitigated` response header (any status);
      - on a tiny page only: a challenge phrase in the title or visible text
        (never in raw HTML, comments or script URLs), when the status is
        403/503, or when the title or the whole visible text is nothing but
        challenge phrases;
      - a tiny page whose only robots directive is noindex,nofollow, but only
        together with a second, independent sign (403/503 status, a challenge
        header, or a challenge phrase);
      - a 403/503 together with any of the markers above.
    A page with substantial visible text is never a challenge on a phrase
    alone. A bare 403 with no marker is an access error, not proof of a
    challenge, and is not flagged here (fetch_page reports it as not measured).
    """
    html = html or ""
    hdrs = _lower_headers(headers)
    signs = []

    visible = _visible_text(html, keep_noscript=True)
    tiny = _visible_word_count(html) < CHALLENGE_TINY_BODY_WORDS
    challenge_status = status_code in CHALLENGE_STATUS_CODES
    challenge_header = "cf-mitigated" in hdrs

    if challenge_header:
        signs.append(f"cf-mitigated header: {hdrs['cf-mitigated']}")

    phrase_sign = False
    if tiny:
        phrases = [p for p in CHALLENGE_PHRASES if p in visible]
        if phrases and (challenge_status or _only_phrases(_title_text(html))
                        or _only_phrases(visible)):
            phrase_sign = True
            signs.append("challenge phrase in title or visible text: " + ", ".join(phrases))

    if tiny and (challenge_status or challenge_header or phrase_sign):
        robots_vals = _robots_meta_values(html)
        if robots_vals and all(_directive_tokens(v) == {"noindex", "nofollow"}
                               for v in robots_vals):
            signs.append(
                f"tiny body (<{CHALLENGE_TINY_BODY_WORDS} visible words) whose only "
                "robots directive is noindex,nofollow"
            )

    if signs and challenge_status:
        signs.append(f"HTTP {status_code} with a challenge marker")

    return {"is_challenge": bool(signs), "signs": signs}


def pick_second_user_agent(first: str) -> str:
    """Pick a user-agent short name different from `first` for verification."""
    for name in ("ClaudeBot", "PerplexityBot", "browser", "GoogleBot"):
        if name != first:
            return name
    return "GoogleBot"


def _ua_string(name: str) -> str:
    if name == "browser":
        return DEFAULT_HEADERS["User-Agent"]
    return AI_CRAWLERS[name]


def second_user_agent_check(url: str, first_result: dict, timeout: int = 30) -> dict:
    """Re-fetch `url` with a DIFFERENT user-agent and compare with `first_result`.

    `first_result` is a fetch_page() result. Outcomes:
      - "confirmed": the second response is real and agrees (same title and
        visible word count within 10%);
      - "differs": the second response is real but does not agree;
      - "could_not_verify": either side was never measured, was challenged,
        may be a block page (`possible_block_page`), answered HTTP >= 400 or
        had no visible text, or the second fetch failed. `reason` says which.
    Two challenge pages, two error pages or two empty pages agreeing with each
    other prove nothing, so they are always "could_not_verify", never
    "confirmed". A first result without `content_measured: True` is not
    trusted.
    """
    first_ua = first_result.get("fetched_as")
    if first_ua is None:
        trail = first_result.get("ua_trail") or []
        first_ua = trail[-1]["user_agent"] if trail else "browser"
    second_ua = pick_second_user_agent(first_ua)
    out = {
        "outcome": "could_not_verify",
        "first_user_agent": first_ua,
        "second_user_agent": second_ua,
        "second_status_code": None,
        "second_challenged": None,
        "second_signs": [],
        "second_possible_block_page": None,
        "reason": None,
        "note": CRAWLER_UA_NOTE,
    }

    if first_result.get("bot_challenge") or first_result.get("content_measured") is not True:
        why = first_result.get("not_measured_reason") or (
            "every fetch attempt received a firewall challenge page"
            if first_result.get("bot_challenge") else "no measurement was recorded")
        out["reason"] = f"first fetch was never measured ({why}); there is nothing to compare"
        return out
    if first_result.get("possible_block_page"):
        out["reason"] = ("first fetch may be a block page (see its caution); two block "
                         "pages agreeing would prove nothing")
        return out

    headers = dict(DEFAULT_HEADERS)
    headers["User-Agent"] = _ua_string(second_ua)
    try:
        resp = with_page_encoding(requests.get(url, headers=headers, timeout=timeout, allow_redirects=True))
    except Exception as e:
        out["reason"] = f"second fetch as {second_ua} failed: {e}"
        return out

    det = looks_like_bot_challenge(resp.status_code, resp.headers, resp.text)
    out["second_status_code"] = resp.status_code
    out["second_challenged"] = det["is_challenge"]
    out["second_signs"] = det["signs"]

    if det["is_challenge"]:
        out["reason"] = (f"second fetch as {second_ua} was {SPOOFED_PROBE_NOTE}; "
                         "a challenge page cannot verify anything")
        return out
    if resp.status_code >= 400:
        out["reason"] = (f"second fetch as {second_ua} returned HTTP {resp.status_code}; "
                         "an error page cannot verify anything")
        return out
    block_signs = block_page_signs(resp.text, resp.headers)
    out["second_possible_block_page"] = bool(block_signs)
    if block_signs:
        out["reason"] = (f"second fetch as {second_ua} may be a block page ("
                         + " and ".join(block_signs) + "); a block page cannot verify anything")
        return out

    # Measure the second page the same way fetch_page measured the first.
    second_title, second_text = _title_and_text(resp.text)
    first_title = " ".join((first_result.get("title") or "").split()) or None
    second_title = " ".join((second_title or "").split()) or None

    first_words = len((first_result.get("text_content") or "").split())
    second_words = len(second_text.split())
    if second_words == 0:
        out["reason"] = (f"second fetch as {second_ua} returned no visible text; "
                         "an empty page cannot verify anything")
        return out
    if first_words == 0:
        out["reason"] = "first fetch had no visible body text; there is nothing to compare"
        return out
    biggest = max(first_words, second_words)
    close = abs(first_words - second_words) / biggest <= 0.10

    if first_title == second_title and close:
        out["outcome"] = "confirmed"
        out["reason"] = "second user-agent received the same page"
    else:
        out["outcome"] = "differs"
        out["reason"] = (f"title {first_title!r} vs {second_title!r}; "
                         f"visible words {first_words} vs {second_words}; "
                         f"status {resp.status_code}")
    return out


def _title_and_text(html: str):
    """Title and body text, extracted exactly as fetch_page extracts them."""
    soup = BeautifulSoup(html or "", "lxml")
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else None
    for element in soup.find_all(["script", "style", "nav", "footer", "header"]):
        element.decompose()
    return title, soup.get_text(separator=" ", strip=True)


def fetch_page(url: str, timeout: int = 30, keep_html: bool = False) -> dict:
    """Fetch a page and return structured analysis data.

    Tries a browser user-agent first. If the response is a firewall challenge
    page, retries as ClaudeBot, then PerplexityBot, stopping at the first
    response that is not a challenge. Extra keys:
      fetched_as       short name of the user-agent that produced the content
                       (None when every attempt was challenged);
      ua_trail         one entry per attempt: user_agent, status_code,
                       challenged, signs;
      bot_challenge    True only when EVERY attempt was challenged;
      content_measured False when no real page was read: every attempt was
                       challenged, the final response was HTTP >= 400, the
                       body had no visible text, or the fetch failed;
      not_measured_reason  short plain reason when content_measured is False;
      warning          plain-words warning when content was not measured;
      x_robots_tag     the X-Robots-Tag response header (None when absent);
      robots_noindex_header  True when that header carries noindex or none;
      possible_block_page  True when a page that WAS read is so thin and
                       carries such signs (see block_page_signs) that it may be
                       a block page served with a success status;
      caution          plain-words caution when possible_block_page is True:
                       do not report its noindex or thin content until the
                       page is confirmed in a real browser (None otherwise);
      raw_html         the page HTML, only when keep_html=True and measured.
    """
    result = {
        "url": url,
        "status_code": None,
        "redirect_chain": [],
        "headers": {},
        "meta_tags": {},
        "title": None,
        "description": None,
        "canonical": None,
        "h1_tags": [],
        "heading_structure": [],
        "word_count": 0,
        "text_content": "",
        "internal_links": [],
        "external_links": [],
        "images": [],
        "structured_data": [],
        "has_ssr_content": True,
        "security_headers": {},
        "errors": [],
        "fetched_as": None,
        "ua_trail": [],
        "bot_challenge": False,
        "content_measured": False,
        "not_measured_reason": None,
        "warning": None,
        "x_robots_tag": None,
        "robots_noindex_header": False,
        "robots_noindex_head": False,
        "robots_noindex_body_only": False,
        "robots_note": None,
        "possible_block_page": False,
        "caution": None,
    }

    parsed_url = urlparse(url)
    if parsed_url.scheme not in ("http", "https"):
        result["errors"].append(f"Unsupported URL scheme: {parsed_url.scheme!r}. Only http and https are allowed.")
        _mark_no_page_read(result, "the address is not an http or https address")
        return result

    try:
        response = None
        for ua_name, ua_string in FETCH_UA_SEQUENCE:
            headers = dict(DEFAULT_HEADERS)
            headers["User-Agent"] = ua_string
            response = with_page_encoding(requests.get(
                url,
                headers=headers,
                timeout=timeout,
                allow_redirects=True,
            ))
            det = looks_like_bot_challenge(
                response.status_code, response.headers, response.text
            )
            result["ua_trail"].append({
                "user_agent": ua_name,
                "status_code": response.status_code,
                "challenged": det["is_challenge"],
                "signs": det["signs"],
            })
            if not det["is_challenge"]:
                result["fetched_as"] = ua_name
                break

        if result["fetched_as"] is None:
            # Every attempt was a challenge page. Record what was received,
            # but parse NOTHING from it: its title, noindex and word count
            # describe the firewall, not the site.
            result["bot_challenge"] = True
            result["content_measured"] = False
            result["has_ssr_content"] = None
            result["status_code"] = response.status_code
            result["headers"] = dict(response.headers)
            attempts = ", ".join(t["user_agent"] for t in result["ua_trail"])
            result["not_measured_reason"] = (
                f"every fetch attempt ({attempts}) received a firewall challenge page")
            result["warning"] = BOT_CHALLENGE_WARNING.format(
                attempts=attempts, note=SPOOFED_PROBE_NOTE
            )
            result["errors"].append(result["warning"])
            return result

        # Track redirects
        if response.history:
            result["redirect_chain"] = [
                {"url": r.url, "status": r.status_code} for r in response.history
            ]

        result["status_code"] = response.status_code
        result["headers"] = dict(response.headers)

        # An error or block status, or a body with no visible text, is not
        # this page. Record status and headers, but parse NOTHING from it.
        if response.status_code >= 400:
            result["errors"].append(
                f"HTTP {response.status_code} response: page content not measured")
            _mark_no_page_read(
                result,
                f"the site answered HTTP {response.status_code}, an error or "
                "block status, so the body is not this page's content",
            )
            return result
        if _visible_word_count(response.text) == 0:
            result["errors"].append(
                f"HTTP {response.status_code} response with no visible text: "
                "page content not measured")
            _mark_no_page_read(
                result,
                f"the response (HTTP {response.status_code}) had no visible text",
            )
            return result

        result["content_measured"] = True
        result.update(robots_meta_placement(response.text))
        hdrs = _lower_headers(response.headers)
        if "x-robots-tag" in hdrs:
            result["x_robots_tag"] = hdrs["x-robots-tag"]
            result["robots_noindex_header"] = x_robots_noindex(hdrs["x-robots-tag"])
        if keep_html:
            result["raw_html"] = response.text
        signs = block_page_signs(response.text, response.headers)
        if signs:
            result["possible_block_page"] = True
            result["caution"] = block_page_caution(response.text, signs)

        # Security headers check
        security_headers = [
            "Strict-Transport-Security",
            "Content-Security-Policy",
            "X-Frame-Options",
            "X-Content-Type-Options",
            "Referrer-Policy",
            "Permissions-Policy",
        ]
        for header in security_headers:
            result["security_headers"][header] = response.headers.get(header, None)

        # Parse HTML
        soup = BeautifulSoup(response.text, "lxml")

        # Title
        title_tag = soup.find("title")
        result["title"] = title_tag.get_text(strip=True) if title_tag else None

        # Meta tags
        for meta in soup.find_all("meta"):
            name = meta.get("name", meta.get("property", ""))
            content = meta.get("content", "")
            if name and content:
                result["meta_tags"][name.lower()] = content
                if name.lower() == "description":
                    result["description"] = content

        # Canonical
        canonical = soup.find("link", rel="canonical")
        result["canonical"] = canonical.get("href") if canonical else None

        # Headings
        for level in range(1, 7):
            for heading in soup.find_all(f"h{level}"):
                text = heading.get_text(strip=True)
                result["heading_structure"].append({"level": level, "text": text})
                if level == 1:
                    result["h1_tags"].append(text)

        # Structured data (JSON-LD) — extract before decompose() mutates the tree.
        # Flatten @graph and top-level arrays so each entity is its own block with
        # its own @type; otherwise a single {"@graph":[...]} block (what Next.js and
        # most CMSs emit) reports as one block with @type None and looks empty.
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                raw = script.string or script.get_text()
                data = json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                result["errors"].append("Invalid JSON-LD detected")
                continue
            for node in (data if isinstance(data, list) else [data]):
                if isinstance(node, dict) and isinstance(node.get("@graph"), list):
                    result["structured_data"].extend(node["@graph"])
                else:
                    result["structured_data"].append(node)

        # SSR check — must run BEFORE decompose() mutates the tree
        js_app_roots = soup.find_all(
            id=re.compile(r"(app|root|__next|__nuxt)", re.I)
        )

        # Check SSR by measuring content inside framework root divs
        # before decompose() strips elements from the tree
        ssr_check_results = []
        for root_el in js_app_roots:
            inner_text = root_el.get_text(strip=True)
            ssr_check_results.append({
                "id": root_el.get("id", "unknown"),
                "text_length": len(inner_text),
            })

        # Text content — decompose non-content elements (destructive)
        for element in soup.find_all(["script", "style", "nav", "footer", "header"]):
            element.decompose()
        text = soup.get_text(separator=" ", strip=True)
        result["text_content"] = text
        result["word_count"] = len(text.split())

        # Links
        parsed_url = urlparse(url)
        base_domain = parsed_url.netloc
        for link in soup.find_all("a", href=True):
            href = urljoin(url, link["href"])
            link_text = link.get_text(strip=True)
            parsed_href = urlparse(href)
            if parsed_href.netloc == base_domain:
                result["internal_links"].append({"url": href, "text": link_text})
            elif parsed_href.scheme in ("http", "https"):
                result["external_links"].append({"url": href, "text": link_text})

        # Images
        for img in soup.find_all("img"):
            img_data = {
                "src": img.get("src", ""),
                "alt": img.get("alt", ""),
                "width": img.get("width"),
                "height": img.get("height"),
                "loading": img.get("loading"),
            }
            result["images"].append(img_data)

        # SSR assessment — use pre-decompose measurements + overall content
        if js_app_roots:
            for check in ssr_check_results:
                # Only flag as client-rendered if both the root div has
                # minimal content AND the overall page has little text.
                # Sites using SSR/prerendering (WordPress, LiteSpeed Cache,
                # Prerender.io) will have substantial text despite having
                # framework-style root divs.
                if check["text_length"] < 50 and result["word_count"] < 200:
                    result["has_ssr_content"] = False
                    result["errors"].append(
                        f"Possible client-side only rendering detected: "
                        f"#{check['id']} has minimal server-rendered content "
                        f"({result['word_count']} words on page)"
                    )

    except requests.exceptions.Timeout:
        result["errors"].append(f"Timeout after {timeout} seconds")
        _mark_no_page_read(result, f"the site did not answer within {timeout} seconds")
    except requests.exceptions.ConnectionError as e:
        result["errors"].append(f"Connection error: {str(e)}")
        _mark_no_page_read(
            result,
            "the connection failed; this includes a rejected or mismatched "
            "security certificate",
        )
    except Exception as e:
        result["errors"].append(f"Unexpected error: {str(e)}")
        _mark_no_page_read(result, "the fetch stopped with an unexpected error")

    return result


def fetch_robots_txt(url: str, timeout: int = 15) -> dict:
    """Fetch and parse robots.txt for AI crawler directives."""
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"

    ai_crawlers = [
        "GPTBot",
        "OAI-SearchBot",
        "ChatGPT-User",
        "ClaudeBot",
        "anthropic-ai",
        "PerplexityBot",
        "CCBot",
        "Bytespider",
        "cohere-ai",
        "Google-Extended",
        "GoogleOther",
        "Applebot-Extended",
        "FacebookBot",
        "Amazonbot",
    ]

    result = {
        "url": robots_url,
        "exists": False,
        "content": "",
        "ai_crawler_status": {},
        "cloudflare_managed": False,
        "sitemaps": [],
        "errors": [],
        "bot_challenge": False,
        "warning": None,
    }

    try:
        response = with_page_encoding(requests.get(robots_url, headers=DEFAULT_HEADERS, timeout=timeout))

        det = looks_like_bot_challenge(response.status_code, response.headers, response.text)
        if det["is_challenge"]:
            # A challenge page is not the robots.txt file: parse nothing.
            result["bot_challenge"] = True
            result["warning"] = (
                f"robots.txt could not be read: the request received a firewall "
                f"challenge page (HTTP {response.status_code}; "
                f"{'; '.join(det['signs'])}). Crawler rules were not measured; "
                "report them as 'could not verify'.")
            result["errors"].append(result["warning"])
        elif response.status_code == 200:
            result["exists"] = True
            result["content"] = response.text
            # Cloudflare's managed robots.txt prepends this block to the origin
            # file and disallows GPTBot, ClaudeBot, Google-Extended and others,
            # often without the site owner realising it is switched on.
            result["cloudflare_managed"] = (
                "# begin cloudflare managed content" in response.text.lower()
            )

            # Parse for each AI crawler
            lines = response.text.split("\n")
            current_agent = None
            agent_rules = {}

            for line in lines:
                line = line.strip()
                if line.lower().startswith("user-agent:"):
                    current_agent = line.split(":", 1)[1].strip()
                    if current_agent not in agent_rules:
                        agent_rules[current_agent] = []
                elif line.lower().startswith("disallow:") and current_agent:
                    path = line.split(":", 1)[1].strip()
                    agent_rules[current_agent].append(
                        {"directive": "Disallow", "path": path}
                    )
                elif line.lower().startswith("allow:") and current_agent:
                    path = line.split(":", 1)[1].strip()
                    agent_rules[current_agent].append(
                        {"directive": "Allow", "path": path}
                    )
                elif line.lower().startswith("sitemap:"):
                    sitemap_url = line.split(":", 1)[1].strip()
                    # Handle case where "Sitemap:" splits off the "http"
                    if not sitemap_url.startswith("http"):
                        sitemap_url = "http" + sitemap_url
                    result["sitemaps"].append(sitemap_url)

            # Determine status for each AI crawler
            for crawler in ai_crawlers:
                if crawler in agent_rules:
                    rules = agent_rules[crawler]
                    if any(
                        r["directive"] == "Disallow" and r["path"] == "/"
                        for r in rules
                    ):
                        result["ai_crawler_status"][crawler] = "BLOCKED"
                    elif any(
                        r["directive"] == "Disallow" and r["path"] for r in rules
                    ):
                        result["ai_crawler_status"][crawler] = "PARTIALLY_BLOCKED"
                    else:
                        result["ai_crawler_status"][crawler] = "ALLOWED"
                elif "*" in agent_rules:
                    wildcard_rules = agent_rules["*"]
                    if any(
                        r["directive"] == "Disallow" and r["path"] == "/"
                        for r in wildcard_rules
                    ):
                        result["ai_crawler_status"][crawler] = "BLOCKED_BY_WILDCARD"
                    else:
                        result["ai_crawler_status"][crawler] = "ALLOWED_BY_DEFAULT"
                else:
                    result["ai_crawler_status"][crawler] = "NOT_MENTIONED"

        elif response.status_code == 404:
            result["errors"].append("No robots.txt found (404)")
            for crawler in ai_crawlers:
                result["ai_crawler_status"][crawler] = "NO_ROBOTS_TXT"
        else:
            result["errors"].append(
                f"Unexpected status code: {response.status_code}"
            )

    except Exception as e:
        result["errors"].append(f"Error fetching robots.txt: {str(e)}")

    return result


def fetch_llms_txt(url: str, timeout: int = 15) -> dict:
    """Check for llms.txt file."""
    parsed = urlparse(url)
    llms_url = f"{parsed.scheme}://{parsed.netloc}/llms.txt"
    llms_full_url = f"{parsed.scheme}://{parsed.netloc}/llms-full.txt"

    result = {
        "llms_txt": {"url": llms_url, "exists": False, "content": "",
                     "status_code": None, "challenged": False},
        "llms_full_txt": {"url": llms_full_url, "exists": False, "content": "",
                          "status_code": None, "challenged": False},
        "errors": [],
        "warning": None,
    }

    challenged = []
    for key, check_url in [("llms_txt", llms_url), ("llms_full_txt", llms_full_url)]:
        try:
            response = with_page_encoding(requests.get(
                check_url, headers=DEFAULT_HEADERS, timeout=timeout
            ))
            result[key]["status_code"] = response.status_code
            det = looks_like_bot_challenge(
                response.status_code, response.headers, response.text)
            if det["is_challenge"]:
                # A challenge page is neither the file nor proof it is missing.
                result[key]["challenged"] = True
                challenged.append(check_url)
            elif response.status_code == 200:
                result[key]["exists"] = True
                result[key]["content"] = response.text
        except Exception as e:
            result["errors"].append(f"Error checking {check_url}: {str(e)}")

    if challenged:
        result["warning"] = (
            "Could not verify " + ", ".join(challenged) + ": the request received a "
            "firewall challenge page, so whether the file exists was not measured.")
        result["errors"].append(result["warning"])
    return result


def extract_content_blocks(html: str) -> list:
    """Extract content blocks for citability analysis."""
    soup = BeautifulSoup(html, "lxml")

    # Remove non-content elements
    for element in soup.find_all(
        ["script", "style", "nav", "footer", "header", "aside"]
    ):
        element.decompose()

    blocks = []
    # Extract content sections (between headings)
    current_heading = None
    current_content = []

    for element in soup.find_all(
        ["h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "table", "blockquote"]
    ):
        tag = element.name

        if tag.startswith("h"):
            # Save previous block
            if current_content:
                text = " ".join(current_content)
                word_count = len(text.split())
                blocks.append(
                    {
                        "heading": current_heading,
                        "content": text,
                        "word_count": word_count,
                        "tag_types": list(
                            set(
                                [
                                    e.name
                                    for e in element.find_all_previous(
                                        ["p", "ul", "ol", "table"]
                                    )
                                ]
                            )
                        ),
                    }
                )
            current_heading = element.get_text(strip=True)
            current_content = []
        else:
            text = element.get_text(strip=True)
            if text:
                current_content.append(text)

    # Don't forget the last block
    if current_content:
        text = " ".join(current_content)
        blocks.append(
            {
                "heading": current_heading,
                "content": text,
                "word_count": len(text.split()),
            }
        )

    return blocks


def crawl_sitemap(url: str, max_pages: int = 50, timeout: int = 15,
                  trail: list = None) -> list:
    """Crawl sitemap.xml to discover pages.

    Pass a list as `trail` to receive one entry per top-level sitemap URL
    tried: url, status_code, challenged. A challenged sitemap is not parsed.
    """
    parsed = urlparse(url)
    sitemap_urls = [
        f"{parsed.scheme}://{parsed.netloc}/sitemap.xml",
        f"{parsed.scheme}://{parsed.netloc}/sitemap_index.xml",
        f"{parsed.scheme}://{parsed.netloc}/sitemap/",
    ]

    discovered_pages = set()

    for sitemap_url in sitemap_urls:
        try:
            response = with_page_encoding(requests.get(
                sitemap_url, headers=DEFAULT_HEADERS, timeout=timeout
            ))
            det = looks_like_bot_challenge(
                response.status_code, response.headers, response.text)
            if trail is not None:
                trail.append({"url": sitemap_url, "status_code": response.status_code,
                              "challenged": det["is_challenge"]})
            if det["is_challenge"]:
                continue
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, "lxml")

                # Check for sitemap index
                for sitemap in soup.find_all("sitemap"):
                    loc = sitemap.find("loc")
                    if loc:
                        # Fetch child sitemap
                        try:
                            child_resp = with_page_encoding(requests.get(
                                loc.text.strip(),
                                headers=DEFAULT_HEADERS,
                                timeout=timeout,
                            ))
                            if child_resp.status_code == 200:
                                child_soup = BeautifulSoup(child_resp.text, "lxml")
                                for url_tag in child_soup.find_all("url"):
                                    loc_tag = url_tag.find("loc")
                                    if loc_tag:
                                        discovered_pages.add(loc_tag.text.strip())
                                    if len(discovered_pages) >= max_pages:
                                        break
                        except Exception:
                            pass
                    if len(discovered_pages) >= max_pages:
                        break

                # Direct URL entries
                for url_tag in soup.find_all("url"):
                    loc = url_tag.find("loc")
                    if loc:
                        discovered_pages.add(loc.text.strip())
                    if len(discovered_pages) >= max_pages:
                        break

                if discovered_pages:
                    break

        except Exception:
            continue

    return list(discovered_pages)[:max_pages]


NO_BLOCKS_NOTE = (
    "No content blocks were extracted because no page was read; see warning."
)


def _blocks(target_url: str) -> dict:
    """Content blocks, behind the same challenge / no-page guard as fetch_page."""
    page = fetch_page(target_url, keep_html=True)
    html = page.pop("raw_html", None)
    data = {
        "url": target_url,
        "status_code": page["status_code"],
        "fetched_as": page["fetched_as"],
        "ua_trail": page["ua_trail"],
        "content_measured": bool(page["content_measured"] and html is not None),
        "warning": page["warning"],
        "possible_block_page": page["possible_block_page"],
        "caution": page["caution"],
        "blocks": [],
        "note": None,
    }
    if data["content_measured"]:
        data["blocks"] = extract_content_blocks(html)
    else:
        data["note"] = NO_BLOCKS_NOTE
    return data


def _sitemap(target_url: str) -> dict:
    trail = []
    pages = crawl_sitemap(target_url, trail=trail)
    data = {"pages": pages, "count": len(pages), "trail": trail, "warning": None}
    challenged = [t["url"] for t in trail if t["challenged"]]
    if challenged and not pages:
        data["warning"] = (
            "Could not verify the sitemap: " + ", ".join(challenged) + " received a "
            "firewall challenge page. A count of 0 here does not mean there is no sitemap.")
    return data


USAGE = """\
Usage: python fetch_page.py <url> [mode]
Modes: page (default), robots, llms, sitemap, blocks, full, verify
  verify: fetch the page, then re-fetch with a different user-agent
          and report confirmed / differs / could_not_verify
  Every mode checks for firewall challenge pages; when content_measured
  is false or warning is set, nothing about the page was measured.
  When caution is set, the page may be a block page served with a normal
  status: confirm it in a real browser before reporting its noindex or
  thin content."""


def main(argv) -> int:
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(USAGE)
        return 0 if len(argv) >= 2 else 1

    target_url = argv[1]
    mode = argv[2] if len(argv) > 2 else "page"

    if mode == "page":
        data = fetch_page(target_url)
    elif mode == "robots":
        data = fetch_robots_txt(target_url)
    elif mode == "llms":
        data = fetch_llms_txt(target_url)
    elif mode == "sitemap":
        data = _sitemap(target_url)
    elif mode == "blocks":
        data = _blocks(target_url)
    elif mode == "verify":
        page = fetch_page(target_url)
        data = {"page": page,
                "second_user_agent_check": second_user_agent_check(target_url, page),
                "user_agent_note": CRAWLER_UA_NOTE}
    elif mode == "full":
        page = fetch_page(target_url)
        robots = fetch_robots_txt(target_url)
        llms = fetch_llms_txt(target_url)
        sitemap_check = _sitemap(target_url)
        data = {
            "page": page,
            "robots": robots,
            "llms": llms,
            # "sitemap" keeps its original shape (a list of page URLs) so an
            # existing reader does not break; the trail and warning are in
            # "sitemap_check".
            "sitemap": sitemap_check["pages"],
            "sitemap_check": sitemap_check,
        }
    else:
        print(f"Unknown mode: {mode}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2

    print(json.dumps(data, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
