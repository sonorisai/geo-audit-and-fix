---
name: geo-update
description: Update the installed GEO toolkit to the newest version. Shows what is new, asks, then runs the toolkit's own installer again, which keeps a copy of any file you changed.
allowed-tools:
  - Bash
  - Read
---

# GEO Update Skill

## Purpose

Gets the newest version of the toolkit and installs it over the current one.

The toolkit's own installer does the work. Do not copy files from the repository into
the installed folders yourself: the installer prepares each file for this computer, and
keeps the list that the uninstaller needs. A file copied by hand has the wrong paths in it.

---

## Update Workflow

### Step 1: Check that there is something to update

Look for `~/.claude/skills/geo/.geo-audit-and-fix`. The installer puts that file there.

- If it is missing, but `~/.claude/skills/geo/SKILL.md` exists, the toolkit was installed
  some other way. Say so, and point the user to "If you already have a GEO toolkit" in the README:
  https://github.com/sonorisai/geo-audit-and-fix. Stop here.
- If neither exists, the toolkit is not installed. Give the user the README link and stop.

### Step 2: Download the newest version

```bash
TEMP_DIR=$(mktemp -d)
git clone --quiet https://github.com/sonorisai/geo-audit-and-fix.git "$TEMP_DIR/repo"
git -C "$TEMP_DIR/repo" log -10 --format='%ad  %s' --date=short
```

If the download fails, report the error and stop. Nothing has been changed yet.

### Step 3: Tell the user and ask

Say in plain words what the latest changes are. Then ask whether to go ahead. Mention that
a file they changed themselves is copied to a `geo-backup-` folder before it is replaced, and
that their `brand.json` is left alone.

### Step 4: Run the installer

```bash
bash "$TEMP_DIR/repo/install.sh" --target claude
```

If the Codex copy is installed too, use `--target both` so the two stay on the same version.

The installer sets up the Python packages again and checks the result. That takes a few
minutes. If it stops with a message, show the user that message as it is.

### Step 5: Clean up and report

```bash
rm -rf "$TEMP_DIR"
```

Tell the user whether the setup check passed, and where the backup folder is if one was
made. Changes to skills take effect in a new session, so ask them to start one.

---

## Important Notes

- Never change `~/.claude/settings.json` or `~/.claude/settings.local.json`. They belong to
  the user, not to this toolkit.
- Never use the installer's `--force` option without asking. It replaces another toolkit's files.
