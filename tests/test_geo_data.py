"""
Tests for scripts/geo_data.py, scripts/validate_audit_data.py and
scripts/finding_catalog.json (the audit data file and its checks).

Run from the repo root:
    python -m unittest tests.test_geo_data tests.test_build_outputs -v

Standard library only. No network.
"""

import contextlib
import datetime
import copy
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, "..", "scripts"))
FIXTURES = os.path.join(HERE, "fixtures")
BAD = os.path.join(FIXTURES, "bad")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import geo_data  # noqa: E402
import validate_audit_data  # noqa: E402


def load(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as fh:
        return json.load(fh)


def run(main, argv):
    """Run a command in this process: (exit code, everything it printed)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = main([str(a) for a in argv])
        except SystemExit as exc:      # argparse
            code = exc.code
    return code, out.getvalue()


# One broken file per rule. Each must be refused for its OWN reason, so the
# value is a phrase from that rule's message and the file gives one problem only.
BAD_FILES = {
    "wrong-total": ["overall", "55", "should be 41"],
    "wrong-total-half": ["overall", "should be 42"],
    "finding-label-missing": ["Finding SCHEMA-NONE", "evidence_label", "missing"],
    "finding-label-invalid": ["Finding SCHEMA-NONE", "evidence_label", "probably"],
    "crawler-label-missing": ["Crawler GPTBot", "evidence_label", "missing"],
    "crawler-label-invalid": ["Crawler GPTBot", "evidence_label", "seen"],
    "crawler-status-disallowed": ["Crawler Google-Extended", "Disallowed", "Blocked"],
    "crawler-unverified-allowed": ["Crawler GPTBot", "could-not-verify", "allowed"],
    "unverified-pass": ["Finding CUSTOM-TECH-HTTPS-OK", "could-not-verify", "never a pass"],
    "unverified-low": ["Finding TECH-SITEMAP-MISSING", "could-not-verify", "medium or higher"],
    "custom-no-lane": ["Finding CUSTOM-CONTENT-OPENING-HOURS-CONFLICT", "lane"],
    "custom-no-steps": ["Finding CUSTOM-CONTENT-OPENING-HOURS-CONFLICT", "at least one step"],
    "custom-no-verify": ["Finding CUSTOM-CONTENT-OPENING-HOURS-CONFLICT", "verify"],
    "duplicate-id": ["Finding SCHEMA-NONE", "used by 2 findings"],
    "id-bad-pattern": ["CUSTOM_opening hours", "capitals, digits and hyphens"],
    "id-not-in-catalogue": ["SCHEMA-NOTHING", "not in the list", "CUSTOM-"],
    "baseline-label": ["baseline", "November 2025 (first run)", "month and a year"],
    "carried-without-baseline": ["brand_authority", "carried_forward", "no baseline"],
    "carried-score-differs": ["brand_authority", "carried_forward", "22", "30"],
    "platform-missing": ["platforms", "gemini"],
}


class GoodFiles(unittest.TestCase):

    def test_sound_fixtures_have_no_problems(self):
        for name in ("sample-audit-data.json", "realistic-audit-data.json"):
            self.assertEqual(geo_data.validate(load(name)), [], name)

    def test_catalogue_finding_without_fix_is_sound(self):
        data = load("sample-audit-data.json")
        plain = [f for f in data["findings"] if f["id"] == "SCHEMA-NONE"][0]
        self.assertNotIn("fix", plain)
        self.assertEqual(geo_data.validate(data), [])

    def test_catalogue_fills_only_what_the_finding_lacks(self):
        finding = {"id": "SCHEMA-NONE", "severity": "high", "title": "Mine",
                   "fix": {"steps": ["only this"]}}
        full = geo_data.resolve_finding(finding)
        self.assertEqual(full["title"], "Mine")
        self.assertEqual(full["fix"]["steps"], ["only this"])
        self.assertEqual(full["fix"]["lane"], "fix-now")
        self.assertTrue(full["fix"]["verify"]["check"])
        self.assertNotIn("lane", finding["fix"], "the caller's data must not be changed")


class BadFiles(unittest.TestCase):

    def test_every_bad_file_is_listed_and_the_reverse(self):
        on_disk = {n[:-5] for n in os.listdir(BAD) if n.endswith(".json")}
        self.assertEqual(on_disk, set(BAD_FILES))
        self.assertGreater(len(on_disk), 0)

    def test_each_bad_file_is_refused_for_its_own_reason_only(self):
        for name, phrases in sorted(BAD_FILES.items()):
            with self.subTest(name):
                problems = geo_data.validate(load(os.path.join("bad", name + ".json")))
                self.assertEqual(len(problems), 1, problems)
                for phrase in phrases:
                    self.assertIn(phrase, problems[0])

    def test_other_values_are_refused_with_the_place_named(self):
        def finding(i, key, value):
            return lambda d: d["findings"][i].__setitem__(key, value)

        def audit(key, value):
            return lambda d: d["audit"].__setitem__(key, value)

        cases = [
            (lambda d: d.__setitem__("schema_version", "2"), "schema_version"),
            (lambda d: d.__setitem__("medium_terms", ["x"]), "medium_terms"),
            (lambda d: d["client"].__setitem__("prepared_by", "Me"), "prepared_by"),
            (audit("date", "15 January 2026"), "date"),
            (audit("date", "2026-02-30"), "date"),
            (audit("date", "2026-1-5"), "date"),
            (audit("url", "https://x.example/;rm -rf ~"), "url"),
            (audit("url", "ftp://x.example"), "url"),
            (audit("brand_name", "Bread <b>"), "brand_name"),
            (audit("brand_name", "  "), "brand_name"),
            (audit("pages_analyzed", 0), "pages_analyzed"),
            (audit("pages_analyzed", True), "pages_analyzed"),
            (audit("measurement_mode", "browser"), "measurement_mode"),
            (audit("site_platform", {"name": "joomla", "evidence": "x"}), "site_platform"),
            (lambda d: d["scores"]["categories"]["schema"].__setitem__("score", 101), "schema"),
            (lambda d: d["scores"]["categories"]["schema"].__setitem__("score", "20"), "schema"),
            (lambda d: d["scores"]["categories"].pop("schema"), "schema"),
            (lambda d: d["scores"]["platforms"].__setitem__("copilot", 3), "copilot"),
            (lambda d: d.__setitem__("findings", []), "findings"),
            (finding(1, "severity", "urgent"), "severity"),
            (finding(1, "category", "seo"), "category"),
            (finding(1, "pages", "https://x"), "pages"),
            (finding(1, "evidence", ""), "evidence"),
            (finding(1, "description", None), "description"),
            (finding(1, "id", "SCHEMA-NONE\n"), "capitals, digits and hyphens"),
            (finding(1, "fix", {"lane": "now"}), "lane"),
            (finding(1, "fix", {"access": ["root"]}), "access"),
            (finding(1, "fix", {"status": "done"}), "status"),
            (finding(1, "fix", {"verify": {"check": "look"}}), "expect"),
            (finding(1, "fix", {"status": "fixed", "status_date": "2026-01-20"}), "status_note"),
            (finding(1, "fix", {"status": "fixed", "status_note": "seen"}), "status_date"),
            (finding(1, "id", ["SCHEMA-NONE"]), "capitals, digits and hyphens"),
            (finding(4, "fix", {"lane": "fix-now"}), "null"),
            (lambda d: d["week_plan"].__setitem__("Week 1: readable to machines", "text"), "week_plan"),
            (lambda d: d["recommended_fixes"][0].__setitem__("impact", 3), "impact"),
            (lambda d: d.__setitem__("not_measured", "speed"), "not_measured"),
            (lambda d: d["scores"].__setitem__("overall", 41.0), "overall"),
        ]
        for i, (change, phrase) in enumerate(cases):
            data = load("sample-audit-data.json")
            change(data)
            with self.subTest(i, phrase=phrase):
                problems = geo_data.validate(data)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(phrase, problems[0])

    def test_a_local_copy_recorded_under_its_public_address_is_refused(self):
        data = load("sample-audit-data.json")
        for finding in data["findings"]:
            finding["pages"] = ["http://127.0.0.1:4173/about"] if finding["pages"] else []
        problems = geo_data.validate(data)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("the address you read", problems[0])
        self.assertIn("http://127.0.0.1:4173/about", problems[0])
        data["audit"]["url"] = "http://127.0.0.1:4173"
        self.assertEqual(geo_data.validate(data), [])

    def test_pages_written_as_paths_are_not_taken_for_a_local_copy(self):
        data = load("sample-audit-data.json")
        for finding in data["findings"]:
            finding["pages"] = ["/about", "the homepage", "https://www.example.com/x"]
        self.assertEqual(geo_data.validate(data), [])

    def test_unknown_id_suggests_the_nearest_known_one(self):
        data = load("sample-audit-data.json")
        data["findings"][0]["id"] = "TECH-SITE-MAP-MISSING"
        self.assertIn("TECH-SITEMAP-MISSING", geo_data.validate(data)[0])

    def test_carried_forward_score_that_matches_is_sound(self):
        data = load("sample-audit-data.json")
        data["scores"]["categories"]["brand_authority"]["carried_forward"] = True
        data["baseline"] = {"label": "November 2025", "categories": {"brand_authority": 30}}
        self.assertEqual(geo_data.validate(data), [])

    def test_a_baseline_with_an_overall_score_needs_all_six_categories(self):
        data = load("sample-audit-data.json")
        data["baseline"] = {"label": "Nov 2025", "overall": 30, "categories": {"schema": 10}}
        problems = geo_data.validate(data)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("technical", problems[0])

    def test_baseline_labels(self):
        good = ["November 2025", "Nov 2025", "May 2026"]
        bad = ["", "2025", "November", "Smarch 2025", "November 2025\n", "early Nov 2025", 7]
        for label in good:
            self.assertTrue(geo_data.is_month_label(label), label)
        for label in bad:
            self.assertFalse(geo_data.is_month_label(label), label)


class Arithmetic(unittest.TestCase):

    def total(self, *scores):
        keys = ("ai_citability", "brand_authority", "content_eeat",
                "technical", "schema", "platform_optimization")
        return geo_data.weighted_total(dict(zip(keys, scores)))

    def test_weights(self):
        self.assertEqual(self.total(100, 0, 0, 0, 0, 0), 25)
        self.assertEqual(self.total(0, 100, 0, 0, 0, 0), 20)
        self.assertEqual(self.total(0, 0, 100, 0, 0, 0), 20)
        self.assertEqual(self.total(0, 0, 0, 100, 0, 0), 15)
        self.assertEqual(self.total(0, 0, 0, 0, 100, 0), 10)
        self.assertEqual(self.total(0, 0, 0, 0, 0, 100), 10)
        self.assertEqual(self.total(100, 100, 100, 100, 100, 100), 100)

    def test_a_half_always_rounds_up(self):
        self.assertEqual(self.total(0, 0, 0, 0, 5, 0), 1)       # 0.5
        self.assertEqual(self.total(0, 0, 0, 0, 25, 0), 3)      # 2.5, not 2
        self.assertEqual(self.total(0, 0, 0, 0, 24, 0), 2)      # 2.4


class Sentences(unittest.TestCase):

    def findings(self, **counts):
        out = []
        for label, n in counts.items():
            out += [{"evidence_label": label.replace("_", "-")}] * n
        return out

    def test_all_measured(self):
        self.assertEqual(
            geo_data.evidence_statement(self.findings(measured=5), "2026-01-15"),
            "All 5 findings in this report were measured directly on the live site "
            "on January 15, 2026.")

    def test_mixed(self):
        text = geo_data.evidence_statement(
            self.findings(measured=9, search_based=2, assumed=3, could_not_verify=4), "2026-01-15")
        self.assertEqual(
            text,
            "This report contains 18 findings. 9 were measured directly on the live site on "
            "January 15, 2026. 2 are based on search results, which can miss things. 3 are "
            "assumptions that were not checked. 4 could not be verified; none of them is "
            "counted as a pass.")
        numbers = [int(n) for n in re.findall(r"(?:^|\. )(\d+) ", text)]
        self.assertEqual(sum(numbers), 18)

    def test_clauses_with_no_findings_are_left_out(self):
        text = geo_data.evidence_statement(self.findings(measured=3, assumed=1), "2026-01-15")
        self.assertIn("1 is an assumption that was not checked.", text)
        self.assertNotIn("search", text)
        self.assertNotIn("verified", text)
        self.assertNotRegex(text, r"\b0\b")

    def test_nothing_measured_never_says_measured(self):
        text = geo_data.evidence_statement(self.findings(search_based=2), "2026-01-15")
        self.assertNotIn("measured", text)

    def test_one_finding(self):
        text = geo_data.evidence_statement(self.findings(measured=1), "2026-01-15")
        self.assertIn("The one finding in this report was measured directly", text)

    def test_a_local_copy_is_not_called_the_live_site(self):
        for url in ("http://127.0.0.1:4173", "http://localhost:3000/", "http://site.test",
                    "http://192.168.1.20:8080", "http://10.0.0.5", "http://[::1]:4173"):
            text = geo_data.evidence_statement(self.findings(measured=2), "2026-01-15", url)
            self.assertNotIn("the live site", text)
            self.assertIn("a local copy of the site", text)

    def test_a_public_address_is_the_live_site(self):
        for url in ("https://example.com", "http://8.8.8.8", "https://10.example.com"):
            self.assertFalse(geo_data.is_local(url), url)

    def scope(self, mode, not_measured=("Core Web Vitals", "press"), **extra):
        audit = dict(load("sample-audit-data.json")["audit"], measurement_mode=mode, **extra)
        return geo_data.scope_statement(audit, list(not_measured))

    def test_scope_for_each_mode(self):
        said = {m: self.scope(m) for m in ("raw-html", "rendered", "both")}
        self.assertEqual(len(set(said.values())), 3)
        self.assertIn("no browser rendering", said["raw-html"])
        self.assertIn("not checked separately", said["rendered"])
        self.assertIn("both", said["both"])
        for text in said.values():
            self.assertIn("6 pages were read", text)
            self.assertIn("Core Web Vitals; press", text)
            self.assertIn("a normal browser user-agent", text)

    def test_scope_with_nothing_left_out_does_not_print_an_empty_list(self):
        self.assertNotIn("Not measured", self.scope("both", not_measured=()))

    def test_scope_names_carried_forward_scores(self):
        data = load("sample-audit-data.json")
        text = geo_data.scope_statement(data["audit"], [], carried=["brand_authority"],
                                        baseline_label="November 2025")
        self.assertIn("Brand authority", text)
        self.assertIn("November 2025", text)
        self.assertIn("not measured again", text)


class Text(unittest.TestCase):

    def test_every_kind_of_line_break_is_a_line_break(self):
        for sep in ("\n", "\r", "\r\n", "\v", "\f", "\x1c", "\x85", "\u2028", "\u2029"):
            self.assertEqual(geo_data.clean_lines("a%sb" % sep), ["a", "b"], repr(sep))
            self.assertEqual(geo_data.one_line("a%sb" % sep), "a b", repr(sep))

    def test_characters_that_hide_text_or_break_files_are_taken_out(self):
        self.assertEqual(geo_data.one_line("a\x00\x1b[31m\u202eb\U000e0041"), "a[31mb")
        self.assertEqual(geo_data.one_line("x\ud800y"), "x\ufffdy")


class Catalogue(unittest.TestCase):

    IDS = """TECH-BOT-CHALLENGE TECH-AI-CRAWLERS-BLOCKED TECH-ROBOTS-MISSING
    TECH-ROBOTS-NO-AI-RULES TECH-JS-ONLY-CONTENT TECH-NOINDEX-HEAD TECH-SITEMAP-MISSING
    TECH-SITEMAP-FAKE TECH-LLMS-TXT-MISSING TECH-LLMS-TXT-FAKE TECH-SOFT-404
    TECH-CANONICAL-MISSING TECH-DUPLICATE-HOST TECH-META-DESCRIPTION-MISSING
    TECH-SECURITY-HEADERS SCHEMA-NONE SCHEMA-ORG-MISSING SCHEMA-LOCALBUSINESS-MISSING
    SCHEMA-FAQ-MISSING SCHEMA-INVALID CITE-FAQ-ANSWERS-NOT-IN-HTML CITE-NO-ANSWER-BLOCKS
    EEAT-NO-AUTHOR EEAT-ABOUT-WEAK BRAND-FEW-THIRD-PARTY-MENTIONS
    BRAND-GBP-MISSING-OR-UNCLAIMED BRAND-LISTINGS-INCONSISTENT PLAT-SEARCH-CONSOLE-NOT-SET-UP
    PLAT-BING-WEBMASTER-NOT-SET-UP""".split()

    def setUp(self):
        self.entries = geo_data.catalog_entries()

    def every_text(self):
        for entry in self.entries.values():
            for name, steps in entry["steps"].items():
                for step in steps:
                    yield entry["id"], step
            yield entry["id"], entry["verify"]["check"]
            yield entry["id"], entry["verify"]["expect"]
        for name, steps in geo_data.load_catalog()["connect"].items():
            for step in steps:
                yield "connect " + name, step

    def test_ids(self):
        self.assertEqual(len(self.IDS), 29)
        self.assertEqual(list(self.entries), self.IDS)

    def test_every_entry_is_complete(self):
        for eid, e in self.entries.items():
            with self.subTest(eid):
                self.assertEqual(set(e), {"id", "category", "default_title", "why_it_matters",
                                          "lane", "access", "steps", "verify", "recipe_checked"})
                self.assertIn(e["category"], geo_data.CATEGORY_WEIGHTS)
                self.assertIn(e["lane"], geo_data.LANES)
                self.assertTrue(e["access"])
                self.assertLessEqual(set(e["access"]), set(geo_data.ACCESS))
                self.assertEqual(set(e["steps"]), {"any", "custom", "wordpress"})
                for steps in e["steps"].values():
                    self.assertGreater(len(steps), 0)
                    self.assertTrue(all(isinstance(s, str) and s.strip() for s in steps))
                self.assertTrue(e["verify"]["check"].strip())
                self.assertTrue(e["verify"]["expect"].strip())
                self.assertEqual(e["recipe_checked"],
                                 {"any": None, "custom": None, "wordpress": None})
                self.assertTrue(e["default_title"].strip())
                self.assertLessEqual(e["why_it_matters"].count(". "), 1, "two sentences at most")

    def test_connect_and_access_help(self):
        catalog = geo_data.load_catalog()
        self.assertEqual(set(catalog["connect"]), {"any", "custom", "wordpress"})
        self.assertEqual(set(catalog["access_help"]), set(geo_data.ACCESS))

    WEAKEN = re.compile(r"\b(turn(ing|ed)? (\w+ ){0,3}off|switch(ing|ed)? (\w+ ){0,3}off|disabl\w+|"
                        r"deactivat\w+|bypass\w*|pause)\b", re.I)
    GUARD = re.compile(r"firewall|security|protection|challenge", re.I)

    def weakens(self, text):
        return any(self.WEAKEN.search(s) and self.GUARD.search(s)
                   for s in re.split(r"(?<=[.:;])\s", text))

    def test_no_step_says_to_weaken_security(self):
        self.assertTrue(self.weakens("Turn the firewall off."))            # the check can fail
        self.assertTrue(self.weakens("Disable the security plugin first."))
        checked = 0
        for where, text in self.every_text():
            checked += 1
            self.assertFalse(self.weakens(text), "%s: %s" % (where, text))
        self.assertGreater(checked, 300)

    def test_rules_written_into_entries(self):
        e = self.entries
        self.assertEqual(e["TECH-BOT-CHALLENGE"]["lane"], "owner-task")
        for steps in e["TECH-BOT-CHALLENGE"]["steps"].values():
            self.assertIn("OAI-SearchBot", " ".join(steps))
        for steps in e["BRAND-LISTINGS-INCONSISTENT"]["steps"].values():
            self.assertIn("source record", steps[0])
            self.assertIn("owner", steps[0])
            self.assertIn("re-check", " ".join(steps).lower())
        for eid in ("SCHEMA-LOCALBUSINESS-MISSING", "BRAND-GBP-MISSING-OR-UNCLAIMED"):
            for steps in e[eid]["steps"].values():
                self.assertRegex(steps[0], r"(?i)confirm .*owner")
        for eid in ("EEAT-NO-AUTHOR", "EEAT-ABOUT-WEAK", "BRAND-FEW-THIRD-PARTY-MENTIONS"):
            self.assertNotEqual(e[eid]["lane"], "fix-now")

    def test_steps_stand_alone(self):
        """No repo path, no tool name, and no placeholder but {site}."""
        for where, text in self.every_text():
            self.assertNotRegex(text, r"docs/|scripts/|skills/|~/|/geo|\$geo|Claude Code|Codex", where)
            self.assertEqual(re.findall(r"\{\w+\}", text.replace("{site}", "")), [], where)


class Command(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="geo data test ")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write(self, name, content):
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as fh:
            fh.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        return path

    def test_exit_codes(self):
        good = os.path.join(FIXTURES, "sample-audit-data.json")
        code, said = run(validate_audit_data.main, [good])
        self.assertEqual(code, 0, said)
        self.assertIn("5 findings", said)
        code, said = run(validate_audit_data.main, [os.path.join(BAD, "wrong-total.json")])
        self.assertEqual(code, 1)
        self.assertIn("should be 41", said)
        code, said = run(validate_audit_data.main, [])
        self.assertEqual(code, 2)

    def test_a_date_after_today_is_refused_where_the_file_is_made(self):
        data, today = load("sample-audit-data.json"), datetime.date.today()
        for days, expected in ((-40, 0), (0, 0), (1, 1)):
            data["audit"]["date"] = (today + datetime.timedelta(days)).isoformat()
            code, said = run(validate_audit_data.main,
                             [self.write("dated.json", json.dumps(data))])
            self.assertEqual(code, expected, said)
        self.assertIn("this computer's clock", said)
        for shape in ("[]", "7", '{"audit": []}'):       # still a list of problems, not a crash
            code, said = run(validate_audit_data.main, [self.write("shape.json", shape)])
            self.assertIn(code, (1, 2), said)
            self.assertNotIn("Traceback", said)

    def test_unreadable_files_get_one_plain_line(self):
        cases = {
            "missing.json": None,
            "broken.json": '{"schema_version": "1",',
            "empty.json": "",
            "utf16.json": '{"a": 1}'.encode("utf-16"),
            "nan.json": '{"scores": NaN}',
            "twice.json": '{"findings": [], "findings": []}',
            "deep.json": "[" * 200000,
        }
        for name, content in cases.items():
            path = os.path.join(self.tmp, name)
            if content is not None:
                self.write(name, content)
            with self.subTest(name):
                code, said = run(validate_audit_data.main, [path])
                self.assertEqual(code, 2, said)
                self.assertNotIn("Traceback", said)
                self.assertIn(name, said)
        code, said = run(validate_audit_data.main, [self.tmp])
        self.assertEqual(code, 2, said)

    def test_a_byte_order_mark_is_fine(self):
        with open(os.path.join(FIXTURES, "sample-audit-data.json"), "rb") as fh:
            path = self.write("bom.json", b"\xef\xbb\xbf" + fh.read())
        self.assertEqual(run(validate_audit_data.main, [path])[0], 0)

    def test_earlier_audit_supplies_the_carried_score(self):
        data = load("sample-audit-data.json")
        data["scores"]["categories"]["brand_authority"]["carried_forward"] = True
        new = self.write("new.json", json.dumps(data))
        old_data = load("sample-audit-data.json")
        old_data["audit"]["date"] = "2025-11-30"
        old = self.write("old.json", json.dumps(old_data))
        self.assertEqual(run(validate_audit_data.main, [new])[0], 1)
        code, said = run(validate_audit_data.main, [new, "--baseline", old])
        self.assertEqual(code, 0, said)


class WrongTypesEverywhere(unittest.TestCase):

    VALUES = [None, True, 3.5, -1, "", "x", "<b>", [], ["x"], [None], [{}], {}, {"a": 1}]

    @classmethod
    def places(cls, node, path=()):
        yield path
        items = node.items() if isinstance(node, dict) else \
            enumerate(node) if isinstance(node, list) else ()
        for key, child in items:
            yield from cls.places(child, path + (key,))

    def test_validate_never_raises(self):
        base = load("sample-audit-data.json")
        base["baseline"] = {"label": "Nov 2025", "overall": 30, "note": "x", "categories": {
            k: v["score"] for k, v in base["scores"]["categories"].items()}}
        self.assertEqual(geo_data.validate(base), [])
        tried = refused = 0
        for path in list(self.places(base)):
            for value in self.VALUES:
                data = copy.deepcopy(base)
                if not path:
                    data = value
                else:
                    node = data
                    for key in path[:-1]:
                        node = node[key]
                    node[path[-1]] = value
                problems = geo_data.validate(data)      # must not raise
                self.assertTrue(all(isinstance(p, str) and "\n" not in p for p in problems))
                tried += 1
                refused += bool(problems)
        self.assertGreater(tried, 1500)
        self.assertGreater(refused, tried // 2)


if __name__ == "__main__":
    unittest.main()
