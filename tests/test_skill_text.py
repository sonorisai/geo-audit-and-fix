"""The skill files must match the scripts they tell an assistant to run."""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
SKILL_FILES = sorted(
    [REPO / "geo" / "SKILL.md"]
    + list((REPO / "skills").glob("*/*.md"))
    + list((REPO / "agents").glob("*.md"))
)
SCRIPT_MENTION = re.compile(r"skills/geo/scripts/([A-Za-z0-9_./-]+\.py)")
INSTALLED_FILE_MENTION = re.compile(r"~/\.claude/((?:skills|agents)/geo[A-Za-z0-9_./-]*\.(?:md|json|css|html))")


def read(path):
    return Path(path).read_text(encoding="utf-8")


def missing_scripts(text):
    return sorted({m for m in SCRIPT_MENTION.findall(text) if not (SCRIPTS / m).is_file()})


def source_of(installed):
    """Map a path under ~/.claude/ to the file in this repo it is installed from."""
    kind, rest = installed.split("/", 1)
    if kind == "agents":
        return REPO / "agents" / rest
    if rest.startswith("geo/"):
        rest = rest[len("geo/"):]
        top = REPO / rest
        return top if top.exists() else REPO / "geo" / rest
    return REPO / "skills" / rest


class ScriptMentions(unittest.TestCase):
    def test_every_script_a_skill_names_exists(self):
        seen = 0
        for path in SKILL_FILES:
            text = read(path)
            seen += len(SCRIPT_MENTION.findall(text))
            self.assertEqual(missing_scripts(text), [], str(path))
        self.assertGreater(seen, 10)

    def test_the_check_can_fail(self):
        self.assertEqual(
            missing_scripts("python3 ~/.claude/skills/geo/scripts/not_a_script.py x"),
            ["not_a_script.py"],
        )

    def test_every_installed_file_a_skill_names_exists(self):
        # Files a user creates, which no installer ships.
        made_by_user = {"skills/geo/brand.json", "skills/geo/white-label/brand.json"}
        seen = 0
        for path in SKILL_FILES:
            for mention in INSTALLED_FILE_MENTION.findall(read(path)):
                if mention in made_by_user:
                    continue
                seen += 1
                self.assertTrue(source_of(mention).exists(), "%s names %s" % (path, mention))
        self.assertGreater(seen, 10)


class GeoFixSkill(unittest.TestCase):
    text = read(REPO / "skills" / "geo-fix" / "SKILL.md")

    def test_names_both_ways_to_start_it(self):
        self.assertIn("/geo-fix", self.text)
        self.assertIn("$geo-fix", self.text)

    def test_names_the_files_and_commands(self):
        for needed in (
            "GEO-AUDIT-DATA.json",
            "GEO-FIX-FILE.md",
            "build_fix_file.py GEO-AUDIT-DATA.json",
            "build_fix_file.py --read-progress GEO-FIX-FILE.md GEO-AUDIT-DATA.json",
        ):
            self.assertIn(needed, self.text)


class AuditSkill(unittest.TestCase):
    text = read(REPO / "skills" / "geo-audit" / "SKILL.md")

    def test_phase_four_runs_every_command(self):
        phase = self.text.split("### Phase 4", 1)[1].split("## Issue Severity", 1)[0]
        for name in (
            "validate_audit_data.py",
            "build_fix_file.py",
            "build_report_payload.py",
            "generate_geo_report.py",
            "--read-progress",
            "--baseline",
            "DATA-FORMAT.md",
            "/geo-fix",
            "$geo-fix",
        ):
            self.assertIn(name, phase)


class DataFormat(unittest.TestCase):
    text = read(REPO / "skills" / "geo-audit" / "DATA-FORMAT.md")

    def example(self):
        section = self.text.split("## A complete small example", 1)[1]
        return json.loads(re.search(r"```json\n(.*?)\n```", section, re.S).group(1))

    def run_script(self, name, data, *extra):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "GEO-AUDIT-DATA.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            args = [a.replace("{dir}", folder) for a in extra]
            return subprocess.run(
                [sys.executable, str(SCRIPTS / name), str(path)] + args,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )

    def test_example_passes_the_checker(self):
        done = self.run_script("validate_audit_data.py", self.example())
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_broken_example_does_not_pass(self):
        data = self.example()
        data["scores"]["overall"] += 5
        done = self.run_script("validate_audit_data.py", data)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)

    def test_example_builds_both_outputs(self):
        for name, out in (("build_fix_file.py", "fix.md"), ("build_report_payload.py", "p.json")):
            done = self.run_script(name, self.example(), "-o", "{dir}/" + out)
            self.assertEqual(done.returncode, 0, name + done.stdout + done.stderr)

    def test_id_list_matches_the_catalogue(self):
        section = self.text.split("## The IDs", 1)[1].split("\n---", 1)[0]
        listed = re.findall(r"^\| `([A-Z0-9-]+)` \|", section, re.M)
        catalogue = json.loads(read(SCRIPTS / "finding_catalog.json"))
        entries = catalogue["findings"] if isinstance(catalogue, dict) and "findings" in catalogue else catalogue
        ids = list(entries) if isinstance(entries, dict) else [e["id"] for e in entries]
        self.assertEqual(sorted(listed), sorted(ids))
        self.assertEqual(len(listed), len(set(listed)))


class RulesLearnedFromRealRuns(unittest.TestCase):
    """Each of these sentences stops something that went wrong in a real run."""

    def test_the_rules_are_still_there(self):
        for name, words in {
            "geo-audit/SKILL.md": ("start all five at once, every time", "stop it by its process id",
                                   "Never close programs by name"),
            "geo-fix/SKILL.md": ("by its process id", "Never close programs by"),
            "geo-audit/DATA-FORMAT.md": ("from this computer's own clock",),
        }.items():
            text = read(REPO / "skills" / name)
            for sentence in words:
                self.assertIn(sentence, text, name)


if __name__ == "__main__":
    unittest.main()
