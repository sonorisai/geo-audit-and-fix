#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# GEO-SEO Skill Uninstaller for Claude Code and Codex
#
#   bash uninstall.sh                    every tool it is installed for
#   bash uninstall.sh --target codex     claude, codex or both
#
# Removes only what install.sh wrote down in its list
# (skills/geo/.install-manifest), and only while a file still is what was
# installed. Anything you added or changed stays, and is named at the end.
#
# The list is treated as untrusted: a line that leads outside the tool's own
# geo folders, or through a link, is refused.
#
# Written for bash 3.2 and BSD tools, which is what a Mac comes with.
# ============================================================

MARKER_NAME=".geo-audit-and-fix"
MANIFEST_NAME=".install-manifest"

# With "curl ... | bash" the script itself is the input, so nothing may ask a
# question. Only recorded, unchanged files are removed, so it goes ahead.
INTERACTIVE=true
if [ ! -t 0 ]; then
    INTERACTIVE=false
fi

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

print_success() { printf "${GREEN}✓ %s${NC}\n" "$1"; }
print_warning() { printf "${YELLOW}⚠ %s${NC}\n" "$1"; }
print_error()   { printf "${RED}✗ %s${NC}\n" "$1"; }

usage() { echo "Usage: bash uninstall.sh [--target claude|codex|both]"; }

TEMP_DIR=$(mktemp -d)
cleanup() { rm -rf "$TEMP_DIR"; }
trap cleanup EXIT

use_target() {
    TARGET="$1"
    case "$TARGET" in
        claude) TOOL_NAME="Claude Code"; BASE_DIR="${HOME}/.claude" ;;
        codex)  TOOL_NAME="Codex";       BASE_DIR="${HOME}/.agents" ;;
    esac
    INSTALL_DIR="${BASE_DIR}/skills/geo"
    MARKER="${INSTALL_DIR}/${MARKER_NAME}"
    MANIFEST="${INSTALL_DIR}/${MANIFEST_NAME}"
    WORK="${TEMP_DIR}/${TARGET}"
    mkdir -p "$WORK"
}

# ---- What a line in the list may name ----

# A plain path below this tool's own geo folders, or one of its helper agents.
is_own_path() {  # <path relative to the tool's folder>
    case "$1" in
        ""|/*|*\\*|*:*|*//*|.|./*|*/.|*/./*|..|../*|*/..|*/../*) return 1 ;;
        */brand.json) return 1 ;;  # always the user's own
    esac
    case "$1" in
        skills/geo|skills/geo/?*|skills/geo-?*) return 0 ;;
        agents/geo-?*/*) return 1 ;;
        agents/geo-?*.md) [ "$TARGET" = claude ] && return 0 ;;
    esac
    return 1
}

# True when the path, or any folder on the way to it, is a link. The skills and
# agents folders themselves may be links: some people keep them elsewhere.
goes_through_link() {
    local rest="${1#*/}" at="${1%%/*}"
    while :; do
        at="$at/${rest%%/*}"
        if [ -L "$BASE_DIR/$at" ]; then return 0; fi
        case "$rest" in
            */*) rest="${rest#*/}" ;;
            *)   return 1 ;;
        esac
    done
}

# ---- Sort the list into what goes and what stays ----

read_manifest() {
    local kind crc size path name
    for name in files dirs refused linked remove edited; do : > "$WORK/$name"; done
    HAS_VENV=false

    while IFS='	' read -r kind crc size path; do
        case "$kind" in
            ""|\#*) continue ;;
            dir)
                case "$path" in
                    .|skills|agents) printf '%s\n' "$path" >> "$WORK/dirs"; continue ;;
                esac ;;
            file|venv) ;;
            *) path="$kind" ;;
        esac
        if ! is_own_path "$path"; then
            printf '%s\n' "$path" >> "$WORK/refused"
        elif goes_through_link "$path"; then
            printf '%s\n' "$path" >> "$WORK/linked"
        elif [ "$kind" = dir ]; then
            printf '%s\n' "$path" >> "$WORK/dirs"
        elif [ "$kind" = venv ]; then
            if [ "$path" = "skills/geo/.venv" ]; then
                HAS_VENV=true
            else
                printf '%s\n' "$path" >> "$WORK/refused"
            fi
        elif [ -f "$BASE_DIR/$path" ]; then
            printf '%s\n' "$path" >> "$WORK/files"
        fi
    done < "$WORK/manifest"

    # A file whose checksum no longer matches was changed after the install.
    if [ -s "$WORK/files" ]; then
        (cd "$BASE_DIR" && tr '\n' '\0' < "$WORK/files" | xargs -0 cksum) \
            | while read -r crc size path; do
                printf 'file\t%s\t%s\t%s\n' "$crc" "$size" "$path"
            done > "$WORK/now"
        { grep -Fx -f "$WORK/manifest" "$WORK/now" || true; } | cut -f 4 > "$WORK/remove"
        { grep -Fxv -f "$WORK/manifest" "$WORK/now" || true; } | cut -f 4 > "$WORK/edited"
    fi
}

# ---- Remove ----

remove_listed() {
    local path folder name compiled
    if [ -s "$WORK/remove" ]; then
        (cd "$BASE_DIR" && tr '\n' '\0' < "$WORK/remove" | xargs -0 rm -f --)
    fi

    # Python leaves a compiled copy beside each script it loads.
    while IFS= read -r path; do
        case "$path" in *.py) ;; *) continue ;; esac
        folder="$BASE_DIR/${path%/*}/__pycache__"
        [ -d "$folder" ] && [ ! -L "$folder" ] || continue
        name="${path##*/}"
        for compiled in "$folder/${name%.py}".*.pyc; do
            if [ -f "$compiled" ]; then rm -f -- "$compiled"; fi
        done
        rmdir "$folder" 2>/dev/null || true
    done < "$WORK/remove"

    if [ "$HAS_VENV" = true ] && [ -d "$INSTALL_DIR/.venv" ]; then
        rm -rf "$INSTALL_DIR/.venv" || {
            print_error "The Python environment is in use: $INSTALL_DIR/.venv"
            echo "  Close ${TOOL_NAME}, then run this uninstaller again."
            return 1
        }
    fi
}

# rmdir only ever removes an empty folder, so the user's own files are safe.
remove_empty_folders() {
    local path
    LC_ALL=C sort -r "$WORK/dirs" | while IFS= read -r path; do
        case "$path" in
            .) ;;
            *) rmdir "$BASE_DIR/$path" 2>/dev/null || true ;;
        esac
    done
    if grep -Fxq . "$WORK/dirs"; then
        rmdir "$BASE_DIR" 2>/dev/null || true
    fi
}

list_lines() { sed "s|^|    |" "$1"; }

# ---- An install this script has no list for ----

explain_unrecorded() {  # <why>
    local path
    print_warning "$1"
    echo "  Nothing was changed. These GEO folders and files are there:"
    for path in "$INSTALL_DIR" "$BASE_DIR"/skills/geo-* "$BASE_DIR"/agents/geo-*.md; do
        if [ -e "$path" ]; then echo "    $path"; fi
    done
    echo ""
    echo "  They may belong to an older version, to another GEO toolkit, or be your own."
    echo "  To remove them by hand: look inside each one, make a copy of anything you want"
    echo "  to keep, then delete it in your file manager, or one at a time with:"
    echo "    rm -r \"<the path from the list above>\""
}

anything_there() {
    local path
    for path in "$INSTALL_DIR" "$BASE_DIR"/skills/geo-* "$BASE_DIR"/agents/geo-*.md; do
        if [ -e "$path" ] || [ -L "$path" ]; then return 0; fi
    done
    return 1
}

# Returns 0 when done or nothing to do, 1 when something needs the user.
uninstall_target() {
    local count reply status=0 path

    if [ -L "$INSTALL_DIR" ]; then
        print_warning "$INSTALL_DIR is a link to another folder, not an install. Nothing was changed."
        return 1
    fi
    if [ ! -f "$MARKER" ]; then
        if anything_there; then
            explain_unrecorded "There are GEO skills for ${TOOL_NAME}, but this toolkit's installer has no record of putting them there."
            return 1
        fi
        echo "Not installed for ${TOOL_NAME}: nothing to remove."
        return 0
    fi
    if [ ! -s "$MANIFEST" ] || [ -L "$MANIFEST" ]; then
        explain_unrecorded "The list of installed files for ${TOOL_NAME} is missing (${MANIFEST})."
        return 1
    fi

    tr -d '\r' < "$MANIFEST" > "$WORK/manifest"
    read_manifest
    count="$(wc -l < "$WORK/remove" | tr -d ' ')"
    echo "This removes ${count} installed files and the Python environment for ${TOOL_NAME} from:"
    echo "    ${BASE_DIR}"
    if [ "$INTERACTIVE" = true ]; then
        read -p "Go ahead? (y/n): " -n 1 -r reply
        echo ""
        case "$reply" in
            [Yy]) ;;
            *) echo "Cancelled. Nothing was changed."; return 0 ;;
        esac
    fi

    remove_listed || return 1
    while IFS= read -r path; do
        if [ -e "$BASE_DIR/$path" ]; then
            print_error "Could not remove $BASE_DIR/$path"
            echo "  Close ${TOOL_NAME} and anything else using it, then run this uninstaller again."
            return 1
        fi
    done < "$WORK/remove"

    if [ -s "$WORK/edited" ]; then
        # Keep a record of just these, so that a later install knows them.
        {
            echo "# Files kept by uninstall.sh because they were changed after the install."
            cut -f 4 "$WORK/manifest" | grep -Fxn -f "$WORK/edited" | cut -d : -f 1 \
                | awk 'NR == FNR { keep[$1] = 1; next } FNR in keep' - "$WORK/manifest"
        } > "$WORK/kept-manifest"
        cp "$WORK/kept-manifest" "$MANIFEST"
    else
        rm -f -- "$MARKER" "$MANIFEST"
    fi
    remove_empty_folders
    print_success "Uninstalled for ${TOOL_NAME}: ${count} files removed."

    if [ -s "$WORK/edited" ]; then
        print_warning "Kept, because you changed them after the install:"
        list_lines "$WORK/edited"
        echo "    (in ${BASE_DIR}; delete them yourself if you do not need them)"
    fi
    if [ -s "$WORK/linked" ]; then
        print_warning "Kept, because they are now links to somewhere else:"
        list_lines "$WORK/linked"
    fi
    if [ -s "$WORK/refused" ]; then
        print_error "Refused: the list named things this installer never puts there. Not touched:"
        list_lines "$WORK/refused"
        status=1
    fi
    for path in "$INSTALL_DIR/brand.json" "$INSTALL_DIR/white-label/brand.json"; do
        if [ -f "$path" ]; then
            echo "  Your brand file was kept: $path"
        fi
    done
    if [ -d "$INSTALL_DIR" ]; then
        # Whatever else is still in the main folder was not on the list.
        find "$INSTALL_DIR" -type f ! -name brand.json ! -path "$MARKER" ! -path "$MANIFEST" \
            > "$WORK/still-there"
        {
            echo "#"
            while IFS= read -r path; do echo "$BASE_DIR/$path"; done < "$WORK/edited"
        } > "$WORK/already-said"
        { grep -Fxv -f "$WORK/already-said" "$WORK/still-there" || true; } > "$WORK/yours"
        if [ -s "$WORK/yours" ]; then
            echo "  Also kept, because the installer did not put them there:"
            list_lines "$WORK/yours"
        fi
    fi
    return "$status"
}

main() {
    local target_choice="" targets="" target status=0
    while [ $# -gt 0 ]; do
        case "$1" in
            --target)   target_choice="${2:-missing}"; shift; if [ $# -gt 0 ]; then shift; fi ;;
            --target=*) target_choice="${1#--target=}"; shift ;;
            -h|--help)  usage; exit 0 ;;
            *)          print_error "Unknown option: $1"; usage; exit 2 ;;
        esac
    done

    echo ""
    case "$target_choice" in
        both)         targets="claude codex" ;;
        claude|codex) targets="$target_choice" ;;
        "")
            for target in claude codex; do
                use_target "$target"
                if [ -f "$MARKER" ]; then targets="$targets $target"; fi
            done
            # Nothing recorded: say so for both tools.
            if [ -z "$targets" ]; then targets="claude codex"; fi ;;
        *) print_error "--target must be claude, codex or both"; usage; exit 2 ;;
    esac

    for target in $targets; do
        use_target "$target"
        uninstall_target || status=1
        echo ""
    done

    if [ -d "$HOME/.geo-prospects" ]; then
        echo "Your client records in ~/.geo-prospects were not touched."
    fi
    exit "$status"
}

main "$@"
