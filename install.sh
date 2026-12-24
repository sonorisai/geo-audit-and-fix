#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# GEO-SEO Skill Installer for Claude Code and Codex
# Mac, Linux, and Windows (Git Bash).
#
#   bash install.sh                    every tool found on this computer
#   bash install.sh --target codex     claude, codex or both
#   curl -fsSL <address>/install.sh | bash -s -- --target both
#
# Everything is prepared in a temporary folder and checked against what is
# already installed before anything is copied. Each tool gets its own copy with
# its own Python environment.
#
# Written for bash 3.2 and BSD tools, which is what a Mac comes with.
# ============================================================

REPO_URL="https://github.com/sonorisai/geo-audit-and-fix.git"
# Set GEO_REPO_URL to install from a different copy of the repository.
CLONE_URL="${GEO_REPO_URL:-$REPO_URL}"
GET_PIP_URL="https://bootstrap.pypa.io/get-pip.py"

MARKER_NAME=".geo-audit-and-fix"
MANIFEST_NAME=".install-manifest"
# Skills that are not installed for Codex: geo-update only knows Claude Code's folders.
CODEX_SKIP="geo-update"

# Windows Python environments (Git Bash / MSYS / Cygwin) keep the interpreter
# at Scripts/python.exe instead of bin/python3.
case "${OSTYPE:-}" in
    msys*|cygwin*|win32*) ON_WINDOWS=true;  VENV_PY_REL="Scripts/python.exe" ;;
    *)                    ON_WINDOWS=false; VENV_PY_REL="bin/python3" ;;
esac

# The folder this script is in, when it is a file in a full copy of the repo.
# Empty when the script is piped into bash.
SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

# With "curl ... | bash" the script itself is the input, so nothing may ask a
# question: every prompt is behind this.
INTERACTIVE=true
if [ ! -t 0 ]; then
    INTERACTIVE=false
fi

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

print_success() { printf "${GREEN}✓ %s${NC}\n" "$1"; }
print_warning() { printf "${YELLOW}⚠ %s${NC}\n" "$1"; }
print_error()   { printf "${RED}✗ %s${NC}\n" "$1"; }
print_info()    { printf "${BLUE}→ %s${NC}\n" "$1"; }

print_header() {
    echo ""
    printf "${BLUE}╔══════════════════════════════════════════╗${NC}\n"
    printf "${BLUE}║   GEO-SEO Skill Installer                ║${NC}\n"
    printf "${BLUE}║   for Claude Code and Codex              ║${NC}\n"
    printf "${BLUE}╚══════════════════════════════════════════╝${NC}\n"
    echo ""
}

usage() {
    cat <<'EOF'
Usage: bash install.sh [--target claude|codex|both] [--force]

  --target   Which tool to install for. Without it: every one of the two found
             on this computer, or Claude Code when neither is found.
  --force    Install even when files of another GEO toolkit are in the way.
             Those files are copied to a backup folder first.
EOF
}

TEMP_DIR=$(mktemp -d)
cleanup() { rm -rf "$TEMP_DIR"; }
trap cleanup EXIT

# ---- What is on this computer ----

is_wsl() {
    [ -n "${WSL_DISTRO_NAME:-}" ] || grep -qi microsoft /proc/version 2>/dev/null
}

# Is Claude Code / Codex here? Inside Linux on Windows (WSL), the Windows copies
# show up on PATH under /mnt/c but use the Windows home folder, so they do not count.
have_tool() {
    local found
    found="$(command -v "$1" 2>/dev/null)" || return 1
    case "$found" in
        /mnt/[a-z]/*) if is_wsl; then return 1; fi ;;
    esac
    return 0
}

# Sets PYTHON_CMD (one or two words) to the first Python that is new enough.
# A name on PATH proves nothing: macOS ships an old python3, Windows puts a
# "python3" there that only opens the Store, and pyenv leaves stubs for versions
# that are not active. So each candidate has to actually run. "py -3" is the
# launcher that comes with Python on Windows.
find_python() {
    local cmd
    for cmd in python3 "py -3" python3.15 python3.14 python3.13 python3.12 python3.11 python3.10 python; do
        PYTHON_CMD=($cmd)
        command -v "${PYTHON_CMD[0]}" > /dev/null 2>&1 || continue
        if "${PYTHON_CMD[@]}" -c 'import sys; sys.exit(sys.version_info < (3, 10))' > /dev/null 2>&1 < /dev/null; then
            return 0
        fi
    done
    return 1
}

# ---- One target at a time: these are set by use_target ----

use_target() {
    TARGET="$1"
    case "$TARGET" in
        claude) TOOL_NAME="Claude Code"; BASE_NAME=".claude"; SLASH="/geo" ;;
        codex)  TOOL_NAME="Codex";       BASE_NAME=".agents"; SLASH="\$geo" ;;
    esac
    BASE_DIR="${HOME}/${BASE_NAME}"
    INSTALL_DIR="${BASE_DIR}/skills/geo"
    VENV_DIR="${INSTALL_DIR}/.venv"
    VENV_PY="${VENV_DIR}/${VENV_PY_REL}"
    MARKER="${INSTALL_DIR}/${MARKER_NAME}"
    MANIFEST="${INSTALL_DIR}/${MANIFEST_NAME}"
    STAGE="${TEMP_DIR}/${TARGET}"
    WORK="${TEMP_DIR}/${TARGET}-lists"
}

# A path as the user can paste it into any terminal on this computer: PowerShell
# does not know Git Bash's /c/... form.
shown_path() {
    if [ "$ON_WINDOWS" = true ]; then cygpath -m "$1"; else printf '%s\n' "$1"; fi
}

# ---- Prepare a full copy in the temporary folder ----

copy_into() {  # <from folder> <to folder>, when the first one exists
    if [ -d "$1" ]; then
        mkdir -p "$2"
        cp -R "$1/." "$2/"
    fi
}

stage_target() {
    local root="$STAGE/skills/geo" shown_base shebang_python
    mkdir -p "$root" "$WORK"

    copy_into "$SOURCE_DIR/geo" "$root"
    copy_into "$SOURCE_DIR/scripts" "$root/scripts"
    copy_into "$SOURCE_DIR/schema" "$root/schema"
    copy_into "$SOURCE_DIR/templates" "$root/templates"
    copy_into "$SOURCE_DIR/hooks" "$root/hooks"
    copy_into "$SOURCE_DIR/docs/wordpress" "$root/docs/wordpress"
    # brand.example.json is the starting point for a brand file. A brand.json is
    # never part of an install, so a reinstall cannot overwrite the user's own.
    copy_into "$SOURCE_DIR/white-label" "$root/white-label"
    rm -f "$root/white-label/brand.json" "$root/brand.json" "$root/scripts/install_rewrite.py"
    # The setup check draws a test report from this.
    mkdir -p "$root/samples"
    cp "$SOURCE_DIR/tests/fixtures/sample-report-payload.json" "$root/samples/"
    cp "$SOURCE_DIR/requirements.txt" "$root/"

    cp -R "$SOURCE_DIR/skills/"geo-* "$STAGE/skills/"
    if [ "$TARGET" = codex ]; then
        rm -rf "$STAGE/skills/${CODEX_SKIP:?}"
    fi

    # Claude Code starts these as helper agents. Codex reads them as instructions.
    if [ "$TARGET" = claude ]; then
        copy_into "$SOURCE_DIR/agents" "$STAGE/agents"
    else
        copy_into "$SOURCE_DIR/agents" "$root/agents"
    fi

    find "$STAGE" -name __pycache__ -type d -prune -exec rm -rf {} +
    find "$STAGE" -name .DS_Store -type f -exec rm -f {} +
    chmod +x "$root/scripts/"*.py 2>/dev/null || true

    # On Mac and Linux "~" is written as it is: the shell expands it when a
    # command runs, and it survives a home folder with a space in its name.
    # shellcheck disable=SC2088
    shown_base="~/${BASE_NAME}"
    shebang_python="$VENV_PY"
    if [ "$ON_WINDOWS" = true ]; then
        shown_base="$(cygpath -m "$BASE_DIR")"
        shebang_python="${shown_base}/skills/geo/.venv/${VENV_PY_REL}"
    fi
    "${PYTHON_CMD[@]}" "$SOURCE_DIR/scripts/install_rewrite.py" --target "$TARGET" \
        --tree "$STAGE" --base "$shown_base" --venv-python "$VENV_PY_REL" \
        --shebang-python "$shebang_python" < /dev/null || {
        print_error "The skill files could not be prepared for ${TOOL_NAME}. Nothing was changed."
        exit 1
    }

    list_stage
}

# Print "file<tab>checksum<tab>size<tab>path" for each path (one per line on
# standard input) under a folder. cksum gives the same numbers on every system.
checksum_lines() {  # <folder>
    local crc size path
    (cd "$1" && tr '\n' '\0' | xargs -0 cksum) | while read -r crc size path; do
        printf 'file\t%s\t%s\t%s\n' "$crc" "$size" "$path"
    done
}

list_stage() {
    (cd "$STAGE" && find . -type f) | sed 's|^\./||' | sort > "$WORK/new-files"
    (cd "$STAGE" && find . -type d) | sed 's|^\./||' | sort > "$WORK/new-dirs"
    checksum_lines "$STAGE" < "$WORK/new-files" > "$WORK/new-lines"
    if [ ! -s "$WORK/new-lines" ]; then
        print_error "No files were prepared for ${TOOL_NAME}. Nothing was changed."
        exit 1
    fi
}

# ---- Compare with what is already there. Changes nothing. ----

# True when the main folder holds nothing but the user's own brand file, which
# is what an uninstall leaves behind.
only_brand_files() {
    [ -z "$(find "$INSTALL_DIR" ! -type d ! -path "$INSTALL_DIR/brand.json" \
        ! -path "$INSTALL_DIR/white-label/brand.json" 2>/dev/null | head -n 1)" ]
}

# Copying into a linked folder or file would change something somewhere else.
refuse_link() {
    print_error "$BASE_DIR/$1 is a link to somewhere else. Nothing was changed."
    echo "  Remove the link, then run this installer again."
    exit 1
}

check_target() {
    local path known=false
    : > "$WORK/old-lines"
    : > "$WORK/in-the-way"
    : > "$WORK/edited"
    : > "$WORK/present"

    while IFS= read -r path; do
        case "$path" in
            skills/geo*) ;;
            *) continue ;;
        esac
        if [ -L "$BASE_DIR/$path" ]; then
            refuse_link "$path"
        fi
    done < "$WORK/new-dirs"

    if [ -f "$MARKER" ]; then
        known=true
        if [ -f "$MANIFEST" ]; then
            tr -d '\r' < "$MANIFEST" > "$WORK/old-lines"
        fi
    fi

    while IFS= read -r path; do
        if [ -L "$BASE_DIR/$path" ]; then
            refuse_link "$path"
        elif [ -e "$BASE_DIR/$path" ]; then
            printf '%s\n' "$path" >> "$WORK/present"
        fi
    done < "$WORK/new-files"

    if [ "$known" = true ] && [ ! -s "$WORK/old-lines" ]; then
        : # An earlier install stopped before it wrote its list. Install over it.
    elif [ -s "$WORK/present" ]; then
        awk -F '\t' '$1 == "file" { print $4 }' "$WORK/old-lines" > "$WORK/old-files"
        if [ -s "$WORK/old-files" ]; then
            grep -Fxv -f "$WORK/old-files" "$WORK/present" > "$WORK/in-the-way" || true
            grep -Fx -f "$WORK/old-files" "$WORK/present" > "$WORK/ours" || true
            # Files this installer wrote that no longer match its record were edited.
            if [ -s "$WORK/ours" ]; then
                checksum_lines "$BASE_DIR" < "$WORK/ours" > "$WORK/now-lines"
                { grep -Fxv -f "$WORK/old-lines" "$WORK/now-lines" || true; } \
                    | cut -f 4 > "$WORK/edited"
            fi
        else
            cp "$WORK/present" "$WORK/in-the-way"
        fi
    fi

    if [ "$known" = false ] && [ -e "$INSTALL_DIR" ] && [ ! -s "$WORK/in-the-way" ] \
        && ! only_brand_files; then
        echo "skills/geo" > "$WORK/in-the-way"
    fi

    if [ -s "$WORK/in-the-way" ] && [ "$FORCE" = false ]; then
        print_error "Another GEO toolkit is installed here; nothing was changed."
        echo ""
        echo "  These are already in ${BASE_DIR} and were not put there by this installer:"
        head -n 8 "$WORK/in-the-way" | sed 's/^/    /'
        if [ "$(wc -l < "$WORK/in-the-way")" -gt 8 ]; then
            echo "    ... and more"
        fi
        echo ""
        echo "  To keep them: do nothing, or install for the other tool with --target."
        echo "  To replace them: run this installer again with --force. The files it"
        echo "  replaces are copied to a backup folder first."
        exit 1
    fi
}

# ---- Copy it into place ----

# Before a file the user may care about is replaced, keep a copy of it.
back_up_replaced_files() {
    local path backup
    cat "$WORK/in-the-way" "$WORK/edited" | sort -u > "$WORK/to-back-up"
    [ -s "$WORK/to-back-up" ] || return 0
    backup="${BASE_DIR}/geo-backup-$(date +%Y%m%d-%H%M%S)"
    while IFS= read -r path; do
        if [ -f "$BASE_DIR/$path" ]; then
            mkdir -p "$backup/$(dirname "$path")"
            cp "$BASE_DIR/$path" "$backup/$path"
        fi
    done < "$WORK/to-back-up"
    if [ -d "$backup" ]; then
        print_warning "Files you had changed, or that came from somewhere else, are being replaced."
        echo "  Your versions are kept in: $backup"
    fi
}

write_manifest() {
    local path
    : > "$WORK/existing-dirs"
    {
        echo "# What the geo-audit-and-fix installer put here. uninstall.sh reads this file."
        echo "# kind, checksum, size, path (separated by tabs)"
        while IFS= read -r path; do
            # Only folders that did not exist before are ours to remove later.
            if [ -d "$BASE_DIR/$path" ]; then
                printf 'dir\t-\t-\t%s\n' "$path" >> "$WORK/existing-dirs"
            else
                printf 'dir\t-\t-\t%s\n' "$path"
            fi
        done < "$WORK/new-dirs"
        if [ -s "$WORK/old-lines" ]; then
            grep -Fx -f "$WORK/old-lines" "$WORK/existing-dirs" || true
        fi
        cat "$WORK/new-lines"
        # Files of an earlier version that this one no longer has stay on the
        # list, so that uninstalling still removes them.
        awk -F '\t' 'NR == FNR { new[$4] = 1; next } $1 == "file" && !($4 in new)' \
            "$WORK/new-lines" "$WORK/old-lines"
        printf 'venv\t-\t-\tskills/geo/.venv\n'
    } > "$WORK/manifest"
}

apply_target() {
    local part
    back_up_replaced_files
    write_manifest
    # The list goes in first, so an install that is cut short can still be
    # finished or removed.
    mkdir -p "$INSTALL_DIR"
    cp "$WORK/manifest" "$MANIFEST"
    echo "Installed by geo-audit-and-fix for ${TOOL_NAME}. The installer and uninstaller look for this file." > "$MARKER"
    for part in skills agents; do
        copy_into "$STAGE/$part" "$BASE_DIR/$part"
    done

    # Count what actually arrived, and compare it byte for byte.
    if checksum_lines "$BASE_DIR" < "$WORK/new-files" | cmp -s - "$WORK/new-lines"; then
        print_success "$(wc -l < "$WORK/new-files" | tr -d ' ') files installed for ${TOOL_NAME} → ${BASE_DIR}/skills/"
    else
        print_error "Some files did not arrive in ${BASE_DIR}. Check the free disk space and run this installer again."
        exit 1
    fi
}

# ---- Python packages, in an environment of their own ----

explain_unfinished() {
    echo ""
    echo "  The skill files are in place, but they need these packages to work."
    echo "  Fix the problem above, then run this installer again."
}

make_venv() {
    print_info "Setting up Python for ${TOOL_NAME} → ${VENV_DIR}"
    rm -rf "$VENV_DIR" || {
        print_error "The earlier Python environment is in use and could not be replaced."
        echo "  Close ${TOOL_NAME} and anything it started, then run this installer again."
        exit 1
    }

    if [ "$USE_UV" = true ]; then
        uv venv "$VENV_DIR" --python "$PYTHON_EXE" --quiet < /dev/null || {
            print_error "uv could not create the Python environment."
            explain_unfinished
            exit 1
        }
        return 0
    fi

    if "${PYTHON_CMD[@]}" -m venv "$VENV_DIR" > /dev/null 2>&1 < /dev/null; then
        return 0
    fi
    # Debian and Ubuntu leave out the piece that puts pip into a new environment.
    # Make the environment without pip, then add pip from its official address.
    rm -rf "$VENV_DIR"
    print_info "This Python comes without pip. Fetching it..."
    if "${PYTHON_CMD[@]}" -m venv --without-pip "$VENV_DIR" > /dev/null 2>&1 < /dev/null \
        && "$VENV_PY" -c 'import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])' \
            "$GET_PIP_URL" "$TEMP_DIR/get-pip.py" > /dev/null 2>&1 < /dev/null \
        && "$VENV_PY" "$TEMP_DIR/get-pip.py" --quiet > /dev/null 2>&1 < /dev/null; then
        return 0
    fi
    rm -rf "$VENV_DIR"
    print_error "Python could not create its own environment (the 'venv' part is missing)."
    echo "  On Ubuntu or Debian, run:  sudo apt update && sudo apt install -y python3-venv"
    echo "  On other systems, install Python from https://www.python.org/downloads/"
    explain_unfinished
    exit 1
}

install_packages() {
    print_info "Installing the Python packages (this can take a few minutes)..."
    if [ "$USE_UV" = true ]; then
        uv pip install --python "$VENV_PY" -r "$INSTALL_DIR/requirements.txt" --quiet < /dev/null || {
            print_error "The Python packages could not be installed. Check your internet connection."
            explain_unfinished
            exit 1
        }
    else
        "$VENV_PY" -m pip install --disable-pip-version-check --quiet \
            -r "$INSTALL_DIR/requirements.txt" < /dev/null || {
            print_error "The Python packages could not be installed. Check your internet connection."
            explain_unfinished
            exit 1
        }
    fi
    print_success "Python packages installed (kept apart from any other Python on this computer)"
}

run_setup_check() {
    print_info "Checking the setup for ${TOOL_NAME}..."
    if "$VENV_PY" "$INSTALL_DIR/scripts/geo_doctor.py" > "$WORK/doctor" 2>&1 < /dev/null; then
        print_success "Setup check passed (it made a test report and deleted it)"
    else
        cat "$WORK/doctor"
        print_error "The setup check for ${TOOL_NAME} found a problem (marked MISSING above)."
        exit 1
    fi
}

offer_playwright() {
    local reply
    if [ "$INTERACTIVE" = true ]; then
        echo ""
        read -p "Install a small browser for page screenshots? It is optional. (y/n): " -n 1 -r reply
        echo ""
        case "$reply" in
            [Yy])
                if "$VENV_PY" -m playwright install chromium; then
                    print_success "Browser installed"
                else
                    print_warning "The browser could not be installed. Everything else works without it."
                fi
                return 0 ;;
        esac
    fi
    echo "  Optional, for page screenshots, any time later:"
    echo "    \"$(shown_path "$VENV_PY")\" -m playwright install chromium"
}

# ---- The whole run ----

main() {
    local target_choice="" target targets

    FORCE=false
    while [ $# -gt 0 ]; do
        case "$1" in
            --target)   target_choice="${2:-missing}"; shift; if [ $# -gt 0 ]; then shift; fi ;;
            --target=*) target_choice="${1#--target=}"; shift ;;
            --force)    FORCE=true; shift ;;
            -h|--help)  usage; exit 0 ;;
            *)          print_error "Unknown option: $1"; usage; exit 2 ;;
        esac
    done
    case "$target_choice" in
        ""|claude|codex|both) ;;
        *) print_error "--target must be claude, codex or both"; usage; exit 2 ;;
    esac

    print_header

    print_info "Checking what is on this computer..."
    if ! find_python; then
        print_error "Python 3.10 or newer is needed and was not found."
        echo "  Install it from https://www.python.org/downloads/ and run this installer again."
        if [ "$ON_WINDOWS" = true ]; then
            echo "  On the first screen, tick 'Add python.exe to PATH'. Then open a new Git Bash window."
        fi
        exit 1
    fi
    PYTHON_EXE="$("${PYTHON_CMD[@]}" -c 'import sys; print(sys.executable)' < /dev/null | tr -d '\r')"
    print_success "Python found: ${PYTHON_CMD[*]} ($("${PYTHON_CMD[@]}" --version < /dev/null | tr -d '\r'))"

    case "$target_choice" in
        both)         targets="claude codex" ;;
        claude|codex) targets="$target_choice" ;;
        "")
            targets=""
            # The desktop apps have no command in the terminal, but they keep their
            # settings in these folders.
            if have_tool claude || [ -d "$HOME/.claude" ]; then targets="claude"; fi
            if have_tool codex || [ -d "$HOME/.codex" ]; then targets="${targets} codex"; fi
            if [ -z "$targets" ]; then
                targets="claude"
                print_warning "Neither Claude Code nor Codex was found. Installing for Claude Code."
                echo "  Get Claude Code: https://code.claude.com/docs/en/setup"
                echo "  For Codex, run this installer again with: --target codex"
            fi ;;
    esac

    USE_UV=false
    if command -v uv > /dev/null 2>&1; then
        USE_UV=true
    fi

    if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/geo/SKILL.md" ] \
        && [ -f "$SCRIPT_DIR/scripts/install_rewrite.py" ]; then
        SOURCE_DIR="$SCRIPT_DIR"
    else
        if ! command -v git > /dev/null 2>&1; then
            print_error "Git is needed to download the files and was not found."
            echo "  Install it from https://git-scm.com/downloads and run this installer again."
            exit 1
        fi
        print_info "Downloading the skill files..."
        SOURCE_DIR="${TEMP_DIR}/repo"
        git clone --quiet --depth 1 "$CLONE_URL" "$SOURCE_DIR" < /dev/null || {
            print_error "The download failed. Check your internet connection. Nothing was changed."
            exit 1
        }
    fi

    # Prepare and check every target before changing any of them.
    for target in $targets; do
        use_target "$target"
        stage_target
        check_target
    done
    for target in $targets; do
        use_target "$target"
        apply_target
    done

    if [ "${GEO_INSTALL_SKIP_DEPS:-}" = 1 ]; then
        print_warning "GEO_INSTALL_SKIP_DEPS=1: THE PYTHON PACKAGES WERE NOT INSTALLED."
        echo "  This copy is for a quick test of the installer. The skills will not work with it."
        return 0
    fi
    for target in $targets; do
        use_target "$target"
        make_venv
        install_packages
        run_setup_check
    done

    offer_playwright

    echo ""
    printf "${GREEN}Installation complete.${NC}\n"
    for target in $targets; do
        use_target "$target"
        echo ""
        echo "  In a new ${TOOL_NAME} session, try:"
        echo "    ${SLASH} quick https://example.com    60-second snapshot"
        echo "    ${SLASH} audit https://example.com    full audit: a PDF report and a fix file"
        echo "    ${SLASH}-fix                          work through the fixes afterwards"
        echo "  Check the setup any time:"
        echo "    \"$(shown_path "$VENV_PY")\" \"$(shown_path "$INSTALL_DIR/scripts/geo_doctor.py")\""
    done
    echo ""
    echo "  Documentation: https://github.com/sonorisai/geo-audit-and-fix"
    echo ""
}

main "$@"
