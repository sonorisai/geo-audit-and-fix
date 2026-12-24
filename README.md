> **This repository is a fork.** It is based on [geo-seo-claude](https://github.com/zubair-trabzada/geo-seo-claude) by Zubair Trabzada, released under the MIT License (see [LICENSE](LICENSE)). The original work is its author's.
>
> This fork adds:
>
> - measurement rules that stop an audit reporting what it did not measure;
> - changes to the original page fetcher so it recognises block pages;
> - a PDF report renderer with brand settings;
> - WordPress guides;
> - one data file per audit, from which both the PDF and a **fix file** are built;
> - `/geo-fix`, which walks you through fixing what the audit found;
> - support for Codex as well as Claude Code;
> - an installer that will not overwrite another GEO toolkit, and an uninstaller that removes only what it installed.
>
> Maintained by Sonoris AI.

<p align="center">
  <img src="assets/banner.svg" alt="GEO-SEO Claude Code Skill" width="900"/>
</p>

<p align="center">
  <strong>GEO-first, SEO-supported.</strong> Optimize websites for AI-powered search engines<br/>
  (ChatGPT, Claude, Perplexity, Gemini, Google AI Overviews) while maintaining traditional SEO foundations.
</p>

<p align="center">
  AI search is eating traditional search. This tool optimizes for where traffic is going, not where it was.
</p>

---

## Start Here

This toolkit audits a website for AI search, writes a report you can send to a client, and then helps you fix what it found. You run it inside Claude Code or Codex by typing a command.

**1. Install it.** You need [Python 3.10 or newer](https://www.python.org/downloads/), [Git](https://git-scm.com/downloads), and Claude Code or Codex. On Mac or Linux, open Terminal. On Windows, open **Git Bash** (it comes with Git), not PowerShell. Paste this line:

```bash
curl -fsSL https://raw.githubusercontent.com/sonorisai/geo-audit-and-fix/main/install.sh | bash
```

It sets up whichever of the two assistants it finds. Close and reopen your assistant afterwards.

**2. Audit a site.** Make an empty folder for the client, open your assistant in it, and type:

| In Claude Code | In Codex |
|---|---|
| `/geo audit https://example.com` | `$geo audit https://example.com` |

When it finishes, the folder holds:

| File | What it is for |
|---|---|
| `GEO-REPORT-<brand>-<date>.pdf` | The report for the client. The first time, it asks for your business name to print on it. |
| `GEO-FIX-FILE.md` | Every problem, with the steps to fix it and how to check it worked. |
| `GEO-AUDIT-DATA.json` | The record both of those are made from. |
| `GEO-AUDIT-REPORT.md` | The full write-up. |

**3. Fix the site.** In the same folder, type `/geo-fix` (in Codex, `$geo-fix`). It sorts the work into what it can fix now, what it drafts for the owner to approve, and what only the owner can do. It takes one item at a time, checks each one, and keeps a log so you can stop and carry on later.

**4. Audit again.** Run the same audit command in the same folder. You get a progress report showing before and after. Audit the same address both times: a copy on your computer and the live site count as two different sites, so their scores are not compared.

**What a full audit costs.** There is no charge for the toolkit. A full audit uses your Claude or ChatGPT plan, and a bigger site uses more. Measured on a four-page site in December 2026:

| | Full audit | Working through the fixes |
|---|---|---|
| Claude Code (Sonnet) | 2 to 6 minutes, about $0.50 to $0.90 of usage at API prices | 15 minutes, about $0.60 |
| Codex | 5 to 12 minutes | 13 minutes |

These times do not include waiting for you to answer its questions.

To try something small first, use `/geo quick https://example.com`.

**Scores are estimates.** An AI model does part of the scoring, so two audits of the same page can differ. We audited one unchanged site several times: Claude Code gave it 27 to 34, and Codex gave it 33 to 44 (33 to 34 after we tightened the scoring rules). For the before and the after, use the same assistant and the same folder: a repeat audit starts from the earlier scores and has to give a reason for each change. The proof of a fix is its own check in the fix file, not the score.

**Your assistant will ask before it runs things.** The audit reads websites and runs the scripts you just installed, so Claude Code or Codex will ask you to allow that. Say yes to commands that start with the toolkit's own Python (the path has `skills/geo/.venv` in it). On Windows, Codex may first report "Access is denied" and then ask; that is its safety sandbox, not a fault. The first time, Windows itself may ask for administrator permission so that Codex can set that sandbox up.

**"I use ChatGPT."** The ChatGPT chat window cannot run this, because it cannot run commands or change a site's files. Codex can. If you only have the chat window, someone else can run the audit, and you can upload `GEO-FIX-FILE.md` to a chat and follow the steps by hand.

**What has not been tested yet.**

- A full audit on a Mac. The install and the setup check were tested on a Mac, on Linux and on Windows; the audit itself was run on Windows.
- The WordPress code templates, on a live WordPress site. Use a test or staging site first.
- The exact menus of Wix, Squarespace, Shopify and Webflow. The fix file tells your assistant to confirm them on your screen.

The score measures how ready a site is for AI search. No score promises a mention or a ranking.

---

## Why GEO Matters (2026)

| Metric | Value |
|--------|-------|
| GEO services market | $850M+ (projected $7.3B by 2031) |
| AI-referred traffic growth | +527% year-over-year |
| AI traffic conversion rate vs organic | 4.4x higher |
| Gartner: search traffic drop by 2028 | -50% |
| Brand mentions vs backlinks for AI | 3x stronger correlation |
| Marketers investing in GEO | Only 23% |

---

## Install Options

The one-line install is in [Start Here](#start-here). It works on macOS, Linux and Windows (Git Bash).

### Choose Claude Code, Codex or both

```bash
curl -fsSL https://raw.githubusercontent.com/sonorisai/geo-audit-and-fix/main/install.sh | bash -s -- --target claude
curl -fsSL https://raw.githubusercontent.com/sonorisai/geo-audit-and-fix/main/install.sh | bash -s -- --target codex
curl -fsSL https://raw.githubusercontent.com/sonorisai/geo-audit-and-fix/main/install.sh | bash -s -- --target both
```

With no `--target`, it sets up whichever of the two it finds on your computer.

| | Claude Code | Codex |
|---|---|---|
| Skills go to | `~/.claude/skills/` | `~/.agents/skills/` |
| Start a command with | `/geo` | `$geo` |
| Update by | `/geo update` | running the install line again |

### Manual Install

```bash
git clone https://github.com/sonorisai/geo-audit-and-fix.git
cd geo-audit-and-fix
./install.sh
```

### Windows (Git Bash)

Requires [Git for Windows](https://git-scm.com/downloads) which includes Git Bash.

```bash
git clone https://github.com/sonorisai/geo-audit-and-fix.git
cd geo-audit-and-fix
./install-win.sh
```

> **Note:** Right-click the folder and select "Open Git Bash here", or open Git Bash and navigate to the directory. Do not use PowerShell or Command Prompt.

### Check the install

The installer checks itself at the end. If something does not work later, run the check again. It says in plain words what is missing:

```bash
# Mac and Linux
~/.claude/skills/geo/.venv/bin/python3 ~/.claude/skills/geo/scripts/geo_doctor.py

# Windows (Git Bash)
~/.claude/skills/geo/.venv/Scripts/python.exe ~/.claude/skills/geo/scripts/geo_doctor.py
```

For Codex, write `~/.agents` in place of `~/.claude`, both times.

### If you already have a GEO toolkit

The installer stops, and changes nothing, when it finds a `geo` skill it did not install. Move or rename the old one first. `--force` replaces it.

### Requirements

- Python 3.10+ (on Debian/Ubuntu also `python3-venv`)
- Claude Code or Codex
- Git
- Optional: [`uv`](https://docs.astral.sh/uv/) — if present, the installer uses it for a faster dependency install
- Optional: Playwright (for screenshots)
- PyMuPDF (installed from `requirements.txt`) is AGPL-licensed. It is used only to check finished PDF reports (the page check in the `geo-report-pdf` skill) and by the test suite; it is not needed to run the audit tools or to draw a report.

### Isolated install

Python dependencies are installed into a dedicated virtual environment at
`~/.claude/skills/geo/.venv/` (for Codex, `~/.agents/skills/geo/.venv/`). Your system Python is **not** touched, and
uninstalling the skill removes the venv together with the rest of the files.

Skill and agent files reference that venv directly, so the tool works
regardless of what `python3` resolves to on your `PATH`.

---

## Commands

Open your assistant and use these commands. In Codex, type `$geo` in place of `/geo`.

| Command | What It Does |
|---------|-------------|
| `/geo audit <url>` | Full GEO + SEO audit. Ends with a PDF report and a fix file |
| `/geo-fix` | Work through the fixes from the last audit |
| `/geo quick <url>` | 60-second GEO visibility snapshot |
| `/geo citability <url>` | Score content for AI citation readiness |
| `/geo crawlers <url>` | Check AI crawler access (robots.txt) |
| `/geo llmstxt <url>` | Analyze or generate llms.txt |
| `/geo brands <url>` | Scan brand mentions across AI-cited platforms |
| `/geo platforms <url>` | Platform-specific optimization |
| `/geo schema <url>` | Structured data analysis & generation |
| `/geo technical <url>` | Technical SEO audit |
| `/geo content <url>` | Content quality & E-E-A-T assessment |
| `/geo report <url>` | Generate client-ready GEO report |
| `/geo report-pdf` | Make the PDF report again, or from an older audit |

---

## Architecture

```
geo-audit-and-fix/
├── geo/                          # Main skill orchestrator
│   └── SKILL.md                  # Primary skill file with commands & routing
├── skills/                       # Specialized sub-skills
│   ├── geo-audit/                # Full audit orchestration & scoring
│   ├── geo-fix/                  # Work through the fixes after an audit
│   ├── geo-citability/           # AI citation readiness scoring
│   ├── geo-crawlers/             # AI crawler access analysis
│   ├── geo-llmstxt/              # llms.txt standard analysis & generation
│   ├── geo-brand-mentions/       # Brand presence on AI-cited platforms
│   ├── geo-platform-optimizer/   # Platform-specific AI search optimization
│   ├── geo-schema/               # Structured data for AI discoverability
│   ├── geo-technical/            # Technical SEO foundations
│   ├── geo-content/              # Content quality & E-E-A-T
│   ├── geo-report/               # Client-ready markdown report generation
│   ├── geo-report-pdf/           # Professional PDF report with charts
│   ├── geo-prospect/             # CRM-lite prospect pipeline management
│   ├── geo-proposal/             # Auto-generate client proposals
│   ├── geo-compare/              # Monthly delta tracking & progress reports
│   └── geo-update/               # Update an installed copy (Claude Code)
├── agents/                       # 5 parallel subagents
│   ├── geo-ai-visibility.md      # GEO audit, citability, crawlers, brands
│   ├── geo-platform-analysis.md  # Platform-specific optimization
│   ├── geo-technical.md          # Technical SEO analysis
│   ├── geo-content.md            # Content & E-E-A-T analysis
│   └── geo-schema.md             # Schema markup analysis
├── scripts/                      # Python utilities
│   ├── fetch_page.py             # Page fetching & parsing
│   ├── page_encoding.py          # Reads page text correctly when the server names no encoding
│   ├── citability_scorer.py      # AI citability scoring engine
│   ├── brand_scanner.py          # Brand mention detection
│   ├── llmstxt_generator.py      # llms.txt validation & generation
│   ├── validate_audit_data.py    # Checks the audit's data file
│   ├── build_report_payload.py   # Data file -> PDF report input
│   ├── build_fix_file.py         # Data file -> fix file
│   ├── generate_geo_report.py    # Draws the PDF report (ReportLab)
│   └── geo_doctor.py             # Checks the install
├── schema/                       # JSON-LD templates
│   ├── organization.json         # Organization schema (with sameAs)
│   ├── local-business.json       # LocalBusiness schema
│   ├── article-author.json       # Article + Person schema (E-E-A-T)
│   ├── software-saas.json        # SoftwareApplication schema
│   ├── product-ecommerce.json    # Product schema with offers
│   └── website-searchaction.json # WebSite + SearchAction schema
├── install.sh                    # One-command installer
├── uninstall.sh                  # Uninstaller
├── requirements.txt              # Python dependencies
└── README.md                     # This file
```

---

## Data Storage

The CRM and reporting skills (`/geo prospect`, `/geo proposal`, `/geo compare`) store runtime data outside the Claude Code directory:

```
~/.geo-prospects/
├── prospects.json              # Client/prospect pipeline data
├── proposals/                  # Generated proposal documents
│   └── <domain>-proposal-<date>.md
└── reports/                    # Monthly delta reports
    └── <domain>-monthly-<YYYY-MM>.md
```

This directory is **not removed** by the uninstaller — delete it manually if you no longer need your prospect data.

---

## How It Works

### Full Audit Flow

When you run `/geo audit https://example.com`:

1. **Discovery** — Fetches homepage, detects business type, crawls sitemap
2. **Parallel Analysis** — Launches 5 subagents simultaneously:
   - AI Visibility (citability, crawlers, llms.txt, brand mentions)
   - Platform Analysis (ChatGPT, Perplexity, Google AIO readiness)
   - Technical SEO (Core Web Vitals, SSR, security, mobile)
   - Content Quality (E-E-A-T, readability, freshness)
   - Schema Markup (detection, validation, generation)
3. **Synthesis** — Aggregates scores, generates composite GEO Score (0-100)
4. **Report** — Outputs prioritized action plan with quick wins
5. **Two outputs** — Writes one checked data file, then builds the PDF and the fix file from it, so they cannot disagree

### Scoring Methodology

| Category | Weight |
|----------|--------|
| AI Citability & Visibility | 25% |
| Brand Authority Signals | 20% |
| Content Quality & E-E-A-T | 20% |
| Technical Foundations | 15% |
| Structured Data | 10% |
| Platform Optimization | 10% |

---

## Key Features

### Citability Scoring
Analyzes content blocks for AI citation readiness. Optimal AI-cited passages are 134-167 words, self-contained, fact-rich, and directly answer questions.

### AI Crawler Analysis
Checks robots.txt for 14+ AI crawlers (GPTBot, ClaudeBot, PerplexityBot, etc.) and provides specific allow/block recommendations.

### Brand Mention Scanning
Brand mentions correlate 3x more strongly with AI visibility than backlinks. Scans YouTube, Reddit, Wikipedia, LinkedIn, and 7+ other platforms.

### Platform-Specific Optimization
Only 11% of domains are cited by both ChatGPT and Google AI Overviews for the same query. Provides tailored recommendations per platform.

### llms.txt Generation
Generates the emerging llms.txt standard file that helps AI crawlers understand your site structure.

### Client-Ready Reports
Generates professional GEO reports in markdown or PDF format. PDF reports include score gauges, bar charts, platform readiness visualizations, color-coded tables, and prioritized action plans — ready to deliver to clients.

---

## Use Cases

- **GEO Agencies** — Run client audits and generate deliverables
- **Marketing Teams** — Monitor and improve AI search visibility
- **Content Creators** — Optimize content for AI citations
- **Local Businesses** — Get found by AI assistants
- **SaaS Companies** — Improve entity recognition across AI platforms
- **E-commerce** — Optimize product pages for AI shopping recommendations

---

## Uninstall

```bash
curl -fsSL https://raw.githubusercontent.com/sonorisai/geo-audit-and-fix/main/uninstall.sh | bash
```

From a cloned copy, `./uninstall.sh` does the same.

It removes only the files the installer put there. Anything you added stays.

---

## Want to Turn This Into a Business?

The tool is free. Learning how to monetize it is where the community comes in.

**[Join the AI Workshop Community →](https://skool.com/aiworkshop)**

Inside you'll get:
- **Video walkthroughs** — Step-by-step setup, running audits, reading results
- **Client acquisition playbook** — How to find prospects, pitch GEO services, and close deals
- **Live office hours** — Bring your audit results, get direct help
- **GEO agency pricing & templates** — Proposal docs, cold outreach scripts, onboarding workflows

GEO agencies charge $2K–$12K/month. This tool does the audit. The community teaches you how to sell it.

---





## License

MIT License

---

## Contributing

Contributions welcome!

---

Built for the AI search era.
