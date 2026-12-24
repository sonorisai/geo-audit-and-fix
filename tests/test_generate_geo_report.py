"""
Tests for scripts/generate_geo_report.py (the ReportLab PDF renderer).

Each test copies the renderer into a fresh temporary folder and runs it there,
so a brand.json that happens to sit in this repo (or in the folder you run the
tests from) can never leak into a test. Nothing here needs the network.

Run from the repo root:
    python -m unittest tests.test_generate_geo_report tests.test_generate_geo_report_hardening -v

PyMuPDF must be installed (it is in requirements.txt). Without it the tests
that read the PDF FAIL with an install instruction; they never skip.

Set GEO_REPORT_SCRIPT_UNDER_TEST to a path to test a different copy of the
renderer (used to prove each test can fail).
"""

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, ".."))
SCRIPT = os.environ.get("GEO_REPORT_SCRIPT_UNDER_TEST") or os.path.join(
    REPO, "scripts", "generate_geo_report.py")
FIXTURE = os.path.join(HERE, "fixtures", "sample-report-payload.json")

BRAND_NAME = "Test Preparer Studio"

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover - depends on the machine
    fitz = None

FITZ_MISSING = ("PyMuPDF is not installed, so the rendered PDF cannot be checked. "
                "Install it with: pip install -r requirements.txt")


def _flat(text):
    """Collapse whitespace so a phrase split by a line wrap still matches."""
    return " ".join(text.split())


class RendererTestBase(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="geo-report-test-")
        # <tmp>/scripts/<renderer>  so  <script>/../brand.json  and
        # <script>/../white-label/brand.json  both point inside <tmp>.
        os.makedirs(os.path.join(self.tmp, "scripts"))
        self.script = os.path.join(self.tmp, "scripts", "generate_geo_report.py")
        shutil.copyfile(SCRIPT, self.script)
        self.payload_dir = os.path.join(self.tmp, "payload")
        os.makedirs(self.payload_dir)
        self.run_dir = os.path.join(self.tmp, "run")   # the current folder for the run
        os.makedirs(self.run_dir)
        with open(FIXTURE, encoding="utf-8") as fh:
            self.payload = json.load(fh)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # helpers -------------------------------------------------------------
    def write_payload(self, data, name="payload.json"):
        path = os.path.join(self.payload_dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return path

    def write_brand(self, folder, data):
        path = os.path.join(folder, "brand.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return path

    def render(self, payload_path, extra_args=()):
        out = os.path.join(self.tmp, "out.pdf")
        proc = subprocess.run(
            [sys.executable, self.script, payload_path, out] + list(extra_args),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=self.run_dir, timeout=180)
        return proc, out

    def require_fitz(self):
        # A missing PyMuPDF is a FAILURE, not a skip: a skipped check has
        # checked nothing, and a run of skips would read as a clean pass.
        if fitz is None:
            self.fail(FITZ_MISSING)

    def pdf_text(self, path):
        self.require_fitz()
        doc = fitz.open(path)
        try:
            return len(doc), _flat("\n".join(page.get_text() for page in doc))
        finally:
            doc.close()

    def page_texts(self, path):
        """Flattened text of each page, in order."""
        self.require_fitz()
        doc = fitz.open(path)
        try:
            return [_flat(page.get_text()) for page in doc]
        finally:
            doc.close()

    def cover_image_count(self, path):
        """Number of images drawn on the cover (page 1)."""
        self.require_fitz()
        doc = fitz.open(path)
        try:
            return len(doc[0].get_images(full=True))
        finally:
            doc.close()


class TestBrandAndPreparer(RendererTestBase):

    def test_renders_with_brand_file(self):
        self.write_brand(self.payload_dir, {"name": BRAND_NAME})
        proc, out = self.render(self.write_payload(self.payload))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(os.path.exists(out), "no PDF was written")
        pages, text = self.pdf_text(out)
        self.assertGreaterEqual(pages, 8)
        self.assertIn("Example Bakery", text)
        self.assertIn(BRAND_NAME, text)
        # Negative twin of the validator test below: a consistent payload is silent.
        self.assertNotIn("COMPOSITE MISMATCH", proc.stderr)

    def test_brand_flag_points_at_a_file_anywhere(self):
        other = os.path.join(self.tmp, "elsewhere")
        os.makedirs(other)
        brand = self.write_brand(other, {"name": "Flag Preparer"})
        proc, out = self.render(self.write_payload(self.payload), ["--brand", brand])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        _, text = self.pdf_text(out)
        self.assertIn("Flag Preparer", text)

    def test_stops_when_no_preparer_name_is_set(self):
        data = copy.deepcopy(self.payload)
        data.pop("prepared_by", None)
        proc, out = self.render(self.write_payload(data))
        self.assertNotEqual(proc.returncode, 0, "renderer should refuse to run")
        self.assertFalse(os.path.exists(out), "a PDF was written without a preparer name")
        err = proc.stderr
        self.assertIn("preparer name is not set", err)
        self.assertIn("brand.json", err)
        self.assertIn('"name"', err)
        self.assertIn("prepared_by", err)

    def test_placeholder_brand_name_counts_as_not_set(self):
        # The example file's name is a placeholder; it must never reach a cover.
        self.write_brand(self.payload_dir, {"name": "Your Agency Inc."})
        proc, out = self.render(self.write_payload(self.payload))
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(os.path.exists(out))
        self.assertIn("preparer name is not set", proc.stderr)

    def test_payload_prepared_by_wins_over_brand_file(self):
        self.write_brand(self.payload_dir, {"name": "Brand File Preparer"})
        data = copy.deepcopy(self.payload)
        data["prepared_by"] = "Payload Preparer"
        proc, out = self.render(self.write_payload(data))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        _, text = self.pdf_text(out)
        self.assertIn("Payload Preparer", text)
        self.assertNotIn("Brand File Preparer", text)


class TestReportContent(RendererTestBase):

    def test_composite_mismatch_warns_but_renders(self):
        self.write_brand(self.payload_dir, {"name": BRAND_NAME})
        data = copy.deepcopy(self.payload)
        data["geo_score"] = 90   # the weighted categories give 41
        proc, out = self.render(self.write_payload(data))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(os.path.exists(out))
        self.assertIn("COMPOSITE MISMATCH", proc.stderr)
        self.assertIn("geo_score=90", proc.stderr)
        self.assertIn("is 41", proc.stderr)

    def test_progress_report_mode(self):
        self.write_brand(self.payload_dir, {"name": BRAND_NAME})
        data = copy.deepcopy(self.payload)
        data.update({
            "baseline_score": 33,
            "baseline_label": "Autumn 2025",
            "current_label": "Jan 2026",
            "baseline_scores": {"ai_citability": 30, "brand_authority": 25,
                                "content_eeat": 45, "technical": 50, "schema": 10,
                                "platform_optimization": 30},
            "comparison_stats": [
                {"metric": "Pages with JSON-LD", "baseline": "0 of 5", "current": "2 of 5"},
            ],
        })
        proc, out = self.render(self.write_payload(data, "progress.json"))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        _, text = self.pdf_text(out)
        self.assertIn("Autumn 2025", text)
        self.assertIn("Then vs. Now", text)
        self.assertIn("Pages with JSON-LD", text)


if __name__ == "__main__":
    unittest.main()
