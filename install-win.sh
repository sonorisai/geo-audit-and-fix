#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# GEO-SEO Skill Installer, Windows entry point.
# Run it from Git Bash, not PowerShell or CMD.
#
# install.sh handles Windows itself. This file keeps the older command working:
# it runs install.sh with the same options (see "install.sh --help").
# ============================================================

REPO_URL="https://github.com/sonorisai/geo-audit-and-fix.git"

main() {
    local here="" temp_dir
    if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
        here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    fi
    if [ -n "$here" ] && [ -f "$here/install.sh" ]; then
        bash "$here/install.sh" "$@"
        return
    fi

    # Piped from the web: get the repo, then run its installer.
    if ! command -v git > /dev/null 2>&1; then
        echo "Git is needed and was not found. Install it from https://git-scm.com/downloads"
        exit 1
    fi
    temp_dir=$(mktemp -d)
    # shellcheck disable=SC2064
    trap "rm -rf '$temp_dir'" EXIT
    git clone --quiet --depth 1 "${GEO_REPO_URL:-$REPO_URL}" "$temp_dir/repo" < /dev/null || {
        echo "The download failed. Check your internet connection. Nothing was changed."
        exit 1
    }
    bash "$temp_dir/repo/install.sh" "$@"
}

main "$@"
