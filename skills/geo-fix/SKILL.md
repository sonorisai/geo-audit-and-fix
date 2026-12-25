---
name: geo-fix
description: >
  Walk through fixing a website after a GEO audit. Reads the audit's data file
  (GEO-AUDIT-DATA.json), makes sure the fix file (GEO-FIX-FILE.md) exists, then
  works through it with the user: fixes what can be fixed in the code or the
  admin, drafts what the owner must approve, and lists what only the owner can
  do. Use after a GEO audit when the user says "fix the site", "fix the report",
  "fix what the audit found", "work through the fixes", "geo fix", or asks what
  to do next with a GEO report. Claude Code: /geo-fix. Codex: $geo-fix.
allowed-tools: Read, Grep, Glob, Bash, WebFetch, Write, Edit
---

# GEO Fix: work through the fix file

Start it with `/geo-fix` in Claude Code or `$geo-fix` in Codex. Run it in the
folder that holds the audit's files, or give it the path to that folder.

This skill is short on purpose. All the instructions for doing the work are inside
the fix file itself, so the same file also works with no skill installed. This
skill finds the file, checks it is current, and closes the loop at the end.

If your own sandbox refuses one of the commands below ("Access is denied", "Unable to
create process"), ask for permission to run that same command outside the sandbox.

## Step 1: Find the audit

Look for `GEO-AUDIT-DATA.json` in the current folder, or in the folder the user gave
you.

If there is none, say: "I need the audit's data file first.
Run `/geo audit <url>` (Codex: `$geo audit <url>`), then come back." Then stop. Do not try to work from a
PDF or from an older report: they do not hold the steps and checks.

If the audit date inside the file is more than 30 days old, say so and offer to run the
audit again first. Go on if the user prefers to.

## Step 2: Make sure the fix file is current

If `GEO-FIX-FILE.md` is missing, or is older than the data file, build it:

```bash
python3 ~/.claude/skills/geo/scripts/build_fix_file.py GEO-AUDIT-DATA.json -o GEO-FIX-FILE.md
```

Building it again keeps the progress already recorded in it. If the command prints
problems, read them to the user in plain words and fix the data file before going on.

## Step 3: Ask one question

Ask the user, once: **"Where can I make changes to this site: a folder with the site's
code, or an admin login such as WordPress? If neither, I will prepare drafts and a task
list for the owner."**

For a site's code, ask for the folder. For an admin login, the user signs in
themselves; follow the "Site and access" part of the fix file for how to connect.

For a WordPress site there are longer guides in
`~/.claude/skills/geo/docs/wordpress/`. Read `README.md` there first. Those templates
have not been run on a live site yet, so use a test or staging site first.

## Step 4: Follow the fix file

Open `GEO-FIX-FILE.md`, read it from "Read this first", and do what it says, one item
at a time, writing each result into its progress log as you go. Tell the user in one
plain sentence what each item is before you start it and what the check showed after.

If you start a preview server, stop only that one, by its process id. Never close programs by
name: that would also close the user's own.

The user can stop at any point. Next time, read the progress log and carry on from the
first item that has no line in it.

## Step 5: Save the results

When the user stops, or the list is finished, copy the progress log back into the data
file:

```bash
python3 ~/.claude/skills/geo/scripts/build_fix_file.py --read-progress GEO-FIX-FILE.md GEO-AUDIT-DATA.json
```

If it refuses, it names the line it could not read. Correct that line in the log and
run it again.

Then tell the user:

- how many items are fixed, drafted, waiting on the owner, tried without success, and
  not started;
- where the drafts are;
- what the owner has to do, in a list they can forward.

## Step 6: Offer the second audit

Once the fixes are live, offer to run the audit again in the same folder:
`/geo audit <url>` (Codex: `$geo audit <url>`). It keeps the first audit as the starting
point and makes a progress report that shows before and after.

Say plainly that the score measures how ready the site is. AI assistants pick up changes
over weeks, and no score promises a mention or a ranking.
