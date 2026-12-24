# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A **GEO-SEO analysis toolkit** distributed as a suite of Claude Code skills + subagents + Python
scripts. "GEO" = Generative Engine Optimization — optimizing websites for AI search engines
(ChatGPT, Claude, Perplexity, Gemini, Google AI Overviews) rather than only traditional search.
Philosophy: **GEO-first, SEO-supported.**

This repo is the **source**. Users install it into `~/.claude/` (see [install](#install--uninstall)),
then invoke `/geo <command> <url>` inside Claude Code. The installer also makes a Codex copy under
`~/.agents/skills/` (`$geo <command> <url>`); `scripts/install_rewrite.py` converts paths and
commands, so edit the files here, written for Claude Code, and never an installed copy. Audits are run from the user's own working
directory and deliverables land there — never in this repo.

Deep documentation already lives in [`docs/`](docs/) — read it before large changes and keep it in
sync (per `CONTRIBUTING.md`):

| Topic | File |
|-------|------|
| Component architecture & data flow | `docs/architecture.md` |
| Composite GEO Score weights & formulas | `docs/scoring-methodology.md` |
| Skills / agents / scripts / schemas map | `docs/skills-and-agents.md` |
| Every `/geo` subcommand | `docs/commands-reference.md` |

## Repository layout

| Path | Contents |
|------|----------|
| `geo/SKILL.md` | Orchestrator — routes `/geo` subcommands, detects business type, fans out and synthesizes the audit |
| `skills/geo-*/` | 16 sub-skills (one `SKILL.md` each) — the reusable units and single-purpose subcommands |
| `agents/geo-*.md` | 5 parallel subagents launched during a full audit |
| `scripts/*.py` | Python analysis scripts (`fetch_page`, `citability_scorer`, `brand_scanner`, `llmstxt_generator`, `crm_dashboard`; `validate_audit_data`, `build_report_payload`, `build_fix_file`, `generate_geo_report` for the audit's outputs; `install_rewrite`, `geo_doctor` for the install) |
| `scripts/webapp/` | Flask + HTMX CRM web UI (`app.py`) |
| `schema/*.json` | JSON-LD schema templates by business type |
| `templates/` | `geo-report-style.css` + `geo-report-template.html` for the PDF report |
| `docs/` | Long-form documentation (keep in sync with code) |
| `examples/` | Sample audit outputs, proposals, demo CRM data |
| `tests/` | Test suite (see [Testing](#testing)) |
| `white-label/` | Agency rebranding config (`brand_config.py`, `brand.example.json`) |
| `install.sh` / `install-win.sh` / `uninstall.sh` | Installers and uninstaller |

## Architecture (in brief)

Three layers — see `docs/architecture.md` for the full picture:

1. **Orchestrator** (`geo/SKILL.md`) routes subcommands, detects business type
   (SaaS / Local / E-commerce / Publisher / Agency / Other, which tailors recommendations), and
   for a full `/geo audit` fans out to subagents then synthesizes a composite **GEO Score (0-100)**.
2. **5 parallel subagents** (`agents/geo-*.md`) run simultaneously during an audit; each owns a
   slice (AI visibility, platform analysis, technical, content, schema) and writes a report section.
3. **16 sub-skills** (`skills/geo-*/`) are the reusable units the subagents invoke and the targets
   of single-purpose subcommands (`citability`, `crawlers`, `llmstxt`, …), plus the agency layer
   (`geo-prospect` CRM, `geo-proposal`, `geo-compare`, `geo-report-pdf`, `geo-update`).

**One record, two outputs:** a full audit ends by writing `GEO-AUDIT-DATA.json` (format:
`skills/geo-audit/DATA-FORMAT.md`). The PDF and `GEO-FIX-FILE.md` are both generated from it. Never
make either output from anything else, or they can disagree.

**Two kinds of state:** audit deliverables are written to the user's current working directory;
agency/CRM data persists under `~/.geo-prospects/` (`prospects.json`, `audits/`, `proposals/`,
`reports/`), which the Python scripts and the Flask webapp read/write directly.

## Install / uninstall

`install.sh --target claude|codex|both` stages a copy, runs `scripts/install_rewrite.py` on it, and
installs it under `~/.claude/` (Claude Code) or `~/.agents/skills/` (Codex), each with its own Python
environment at `skills/geo/.venv`. The rewrite step points every command at that environment
(`.venv/bin/python3`, or `.venv/Scripts/python.exe` on Windows), which is why the files in this repo
can simply say `python3 ~/.claude/skills/geo/scripts/...`. For Codex it also changes the paths, the
command prefix and the header. The installer then runs `scripts/geo_doctor.py`.

It keeps a list of what it installed (`skills/geo/.install-manifest`) and a marker file
(`.geo-audit-and-fix`). It refuses to write over files it did not install unless given `--force`.
`uninstall.sh` removes only what is on the list, and keeps files the user changed.

After changing the installer, run `bash tests/test_install_sandbox.sh`. It uses temporary home
folders and never touches your own.

## Running the scripts (from the repo)

Scripts print **JSON to stdout** so skills/agents can parse them — preserve that contract. Run them
with any Python that has `requirements.txt` installed (beautifulsoup4, requests, lxml, playwright,
Pillow, flask, rich, validators):

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python3 -m playwright install chromium   # fetch_page.py uses Playwright for SSR/JS checks

python3 scripts/fetch_page.py <url>
python3 scripts/citability_scorer.py <url>
python3 scripts/brand_scanner.py "<brand name>"
python3 scripts/llmstxt_generator.py <url>
python3 scripts/crm_dashboard.py          # rich CLI over ~/.geo-prospects
python3 scripts/webapp/app.py             # CRM web UI at http://localhost:5050
```

## Testing

Tests are pytest-style classes (`tests/test_fetch_page_ssr.py`, using `unittest.mock`, no network).
`unittest discover` does not collect them, so run them with pytest (`pip install pytest`):

```bash
python3 -m pytest tests/                                        # all tests
python3 -m pytest tests/test_fetch_page_ssr.py -k ssr_content   # a single test
```

## Conventions

- **Docs stay in sync:** when changing code or behavior, update the matching file in `docs/`
  (a `CONTRIBUTING.md` requirement). Match existing structure and tone.
- **Commit messages:** imperative present tense, first line ≤ 72 chars, reference issues after.
- **Scripts → JSON stdout.** Keep the machine-readable output contract.
- Some code and docstrings are in Italian (e.g. `scripts/crm_dashboard.py`) — match the language of
  the file you edit.
- Crawl quality gates (from `geo/SKILL.md`): max 50 pages/audit, 30s fetch timeout, 1s delay between
  requests, max 5 concurrent, always respect robots.txt.
- Market-context stats and dates in `geo/SKILL.md` / `README.md` are editorial point-in-time content,
  not code.
- White-labeling for agencies is driven by `white-label/` — don't hardcode brand strings that belong
  in `brand.example.json`.
