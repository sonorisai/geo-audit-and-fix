#!/usr/bin/env python3
"""
Shared code for the audit data file (GEO-AUDIT-DATA.json).

One data file is the record of an audit. The PDF payload (build_report_payload.py)
and the fix file (build_fix_file.py) are both made from it, so they always agree.
This module reads the file, checks it, fills in the standard fixes from
finding_catalog.json, and writes the sentences that say how the audit was done.

Standard library only. Nothing here goes to the network.
"""

import copy
import datetime
import difflib
import functools
import hashlib
import ipaddress
import json
import math
import os
import re
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CATALOG_PATH = os.path.join(SCRIPT_DIR, "finding_catalog.json")
SCHEMA_VERSION = "1"
DATA_FILE = "GEO-AUDIT-DATA.json"

# Percent of the overall score. They add up to 100.
CATEGORY_WEIGHTS = {
    "ai_citability": 25,
    "brand_authority": 20,
    "content_eeat": 20,
    "technical": 15,
    "schema": 10,
    "platform_optimization": 10,
}
CATEGORY_NAMES = {
    "ai_citability": "AI citability",
    "brand_authority": "Brand authority",
    "content_eeat": "Content",
    "technical": "Technical",
    "schema": "Structured data",
    "platform_optimization": "Platforms",
}
# Data key -> the name printed in the report, in the report's order.
PLATFORM_NAMES = {
    "google_aio": "Google AI Overviews",
    "chatgpt": "ChatGPT",
    "perplexity": "Perplexity",
    "gemini": "Google Gemini",
    "bing_copilot": "Bing Copilot",
}
SEVERITIES = ("critical", "high", "medium", "low", "pass")
EVIDENCE_LABELS = ("measured", "search-based", "assumed", "could-not-verify")
LANES = ("fix-now", "draft-for-approval", "owner-task")
ACCESS = ("site-code", "cms-admin", "hosting-or-firewall", "google-business-profile",
          "search-console", "bing-webmaster", "third-party-listing", "none")
LOG_STATUSES = ("fixed", "drafted", "waiting-on-owner", "not-doing", "did-not-work")
SITE_PLATFORMS = ("wordpress", "shopify", "wix", "squarespace", "webflow",
                  "site-builder", "custom", "unknown")
MEASUREMENT_MODES = ("raw-html", "rendered", "both")

TOP_KEYS = ("schema_version", "audit", "client", "scores", "baseline", "crawler_access",
            "executive_summary", "quick_wins", "medium_term", "strategic", "week_plan",
            "recommended_fixes", "comparison_stats", "cover_callout", "not_measured", "findings")
CLIENT_KEYS = ("logo_path", "logo_color", "brand_text_color", "brand_accent_color", "logo_box")
FINDING_KEYS = ("id", "title", "severity", "category", "evidence_label", "evidence", "pages",
                "why_it_matters", "description", "fix")
FIX_KEYS = ("lane", "access", "steps", "verify", "status", "status_note", "status_date")

ID_PATTERN = re.compile(r"[A-Z][A-Z0-9]*(-[A-Z0-9]+)+")
HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")


class DataFileError(Exception):
    """The file cannot be read at all. The text is ready to show the user."""


# ---------------------------------------------------------------------------
# Text
# ---------------------------------------------------------------------------

_BREAKS = re.compile("\r\n|[\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]")
# Characters that are not seen but change or hide what is read: control
# characters, text-direction switches, zero-width marks and tag characters.
_UNSEEN = re.compile("[\x00-\x08\x0e-\x1b\x1f\x7f-\x84\x86-\x9f\u061c\u200b\u200e\u200f"
                     "\u202a-\u202e\u2060-\u206f\ufeff\ufff9-\ufffb"
                     "\U000e0000-\U000e007f\U000e0100-\U000e01ef]")
_HALF_CHARACTER = re.compile("[\ud800-\udfff]")


def clean_lines(text):
    """The text as a list of lines, split at every character that any program
    treats as a line break, with unseen characters taken out."""
    lines = []
    for line in _BREAKS.split(str(text)):
        line = _UNSEEN.sub("", line).replace("\t", "    ")
        lines.append(_HALF_CHARACTER.sub("\ufffd", line))
    return lines


def one_line(text):
    return " ".join(part.strip() for part in clean_lines(text) if part.strip())


def show(value):
    """A value as it is quoted in a message: short, on one line."""
    if isinstance(value, str):
        text = one_line(value)
        return '"%s"' % (text if len(text) <= 80 else text[:77] + "...")
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        return "an object"
    if isinstance(value, list):
        return "a list"
    return one_line(repr(value))[:80]


# ---------------------------------------------------------------------------
# Reading and writing
# ---------------------------------------------------------------------------

def _no_repeated_keys(pairs):
    found = {}
    for key, value in pairs:
        if key in found:
            raise ValueError("the name %s is used twice in the same place" % show(key))
        found[key] = value
    return found


def _no_constants(name):
    raise ValueError("%s is not a number that can be used here" % name)


def read_text(path):
    """The file as text, without a byte order mark. Raises DataFileError."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        raise DataFileError("ERROR: %s does not exist." % path)
    except OSError as exc:
        raise DataFileError("ERROR: %s cannot be opened: %s" % (path, exc.strerror or exc))
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DataFileError("ERROR: %s is not saved as UTF-8 text. Save it again as UTF-8." % path)


def load_data(path):
    text = read_text(path)
    try:
        return json.loads(text, object_pairs_hook=_no_repeated_keys,
                          parse_constant=_no_constants)
    except json.JSONDecodeError as exc:
        raise DataFileError("ERROR: %s is not valid JSON: line %d, column %d: %s"
                            % (path, exc.lineno, exc.colno, exc.msg))
    except ValueError as exc:
        raise DataFileError("ERROR: %s cannot be used: %s" % (path, one_line(exc)))
    except RecursionError:
        raise DataFileError("ERROR: %s cannot be used: it is nested too deeply." % path)


def write_text(path, text):
    """Write the whole file or nothing. Raises DataFileError."""
    folder = os.path.dirname(os.path.abspath(path))
    temporary = None
    try:
        handle, temporary = tempfile.mkstemp(prefix=".geo-", suffix=".tmp", dir=folder)
        with os.fdopen(handle, "wb") as fh:
            fh.write(text.encode("utf-8"))
        if os.path.exists(path):
            os.chmod(temporary, os.stat(path).st_mode & 0o777)
        elif os.name != "nt":
            mask = os.umask(0)
            os.umask(mask)
            os.chmod(temporary, 0o666 & ~mask)
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        raise DataFileError("ERROR: %s cannot be written: %s" % (path, exc.strerror or exc))
    finally:
        if temporary and os.path.exists(temporary):
            os.remove(temporary)


def to_json(data):
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if _HALF_CHARACTER.search(text):
        text = json.dumps(data, indent=2)
    return text + "\n"


def fingerprint(value):
    text = json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def data_fingerprint(data):
    """Changes when the audit changes, but not when only fix progress is recorded."""
    kept = copy.deepcopy(data)
    for finding in kept.get("findings", []):
        if isinstance(finding.get("fix"), dict):
            for key in ("status", "status_note", "status_date"):
                finding["fix"].pop(key, None)
        if not finding.get("fix"):
            finding.pop("fix", None)
    return fingerprint(kept)


def stamp_payload(payload, data, name):
    """Lets the report tell that its input still is what the data file says."""
    payload["built_from"] = {"file": name, "data": data_fingerprint(data),
                             "content": fingerprint(payload)}
    return payload


def payload_problem(payload, folder):
    """Why this payload must not be drawn, or None."""
    again = "Build it again with build_report_payload.py, then make the report."
    stamp = payload.get("built_from") if isinstance(payload, dict) else None
    if stamp is None:
        if folder and os.path.exists(os.path.join(folder, DATA_FILE)):
            return ("there is a %s in this folder, but this input was not made from it. %s"
                    % (DATA_FILE, again))
        return None
    if not isinstance(stamp, dict):
        return "its \"built_from\" part was changed by hand. " + again
    rest = {key: value for key, value in payload.items() if key != "built_from"}
    if stamp.get("content") != fingerprint(rest):
        return ("it was changed by hand after it was built. Correct %s instead. %s"
                % (stamp.get("file") or DATA_FILE, again))
    path = os.path.join(folder or "", os.path.basename(str(stamp.get("file") or DATA_FILE)))
    if folder and os.path.exists(path):
        try:
            now = data_fingerprint(load_data(path))
        except (DataFileError, AttributeError, TypeError):
            return "%s can no longer be read. Correct it. %s" % (path, again)
        if now != stamp.get("data"):
            return "%s has changed since this input was built. %s" % (path, again)
    return None


def same_file(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def safe_output():
    """Printing a name the terminal has no letters for must not stop the work."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")


def print_problems(path, problems):
    print("%s has %d problem%s:" % (path, len(problems), "" if len(problems) == 1 else "s"),
          file=sys.stderr)
    for problem in problems:
        print("  - " + problem, file=sys.stderr)


# ---------------------------------------------------------------------------
# The list of known findings
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def load_catalog():
    return load_data(CATALOG_PATH)


@functools.lru_cache(maxsize=None)
def catalog_entries():
    """{id: entry} in the order of the file."""
    return {entry["id"]: entry for entry in load_catalog()["findings"]}


def resolve_finding(finding):
    """A copy of the finding with everything it leaves out filled in from the
    catalogue. What the audit wrote always wins. "verify" is taken as one piece:
    the audit's own check is never paired with the standard expected result."""
    full = copy.deepcopy(finding)
    entry = catalog_entries().get(full.get("id"))
    if entry is None or full.get("severity") == "pass":
        return full
    if full.get("title") is None:
        full["title"] = entry["default_title"]
    if full.get("why_it_matters") is None:
        full["why_it_matters"] = entry["why_it_matters"]
    fix = full.get("fix")
    if fix is None:
        fix = full["fix"] = {}
    if isinstance(fix, dict):
        for key in ("lane", "access", "verify"):
            if fix.get(key) is None:
                fix[key] = copy.deepcopy(entry[key])
    return full


# ---------------------------------------------------------------------------
# Small checks
# ---------------------------------------------------------------------------

def is_text(value):
    return isinstance(value, str) and bool(one_line(value))


def is_whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def is_score(value):
    return is_whole(value) and 0 <= value <= 100


def is_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        datetime.date(int(value[:4]), int(value[5:7]), int(value[8:]))
    except ValueError:
        return False
    return True


def is_month_label(value):
    if not isinstance(value, str):
        return False
    match = re.fullmatch(r"([A-Za-z]+) ([0-9]{4})", value)
    return bool(match) and match.group(1) in MONTHS + tuple(m[:3] for m in MONTHS)


def month_label(date):
    return "%s %s" % (MONTHS[int(date[5:7]) - 1], date[:4])


def long_date(date):
    return "%s %d, %s" % (MONTHS[int(date[5:7]) - 1], int(date[8:]), date[:4])


_URL = re.compile(r"(https?://)((?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\])(?::[0-9]{1,5})?)"
                  r"(?:[/?#][^\s\"'`<>\\^{}|;$]*)?")


def site_origin(url):
    """https://www.example.com/a/b -> https://www.example.com"""
    match = _URL.fullmatch(url)
    return match.group(1) + match.group(2)


def site_host(url):
    """The host name alone, without the port and a leading www."""
    host = re.sub(r":[0-9]+$", "", _URL.fullmatch(url).group(2)).lower()
    return host[4:] if host.startswith("www.") else host


def is_local(url):
    host = site_host(url)
    try:
        address = ipaddress.ip_address(host.strip("[]"))
        return address.is_loopback or address.is_private or address.is_link_local
    except ValueError:
        return host == "localhost" or host.endswith((".localhost", ".test", ".local"))


def weighted_total(scores):
    """The overall score for six category scores. A half rounds up.
    Whole-number arithmetic, so no half is lost to a rounding error."""
    hundredths = sum(CATEGORY_WEIGHTS[key] * scores[key] for key in CATEGORY_WEIGHTS)
    return (hundredths + 50) // 100


# ---------------------------------------------------------------------------
# The checks
# ---------------------------------------------------------------------------

class _Checker:

    def __init__(self):
        self.problems = []

    def add(self, text, *values):
        self.problems.append(one_line(text % values if values else text))

    def text(self, where, holder, key, optional=False):
        if optional and holder.get(key) is None:
            return
        if key not in holder:
            self.add("%s: %s is missing.", where, key)
        elif not is_text(holder[key]):
            self.add("%s: %s must be text that is not empty, not %s.", where, key,
                     show(holder[key]))

    def choice(self, where, holder, key, allowed):
        """True when the value is one of the allowed ones."""
        if holder.get(key) is None:
            self.add("%s: %s is missing. Use one of: %s.", where, key, ", ".join(allowed))
        elif not isinstance(holder[key], str) or holder[key] not in allowed:
            self.add("%s: %s is %s. Use one of: %s.", where, key, show(holder[key]),
                     ", ".join(allowed))
        else:
            return True
        return False

    def texts(self, where, value, may_be_empty=True):
        if not isinstance(value, list) or not all(is_text(item) for item in value):
            self.add("%s must be a list of texts, none of them empty.", where)
        elif not value and not may_be_empty:
            self.add("%s is empty.", where)
        else:
            return True
        return False

    def known_keys(self, where, holder, allowed):
        for key in holder:
            if key in allowed or key.startswith("_"):
                continue
            near = difflib.get_close_matches(key, allowed, 1)
            self.add("%s: %s is not a field of this file%s", where, show(key),
                     ". Did you mean %s?" % near[0] if near else ", so nothing would print it.")

    # -- the parts of the file ------------------------------------------------

    def audit(self, audit):
        if not isinstance(audit, dict):
            self.add("audit must be an object with the audit's details.")
            return
        for key in ("business_type", "fetched_as", "tool"):
            self.text("audit", audit, key)
        self.text("audit", audit, "brand_name")
        if is_text(audit.get("brand_name")) and re.search("[<>]", audit["brand_name"]):
            self.add("audit: brand_name may not contain < or >.")
        url = audit.get("url")
        if not isinstance(url, str) or not _URL.fullmatch(url):
            self.add("audit: url is %s. It must be a full web address that starts with http:// "
                     "or https://, without spaces, quotes or semicolons.", show(url))
        if not is_date(audit.get("date")):
            self.add("audit: date is %s. It must be a real date written YYYY-MM-DD.",
                     show(audit.get("date")))
        if not is_whole(audit.get("pages_analyzed")) or audit["pages_analyzed"] < 1:
            self.add("audit: pages_analyzed is %s. It must be a whole number, 1 or more.",
                     show(audit.get("pages_analyzed")))
        self.choice("audit", audit, "measurement_mode", MEASUREMENT_MODES)
        platform = audit.get("site_platform")
        if not isinstance(platform, dict):
            self.add('audit: site_platform must be an object with "name" and "evidence".')
        else:
            self.choice("audit: site_platform", platform, "name", SITE_PLATFORMS)
            self.text("audit: site_platform", platform, "evidence")

    def client(self, client):
        if not isinstance(client, dict):
            self.add("client must be an object, or be left out.")
            return
        self.known_keys("client", client, CLIENT_KEYS)
        self.text("client", client, "logo_path", optional=True)
        for key in ("logo_color", "brand_text_color", "brand_accent_color"):
            value = client.get(key)
            if value is not None and not (isinstance(value, str) and HEX_COLOR.fullmatch(value)):
                self.add("client: %s is %s. It must be a colour written like #C79977.", key,
                         show(value))
        box = client.get("logo_box")
        if box is not None and not (isinstance(box, list) and len(box) == 2 and all(
                isinstance(n, (int, float)) and not isinstance(n, bool) and 0 < n <= 1000
                for n in box)):
            self.add("client: logo_box must be two numbers, [width, height].")

    def scores(self, scores):
        """The category scores when all six can be used, else None."""
        if not isinstance(scores, dict):
            self.add('scores must be an object with "overall", "categories" and "platforms".')
            return None
        usable = {}
        categories = scores.get("categories")
        if not isinstance(categories, dict):
            self.add("scores: categories must be an object with the six categories.")
        else:
            self.known_keys("scores: categories", categories, tuple(CATEGORY_WEIGHTS))
            for key in CATEGORY_WEIGHTS:
                part = categories.get(key)
                if key not in categories:
                    self.add("scores: categories has no %s. All six are needed.", key)
                elif not isinstance(part, dict):
                    self.add('scores: %s must be an object with "score" and "carried_forward".',
                             key)
                else:
                    if not is_score(part.get("score")):
                        self.add("scores: %s has the score %s. It must be a whole number from "
                                 "0 to 100.", key, show(part.get("score")))
                    else:
                        usable[key] = part["score"]
                    if not isinstance(part.get("carried_forward"), bool):
                        self.add("scores: %s needs carried_forward: true or false.", key)
        overall = scores.get("overall")
        if not is_score(overall):
            self.add("scores: overall is %s. It must be a whole number from 0 to 100.",
                     show(overall))
        elif len(usable) == len(CATEGORY_WEIGHTS) and overall != weighted_total(usable):
            self.add("scores: overall is %d, but the six category scores give %s: it should be "
                     "%d.", overall, "a weighted average of %d" % weighted_total(usable),
                     weighted_total(usable))
        platforms = scores.get("platforms")
        if not isinstance(platforms, dict):
            self.add("scores: platforms must be an object with the five platforms.")
        else:
            self.known_keys("scores: platforms", platforms, tuple(PLATFORM_NAMES))
            for key, name in PLATFORM_NAMES.items():
                if key not in platforms:
                    self.add("scores: platforms has no %s (%s). All five are needed.", key, name)
                elif not is_score(platforms[key]):
                    self.add("scores: platforms: %s is %s. It must be a whole number from 0 to "
                             "100.", key, show(platforms[key]))
        return usable

    def baseline(self, baseline):
        """The earlier category scores that can be used."""
        if not isinstance(baseline, dict):
            self.add("baseline must be an object, or be left out.")
            return {}
        self.known_keys("baseline", baseline, ("label", "overall", "categories", "note"))
        if not is_month_label(baseline.get("label")):
            self.add('baseline: label is %s. It must be a month and a year only, such as '
                     '"November 2025". Put anything else in note.', show(baseline.get("label")))
        self.text("baseline", baseline, "note", optional=True)
        categories = baseline.get("categories", {})
        if not isinstance(categories, dict):
            self.add("baseline: categories must be an object of category scores.")
            return {}
        self.known_keys("baseline: categories", categories, tuple(CATEGORY_WEIGHTS))
        usable = {k: v for k, v in categories.items() if k in CATEGORY_WEIGHTS and is_score(v)}
        for key in categories:
            if key in CATEGORY_WEIGHTS and key not in usable:
                self.add("baseline: %s is %s. It must be a whole number from 0 to 100.", key,
                         show(categories[key]))
        if baseline.get("overall") is not None:
            missing = [key for key in CATEGORY_WEIGHTS if key not in categories]
            if not is_score(baseline["overall"]):
                self.add("baseline: overall is %s. It must be a whole number from 0 to 100.",
                         show(baseline["overall"]))
            elif missing:
                self.add("baseline: a comparison needs all six earlier category scores. "
                         "Missing: %s.", ", ".join(missing))
        return usable

    def carried(self, categories, has_baseline, earlier):
        if not isinstance(categories, dict):
            return
        for key in CATEGORY_WEIGHTS:
            part = categories.get(key)
            if not isinstance(part, dict) or part.get("carried_forward") is not True \
                    or not is_score(part.get("score")):
                continue
            if not has_baseline:
                self.add("scores: %s is marked carried_forward, but there is no baseline it could "
                         "come from. Run this again with --baseline and the earlier data file, "
                         "or measure the category again.", key)
            elif key not in earlier:
                self.add("scores: %s is marked carried_forward, but the baseline has no score "
                         "for it.", key)
            elif earlier[key] != part["score"]:
                self.add("scores: %s is marked carried_forward with the score %d, but the "
                         "baseline says %d. A carried score does not change.", key,
                         part["score"], earlier[key])

    def crawlers(self, crawlers):
        if not isinstance(crawlers, dict) or not crawlers:
            self.add("crawler_access must be an object with at least one crawler.")
            return
        for name, row in crawlers.items():
            where = "Crawler %s" % one_line(name)
            if not one_line(name) or not isinstance(row, dict):
                self.add('%s: must be an object with "status", "platform", "recommendation" and '
                         '"evidence_label".', where)
                continue
            for key in ("status", "platform", "recommendation"):
                self.text(where, row, key)
            label_ok = self.choice(where, row, "evidence_label", EVIDENCE_LABELS)
            status = row.get("status")
            if not is_text(status) or "allow" not in status.lower():
                continue
            # The report prints any status with "allow" in it in green.
            if re.search(r"disallow|\bnot\b|n't|block|unknown|verif", status, re.I):
                self.add('%s: status is %s. Anything with "allow" in it prints in green as '
                         'allowed. Write "Allowed", "Blocked" or "Could not verify".', where,
                         show(status))
            elif label_ok and row["evidence_label"] == "could-not-verify":
                self.add("%s: the evidence_label is could-not-verify, so its status cannot say "
                         'it is allowed. Write "Could not verify".', where)

    def report_parts(self, data):
        self.text("The file", data, "executive_summary")
        for key, needed in (("quick_wins", True), ("not_measured", True),
                            ("medium_term", False), ("strategic", False)):
            if key not in data:
                if needed:
                    self.add("The file: %s is missing. It must be a list of texts.", key)
            else:
                self.texts(key, data[key])
        week_plan = data.get("week_plan", {})
        if not isinstance(week_plan, dict):
            self.add('week_plan must be an object like {"Week 1: theme": ["item"]}.')
        else:
            for week, items in week_plan.items():
                if not one_line(week):
                    self.add("week_plan: one week has no name.")
                else:
                    self.texts("week_plan: %s" % one_line(week), items)
        self.rows("recommended_fixes", data.get("recommended_fixes", []),
                  ("title", "description", "impact"))
        stats = data.get("comparison_stats", [])
        if not isinstance(stats, list) or not all(isinstance(row, dict) for row in stats):
            self.add("comparison_stats must be a list of {metric, baseline, current}.")
        else:
            for number, row in enumerate(stats, 1):
                self.text("comparison_stats item %d" % number, row, "metric")
                for key in ("baseline", "current"):
                    value = row.get(key)
                    if not is_text(value) and (isinstance(value, bool) or not isinstance(
                            value, (int, float)) or not math.isfinite(value)):
                        self.add("comparison_stats item %d: %s must be a number or text, not %s.",
                                 number, key, show(value))
        callout = data.get("cover_callout")
        if "cover_callout" in data:
            if not isinstance(callout, dict):
                self.add("cover_callout must be an object {headline, body, accent}.")
            else:
                self.text("cover_callout", callout, "headline")
                self.text("cover_callout", callout, "body", optional=True)
                accent = callout.get("accent")
                if accent is not None and not (isinstance(accent, str)
                                               and HEX_COLOR.fullmatch(accent)):
                    self.add("cover_callout: accent must be a colour written like #C79977.")

    def rows(self, name, value, fields):
        if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
            self.add("%s must be a list of {%s}.", name, ", ".join(fields))
            return
        for number, row in enumerate(value, 1):
            for key in fields:
                self.text("%s item %d" % (name, number), row, key)

    def findings(self, findings):
        if not isinstance(findings, list) or not findings:
            self.add("findings must be a list with at least one finding.")
            return
        known = catalog_entries()
        seen = {}
        for number, finding in enumerate(findings, 1):
            if not isinstance(finding, dict):
                self.add("Finding number %d must be an object, not %s.", number, show(finding))
                continue
            fid = finding.get("id")
            if not isinstance(fid, str) or not ID_PATTERN.fullmatch(fid):
                self.add("Finding number %d: the id is %s. An id is capitals, digits and hyphens "
                         "with no spaces or line breaks, such as SCHEMA-NONE.", number, show(fid))
                continue
            where = "Finding %s" % fid
            seen[fid] = seen.get(fid, 0) + 1
            if fid not in known and not fid.startswith("CUSTOM-"):
                near = difflib.get_close_matches(fid, list(known), 1)
                self.add("%s: this id is not in the list of known findings.%s For a finding "
                         "of your own, start the id with CUSTOM- and write its fix.", where,
                         " Did you mean %s?" % near[0] if near else "")
                continue
            self.finding(where, finding)
        for fid, count in seen.items():
            if count > 1:
                self.add("Finding %s: this id is used by %d findings. Each id is used once.",
                         fid, count)

    def finding(self, where, written):
        self.known_keys(where, written, FINDING_KEYS)
        finding = resolve_finding(written)
        for key in ("title", "evidence", "why_it_matters", "description"):
            self.text(where, finding, key)
        if "pages" not in finding or not isinstance(finding["pages"], list) or not all(
                is_text(page) for page in finding["pages"]):
            self.add("%s: pages must be a list of addresses. Use an empty list if it is not about "
                     "a page.", where)
        severity_ok = self.choice(where, finding, "severity", SEVERITIES)
        self.choice(where, finding, "category", tuple(CATEGORY_WEIGHTS))
        label_ok = self.choice(where, finding, "evidence_label", EVIDENCE_LABELS)
        severity = finding.get("severity")
        if severity_ok and label_ok and finding["evidence_label"] == "could-not-verify":
            if severity == "pass":
                self.add("%s: could-not-verify is never a pass. Give it the severity the problem "
                         "would have if it is there.", where)
            elif severity == "low":
                self.add("%s: could-not-verify cannot have the severity low, because "
                         "nobody has seen how big the problem is. Use medium or higher.", where)
        if not severity_ok:
            return
        fix = finding.get("fix")
        if severity == "pass":
            if fix is not None:
                self.add("%s: a pass has nothing to fix, so its fix must be null.", where)
        elif not isinstance(fix, dict):
            if fix is None:
                self.add("%s: it has no fix. A CUSTOM- finding needs its own lane, access, steps "
                         "and verify.", where)
            else:
                self.add("%s: fix must be an object, not %s.", where, show(fix))
        else:
            self.fix(where, fix, standard=not str(finding.get("id")).startswith("CUSTOM-"))

    def fix(self, where, fix, standard):
        self.known_keys(where + ": fix", fix, FIX_KEYS)
        where += ": fix"
        self.choice(where, fix, "lane", LANES)
        access = fix.get("access")
        if not isinstance(access, list) or not access or not all(
                isinstance(item, str) and item in ACCESS for item in access):
            self.add("%s: access must be a list with one or more of: %s.", where,
                     ", ".join(ACCESS))
        if fix.get("steps") is None and standard:
            pass                                    # the standard steps are used
        elif not isinstance(fix.get("steps"), list) or not fix["steps"] or not all(
                is_text(step) for step in fix["steps"]):
            self.add("%s: steps must be a list with at least one step, none of them empty.",
                     where)
        verify = fix.get("verify")
        if not isinstance(verify, dict):
            self.add('%s: verify is missing. It needs "check" and "expect".', where)
        else:
            for key in ("check", "expect"):
                self.text(where + ": verify", verify, key)
        status = fix.get("status")
        if status is None or status == "open":
            return
        if not isinstance(status, str) or status not in LOG_STATUSES:
            self.add("%s: status is %s. Use one of: open, %s.", where, show(status),
                     ", ".join(LOG_STATUSES))
        elif not is_date(fix.get("status_date")) or not is_text(fix.get("status_note")):
            self.add("%s: a status needs a status_date (YYYY-MM-DD) and a status_note.", where)

    def address_read(self, audit, findings):
        """A local copy recorded under its public address would make the report
        say "the live site" about pages nobody looked at there."""
        url = audit.get("url") if isinstance(audit, dict) else None
        if not isinstance(url, str) or not _URL.fullmatch(url) or is_local(url):
            return
        for finding in findings if isinstance(findings, list) else []:
            pages = finding.get("pages") if isinstance(finding, dict) else None
            for page in pages if isinstance(pages, list) else []:
                if isinstance(page, str) and _URL.fullmatch(page) and is_local(page):
                    self.add("audit: url is %s, but the findings are about a local copy (%s). "
                             "url must be the address you read. Name the public address in "
                             "executive_summary instead.", show(url), show(page))
                    return


def validate(data, check_carried=True):
    """Every problem in the data, as plain sentences. An empty list means sound.

    check_carried=False leaves out the comparison of carried-forward scores with
    the earlier audit, for uses that print no scores.
    """
    check = _Checker()
    if not isinstance(data, dict):
        check.add("The file must hold one object ({...}), not %s.", show(data))
        return check.problems
    check.known_keys("The file", data, TOP_KEYS)
    if data.get("schema_version") != SCHEMA_VERSION:
        check.add('schema_version is %s. This version of the tool reads "%s".',
                  show(data.get("schema_version")), SCHEMA_VERSION)
    check.audit(data.get("audit"))
    if "client" in data:
        check.client(data["client"])
    check.scores(data.get("scores"))
    has_baseline = "baseline" in data
    earlier = check.baseline(data["baseline"]) if has_baseline else {}
    if check_carried and isinstance(data.get("scores"), dict):
        check.carried(data["scores"].get("categories"), has_baseline, earlier)
    check.crawlers(data.get("crawler_access"))
    check.report_parts(data)
    check.findings(data.get("findings"))
    check.address_read(data.get("audit"), data.get("findings"))
    return check.problems


def with_baseline(data, old):
    """(the data with its baseline taken from an earlier data file, problems)."""
    problems = ["In the earlier audit's file: " + p for p in validate(old, check_carried=False)]
    now, then = data.get("audit") if isinstance(data, dict) else None, None
    if problems or not isinstance(now, dict):
        return data, problems
    then = old["audit"]
    if isinstance(now.get("url"), str) and _URL.fullmatch(now["url"]) \
            and site_host(now["url"]) != site_host(then["url"]):
        problems.append("The earlier audit is of another site: %s, not %s."
                        % (site_host(then["url"]), site_host(now["url"])))
    if is_date(now.get("date")) and then["date"] > now["date"]:
        problems.append("The earlier audit is dated %s, which is later than this one (%s). "
                        "Were the two files swapped?" % (then["date"], now["date"]))
    if problems:
        return data, problems
    new = copy.deepcopy(data)
    note = new["baseline"].get("note") if isinstance(new.get("baseline"), dict) else None
    new["baseline"] = {
        "label": month_label(then["date"]),
        "overall": old["scores"]["overall"],
        "categories": {k: old["scores"]["categories"][k]["score"] for k in CATEGORY_WEIGHTS},
    }
    if note is not None:
        new["baseline"]["note"] = note
    return new, []


# ---------------------------------------------------------------------------
# What the report says about itself
# ---------------------------------------------------------------------------

def evidence_statement(findings, date, url=None):
    """One paragraph that says how many findings rest on what."""
    where = "a local copy of the site" if url and is_local(url) else "the live site"
    count = {label: 0 for label in EVIDENCE_LABELS}
    for finding in findings:
        count[finding["evidence_label"]] += 1
    total = len(findings)
    if count["measured"] == total:
        subject = ("The one finding in this report was" if total == 1
                   else "All %d findings in this report were" % total)
        return "%s measured directly on %s on %s." % (subject, where, long_date(date))
    parts = ["This report contains %d finding%s." % (total, "" if total == 1 else "s")]
    n = count["measured"]
    if n:
        parts.append("%d %s measured directly on %s on %s."
                     % (n, "was" if n == 1 else "were", where, long_date(date)))
    n = count["search-based"]
    if n:
        parts.append("%d %s based on search results, which can miss things."
                     % (n, "is" if n == 1 else "are"))
    n = count["assumed"]
    if n:
        parts.append("1 is an assumption that was not checked." if n == 1
                     else "%d are assumptions that were not checked." % n)
    n = count["could-not-verify"]
    if n:
        parts.append("%d could not be verified; %s counted as a pass."
                     % (n, "it is not" if n == 1 else "none of them is"))
    return " ".join(parts)


def scope_statement(audit, not_measured, carried=(), baseline_label=None, note=None):
    """One paragraph that says what was read, how, and what was left out."""
    n = audit["pages_analyzed"]
    parts = ["%d page%s read, fetched as %s." % (n, " was" if n == 1 else "s were",
                                                one_line(audit["fetched_as"]).rstrip("."))]
    parts.append({
        "raw-html": "The audit read the HTML as the server sends it; no browser rendering was "
                    "done, so text that appears only after scripts run counts as missing.",
        "rendered": "The audit read the pages as a browser shows them; the HTML as the server "
                    "sends it was not checked separately.",
        "both": "The audit read both the HTML as the server sends it and the page as a browser "
                "shows it.",
    }[audit["measurement_mode"]])
    names = [CATEGORY_NAMES[key] for key in carried]
    if names:
        listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        parts.append("%s %s not measured again; the score%s carried forward from %s."
                     % (listed, "was" if len(names) == 1 else "were",
                        " is" if len(names) == 1 else "s are",
                        baseline_label or "the earlier audit"))
    if note:
        parts.append("About the earlier audit: %s." % one_line(note).rstrip("."))
    if not_measured:
        parts.append("Not measured: %s."
                     % "; ".join(one_line(item).rstrip(".") for item in not_measured))
    return " ".join(parts)
