#!/usr/bin/env bash
# Tests install.sh, install-win.sh and uninstall.sh in a throwaway home folder.
#
#   bash tests/test_install_sandbox.sh          quick: no Python packages, no network
#   bash tests/test_install_sandbox.sh --real   also installs the packages for both
#                                               tools and runs the setup check (minutes,
#                                               needs the network)
#
# Every run of an installer goes through run_in, which sets HOME and USERPROFILE
# to a folder inside this test's own temporary folder and refuses anything else.
# Your real skill folders are never touched.
set -u

REPO="$(cd "$(dirname "$0")/.." && pwd)"
INSTALL="${INSTALL_UNDER_TEST:-$REPO/install.sh}"
UNINSTALL="${UNINSTALL_UNDER_TEST:-$REPO/uninstall.sh}"
REAL_HOME="$HOME"
REAL_PROFILE="${USERPROFILE:-$HOME}"
export PYTHONDONTWRITEBYTECODE=1
PASSED=0
FAILED=0

case "${OSTYPE:-}" in
    msys*|cygwin*) WINDOWS=true ;;
    *)             WINDOWS=false ;;
esac

# The space in the name is part of the test.
TMP_PARENT="$(cd "${TMPDIR:-/tmp}" && pwd -P)"
SANDBOX="$(mktemp -d "$TMP_PARENT/geo install test.XXXXXX")" || exit 2
SANDBOX="$(cd "$SANDBOX" && pwd -P)"
trap 'rm -rf "$SANDBOX"' EXIT

ok()   { PASSED=$((PASSED + 1)); echo "ok    $1"; }
fail() { FAILED=$((FAILED + 1)); echo "FAIL  $1"; }

check() {  # <what> <command...>
    local what="$1"; shift
    if "$@"; then ok "$what"; else fail "$what"; fi
}
refute() {
    local what="$1"; shift
    if "$@"; then fail "$what"; else ok "$what"; fi
}
says()  { grep -qF -- "$1" "$SANDBOX/out"; }  # the last run printed this
show()  { sed 's/^/        | /' "$SANDBOX/out" | tail -n 25; }

# ---- The safety catch ----

real_path() { (cd "$1" 2>/dev/null && pwd -P); }

is_safe_home() {
    local home bad
    home="$(real_path "$1")" || return 1
    case "$home" in "$SANDBOX"/?*) ;; *) return 1 ;; esac
    for bad in "$REAL_HOME" "$REAL_PROFILE" ~; do
        [ "$home" != "$(real_path "$bad")" ] || return 1
    done
}

run_in() {  # <home> <command...>: output goes to $SANDBOX/out, returns the exit code
    local home="$1" profile="$1"; shift
    if ! is_safe_home "$home"; then
        echo "STOP: refusing to run with this home folder: $home"
        exit 2
    fi
    if [ "$WINDOWS" = true ]; then profile="$(cygpath -w "$home")"; fi
    env -u CLAUDE_CONFIG_DIR -u CODEX_HOME HOME="$home" USERPROFILE="$profile" \
        GEO_INSTALL_SKIP_DEPS="${SKIP_DEPS:-1}" "$@" > "$SANDBOX/out" 2>&1 < "${STDIN:-/dev/null}"
}

new_home() { mkdir -p "$SANDBOX/$1"; echo "$SANDBOX/$1"; }

# Every file (with its checksum) and folder under a folder.
listing() { (cd "$1" && find . -type d | LC_ALL=C sort && find . -type f -print0 | xargs -0 cksum | LC_ALL=C sort); }

link_folder() {  # <existing folder> <link>
    if [ "$WINDOWS" = true ]; then
        cmd //c mklink //J "$(cygpath -w "$2")" "$(cygpath -w "$1")" > /dev/null
    else
        ln -s "$1" "$2"
    fi
    [ -L "$2" ]
}

echo "== the safety catch"
refute "the real home folder is refused" is_safe_home "$REAL_HOME"
refute "the real profile folder is refused" is_safe_home "$REAL_PROFILE"
refute "a way round to the real home is refused" is_safe_home "$SANDBOX/../../../../../../../../../../../..$REAL_HOME"
refute "the sandbox folder itself is refused" is_safe_home "$SANDBOX"
H="$(new_home "home dir")"
check "a sandbox home is accepted" is_safe_home "$H"
if ( run_in "$REAL_HOME" true ) > /dev/null; then
    fail "run_in stops on the real home folder"; exit 2
else
    ok "run_in stops on the real home folder"
fi

# ---- Install for both ----

echo "== install for both tools"
SKILL_TOTAL=0
for d in "$REPO"/skills/*/; do SKILL_TOTAL=$((SKILL_TOTAL + 1)); done
count_skills() { local n=0 d; for d in "$1"/skills/geo-*/; do [ -f "$d/SKILL.md" ] && n=$((n + 1)); done; echo "$n"; }

run_in "$H" bash "$INSTALL" --target both; code=$?
C="$H/.claude/skills"
X="$H/.agents/skills"
check "exit 0" test "$code" -eq 0
[ "$code" -eq 0 ] || show
check "it says loudly that the packages were skipped" says "PACKAGES WERE NOT INSTALLED"
check "the repo has skills to count" test "$SKILL_TOTAL" -gt 10
check "Claude Code has all $SKILL_TOTAL sub-skills" test "$(count_skills "$H/.claude")" -eq "$SKILL_TOTAL"
check "Codex has all of them but geo-update" test "$(count_skills "$H/.agents")" -eq $((SKILL_TOTAL - 1))
refute "geo-update is not in the Codex copy" test -e "$X/geo-update"
check "geo-fix is in both" test -f "$C/geo-fix/SKILL.md" -a -f "$X/geo-fix/SKILL.md"
check "helper agents are where Claude Code looks" test -f "$H/.claude/agents/geo-technical.md"
check "helper agents are inside the Codex skill" test -f "$X/geo/agents/geo-technical.md"
refute "no agents folder beside the Codex skills" test -e "$H/.agents/agents"
refute "nothing is written to .codex" test -e "$H/.codex"
for root in "$C/geo" "$X/geo"; do
    for f in SKILL.md docs/wordpress/README.md samples/sample-report-payload.json requirements.txt \
             scripts/geo_doctor.py scripts/webapp/app.py white-label/brand.example.json \
             .geo-audit-and-fix .install-manifest; do
        check "${root#"$H"/}/$f is there" test -f "$root/$f"
    done
done
refute "the installer's own helper is not installed" test -e "$C/geo/scripts/install_rewrite.py"
check "no compiled Python files came along" test -z "$(find "$H" -name __pycache__)"
refute "the Codex copy never mentions the other tool's folder" grep -rqF ".claude" "$X"
check "(control: that search finds it in the other copy)" grep -rqF ".claude" "$C"
if [ "$WINDOWS" = true ]; then BASE="$(cygpath -m "$H")"; PY=".venv/Scripts/python.exe"; else BASE="~"; PY=".venv/bin/python3"; fi
check "commands name the installed Python (Claude Code)" grep -qF "$BASE/.claude/skills/geo/$PY" "$C/geo-fix/SKILL.md"
check "commands name the installed Python (Codex)" grep -qF "$BASE/.agents/skills/geo/$PY" "$X/geo-fix/SKILL.md"
check "Codex commands start with \$geo" grep -qF '| `$geo audit <url>`' "$X/geo/SKILL.md"
check "no temporary folder is left inside the home" test -z "$(find "$H" -maxdepth 1 -mindepth 1 ! -name .claude ! -name .agents)"

# ---- Reinstall, with the user's own things in place ----

echo "== reinstall over a copy the user has worked in"
echo '{"name": "Fictional Studio"}' > "$C/geo/brand.json"
echo '{"name": "Fictional Studio"}' > "$C/geo/white-label/brand.json"
mkdir -p "$C/geo-mine"; echo "my own skill" > "$C/geo-mine/SKILL.md"
echo "my edit" >> "$C/geo-content/SKILL.md"
rm "$C/geo-schema/SKILL.md"
run_in "$H" bash "$INSTALL" --target claude; code=$?
check "exit 0" test "$code" -eq 0
[ "$code" -eq 0 ] || show
check "brand.json is kept" grep -q "Fictional Studio" "$C/geo/brand.json"
check "white-label/brand.json is kept" grep -q "Fictional Studio" "$C/geo/white-label/brand.json"
check "a skill of the user's own is kept" grep -q "my own skill" "$C/geo-mine/SKILL.md"
check "a deleted file is back" test -f "$C/geo-schema/SKILL.md"
refute "an edited file is replaced" grep -q "my edit" "$C/geo-content/SKILL.md"
check "but the user's version is kept in a backup folder" \
    grep -rq "my edit" "$H"/.claude/geo-backup-*/skills/geo-content/SKILL.md
check "only that file is in the backup" test "$(find "$H"/.claude/geo-backup-* -type f | wc -l)" -eq 1
rm -rf "$H"/.claude/geo-backup-*

# ---- Uninstall ----

echo "== uninstall"
echo "my edit" >> "$C/geo-content/SKILL.md"
echo "my notes" > "$C/geo-audit/notes.txt"
mkdir -p "$C/geo/scripts/__pycache__"; : > "$C/geo/scripts/__pycache__/fetch_page.cpython-312.pyc"
mkdir -p "$C/geo/.venv/lib"; : > "$C/geo/.venv/lib/x"
run_in "$H" bash "$UNINSTALL" --target both; code=$?
check "exit 0" test "$code" -eq 0
[ "$code" -eq 0 ] || show
refute "everything of the Codex copy is gone, with the folders it made" test -e "$H/.agents"
(cd "$H" && find . -type f | LC_ALL=C sort) > "$SANDBOX/left"
printf '%s\n' ./.claude/skills/geo-audit/notes.txt ./.claude/skills/geo-content/SKILL.md \
    ./.claude/skills/geo-mine/SKILL.md ./.claude/skills/geo/.geo-audit-and-fix \
    ./.claude/skills/geo/.install-manifest ./.claude/skills/geo/brand.json \
    ./.claude/skills/geo/white-label/brand.json | LC_ALL=C sort > "$SANDBOX/expected"
check "only the user's own and changed files are left" diff "$SANDBOX/expected" "$SANDBOX/left"
check "it names the brand file it kept" says "geo/brand.json"
check "it names the changed file it kept" says "skills/geo-content/SKILL.md"
run_in "$H" bash "$INSTALL" --target claude; code=$?
check "installing again after that works" test "$code" -eq 0
rm "$C/geo-content/SKILL.md" "$C/geo-audit/notes.txt"
run_in "$H" bash "$UNINSTALL"; code=$?
check "uninstall without --target finds the install" test "$code" -eq 0
check "with only a brand file left, no marker stays behind" test ! -e "$C/geo/.geo-audit-and-fix" -a -f "$C/geo/brand.json"
listing "$H" > "$SANDBOX/before"
run_in "$H" bash "$UNINSTALL"; code=$?
check "a second uninstall changes nothing" sh -c 'cd "$1" && test -f .claude/skills/geo/brand.json' _ "$H"
listing "$H" > "$SANDBOX/after"
check "(same files before and after)" cmp -s "$SANDBOX/before" "$SANDBOX/after"

# ---- Another toolkit is already there ----

echo "== another GEO toolkit is already installed"
F="$(new_home "foreign home")"
mkdir -p "$F/.agents/skills/geo/scripts" "$F/.agents/skills/geo-audit"
echo "someone else's" > "$F/.agents/skills/geo/SKILL.md"
echo "someone else's" > "$F/.agents/skills/geo-audit/SKILL.md"
listing "$F" > "$SANDBOX/before"
run_in "$F" bash "$INSTALL" --target both; code=$?
listing "$F" > "$SANDBOX/after"
check "the installer stops with exit 1" test "$code" -eq 1
check "it says why" says "Another GEO toolkit is installed here; nothing was changed"
check "nothing changed, for either tool" cmp -s "$SANDBOX/before" "$SANDBOX/after"
echo x > "$F/extra"; listing "$F" > "$SANDBOX/after"; rm "$F/extra"
refute "(control: one more file makes the comparison fail)" cmp -s "$SANDBOX/before" "$SANDBOX/after"
run_in "$F" bash "$UNINSTALL" --target both; code=$?
listing "$F" > "$SANDBOX/after"
check "the uninstaller leaves it alone too" cmp -s "$SANDBOX/before" "$SANDBOX/after"
check "and says so, with a way to remove it by hand" test "$code" -eq 1
check "(it says nothing was changed)" says "Nothing was changed"
check "(it lists what it found)" says ".agents/skills/geo-audit"
rm -rf "$F/.agents/skills/geo"
run_in "$F" bash "$INSTALL" --target codex; code=$?
check "one foreign sub-skill is enough to stop" test "$code" -eq 1
run_in "$F" bash "$INSTALL" --target codex --force; code=$?
check "--force installs" test "$code" -eq 0
check "--force keeps a copy of what it replaced" \
    grep -q "someone else's" "$F"/.agents/geo-backup-*/skills/geo-audit/SKILL.md

echo "== a folder that is a link"
L="$(new_home "link home")"
mkdir -p "$L/elsewhere" "$L/.agents/skills"; echo "precious" > "$L/elsewhere/SKILL.md"
if link_folder "$L/elsewhere" "$L/.agents/skills/geo-audit"; then
    run_in "$L" bash "$INSTALL" --target codex --force; code=$?
    check "the installer does not write through it" test "$code" -eq 1 -a ! -e "$L/.agents/skills/geo"
    check "its contents are unchanged" grep -qx "precious" "$L/elsewhere/SKILL.md"
else
    fail "could not make a link to test with"
fi

# ---- A damaged or tampered list ----

echo "== a tampered list cannot reach outside"
T="$(new_home "tampered home")"
B="$T/.claude"
mkdir -p "$B/skills/geo" "$B/skills/geo-linked-real" "$B/skills/private" "$B/agents" "$T/outside"
sum_line() { printf 'file\t%s\t%s\t%s\n' $(cksum < "$1") "$2"; }
for f in "$T/outside/a.txt" "$B/settings.json" "$B/skills/private/SKILL.md" "$B/agents/private.md" \
         "$B/skills/geo/brand.json" "$B/skills/geo/mine.md"; do echo "precious" > "$f"; done
link_folder "$T/outside" "$B/skills/geo-linked" || fail "could not make a link to test with"
echo "installed" > "$B/skills/geo/SKILL.md"
: > "$B/skills/geo/.geo-audit-and-fix"
P="$T/outside/a.txt"
{
    echo "# list"
    for f in "$P" ../outside/a.txt skills/geo/../../../outside/a.txt skills/geo-linked/a.txt \
             agents/geo-x/../private.md 'C:\outside\a.txt'; do sum_line "$P" "$f"; done
    sum_line "$P" settings.json
    sum_line "$P" skills/private/SKILL.md
    sum_line "$P" agents/private.md
    sum_line "$P" skills/geo/brand.json
    printf 'venv\t-\t-\tskills/private\n'
    printf 'venv\t-\t-\tskills/geo\n'
    printf 'dir\t-\t-\t../outside\n'
    echo "nonsense"
    sum_line "$B/skills/geo/SKILL.md" skills/geo/SKILL.md
} > "$B/skills/geo/.install-manifest"
run_in "$T" bash "$UNINSTALL" --target claude; code=$?
check "exit 1" test "$code" -eq 1
check "it says it refused" says "Refused"
for f in "$T/outside/a.txt" "$B/settings.json" "$B/skills/private/SKILL.md" "$B/agents/private.md" \
         "$B/skills/geo/brand.json" "$B/skills/geo/mine.md"; do
    check "still there: ${f#"$T"/}" grep -qx "precious" "$f"
done
refute "(control: the one honest line was removed)" test -e "$B/skills/geo/SKILL.md"

rm -f "$B/skills/geo/.install-manifest"; : > "$B/skills/geo/.geo-audit-and-fix"
run_in "$T" bash "$UNINSTALL" --target claude; code=$?
check "no list at all: exit 1, nothing changed" test "$code" -eq 1 -a -f "$B/skills/geo/mine.md"
check "(and it says so)" says "Nothing was changed"

# ---- Finding Python, piping, options ----

echo "== finding Python"
if [ "$WINDOWS" = true ]; then WORKING="$(py -3 -c 'import sys; print(sys.executable)' | tr -d '\r')"; else WORKING="$(command -v python3)"; fi
mkdir -p "$SANDBOX/stubs"
for name in python3 python python3.15 python3.14 python3.13 python3.12 python3.11 python3.10; do
    printf '#!/bin/sh\necho "Python was not found" >&2\nexit 49\n' > "$SANDBOX/stubs/$name"
done
printf '#!/bin/sh\n[ "$1" = "-3" ] || exit 3\nshift\nexec "%s" "$@"\n' "$WORKING" > "$SANDBOX/stubs/py"
chmod +x "$SANDBOX/stubs/"*
P="$(new_home "python home")"
PATH="$SANDBOX/stubs:$PATH" run_in "$P" bash "$INSTALL" --target codex; code=$?
check "with only broken python stubs, the 'py' launcher is used" test "$code" -eq 0
check "(it says which one)" says "Python found: py -3"
[ "$code" -eq 0 ] || show
printf '#!/bin/sh\nexit 103\n' > "$SANDBOX/stubs/py"
P="$(new_home "no python home")"
PATH="$SANDBOX/stubs:$PATH" run_in "$P" bash "$INSTALL" --target codex; code=$?
check "with no working Python it stops and says what to install" says "https://www.python.org/downloads/"
check "(exit 1, nothing written)" test "$code" -eq 1 -a -z "$(ls -A "$P")"

echo "== a Windows clone, and the piped form"
# A throwaway repo made from the files as they are now, cloned the way Git for
# Windows does by default.
mkdir "$SANDBOX/repo"
(cd "$REPO" && git ls-files -co --exclude-standard -z | xargs -0 tar cf - 2>/dev/null) | tar xf - -C "$SANDBOX/repo"
git_quiet() { git -c user.name=test -c user.email=test@example.invalid -c commit.gpgsign=false -c core.hooksPath=/dev/null "$@" > /dev/null 2>&1; }
git_quiet -C "$SANDBOX/repo" init
git_quiet -C "$SANDBOX/repo" -c core.autocrlf=true add -A
git_quiet -C "$SANDBOX/repo" commit -m test
git_quiet -c core.autocrlf=true clone "$SANDBOX/repo" "$SANDBOX/windows clone"
W="$SANDBOX/windows clone"
# Counted with tr, because grep on Windows does not see these characters.
has_cr() { [ "$(tr -cd '\r' < "$1" | wc -c)" -gt 0 ]; }
check "the clone has the installer" test -s "$W/install.sh"
for f in install.sh install-win.sh uninstall.sh tests/test_install_sandbox.sh scripts/geo_doctor.py; do
    refute "$f has no Windows line endings" has_cr "$W/$f"
done
check "(control: other files in that clone do)" has_cr "$W/README.md"

address="$SANDBOX/repo"
if [ "$WINDOWS" = true ]; then address="$(cygpath -m "$address")"; fi
P="$(new_home "piped home")"
STDIN="$INSTALL" GEO_REPO_URL="file://$address" run_in "$P" bash -s -- --target codex; code=$?
check "piped into bash, it downloads, asks nothing and installs" test "$code" -eq 0 -a -f "$P/.agents/skills/geo/SKILL.md"
[ "$code" -eq 0 ] || show
check "(it took the download route)" says "Downloading the skill files"
refute "only the tool asked for is installed" test -e "$P/.claude"
STDIN="$UNINSTALL" run_in "$P" bash -s -- --target codex; code=$?
check "the uninstaller works piped too" test "$code" -eq 0 -a -z "$(ls -A "$P")"

echo "== options"
P="$(new_home "option home")"
run_in "$P" bash "$REPO/install-win.sh" --help; code=$?
check "install-win.sh passes its options on to install.sh" says "--target claude|codex|both"
run_in "$P" bash "$INSTALL" --target cursor; code=$?
check "an unknown tool is refused" test "$code" -eq 2 -a -z "$(ls -A "$P")"

# Which tools are "found": a PATH with only what the installer itself needs.
mkdir -p "$SANDBOX/tools"
for name in claude codex; do printf '#!/bin/sh\nexit 0\n' > "$SANDBOX/tools/$name"; chmod +x "$SANDBOX/tools/$name"; done
if [ "$WINDOWS" = true ]; then
    printf '#!/bin/sh\nshift\nexec "%s" "$@"\n' "$WORKING" > "$SANDBOX/stubs/py"
    CLEAN="$SANDBOX/stubs:/usr/bin:/bin"
else
    # A Mac's own Python is too old, so offer the working one under its usual name.
    mkdir "$SANDBOX/python"
    printf '#!/bin/sh\nexec "%s" "$@"\n' "$WORKING" > "$SANDBOX/python/python3"
    chmod +x "$SANDBOX/python/python3"
    CLEAN="$SANDBOX/python:/usr/bin:/bin"
fi
rm "$SANDBOX/tools/claude"
P="$(new_home "detect codex")"
PATH="$SANDBOX/tools:$CLEAN" run_in "$P" bash "$INSTALL"; code=$?
check "without --target, only the tool that is there" test "$code" -eq 0 -a -d "$P/.agents/skills/geo" -a ! -e "$P/.claude"
P="$(new_home "detect none")"
PATH="$CLEAN" run_in "$P" bash "$INSTALL"; code=$?
check "with neither there, Claude Code" test "$code" -eq 0 -a -d "$P/.claude/skills/geo" -a ! -e "$P/.agents"
P="$(new_home "detect app")"
mkdir -p "$P/.codex"
PATH="$CLEAN" run_in "$P" bash "$INSTALL"; code=$?
check "a desktop app without a terminal command is found by its settings folder" \
    test "$code" -eq 0 -a -d "$P/.agents/skills/geo" -a ! -e "$P/.claude"

# ---- With the real packages ----

if [ "${1:-}" = --real ]; then
    echo "== real packages, both tools (minutes)"
    P="$(new_home "real home")"
    SKIP_DEPS=0 run_in "$P" bash "$INSTALL" --target both; code=$?
    check "exit 0" test "$code" -eq 0
    [ "$code" -eq 0 ] || show
    check "the installer ran its setup check" says "Setup check passed"
    for root in "$P/.claude/skills/geo" "$P/.agents/skills/geo"; do
        check "the setup check passes in ${root#"$P"/}" run_in "$P" "$root/$PY" "$root/scripts/geo_doctor.py"
        check "(it made a test report)" says "Made a test report"
        show
    done
    run_in "$P" bash "$UNINSTALL" --target claude
    check "removing one copy leaves the other working" \
        run_in "$P" "$P/.agents/skills/geo/$PY" "$P/.agents/skills/geo/scripts/geo_doctor.py"
    run_in "$P" bash "$UNINSTALL" --target codex
    # pip and uv keep a download cache in the home folder; that is not part of the install.
    check "after both are removed, nothing of the install is left" test ! -e "$P/.claude" -a ! -e "$P/.agents"
    echo "      (left in the home folder: $(ls -A "$P" | tr '\n' ' '))"
fi

# ---- Clean up, and prove it ----

rm -rf "$SANDBOX"
refute "the temporary folder is gone" test -e "$SANDBOX"

echo ""
echo "$PASSED passed, $FAILED failed"
[ "$FAILED" -eq 0 ] && [ "$PASSED" -gt 90 ]
