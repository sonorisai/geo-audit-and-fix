"""
Tests for scripts/install_rewrite.py (makes the installed skill files point at
the installed Python and at the right tool's folder) and scripts/geo_doctor.py
(the setup check).

Nothing here runs an installer or touches your home folder: every test works in
a temporary folder. The installer itself is tested by tests/test_install_sandbox.sh.

Run from the repo root:
    python -m unittest tests.test_install_rewrite -v
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(SCRIPTS))

import geo_doctor  # noqa: E402
import install_rewrite  # noqa: E402
from install_rewrite import Layout, rewrite_markdown  # noqa: E402

FETCH = "python3 ~/.claude/skills/geo/scripts/fetch_page.py"

CLAUDE = Layout("claude", "~/.claude", "bin/python3")
CODEX = Layout("codex", "~/.agents", "bin/python3")
CLAUDE_WIN = Layout("claude", "C:/Users/Jo Smith/.claude", "Scripts/python.exe")
CODEX_WIN = Layout("codex", "C:/Users/Jo Smith/.agents", "Scripts/python.exe")
CODEX_WIN_PLAIN = Layout("codex", "C:/Users/jo/.agents", "Scripts/python.exe")
ALL_LAYOUTS = [CLAUDE, CODEX, CLAUDE_WIN, CODEX_WIN, CODEX_WIN_PLAIN]

ONE_LINE_HEADER = "---\nname: x\nallowed-tools: Read, Bash\n---\n\nBody\n"
LIST_HEADER = "---\nname: x\nallowed-tools:\n  - Read\n  - Bash\ntags: [a]\n---\n\nBody\n"


def source_markdown():
    """Every Markdown file the installer ships, straight from this repo."""
    files = [REPO / "geo" / "SKILL.md"]
    files += sorted((REPO / "skills").glob("**/*.md"))
    files += sorted((REPO / "agents").glob("*.md"))
    files += sorted((REPO / "docs" / "wordpress").glob("**/*.md"))
    return files


def build_tree(target, folder):
    """Lay the repo out the way the installer does, without running it."""
    base = Path(folder)
    root = base / "skills" / "geo"
    junk = shutil.ignore_patterns("__pycache__")
    shutil.copytree(REPO / "geo", root, ignore=junk)
    shutil.copytree(SCRIPTS, root / "scripts", ignore=junk)
    (root / "scripts" / "install_rewrite.py").unlink()
    shutil.copytree(REPO / "docs" / "wordpress", root / "docs" / "wordpress")
    (root / "samples").mkdir()
    shutil.copy(REPO / "tests" / "fixtures" / "sample-report-payload.json", root / "samples")
    for skill in sorted((REPO / "skills").iterdir()):
        if skill.is_dir() and not (target == "codex" and skill.name == "geo-update"):
            shutil.copytree(skill, base / "skills" / skill.name, ignore=junk)
    agents = base / "agents" if target == "claude" else root / "agents"
    shutil.copytree(REPO / "agents", agents)
    return base


def run_rewrite(tree, layout):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "install_rewrite.py"), "--target", layout.target,
         "--tree", str(tree), "--base", layout.base, "--venv-python", layout.venv_python],
        capture_output=True, text=True, encoding="utf-8")


class ClaudeTarget(unittest.TestCase):
    def test_script_command_gets_the_installed_python_and_nothing_else_changes(self):
        self.assertEqual(
            rewrite_markdown("Run `%s <url> verify`. Then read." % FETCH, CLAUDE),
            "Run `~/.claude/skills/geo/.venv/bin/python3 "
            "~/.claude/skills/geo/scripts/fetch_page.py <url> verify`. Then read.")

    def test_inline_snippets_get_the_installed_python(self):
        self.assertEqual(rewrite_markdown('  python3 -c "\nimport x', CLAUDE),
                         '  ~/.claude/skills/geo/.venv/bin/python3 -c "\nimport x')
        self.assertEqual(rewrite_markdown("python3 -m pip install x", CLAUDE),
                         "~/.claude/skills/geo/.venv/bin/python3 -m pip install x")

    def test_other_mentions_of_python_are_left_alone(self):
        for text in ("```python3\nx = 1\n```", "Use `python3`.", "/usr/bin/python3 -m venv x",
                     "~/.claude/skills/geo/.venv/bin/python3 -c 'x'", "mypython3 -c x"):
            self.assertEqual(rewrite_markdown(text, CLAUDE), text)

    def test_header_and_commands_are_kept(self):
        text = LIST_HEADER + "Run `/geo audit <url>`.\n"
        self.assertEqual(rewrite_markdown(text, CLAUDE), text)


class CodexTarget(unittest.TestCase):
    def test_paths_move_to_the_codex_folder(self):
        self.assertEqual(
            rewrite_markdown(FETCH + " <url>", CODEX),
            "~/.agents/skills/geo/.venv/bin/python3 ~/.agents/skills/geo/scripts/fetch_page.py <url>")
        self.assertEqual(
            rewrite_markdown("read `~/.claude/agents/geo-schema.md`, then go", CODEX),
            "read `~/.agents/skills/geo/agents/geo-schema.md`, then go")

    def test_home_variable_form(self):
        self.assertEqual(rewrite_markdown('"$HOME/.claude/skills/geo/x"', CODEX),
                         '"$HOME/.agents/skills/geo/x"')
        self.assertEqual(rewrite_markdown('"${HOME}/.claude/skills/geo/x"', CODEX_WIN),
                         '"C:/Users/Jo Smith/.agents/skills/geo/x"')

    def test_commands_use_the_codex_form(self):
        for source, expected in (
            ("| `/geo audit <url>` | Full audit |", "| `$geo audit <url>` | Full audit |"),
            ("/geo quick https://example.com", "$geo quick https://example.com"),
            ("type `/geo-fix` next", "type `$geo-fix` next"),
            ("Run /geo.", "Run $geo."),
            ("(/geo crawlers)", "($geo crawlers)"),
        ):
            self.assertEqual(rewrite_markdown(source, CODEX), expected)

    def test_a_path_or_address_is_not_a_command(self):
        for text in ("`agents/geo-content.md`", "`skills/geo/`", "https://example.com/geo page",
                     "/geo/scripts", "/geo-audit/SKILL.md", "/geography", "/geo.md"):
            self.assertEqual(rewrite_markdown(text, CODEX), text)

    def test_a_line_that_names_both_forms_is_left_as_written(self):
        for text in ("type `/geo-fix` (Codex: `$geo-fix`)",
                     "Start with `/geo` in Claude Code. In Codex, start with `$geo`.",
                     "Claude Code: `/geo audit <url>`"):
            self.assertEqual(rewrite_markdown(text, CODEX), text)

    def test_allowed_tools_is_removed_from_the_header_in_both_forms(self):
        self.assertEqual(rewrite_markdown(ONE_LINE_HEADER, CODEX), "---\nname: x\n---\n\nBody\n")
        self.assertEqual(rewrite_markdown(LIST_HEADER, CODEX),
                         "---\nname: x\ntags: [a]\n---\n\nBody\n")

    def test_body_text_about_allowed_tools_is_kept(self):
        text = "---\nname: x\n---\n\nBots are allowed.\nallowed-tools: this is prose\n  - kept\n---\n"
        self.assertEqual(rewrite_markdown(text, CODEX), text)

    def test_the_update_command_says_what_to_do_instead(self):
        out = rewrite_markdown("| `/geo update` | Pull latest updates |\n"
                               "| 14 | geo-update | `skills/geo-update/` | Pull latest |\n", CODEX)
        self.assertIn("Run the installer again", out)
        self.assertNotIn("skills/geo-update/", out)


class WindowsForm(unittest.TestCase):
    PY = '"C:/Users/Jo Smith/.claude/skills/geo/.venv/Scripts/python.exe"'

    def test_command_in_backticks_is_quoted_when_the_home_folder_has_a_space(self):
        self.assertEqual(
            rewrite_markdown("Run `%s <url> verify`." % FETCH, CLAUDE_WIN),
            'Run `%s "C:/Users/Jo Smith/.claude/skills/geo/scripts/fetch_page.py" <url> verify`.'
            % self.PY)

    def test_command_in_a_code_block_is_quoted(self):
        out = rewrite_markdown(
            "```bash\npandoc \\\n  --css ~/.claude/skills/geo/templates/a.css \\\n```\n", CLAUDE_WIN)
        self.assertIn('  --css "C:/Users/Jo Smith/.claude/skills/geo/templates/a.css" \\\n', out)

    def test_a_path_that_stands_alone_is_not_quoted(self):
        self.assertEqual(rewrite_markdown("Read `~/.claude/skills/geo-audit/A.md` first.", CLAUDE_WIN),
                         "Read `C:/Users/Jo Smith/.claude/skills/geo-audit/A.md` first.")

    def test_no_quotes_when_there_is_no_space(self):
        self.assertEqual(
            rewrite_markdown("```\n%s u\n```" % FETCH, CODEX_WIN_PLAIN),
            "```\nC:/Users/jo/.agents/skills/geo/.venv/Scripts/python.exe "
            "C:/Users/jo/.agents/skills/geo/scripts/fetch_page.py u\n```")

    def test_no_tilde_or_backslash_path_is_written(self):
        checked = 0
        for path in source_markdown():
            text = path.read_text(encoding="utf-8")
            if path.parent.name == "geo-update" or "~/.claude/skills/" not in text:
                continue
            checked += 1
            out = rewrite_markdown(text, CLAUDE_WIN)
            self.assertNotIn("~/.claude/skills/", out, str(path))
            self.assertNotIn("Smith\\", out, str(path))
        self.assertGreater(checked, 5)


class EveryShippedFile(unittest.TestCase):
    def test_rewriting_twice_gives_the_same_file(self):
        changed = 0
        for layout in ALL_LAYOUTS:
            for path in source_markdown():
                text = path.read_text(encoding="utf-8")
                once = rewrite_markdown(text, layout)
                changed += once != text
                self.assertEqual(rewrite_markdown(once, layout), once, "%s %s" % (layout, path))
        self.assertGreater(changed, 20)

    def test_line_endings_are_kept_and_do_not_change_the_result(self):
        checked = 0
        extra = [ONE_LINE_HEADER, LIST_HEADER, "```\n%s u\n```\n| `/geo update` | x |\n" % FETCH]
        texts = [p.read_bytes().decode("utf-8") for p in source_markdown()] + extra
        for layout in ALL_LAYOUTS:
            for text in texts:
                unix = text.replace("\r\n", "\n")
                windows = unix.replace("\n", "\r\n")
                out_unix = rewrite_markdown(unix, layout)
                out_windows = rewrite_markdown(windows, layout)
                self.assertNotIn("\r", out_unix)
                self.assertNotRegex(out_windows, r"(?<!\r)\n")
                self.assertEqual(out_windows.replace("\r\n", "\n"), out_unix)
                checked += 1
        self.assertGreater(checked, 100)


class WholeTree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = tempfile.TemporaryDirectory(prefix="geo rewrite ")
        cls.trees, cls.runs = {}, {}
        for layout in (CLAUDE, CODEX):
            tree = build_tree(layout.target, Path(cls.shared.name) / layout.target)
            cls.runs[layout.target] = run_rewrite(tree, layout)
            cls.trees[layout.target] = tree

    @classmethod
    def tearDownClass(cls):
        cls.shared.cleanup()

    def setUp(self):
        for done in self.runs.values():
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.tmp = tempfile.TemporaryDirectory(prefix="geo rewrite ")
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def test_both_tools_get_the_same_skills_and_codex_has_no_path_to_the_other_tool(self):
        names = {target: {p.name for p in (tree / "skills").iterdir()}
                 for target, tree in self.trees.items()}
        self.assertEqual(names["claude"] - names["codex"], {"geo-update"})
        self.assertLessEqual(names["codex"], names["claude"])
        self.assertIn("geo-fix", names["codex"])

        texts = 0
        for path in self.trees["codex"].rglob("*"):
            if path.is_file():
                texts += 1
                self.assertNotIn(b".claude", path.read_bytes(), str(path))
        self.assertGreater(texts, 40)

    def test_a_leftover_path_makes_the_codex_rewrite_fail(self):
        skill = self.folder / "t" / "skills" / "geo-fix" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("Edit ~/.claude/settings.json\n", encoding="utf-8")
        done = run_rewrite(self.folder / "t", CODEX)
        self.assertEqual(done.returncode, 1)
        self.assertIn("geo-fix", done.stdout + done.stderr)

    def test_every_installed_path_named_in_the_codex_tree_exists(self):
        tree = self.trees["codex"]
        made_later = re.compile(r"\.venv/|/brand\.json$|/white-label/")
        seen, agents = 0, 0
        for path in tree.rglob("*.md"):
            text = path.read_text(encoding="utf-8")
            for name in re.findall(r"~/\.agents/([A-Za-z0-9_./-]+\.(?:md|py|json))", text):
                if made_later.search(name):
                    continue
                seen += 1
                agents += "/agents/" in name
                self.assertTrue((tree / name).is_file(), "%s names %s" % (path, name))
        self.assertGreater(seen, 20)
        self.assertGreaterEqual(agents, 5)

    def test_files_keep_their_own_line_endings_on_disk(self):
        folder = self.folder / "t" / "skills" / "geo"
        folder.mkdir(parents=True)
        (folder / "unix.md").write_bytes(b"/geo audit\nx\n")
        (folder / "windows.md").write_bytes(b"/geo audit\r\nx\r\n")
        self.assertEqual(run_rewrite(self.folder / "t", CODEX).returncode, 0)
        self.assertEqual((folder / "unix.md").read_bytes(), b"$geo audit\nx\n")
        self.assertEqual((folder / "windows.md").read_bytes(), b"$geo audit\r\nx\r\n")

    def test_an_empty_tree_is_an_error_not_a_success(self):
        (self.folder / "empty").mkdir()
        self.assertNotEqual(run_rewrite(self.folder / "empty", CODEX).returncode, 0)

    def test_shebangs_are_pinned_only_when_the_path_has_no_space(self):
        folder = self.folder / "t" / "skills" / "geo" / "scripts"
        folder.mkdir(parents=True)
        (folder.parent / "SKILL.md").write_text("x\n", encoding="utf-8")
        script = folder / "a.py"
        for python, first in (("/opt/geo/bin/python3", b"#!/opt/geo/bin/python3\n"),
                              ("/opt/my geo/bin/python3", b"#!/usr/bin/env python3\n")):
            script.write_bytes(b"#!/usr/bin/env python3\nprint(1)\n")
            install_rewrite.pin_shebangs(self.folder / "t", python)
            self.assertEqual(script.read_bytes(), first + b"print(1)\n")


class Doctor(unittest.TestCase):
    """Runs the doctor from an installed-looking tree, with this Python."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="geo doctor ")
        cls.tree = build_tree("claude", Path(cls.tmp.name) / "tree")
        cls.root = cls.tree / "skills" / "geo"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def doctor(self):
        done = subprocess.run(
            [sys.executable, str(self.root / "scripts" / "geo_doctor.py")],
            capture_output=True, text=True, encoding="utf-8", cwd=self.tmp.name,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        return done.returncode, done.stdout + done.stderr

    def hide(self, path):
        """Take a file away for one test and put it back afterwards."""
        kept = path.read_bytes()
        self.addCleanup(path.write_bytes, kept)
        path.unlink()

    def test_full_install_passes_and_leaves_nothing_behind(self):
        before = sorted(p for p in Path(self.tmp.name).rglob("*"))
        code, out = self.doctor()
        self.assertEqual(code, 0, out)
        self.assertIn("Everything needed is in place", out)
        self.assertIn("test report", out.lower())
        self.assertIn("brand", out.lower())  # no brand set up yet: a note, not a failure
        self.assertEqual(sorted(p for p in Path(self.tmp.name).rglob("*")), before)

    def check(self, name):
        """Run one check of the installed copy in this process: (failed, output)."""
        spec = importlib.util.spec_from_file_location(
            "installed_doctor", self.root / "scripts" / "geo_doctor.py")
        doctor = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(doctor)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            getattr(doctor, name)()
        return bool(doctor.problems), out.getvalue()

    def test_a_deleted_script_is_named(self):
        self.hide(self.root / "scripts" / "citability_scorer.py")
        failed, out = self.check("check_files")
        self.assertTrue(failed, out)
        self.assertIn("citability_scorer.py", out)

    def test_a_deleted_file_from_the_install_record_is_named(self):
        manifest = self.root / ".install-manifest"
        self.addCleanup(manifest.unlink)
        listed = "# x\nfile\t1\t1\tskills/geo-audit/SKILL.md\n"
        manifest.write_text(listed, encoding="utf-8")
        self.assertEqual(self.check("check_files"), (False, "OK       All 1 installed files\n"))
        manifest.write_text(listed + "file\t1\t1\tskills/geo-gone/SKILL.md\n", encoding="utf-8")
        failed, out = self.check("check_files")
        self.assertTrue(failed, out)
        self.assertIn("geo-gone", out)
        self.assertNotIn("geo-audit/SKILL.md", out)

    def test_a_damaged_sample_fails_the_test_report(self):
        sample = self.root / "samples" / "sample-report-payload.json"
        self.addCleanup(sample.write_bytes, sample.read_bytes())
        sample.write_text("{ not json", encoding="utf-8")
        failed, out = self.check("check_test_report")
        self.assertTrue(failed, out)
        self.assertRegex(out, r"MISSING.*test report")

    def test_a_missing_package_is_named_with_the_fix(self):
        with mock.patch.dict(sys.modules, {"validators": None}):  # None makes the import fail
            failed, out = self.check("check_packages")
        self.assertTrue(failed, out)
        self.assertIn("validators", out)
        self.assertIn("installer", out)

    def test_a_path_into_another_tools_folder_is_named(self):
        self.assertFalse(self.check("check_paths")[0])
        skill = self.tree / "skills" / "geo-fix" / "SKILL.md"
        self.addCleanup(skill.write_bytes, skill.read_bytes())
        with open(skill, "a", encoding="utf-8") as handle:
            handle.write("\nRead `~/.agents/skills/geo/x.md`\n")
        failed, out = self.check("check_paths")
        self.assertTrue(failed, out)
        self.assertIn("geo-fix", out)

    def test_brand_name_is_shown_and_a_missing_one_is_only_a_note(self):
        failed, out = self.check("check_brand")
        self.assertFalse(failed)
        self.assertIn("NOTE", out)
        brand = self.root / "brand.json"
        self.addCleanup(brand.unlink)
        brand.write_text(json.dumps({"name": "Fictional Studio"}), encoding="utf-8")
        failed, out = self.check("check_brand")
        self.assertFalse(failed)
        self.assertIn("Fictional Studio", out)

    def test_foreign_paths_finder_checks_both_directions(self):
        find = geo_doctor.foreign_paths
        self.assertTrue(find("see ~/.claude/skills/geo/x", "codex"))
        self.assertTrue(find("see C:/Users/Jo Smith/.agents/skills/geo/x", "claude"))
        self.assertFalse(find("see ~/.agents/skills/geo/x", "codex"))
        self.assertFalse(find("see ~/.claude/skills/geo/x", "claude"))


if __name__ == "__main__":
    unittest.main()
