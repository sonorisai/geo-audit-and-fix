"""
Hardening tests for scripts/generate_geo_report.py.

Covers: the preparer check (blank and placeholder names), a score of 0,
scores outside 0 to 100, plain errors for wrong value types and for any
other failure while drawing, the warning for missing required keys,
the optional evidence and scope statements, the brand-file lookup order, the
brand logo, and the progress-report table header.

Uses the same isolated temporary folder as tests/test_generate_geo_report.py.
Run from the repo root:
    python -m unittest tests.test_generate_geo_report tests.test_generate_geo_report_hardening -v
"""

import copy
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_generate_geo_report import RendererTestBase, BRAND_NAME  # noqa: E402

DEFAULT_EVIDENCE = "Every finding in this report was measured directly against the live site"
DEFAULT_SCOPE = "All findings derive from direct measurement of the live site"


def _write_png(path):
    """A small PNG with real transparency, so the renderer draws it as a mark."""
    from PIL import Image
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    for x in range(16, 48):
        for y in range(16, 48):
            img.putpixel((x, y), (200, 40, 40, 255))
    img.save(path)
    return path


class HardeningBase(RendererTestBase):

    def with_preparer(self, **changes):
        data = copy.deepcopy(self.payload)
        data["prepared_by"] = BRAND_NAME
        data.update(changes)
        return data

    def assert_refused(self, proc, out, *needles):
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertFalse(os.path.exists(out), "a PDF was written")
        self.assertNotIn("Traceback", proc.stderr)
        for needle in needles:
            self.assertIn(needle, proc.stderr)


class TestPreparerNameIsReallySet(HardeningBase):

    def test_blank_payload_prepared_by_is_refused(self):
        proc, out = self.render(self.write_payload(self.with_preparer(prepared_by="   ")))
        self.assert_refused(proc, out, "preparer name is not set")

    def test_placeholder_payload_prepared_by_is_refused(self):
        for name in ("Your Agency Inc.", "your agency", "YOUR AGENCY NAME", "Your Company Name"):
            with self.subTest(name=name):
                proc, out = self.render(self.write_payload(self.with_preparer(prepared_by=name)))
                self.assert_refused(proc, out, "preparer name is not set")

    def test_blank_or_placeholder_brand_name_is_refused(self):
        for name in ("   ", "Your Agency Name", "your  agency  inc."):
            with self.subTest(name=name):
                self.write_brand(self.payload_dir, {"name": name})
                proc, out = self.render(self.write_payload(self.payload))
                self.assert_refused(proc, out, "preparer name is not set")

    def test_blank_payload_name_falls_back_to_a_real_brand_name(self):
        # Positive twin: a blank payload value is "not set", so the brand file decides.
        self.write_brand(self.payload_dir, {"name": "Fallback Studio"})
        proc, out = self.render(self.write_payload(self.with_preparer(prepared_by="  ")))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        _, text = self.pdf_text(out)
        self.assertIn("Fallback Studio", text)


class TestZeroScore(HardeningBase):

    def test_geo_score_zero_renders(self):
        data = self.with_preparer(geo_score=0)
        data["scores"] = {k: 0 for k in data["scores"]}
        proc, out = self.render(self.write_payload(data))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        pages = self.page_texts(out)
        self.assertIn("0 / 100", pages[0])
        self.assertIn("Critical", pages[0])

    def test_baseline_score_zero_renders(self):
        data = self.with_preparer(baseline_score=0, baseline_label="Spring")
        proc, out = self.render(self.write_payload(data))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        _, text = self.pdf_text(out)
        self.assertIn("Up from 0/100 in Spring", text)


class TestWrongTypes(HardeningBase):

    CASES = {
        "prepared_by": 123,
        "geo_score": "24",
        "baseline_score": "3",
        "brand_name": 5,
        "scores": [1, 2],
        "platforms": ["ChatGPT"],
        "crawler_access": ["GPTBot"],
        "findings": ["a finding written as plain text"],
        "recommended_fixes": ["a fix written as plain text"],
        "quick_wins": [5],
        "evidence_statement": 7,
        "scope_statement": ["x"],
    }

    def test_wrong_type_gives_one_plain_line(self):
        for key, bad in self.CASES.items():
            with self.subTest(key=key):
                proc, out = self.render(self.write_payload(self.with_preparer(**{key: bad})))
                self.assert_refused(proc, out, key)
                lines = [l for l in proc.stderr.splitlines() if l.strip()]
                self.assertEqual(len(lines), 1, proc.stderr)
                self.assertTrue(lines[0].startswith("ERROR:"), lines[0])

    def test_wrong_type_inside_scores_names_the_category(self):
        data = self.with_preparer()
        data["scores"] = dict(data["scores"], technical="50")
        proc, out = self.render(self.write_payload(data))
        self.assert_refused(proc, out, "scores", "technical")

    def test_payload_that_is_not_valid_json(self):
        path = os.path.join(self.payload_dir, "broken.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('{"brand_name": "Example Bakery",')
        proc, out = self.render(path)
        self.assert_refused(proc, out, "not valid JSON")

    def test_payload_that_is_not_an_object(self):
        proc, out = self.render(self.write_payload([1, 2]))
        self.assert_refused(proc, out, "payload")


class TestRequiredKeysWarning(HardeningBase):

    MARK = "REQUIRED KEYS MISSING"

    def test_missing_required_keys_warn_once_and_still_render(self):
        # "geo_score" and "scores" are refused when missing (see TestScoreRefusals
        # and TestCategoryScoresMustBeComplete), so this minimal payload keeps them.
        data = {k: self.payload[k] for k in ("brand_name", "url", "date", "geo_score", "scores")}
        data["prepared_by"] = BRAND_NAME
        proc, out = self.render(self.write_payload(data))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(os.path.exists(out))
        self.assertEqual(proc.stderr.count(self.MARK), 1, proc.stderr)
        warn = [l for l in proc.stderr.splitlines() if self.MARK in l][0]
        for key in ("platforms", "crawler_access", "executive_summary",
                    "findings", "quick_wins"):
            self.assertIn(key, warn)
        self.assertNotIn("brand_name", warn)
        self.assertNotIn("scores", warn)

    def test_complete_payload_does_not_warn(self):
        proc, out = self.render(self.write_payload(self.with_preparer()))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(self.MARK, proc.stderr)


class TestEvidenceAndScopeStatements(HardeningBase):

    def test_defaults_are_unchanged_when_keys_are_absent(self):
        proc, out = self.render(self.write_payload(self.with_preparer()))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        _, text = self.pdf_text(out)
        self.assertIn(DEFAULT_EVIDENCE, text)
        self.assertIn(DEFAULT_SCOPE, text)

    def test_evidence_statement_replaces_the_closing_line(self):
        mine = "Most findings were measured on the live site; two came from search results."
        proc, out = self.render(self.write_payload(self.with_preparer(evidence_statement=mine)))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        _, text = self.pdf_text(out)
        self.assertIn(mine, text)
        self.assertNotIn(DEFAULT_EVIDENCE, text)
        self.assertIn(DEFAULT_SCOPE, text)   # the other sentence is untouched

    def test_scope_statement_replaces_the_scope_sentence(self):
        mine = "Pages were read as raw HTML only; brand mentions came from a web search."
        proc, out = self.render(self.write_payload(self.with_preparer(scope_statement=mine)))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        _, text = self.pdf_text(out)
        self.assertIn("Scope: " + mine, text)
        self.assertNotIn(DEFAULT_SCOPE, text)
        self.assertIn(DEFAULT_EVIDENCE, text)


class TestBrandLookupAndLogo(HardeningBase):

    def name_on_report(self, extra_args=()):
        proc, out = self.render(self.write_payload(self.payload), extra_args)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        _, text = self.pdf_text(out)
        for name in ("Payload Folder Brand", "Current Folder Brand",
                     "Script Parent Brand", "White Label Brand"):
            if name in text:
                return name
        return None

    def test_brand_json_in_current_folder_is_found(self):
        self.write_brand(self.run_dir, {"name": "Current Folder Brand"})
        self.assertEqual(self.name_on_report(), "Current Folder Brand")

    def test_brand_json_above_the_scripts_folder_is_found(self):
        self.write_brand(self.tmp, {"name": "Script Parent Brand"})
        self.assertEqual(self.name_on_report(), "Script Parent Brand")

    def test_brand_json_in_white_label_folder_is_found(self):
        wl = os.path.join(self.tmp, "white-label")
        os.makedirs(wl)
        self.write_brand(wl, {"name": "White Label Brand"})
        self.assertEqual(self.name_on_report(), "White Label Brand")

    def test_lookup_order(self):
        wl = os.path.join(self.tmp, "white-label")
        os.makedirs(wl)
        files = [
            (self.write_brand(self.payload_dir, {"name": "Payload Folder Brand"}), "Payload Folder Brand"),
            (self.write_brand(self.run_dir, {"name": "Current Folder Brand"}), "Current Folder Brand"),
            (self.write_brand(self.tmp, {"name": "Script Parent Brand"}), "Script Parent Brand"),
            (self.write_brand(wl, {"name": "White Label Brand"}), "White Label Brand"),
        ]
        for path, expected in files:
            with self.subTest(expected=expected):
                self.assertEqual(self.name_on_report(), expected)
            os.remove(path)

    def test_missing_brand_flag_file_stops(self):
        missing = os.path.join(self.tmp, "no-such-folder", "brand.json")
        data = self.with_preparer()
        proc, out = self.render(self.write_payload(data), ["--brand", missing])
        self.assert_refused(proc, out, "brand file not found")

    def test_brand_logo_is_drawn(self):
        logo = _write_png(os.path.join(self.tmp, "mark.png"))
        self.write_brand(self.payload_dir, {"name": BRAND_NAME})
        proc, out = self.render(self.write_payload(self.payload))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        without = self.cover_image_count(out)
        self.write_brand(self.payload_dir, {"name": BRAND_NAME, "logo_path": logo})
        proc, out = self.render(self.write_payload(self.payload))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.cover_image_count(out), without + 1)

    def test_relative_logo_path_is_read_from_the_brand_files_folder(self):
        brand_dir = os.path.join(self.tmp, "brandkit")
        os.makedirs(brand_dir)
        _write_png(os.path.join(brand_dir, "mark.png"))
        brand = self.write_brand(brand_dir, {"name": BRAND_NAME, "logo_path": "mark.png"})
        # The run folder has no mark.png, so a path read from there finds nothing.
        proc, out = self.render(self.write_payload(self.payload), ["--brand", brand])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("PREPARER LOGO NOT FOUND", proc.stderr)
        self.assertEqual(self.cover_image_count(out), 1)


def _error_lines(stderr):
    return [l for l in stderr.splitlines() if l.startswith("ERROR:")]


class TestScoreRefusals(HardeningBase):
    """Scores must be numbers from 0 to 100; true/false is not a number."""

    def assert_one_error(self, proc, out, *needles):
        self.assert_refused(proc, out, *needles)
        self.assertEqual(len(_error_lines(proc.stderr)), 1, proc.stderr)

    def test_missing_geo_score_is_refused(self):
        data = self.with_preparer()
        del data["geo_score"]
        proc, out = self.render(self.write_payload(data))
        self.assert_one_error(proc, out, "geo_score")

    def test_bad_geo_score_is_refused(self):
        for bad in (True, False, None, 150, -5, 100.5, -0.1):
            with self.subTest(bad=bad):
                proc, out = self.render(self.write_payload(self.with_preparer(geo_score=bad)))
                self.assert_one_error(proc, out, "geo_score")

    def test_edge_geo_scores_still_render(self):
        # Positive twin: the ends of the range and a decimal are valid.
        for good in (0, 100, 41.0):
            with self.subTest(good=good):
                proc, out = self.render(self.write_payload(self.with_preparer(geo_score=good)))
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertTrue(os.path.exists(out))

    def test_bad_baseline_score_is_refused(self):
        for bad in (101, -1, True):
            with self.subTest(bad=bad):
                data = self.with_preparer(baseline_score=bad, baseline_label="Spring")
                proc, out = self.render(self.write_payload(data))
                self.assert_one_error(proc, out, "baseline_score")

    def test_bad_category_score_is_refused(self):
        for key in ("scores", "baseline_scores"):
            for bad in (120, -3, True):
                with self.subTest(key=key, bad=bad):
                    data = self.with_preparer(baseline_score=30, baseline_label="Spring")
                    data[key] = dict(self.payload["scores"], technical=bad)
                    proc, out = self.render(self.write_payload(data))
                    self.assert_one_error(proc, out, key, "technical")

    def test_bad_platform_score_is_refused(self):
        for bad in (250, -1, True):
            with self.subTest(bad=bad):
                data = self.with_preparer()
                data["platforms"] = dict(self.payload["platforms"], **{"Example Engine": bad})
                proc, out = self.render(self.write_payload(data))
                self.assert_one_error(proc, out, "platforms", "Example Engine")


SIX = ("ai_citability", "brand_authority", "content_eeat", "technical", "schema",
       "platform_optimization")


class TestCategoryScoresMustBeComplete(HardeningBase):
    """A category missing from "scores" used to be drawn as a made-up 0.

    The same goes for a category missing from a non-empty "baseline_scores".
    An empty or absent "baseline_scores" draws no category comparison at all
    (measured: one bar per category, no invented baseline), so it still renders.
    """

    def assert_one_error(self, proc, out, *needles):
        self.assert_refused(proc, out, *needles)
        self.assertEqual(len(_error_lines(proc.stderr)), 1, proc.stderr)

    def test_missing_scores_is_refused(self):
        data = self.with_preparer()
        del data["scores"]
        proc, out = self.render(self.write_payload(data))
        self.assert_one_error(proc, out, '"scores"')

    def test_empty_scores_is_refused(self):
        proc, out = self.render(self.write_payload(self.with_preparer(scores={})))
        self.assert_one_error(proc, out, '"scores"', *SIX)

    def test_each_missing_category_is_refused_and_named(self):
        for cat in SIX:
            with self.subTest(cat=cat):
                data = self.with_preparer()
                data["scores"] = {k: v for k, v in self.payload["scores"].items() if k != cat}
                proc, out = self.render(self.write_payload(data))
                self.assert_one_error(proc, out, '"scores"', '"%s"' % cat)
                line = _error_lines(proc.stderr)[0]
                for other in SIX:
                    if other != cat:
                        self.assertNotIn('"%s"' % other, line)

    def test_partial_baseline_scores_is_refused(self):
        data = self.with_preparer(baseline_score=30, baseline_label="Spring",
                                  baseline_scores={"schema": 10})
        proc, out = self.render(self.write_payload(data))
        self.assert_one_error(proc, out, '"baseline_scores"', "ai_citability")

    def test_baseline_without_category_scores_still_renders(self):
        # Positive twin: no category comparison is drawn, so nothing is invented.
        for value in (None, {}):
            with self.subTest(baseline_scores=value):
                data = self.with_preparer(baseline_score=30, baseline_label="Spring")
                if value is not None:
                    data["baseline_scores"] = value
                proc, out = self.render(self.write_payload(data))
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertTrue(os.path.exists(out))

    def test_complete_baseline_scores_render(self):
        data = self.with_preparer(baseline_score=30, baseline_label="Spring",
                                  baseline_scores=dict(self.payload["scores"]))
        proc, out = self.render(self.write_payload(data))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(os.path.exists(out))


class TestCoverChangeWording(HardeningBase):
    """The cover line under the score said "Up from" even when the score fell."""

    def cover(self, baseline):
        data = self.with_preparer(baseline_score=baseline, baseline_label="Spring")
        proc, out = self.render(self.write_payload(data))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return self.page_texts(out)[0]

    def test_fall_says_down(self):
        geo = self.payload["geo_score"]
        page = self.cover(geo + 5)
        self.assertIn("Down from %d/100" % (geo + 5), page)
        self.assertNotIn("Up from", page)

    def test_no_change_says_unchanged(self):
        geo = self.payload["geo_score"]
        page = self.cover(geo)
        self.assertIn("Unchanged from %d/100" % geo, page)
        self.assertNotIn("Up from", page)

    def test_rise_still_says_up(self):
        # Positive twin: a rising score keeps the original wording exactly.
        geo = self.payload["geo_score"]
        page = self.cover(geo - 5)
        self.assertIn("Up from %d/100" % (geo - 5), page)
        self.assertNotIn("Down from", page)


class TestPlaceholderShapes(HardeningBase):

    PLACEHOLDERS = ("[Your Name]", "{{NAME}}", "<name>", "{agency}", "  [ agency ]  ",
                    "TBD", "todo", "N/A", "n/a", "None", "XXX", "xxx")

    def test_placeholder_shapes_in_payload_are_refused(self):
        for name in self.PLACEHOLDERS:
            with self.subTest(name=name):
                proc, out = self.render(self.write_payload(self.with_preparer(prepared_by=name)))
                self.assert_refused(proc, out, "preparer name is not set")

    def test_placeholder_shape_in_brand_file_is_refused(self):
        self.write_brand(self.payload_dir, {"name": "{{AGENCY_NAME}}"})
        proc, out = self.render(self.write_payload(self.payload))
        self.assert_refused(proc, out, "preparer name is not set")

    def test_real_names_that_contain_those_shapes_still_render(self):
        # Positive twin: only a name that is ENTIRELY a placeholder is refused.
        for name in ("Studio [North]", "Nonesuch Design", "TBD Labs"):
            with self.subTest(name=name):
                proc, out = self.render(self.write_payload(self.with_preparer(prepared_by=name)))
                self.assertEqual(proc.returncode, 0, proc.stderr)
                _, text = self.pdf_text(out)
                self.assertIn(name, text)


class TestUnexpectedFailures(HardeningBase):
    """A failure while drawing ends as one ERROR line, exit 2, no traceback."""

    def assert_clean_failure(self, proc, out):
        self.assert_refused(proc, out)
        self.assertEqual(len(_error_lines(proc.stderr)), 1, proc.stderr)

    CASES = {
        "finding title is a number": {"findings": [{"severity": "high", "title": 5,
                                                    "description": "x"}]},
        "finding severity is a number": {"findings": [{"severity": 3, "title": "a",
                                                       "description": "b"}]},
        "date is a number": {"date": 20260115},
        "week_plan is a list": {"week_plan": ["a"]},
        "comparison_stats is text": {"comparison_stats": "x", "baseline_score": 10},
        "cover_callout is text": {"cover_callout": "hi"},
        "unbalanced markup": {"executive_summary": "a <b>bold & co < 5"},
    }

    def test_bad_values_end_in_one_error_line(self):
        for name, change in self.CASES.items():
            with self.subTest(name):
                proc, out = self.render(self.write_payload(self.with_preparer(**change)))
                self.assert_clean_failure(proc, out)

    def test_missing_payload_file(self):
        proc, out = self.render(os.path.join(self.payload_dir, "no-such-payload.json"))
        self.assert_clean_failure(proc, out)
        self.assertIn("no-such-payload.json", proc.stderr)

    def test_brand_file_that_is_a_list(self):
        path = os.path.join(self.payload_dir, "brand.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump([1, 2], fh)
        proc, out = self.render(self.write_payload(self.payload))
        self.assert_clean_failure(proc, out)
        self.assertIn("brand", proc.stderr)

    def test_debug_flag_shows_the_traceback(self):
        # Control: the traceback is hidden on purpose, not lost.
        data = self.with_preparer(executive_summary="a <b>bold & co < 5")
        proc, out = self.render(self.write_payload(data), ["--debug"])
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Traceback", proc.stderr)
        self.assertFalse(os.path.exists(out))


class TestProgressTableHeader(HardeningBase):

    def test_baseline_label_is_the_then_vs_now_column_header(self):
        data = self.with_preparer(
            baseline_score=33, baseline_label="Autumn 2025", current_label="Jan 2026",
            comparison_stats=[{"metric": "Pages with JSON-LD", "baseline": "0 of 5",
                               "current": "2 of 5"}])
        proc, out = self.render(self.write_payload(data))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        pages = self.page_texts(out)
        summary = [p for p in pages if "Then vs. Now" in p]
        self.assertEqual(len(summary), 1)
        self.assertIn("Metric Autumn 2025 Jan 2026", summary[0])


class TestAmpersandInNames(HardeningBase):
    """Many businesses have an & in their name. It must print as typed."""

    def test_names_and_address_print_as_typed(self):
        proc, out = self.render(self.write_payload(self.with_preparer(
            brand_name="R&D Labs", url="https://example.com/?a=1&b=2",
            prepared_by="Q&A Studio")))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        text = self.pdf_text(out)[1]
        self.assertNotIn("&D;", text)
        self.assertNotIn("&b;", text)
        self.assertNotIn("&A;", text)
        self.assertIn("places R&D Labs in", " ".join(text.split()))
        self.assertIn("https://example.com/?a=1&b=2", text)
        self.assertIn("Prepared by Q&A Studio", " ".join(text.split()))

    def test_a_name_already_written_as_markup_is_not_escaped_twice(self):
        proc, out = self.render(self.write_payload(self.with_preparer(brand_name="R&amp;D Labs")))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("places R&D Labs in", " ".join(self.pdf_text(out)[1].split()))


class TestCompositeCheckAcceptsAnExactHalf(HardeningBase):
    SCORES = {"ai_citability": 42, "brand_authority": 30, "content_eeat": 50,
              "technical": 60, "schema": 20, "platform_optimization": 40}  # 41.5 exactly

    def stderr_for(self, score):
        proc, _ = self.render(self.write_payload(self.with_preparer(
            geo_score=score, scores=dict(self.SCORES))))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stderr

    def test_a_half_may_round_either_way(self):
        self.assertNotIn("COMPOSITE MISMATCH", self.stderr_for(41))
        self.assertNotIn("COMPOSITE MISMATCH", self.stderr_for(42))

    def test_a_wrong_score_is_still_reported(self):
        self.assertIn("COMPOSITE MISMATCH", self.stderr_for(43))
        self.assertIn("COMPOSITE MISMATCH", self.stderr_for(40))


if __name__ == "__main__":
    unittest.main()
