#!/usr/bin/env python3
"""Check that the GEO toolkit is set up, and say in plain words what is not.

Run it with the Python the installer set up (the installer prints the exact
command). It changes nothing: the test report is made in a temporary folder and
deleted. Exit code 0 when everything needed is there, 1 when something is missing.

Standard library only, so it can still run when the packages are missing.
"""

import importlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent                 # .../skills/geo
BASE = ROOT.parent.parent             # the tool's own folder, which holds skills/

MIN_PYTHON = (3, 10)

# import name -> the package that provides it
PACKAGES = {
    "bs4": "beautifulsoup4", "requests": "requests", "lxml": "lxml",
    "playwright": "playwright", "PIL": "Pillow", "urllib3": "urllib3",
    "validators": "validators", "flask": "flask", "rich": "rich",
    "reportlab": "reportlab", "pymupdf": "PyMuPDF",
}

SCRIPT_FILES = (
    "fetch_page.py", "page_encoding.py", "citability_scorer.py", "brand_scanner.py", "llmstxt_generator.py",
    "crm_dashboard.py", "generate_geo_report.py", "geo_data.py", "validate_audit_data.py",
    "build_report_payload.py", "build_fix_file.py", "finding_catalog.json",
)

INSTALL_AGAIN = "Run the installer again."

# A path into some tool's skills or helper folder. Group 1 is the tool's folder name.
TOOL_PATH = re.compile(r"[/\\]\.(claude|agents|codex)[/\\](?:skills|agents)\b")
OWN_FOLDER = {"claude": "claude", "codex": "agents"}

problems = []


def ok(text):
    print("OK       " + text)


def note(text):
    print("NOTE     " + text)


def missing(text, fix):
    problems.append(text)
    print("MISSING  " + text)
    print("         " + fix)


def one_line(text):
    return " ".join(str(text).split())[:300]


def foreign_paths(text, target):
    """Paths in `text` that lead into a different tool's folder."""
    return [m.group(0) for m in TOOL_PATH.finditer(text) if m.group(1) != OWN_FOLDER[target]]


def check_python():
    version = "%d.%d" % sys.version_info[:2]
    if sys.version_info >= MIN_PYTHON:
        ok("Python %s" % version)
    else:
        missing("Python 3.10 or newer (this is %s)" % version,
                "Install it from https://www.python.org/downloads/ and run the installer again.")


def check_packages():
    gone = []
    for module, package in PACKAGES.items():
        try:
            importlib.import_module(module)
        except Exception:  # a broken package is as unusable as a missing one
            gone.append(package)
    if gone:
        missing("Python packages: " + ", ".join(gone),
                "Run the installer again. If you started this check with a different Python, "
                "use the command the installer printed.")
    else:
        ok("%d Python packages" % len(PACKAGES))


def check_files():
    gone = [name for name in SCRIPT_FILES if not (SCRIPTS / name).is_file()]
    record = ROOT / ".install-manifest"
    listed = 0
    if record.is_file():
        for line in record.read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if parts[0] == "file" and len(parts) == 4:
                listed += 1
                if not (BASE / parts[3]).is_file() and Path(parts[3]).name not in gone:
                    gone.append(parts[3])
    if gone:
        missing("files: " + ", ".join(gone), INSTALL_AGAIN)
    elif listed:
        ok("All %d installed files" % listed)
    else:
        ok("All %d scripts" % len(SCRIPT_FILES))


def installed_target():
    return "codex" if BASE.name == ".agents" or (ROOT / "agents").is_dir() else "claude"


def check_paths():
    target = installed_target()
    files = sorted(ROOT.glob("*.md")) + sorted(ROOT.glob("agents/*.md"))
    for folder in sorted(ROOT.parent.glob("geo-*")):
        files += sorted(folder.rglob("*.md"))
    wrong = []
    for path in files:
        found = foreign_paths(path.read_text(encoding="utf-8", errors="replace"), target)
        if found:
            wrong.append("%s/%s" % (path.parent.name, path.name))
    if not files:
        missing("skill files", INSTALL_AGAIN)
    elif wrong:
        missing("the right folder in: " + ", ".join(wrong)
                + " (they point at another tool's folder)", INSTALL_AGAIN)
    else:
        ok("%d skill files point at the right folder" % len(files))


def check_brand():
    for path in (ROOT / "brand.json", ROOT / "white-label" / "brand.json"):
        if not path.is_file():
            continue
        try:
            name = json.loads(path.read_text(encoding="utf-8")).get("name")
        except (ValueError, AttributeError, OSError) as error:
            note("Your brand file could not be read: %s (%s)" % (path, one_line(error)))
            return
        if isinstance(name, str) and name.strip():
            ok("Reports will say they were prepared by: " + name.strip())
        else:
            note('Your brand file has no "name" in it: %s' % path)
        return
    note("No brand name set yet. The first audit asks for your business name. To set it "
         "for every report, make a file %s holding {\"name\": \"Your Business\"}"
         % (ROOT / "brand.json"))


def check_test_report():
    sample = ROOT / "samples" / "sample-report-payload.json"
    renderer = SCRIPTS / "generate_geo_report.py"
    what = "a working test report (PDF)"
    if not sample.is_file() or not renderer.is_file():
        missing(what + ": the sample or the report script is not there", INSTALL_AGAIN)
        return
    with tempfile.TemporaryDirectory(prefix="geo-doctor-") as folder:
        brand = Path(folder) / "brand.json"
        pdf = Path(folder) / "test.pdf"
        brand.write_text('{"name": "Setup Check"}', encoding="utf-8")
        try:
            done = subprocess.run(
                [sys.executable, str(renderer), str(sample), str(pdf), "--brand", str(brand)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                cwd=folder, timeout=180)
        except (OSError, subprocess.TimeoutExpired) as error:
            missing("%s: %s" % (what, one_line(error)), INSTALL_AGAIN)
            return
        made = pdf.is_file() and pdf.read_bytes()[:5] == b"%PDF-"
        if done.returncode != 0 or not made:
            missing("%s: %s" % (what, one_line(done.stderr or done.stdout or "no PDF was made")),
                    INSTALL_AGAIN)
            return
    ok("Made a test report (PDF) and deleted it")


def main():
    for stream in (sys.stdout, sys.stderr):
        # A name with an accent must not crash the check on an older Windows console.
        stream.reconfigure(errors="replace")
    sys.dont_write_bytecode = True
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    print("GEO setup check: %s\n" % ROOT)
    check_python()
    check_packages()
    check_files()
    check_paths()
    check_brand()
    check_test_report()
    if problems:
        print("\nNot ready: %d thing%s to fix, marked MISSING above."
              % (len(problems), "" if len(problems) == 1 else "s"))
        return 1
    print("\nEverything needed is in place.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
