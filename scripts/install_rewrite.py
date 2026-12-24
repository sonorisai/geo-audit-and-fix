#!/usr/bin/env python3
"""Point freshly copied skill files at the place they are being installed.

The skill files in this repo are written for one place: ~/.claude/skills/, run
with "python3". The installer copies them to a staging folder and runs this
script on it, so that every command names the Python that holds the packages,
and every path is one the tool on this computer can open:

  - "python3 ~/.claude/skills/geo/scripts/x.py", "python3 -c", "python3 -m"
    use the Python inside the install (geo/.venv).
  - On Windows, paths are written in full with forward slashes, because
    PowerShell does not expand "~" in a command's arguments.
  - For Codex, paths move to ~/.agents/skills/, commands start with "$geo"
    instead of "/geo", and the "allowed-tools" header entry is removed.

Used by install.sh; not copied into the install itself. Standard library only.
"""

import argparse
import re
import sys
from collections import namedtuple
from pathlib import Path

# target:      "claude" or "codex"
# base:        how the tool's folder is written: "~/.claude" on Mac and Linux,
#              "C:/Users/Name/.claude" on Windows
# venv_python: the Python inside geo/.venv: "bin/python3" or "Scripts/python.exe"
Layout = namedtuple("Layout", "target base venv_python")

_HOME = r"(?:~|\$HOME|\$\{HOME\})"
_PYTHON = re.compile(
    r"(?<![\w./\\-])python3(?= -[cm] | \"?" + _HOME + r"/\.claude/skills/\S+\.py)")
_PATH = re.compile(
    r"(?P<home>" + _HOME + r")/\.claude/(?:skills/|(?P<agent>agents/)(?=geo-))"
    r"(?P<rest>[^\s`\"'<>|)\],;]*)")
# "/geo" or "/geo-fix" as a command: not a piece of a path or a web address.
_COMMAND = re.compile(r"(?<![\w./~}>\\$-])(?<!/\*)/(geo(?:-[a-z]+)*)(?![\w/-]|\.\w)")
_FENCE = re.compile(r"[\s>]*(?:```|~~~)")
_NEEDS_QUOTES = re.compile(r"[\s()&;$]")


def _rewrite_paths(line, layout, in_fence):
    def replace(match):
        path = layout.base
        if path.startswith("~"):
            path = match["home"] + path[1:]
        if layout.target == "codex" and match["agent"]:
            path += "/skills/geo/agents/" + match["rest"]
        else:
            path += "/" + (match["agent"] or "skills/") + match["rest"]

        before = line[match.start() - 1:match.start()]
        after = line[match.end():match.end() + 1]
        in_command = in_fence or line.count("`", 0, match.start()) % 2 == 1
        alone = before == "`" and after == "`"
        # "$HOME/..." is only ever kept as written, so its "$" needs no quotes.
        if (in_command and not alone and before not in ("'", '"')
                and _NEEDS_QUOTES.search(layout.base)):
            return '"%s"' % path
        return path

    return _PATH.sub(replace, line)


def _rewrite_line_for_codex(line):
    if line.lstrip().startswith("|"):
        if "`/geo update`" in line:
            ending = "\r" if line.endswith("\r") else ""
            return ("| `$geo update` | Not part of the Codex copy. "
                    "Run the installer again to get the newest version |" + ending)
        line = line.replace("`skills/geo-update/`", "not in the Codex copy")
    # A line that already names both forms, or says which tool it is about, is
    # right as it stands.
    if "$geo" in line or "Claude Code" in line:
        return line
    return _COMMAND.sub(r"$\1", line)


def _without_allowed_tools(lines):
    """Drop "allowed-tools" (one line, or a list under it) from the header."""
    if not lines or lines[0].rstrip() != "---":
        return lines
    end = next((i for i, l in enumerate(lines[1:], 1) if l.rstrip() == "---"), None)
    if end is None:
        return lines
    header, dropping = [], False
    for line in lines[1:end]:
        if line.startswith("allowed-tools:"):
            dropping = True
        elif not (dropping and re.match(r"\s|-", line)):
            dropping = False
            header.append(line)
    return lines[:1] + header + lines[end:]


def rewrite_markdown(text, layout):
    """Return `text` as it should read once installed. Keeps CRLF or LF as found."""
    lines = text.split("\n")
    if layout.target == "codex":
        lines = _without_allowed_tools(lines)
    out, in_fence = [], False
    for line in lines:
        if _FENCE.match(line):
            in_fence = not in_fence
        line = _PYTHON.sub(
            lambda _m: "~/.claude/skills/geo/.venv/" + layout.venv_python, line)
        line = _rewrite_paths(line, layout, in_fence)
        if layout.target == "codex":
            line = _rewrite_line_for_codex(line)
        out.append(line)
    return "\n".join(out)


def rewrite_tree(tree, layout):
    """Rewrite every Markdown file under `tree`. Returns how many there were."""
    count = 0
    for path in sorted(Path(tree).rglob("*.md")):
        before = path.read_bytes()
        after = rewrite_markdown(before.decode("utf-8"), layout).encode("utf-8")
        if after != before:
            path.write_bytes(after)
        count += 1
    return count


def pin_shebangs(tree, python):
    """Let the scripts run on their own on Mac and Linux.

    A "#!" line cannot hold a path with a space, or a very long one. Those are
    left alone: the skill files always name the Python to use anyway.
    """
    if re.search(r"\s", python) or len(python) > 120:
        return
    for path in sorted((Path(tree) / "skills" / "geo" / "scripts").glob("*.py")):
        first, newline, rest = path.read_bytes().partition(b"\n")
        if first.startswith(b"#!"):
            path.write_bytes(b"#!" + python.encode("utf-8") + newline + rest)


def leftovers(tree):
    """Files under a Codex tree that still mention the other tool's folder."""
    return [path for path in sorted(Path(tree).rglob("*"))
            if path.is_file() and b".claude" in path.read_bytes()]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--target", required=True, choices=("claude", "codex"))
    parser.add_argument("--tree", required=True, help="folder that holds skills/")
    parser.add_argument("--base", required=True, help="how to write the tool's folder")
    parser.add_argument("--venv-python", required=True, help="path inside geo/.venv")
    parser.add_argument("--shebang-python", help="full path for the scripts' first line")
    args = parser.parse_args()

    layout = Layout(args.target, args.base.rstrip("/"), args.venv_python)
    count = rewrite_tree(args.tree, layout)
    if not count:
        print("ERROR: no skill files found in %s" % args.tree, file=sys.stderr)
        return 1
    if args.shebang_python:
        pin_shebangs(args.tree, args.shebang_python)
    if args.target == "codex":
        left = leftovers(args.tree)
        if left:
            print("ERROR: these files still point at Claude Code's folder:", file=sys.stderr)
            for path in left:
                print("  %s" % path, file=sys.stderr)
            return 1
    print("%d skill files prepared" % count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
