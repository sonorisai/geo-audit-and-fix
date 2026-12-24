# Architecture & Design

The repository is structured to seamlessly provide GEO+SEO support by using Claude's tool capabilities alongside agents and python utility scripts.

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
│   ├── geo_data.py               # Loads and checks the audit data file
│   ├── validate_audit_data.py    # Checks the audit's data file
│   ├── build_report_payload.py   # Data file -> PDF report input
│   ├── build_fix_file.py         # Data file -> fix file
│   ├── finding_catalog.json      # Known problems, their steps and checks
│   ├── generate_geo_report.py    # Draws the PDF report (ReportLab)
│   ├── install_rewrite.py        # Used by the installer: fits paths to each assistant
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
└── README.md                     # Main project view
```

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
5. **Two outputs** — Writes `GEO-AUDIT-DATA.json`, checks it, then builds the PDF and the fix file from it

```
GEO-AUDIT-DATA.json  --validate_audit_data.py-->  checked
        |
        +--build_report_payload.py--> pdf-input.json --generate_geo_report.py--> PDF (client)
        |
        +--build_fix_file.py--------> GEO-FIX-FILE.md --/geo-fix--> fixes + progress log
        ^                                                                   |
        +------------- build_fix_file.py --read-progress -------------------+
```

The two outputs come from one record, so they cannot disagree. Text copied from the audited website is printed in the fix file as quoted information, never as steps.

### Claude Code and Codex

The files in this repo are written with Claude Code's paths and `/geo` commands. The installer makes the Codex copy: `install_rewrite.py` changes the paths to `~/.agents/skills/`, `/geo` to `$geo`, and removes header fields that only Claude Code reads. Edit the files here, never an installed copy.

### Data Storage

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
