---
name: geo-report-pdf
description: Turn a finished GEO audit into a client-ready PDF report. Builds a JSON payload from GEO-AUDIT-REPORT.md and renders it with the ReportLab renderer (scripts/generate_geo_report.py) - dark cover with the client logo top left and your logo top right, score gauges, category bars, severity-coded findings, AI platform and crawler tables, a 30-day action plan and a methodology page. Handles first audits and month-over-month progress reports. Use whenever a GEO or SEO audit needs to become a PDF deliverable, or an existing report needs regenerating. The original pandoc + Chrome HTML report is kept as an alternative at the end.
version: 3.0.0
author: geo-seo-claude
tags: [geo, pdf, report, client-deliverable, professional, reportlab]
allowed-tools: Read, Grep, Glob, Bash, Write
---

# GEO PDF Report Generator

This skill turns a GEO audit into a PDF you can hand to a client.

It works in three steps:

1. Read the audit (`GEO-AUDIT-REPORT.md`, made by `/geo audit`).
2. Write the numbers and findings into a JSON file called the **payload**.
3. Run the renderer on the payload. It draws the PDF.

The renderer is `~/.claude/skills/geo/scripts/generate_geo_report.py`. It needs
Python and the `reportlab` and `Pillow` packages. Checking the finished PDF
(Step 5) needs `PyMuPDF`. All three are in `requirements.txt`.

---

## What the report contains

| Page | What it shows |
|---|---|
| Cover | Dark page. Client logo top left. Your logo and "Prepared by <your name>" top right. The client name and web address, the GEO score in large type with its band, and a large faint copy of the score behind everything. Progress reports add an "Up from ..." line. An optional highlighted callout box. |
| 01 Executive Summary | Your summary paragraph. A row of four numbers: GEO score, critical issues, warnings, action items. Progress reports add a "Then vs. Now" table. |
| 02 Overall GEO Score | A round score gauge (two gauges with the change in between for progress reports), the score scale, and a bar for each of the six categories. |
| 03 Top 5 Quick Wins | The first five quick wins, numbered. |
| 04 Key Findings | Each finding with a coloured severity label. |
| 05 AI Platform Readiness | A bar and a table row for each AI platform. |
| 06 AI Crawler Access | A table: crawler, platform, allowed or blocked, what to do. |
| 07 30-Day Action Plan | Your week-by-week plan, or the quick wins, medium-term and strategic lists. |
| 08 Recommended Fixes | Only if you supply fixes. Each fix with its impact. |
| Appendix: Methodology | How the score is weighted, what was measured, a glossary, and a closing line that signs the work. |

Every content page has a header with the client name and a footer with the page
number and date.

---

## First run: set up your brand

The cover says "Prepared by <name>". The renderer will **not** make up a name.
If it cannot find yours it stops and tells you how to set it. No PDF is written.

On the first run, ask the user two things:

1. **Your agency or business name** (this goes on every report).
2. **Your logo file** (optional). A PNG with a transparent background works best.
   A square mark looks best opposite the client logo.

Then write a file called `brand.json`:

```json
{
  "name": "Your Agency Name",
  "logo_path": "logo.png"
}
```

- `name` is required. A blank name (empty or only spaces) and the placeholder
  names "Your Agency", "Your Agency Inc.", "Your Agency Name" and "Your Company
  Name" (any capitals, any spacing) count as not set. So do TBD, TODO, N/A, NONE
  and XXX (any capitals), and a name that is entirely wrapped in brackets, braces
  or angle brackets, such as `[Your Name]`, `{{NAME}}` or `<name>`. The same rule applies to
  `prepared_by` in the payload. When the name is not set the renderer stops with
  exit code 2 and writes no PDF.
- `logo_path` is optional. A relative path is read from the folder that holds
  `brand.json`. Put the logo file next to it.
- Other keys from `~/.claude/skills/geo/white-label/brand.example.json` are
  allowed. This renderer only reads `name` and `logo_path`.

**Where to put brand.json.** The renderer looks in this order and uses the first
one it finds:

1. The path given with `--brand <path>`.
2. `brand.json` in the same folder as the payload file.
3. `brand.json` in the folder you run the command from.
4. `~/.claude/skills/geo/brand.json` (the folder above the scripts folder).
5. `~/.claude/skills/geo/white-label/brand.json`.

A path given with `--brand` that does not exist stops the render (exit code 2).

The installer puts `brand.example.json` in `~/.claude/skills/geo/white-label/`.
The quickest setup is to copy it to `brand.json` in that same folder and change
`name` (the example's name is a placeholder, so an unedited copy is refused).

For one brand on every report, use `~/.claude/skills/geo/brand.json`.
For a different brand on one client, put a `brand.json` next to that client's
payload. Updating and uninstalling both leave your `brand.json` where it is.

You can also skip the file and put `"prepared_by"` (and `"preparer_logo_path"`)
in the payload. **A value in the payload always wins over the brand file.**

---

## Workflow

### Step 1: Find the audit

Look for `GEO-AUDIT-REPORT.md` in the current folder. If it is not there, tell the
user to run `/geo audit <url>` first.

### Step 2: Check the brand

Look for a `brand.json` in the places listed above, or a `prepared_by` you plan to
put in the payload. If neither exists, do the first-run setup above.

### Step 3: Build the payload

**If `GEO-AUDIT-DATA.json` is in the folder, let the script build it.** This is the normal route, because the PDF and the fix file then come from the same record. It also writes the scope sentence and the closing line from how each finding was really checked:

```bash
python3 ~/.claude/skills/geo/scripts/build_report_payload.py GEO-AUDIT-DATA.json -o pdf-input.json
```

For a progress report add `--baseline <the earlier period's data file>`. Then go to Step 4. If a number or a finding is wrong, correct the data file and build again. Do not edit `pdf-input.json` by hand: the report refuses it.

**With no data file** (an audit made before the data file existed), build the payload by hand:

Read the audit and write `pdf-input.json` (any name works) next to it. Use the
schema below. Follow these rules:

- **Copy numbers, do not invent them.** Every score comes from the audit.
- `brand_name`, `url`, `date`: from the top of the audit.
- `geo_score`: the overall score line. It must equal the weighted average of the six
  category scores (see "The score must match its method" below).
- `scores`: the six category scores from the audit's score summary.
- `platforms`: one entry per AI platform, using the platform's readable name as the
  key, because the key is printed as the label.
- `crawler_access`: one entry per crawler from the crawler section.
- `findings`: the critical, high and medium issues, plus a few passes.
- `quick_wins`, `medium_term`, `strategic`: from the action plan.
  Write each quick win as `Short title — one line of detail`.
- `week_plan`: optional. A 4-week plan in your own words.
- `recommended_fixes`: optional. The fixes worth explaining in detail.
- `executive_summary`: three to five plain sentences. Lead with the main finding.

### Step 4: Render

```bash
python3 ~/.claude/skills/geo/scripts/generate_geo_report.py pdf-input.json GEO-REPORT.pdf
```

With a brand file somewhere the lookup does not reach:

```bash
python3 ~/.claude/skills/geo/scripts/generate_geo_report.py pdf-input.json GEO-REPORT.pdf --brand /path/to/brand.json
```

The payload can also be `-` to read it from standard input. If the output name is left out, the file is
called `GEO-REPORT.pdf`.

Read everything the command prints. Warnings go to the error stream and start
with `***`. A warning does not stop the render, so it is easy to miss:

- `REQUIRED KEYS MISSING` names the required payload keys that are not in the
  payload. The report is still drawn, with defaults (for example a score of 0 or
  an empty table) where those keys would be. See "The payload schema".
- `COMPOSITE MISMATCH` means `geo_score` does not match the weighted categories.
- `CLIENT LOGO NOT RENDERED` means the client logo is missing from the cover.
- `PREPARER LOGO NOT FOUND` means your logo path in `brand.json` is wrong.

Fix the cause and render again. Do not send a report that printed a warning.

A `CELL OVERFLOW` error stops the render. It means a crawler name is too wide for
its column and would be cut off. Shorten the name.

A line starting with `ERROR:` that names a payload key stops the render with exit
code 2 and no PDF. It means the value has the wrong type, for example
`"geo_score": "24"` (text) where a number is needed. Fix that value.

### Step 5: Look at every page

**Turn the PDF pages into images and look at them.** The text layer hides layout
faults. A box can sit in the wrong place, a logo can be missing, or a label can be
painted over, while the extracted text reads perfectly.

```python
import pymupdf
doc = pymupdf.open("GEO-REPORT.pdf")
for i, page in enumerate(doc, 1):
    page.get_pixmap(dpi=110).save(f"page-{i:02d}.png")
```

PyMuPDF is in `requirements.txt`. If `import pymupdf` fails, run
`pip install -r requirements.txt`. Open each image. Check the cover first: both logos, the score, the band sentence.
Never tell the user a report is ready if you have not looked at it.

### Step 6: Report back

Tell the user where the PDF is, how many pages it has, and any warning you fixed.

---

## The payload schema

> **WARNING: the default wording says everything was measured directly.**
> Unless you set two keys, every report prints two sentences that say all findings
> were measured directly against the live site:
>
> - the **Scope** sentence on the methodology page ("All findings derive from
>   direct measurement of the live site ... served HTML, browser-rendered content
>   ..."), and
> - the **closing line** on the last page ("Every finding in this report was
>   measured directly against the live site on <date> ...").
>
> Leave them as they are only when that is true. If **any** finding came from a
> web search, was assumed or estimated, or could not be verified (for example a
> page that returned a bot-protection challenge, or pages read as raw HTML only),
> the payload **must** set both `scope_statement` and `evidence_statement` with
> words that are true. See rules 16 to 18 in `geo-audit/MEASUREMENT-RULES.md`.
> A short honest example:
>
> ```json
> "scope_statement": "Pages were read as raw HTML, the way AI crawlers fetch them, with no browser rendering. Brand mentions and review counts came from web searches, not from the site itself. Core Web Vitals were not measured.",
> "evidence_statement": "Site findings were measured directly on the live site on the audit date. Brand and review findings come from web search results on the same day and are marked as such. The method is set out in the Methodology appendix."
> ```
>
> Both are printed exactly as written. Unlike the defaults, they do not insert
> the audit date for you; write it in if you want it there.

Every key the renderer reads. Text fields may use ReportLab markup such as
`<b>bold</b>`; write `&amp;` for a plain `&`.

**Required keys.** A key marked "yes" should always be in the payload. If one or
more are missing, the renderer still draws the report, using a default where the
key would be (a score of 0, "Client", an empty table), and prints ONE warning line
to the error stream that names every missing key:
`*** REQUIRED KEYS MISSING from the payload: ... ***`. It does not stop. Treat the
warning as a fault and add the keys before sending. `prepared_by` is the
exception: it is not in that warning, because a missing preparer name stops the
render (see "First run").

**Wrong types stop the render.** A value of the wrong type (text where a number
is needed, a number where text is needed, a list where an object is needed) stops
the render with exit code 2, no PDF, and one line such as
`ERROR: payload key "geo_score" must be a number from 0 to 100, got text ('24'). No report was made.`

**Scores must be numbers from 0 to 100.** `geo_score` is required: a missing
one stops the render rather than printing a made-up 0. `true`/`false` is not a
number. The same check applies to `baseline_score`, every category in `scores`
and `baseline_scores`, and every value in `platforms`.

**All six category scores are required.** `scores` must hold all six categories.
A missing `scores`, an empty one, or one missing a category stops the render
with one line naming what is missing, because a missing category would be drawn
as a made-up 0. The same applies to `baseline_scores` when it has any entries.
An empty or absent `baseline_scores` is fine: the breakdown page then draws one
bar per category and no comparison.

**Any other failure while drawing** (for example unbalanced markup such as an
unclosed `<b>`) also stops with exit code 2, no PDF and one `ERROR:` line saying
what failed. Add `--debug` (or set `GEO_REPORT_DEBUG=1`) to see the full error.

### Client and preparer

| Key | Type | Required | What it draws |
|---|---|---|---|
| `brand_name` | string | yes | The CLIENT's name. Cover, page headers, score sentences, last line. Defaults to "Client". |
| `url` | string | yes | Client web address. Cover, methodology, last line. |
| `date` | string `YYYY-MM-DD` | yes | Audit date, shown as "January 15, 2026" in headers, methodology and closing line. Defaults to today. Any other format is printed as given. |
| `prepared_by` | string | yes, unless a brand file sets `name` | "Prepared by" on the cover and the last line. Wins over the brand file. |
| `preparer_logo_path` | string (path) | no | Your logo, top right of the cover, 88pt square. Wins over `logo_path` in the brand file. |
| `logo_path` | string (path) | no | The CLIENT's logo, top left. An absolute path is safest. A relative path is tried against `asset_base`, then `_payload_dir`, then the folder you run from. |
| `logo_color` | hex string | no | Recolours a single-colour transparent logo (for example a white mark) to this colour. Saves a recoloured copy next to the original. Leave it out for full-colour logos. |
| `logo_box` | `[width, height]` in points | no | Overrides the box the client logo is fitted into. Rarely needed. |
| `asset_base` | string (folder) | no | Folder used to resolve a relative `logo_path`. |
| `_payload_dir` | string (folder) | no | A second folder for a relative `logo_path`, for scripts that call the renderer. |
| `brand_text_color` | hex string | no | Colour of the client name on the cover. Default `#EEE9DF`. |
| `brand_accent_color` | hex string | no | Colour of the separator dot and web address on the cover. Default `#C79977`. |

### Scores

| Key | Type | Required | What it draws |
|---|---|---|---|
| `geo_score` | integer 0-100 | yes | Cover number, faint background number, band sentence, gauge, stat row. |
| `scores` | object | yes, all six keys | One bar per category on page 02. Keys: `ai_citability`, `brand_authority`, `content_eeat`, `technical`, `schema`, `platform_optimization`, each 0-100. A missing key stops the render. Also used to check `geo_score`. |
| `platforms` | object `{name: score}` | yes | Page 05 bars and table, one row per entry, in the order given. The key is printed as the label. |
| `crawler_access` | object `{crawler: {status, platform, recommendation}}` | yes | Page 06 table. A `status` containing "allow" (any case) is green, anything else red. Write "Allowed" or "Blocked"; "Disallowed" contains "allow" and would show green. The crawler name must fit a 108pt column or the render stops. |

Score colours and bands: 80 and up Excellent (green), 60-79 Good (teal),
40-59 Below Average (amber), under 40 Critical (red).

### Content

| Key | Type | Required | What it draws |
|---|---|---|---|
| `executive_summary` | string | yes | Page 01 paragraph. |
| `findings` | list of `{severity, title, description}` | yes | Page 04. `severity`: `critical` (red, CRITICAL), `high` (amber, WARNING), `medium` (teal, NOTE), `low` or `pass` (green, PASS). Critical ones are counted as "Critical Issues" and high ones as "Warnings" on page 01. Note that `low` prints as PASS, so never send a problem as `low`: `build_report_payload.py` sends it as `medium`. |
| `quick_wins` | list of strings (or `{action}`) | yes | Page 03 shows the first five. Also used in the action plan when there is no `week_plan`. |
| `medium_term` | list of strings (or `{action}`) | no | Action plan, when there is no `week_plan`. Counted in "Action Items". |
| `strategic` | list of strings (or `{action}`) | no | Action plan, when there is no `week_plan`. Counted in "Action Items". |
| `week_plan` | object `{week title: [items]}` | no | Replaces the three lists on page 07 with one heading per week. |
| `recommended_fixes` | list of `{title, description, impact}` | no | Adds page 08. `impact`: `High` (green), `Medium` (amber), `Low` (grey). Without it, the methodology page is numbered 08. |
| `cover_callout` | `{headline, body, accent}` | no | A highlighted box under the score on the cover. Only drawn when `headline` is set. `body` and `accent` (hex) are optional. |
| `score_statement`, `platforms_statement`, `crawlers_statement`, `method_statement` | string | no | Replace the sentence under the score, the opening lines of pages 05 and 06, and the words about how the scores were made on the methodology page. Set them when you build a payload by hand. `build_report_payload.py` always sets them, because the defaults claim more than an audit can measure. |
| `scope_statement` | string | no, but see the warning above | Replaces the sentence after "Scope:" on the methodology page. Printed as written. Left out, the default says all findings were measured directly. |
| `evidence_statement` | string | no, but see the warning above | Replaces the closing line on the last page. Printed as written. Left out, the default says every finding was measured directly against the live site. |

**Quick win separator.** The renderer splits each quick win on `" — "`: a space,
an em dash (U+2014), and a space. The part before it is the bold title. The part
after it is the grey detail line. A plain hyphen or a period does not split. With
no em dash, the text before the first `(` becomes the title. With neither, the
whole entry is one bold line.

### Progress report keys (baseline)

| Key | Type | What it draws |
|---|---|---|
| `baseline_score` | integer | Turns on the cover line ("Up from ...", "Down from ..." or "Unchanged from ...", by the direction of the change) and the two-gauge layout with the change between them. |
| `baseline_label` | string | Name of the earlier period, for example "Nov 2025". Printed on the cover, table header, gauges and bars. Default "Baseline". Keep it short: in the category bars it gets an 80pt gutter and long labels are shrunk and cut. |
| `current_label` | string | Name of this period. Default "Current". |
| `baseline_scores` | object (same six keys as `scores`) | Two bars per category, earlier above this period, with the change. When it has any entries it needs all six, or the render stops. Leave it out (or empty) to draw one bar per category. |
| `comparison_stats` | list of `{metric, baseline, current}` | A "Then vs. Now" table on page 01. |

---

## First audit or progress report

**First audit.** Leave out all the baseline keys. The report shows one score
gauge and one bar per category.

**Progress report.** Add the baseline keys. The report shows the change from the
earlier period. Follow these rules, because each one protects the client from a
misleading number:

- **The baseline is the previous period's end-of-month payload. Never the previous
  run.** If you ran the audit twice this month, the earlier run is not the
  baseline. Take `baseline_score` and `baseline_scores` from last period's final
  payload, and name it in `baseline_label`.
- **Say when a category was not re-measured.** If a category was not measured again
  this run, its score is carried forward from the baseline. Say so in the summary or
  in that category's finding, for example "Brand authority was not re-measured this
  month; the score is carried forward."
- **A fixed measuring method is a correction, not progress.** If a score moved
  because the way it is measured was fixed (a detector that missed something, a
  page that was read wrongly), say it is a correction. Do not present it as an
  improvement the client made.
- The cover line reads "Up from ...", "Down from ..." or "Unchanged from ...", by the
  direction of the change, and a fall is shown in red. If the score went down, mention
  it plainly in the summary.

---

## The cover standard

**Two logos, every report.** The client's logo goes top left. Your logo and
"Prepared by <your name>" go top right. The report is about them, made by you.
If the payload has no `logo_path`, the top left stays empty with no warning, so
check the cover. If `logo_path` is set but the file cannot be drawn, the render
prints a warning. If there is no preparer logo, your name is set in type on the
right.

**The three logo lanes.** The renderer looks at the client logo file and picks how
to draw it:

| Client logo | Lane | How it is drawn |
|---|---|---|
| Transparent PNG, one colour (for example a white mark) | **bare** | Drawn straight onto the dark cover. Use `logo_color` to recolour it. No background panel. |
| Opaque logo (JPG, or a PNG with a solid white background) | **chip** | Drawn on a light rounded panel, sized so the panel is never taller than your mark. |
| Logo taken from a photo with no white inside it | **reversed** | Prepare a transparent version first, by hand, and check it. Then it uses the bare lane. |

Do not remove a white background with a script. Logos often have white inside them
(letters, clothing), and removing all white punches holes in the artwork. The panel
is the safe answer.

**Prefer a wide (horizontal) logo when the client has one.** A stacked logo (icon
above the name) fitted into the box prints its name very small.

**The client's accent colour comes from the client's own artwork.** Set
`brand_accent_color` to a colour measured from their logo (a bright, saturated
colour from the logo, not an average of all its pixels, which tends to come out
muddy). Never use your own brand colour on the client's name or web address. It
makes the cover look as if the client is one of your brands.

**Check the band sentence against the platform scores.** The cover says, for
example, "Good — Moderate AI Visibility". That comes from the overall score alone.
An overall score can read "moderate" while some AI platforms score far lower. If the
sentence and the platform scores disagree, say so in the executive summary. Never
change the weights to make the number look better or worse.

**Letter-spaced text needs `&nbsp;`.** ReportLab joins runs of spaces into one. To
space letters out in any text you add (for example a callout headline), write
`&nbsp;` between them, not plain spaces.

---

## The score must match its method

The methodology page states that the GEO score is a weighted average:

| Category | Weight |
|---|---|
| AI Citability (`ai_citability`) | 25% |
| Brand Authority (`brand_authority`) | 20% |
| Content and E-E-A-T (`content_eeat`) | 20% |
| Technical (`technical`) | 15% |
| Schema (`schema`) | 10% |
| Platform Optimization (`platform_optimization`) | 10% |

The renderer works this out from `scores`, rounds it, and prints a
`COMPOSITE MISMATCH` warning if `geo_score` is different. It does not change your
number. Fix the payload so the report does not describe a method it did not use.

---

## Say how pages were measured

Every report must say whether each page was measured as **raw HTML** (what a
crawler downloads) or as a **rendered page** (what a browser shows after JavaScript
runs). They can differ a lot. Put it in the executive summary or in the
description of the findings it affects, for example "Measured as raw HTML, the way
AI crawlers fetch it."

Some related habits that keep a report honest:

- A finding that something is missing ("none of the N pages checked has a meta description") is
  a claim about your detector. Before you report it, check the detector finds the
  thing on a page that does have it.
- A bot-protection challenge page ("Just a moment...") is not the client's site.
  If the audit scored a challenge page, re-measure before rendering.
- A request sent with a fake crawler name cannot prove the real crawler is blocked.
  Report what was measured, not more.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `ERROR: the preparer name is not set` | Make a `brand.json` with `"name"`, or add `"prepared_by"` to the payload. See "First run". |
| `could not read the brand settings file` | The `--brand` path is wrong, or `brand.json` is not valid JSON. |
| `ERROR: payload key "..." must be ...` | That value has the wrong type. Fix it as the message says. |
| `ERROR: the report could not be drawn (...)` | The part in brackets says what failed, often markup in a text field. Fix it, or rerun with `--debug` for the full error. |
| `REQUIRED KEYS MISSING` | Add the keys it names. The PDF was drawn with defaults in their place. |
| `No module named 'reportlab'` | `pip install -r requirements.txt` |
| Client logo missing from the cover | Read the `CLIENT LOGO NOT RENDERED` warning. Use an absolute `logo_path`, or set `asset_base`. |
| Quick win prints as one bold block | Add `" — "` (space, em dash, space) between the title and the detail. |
| A bar label is cut short | Shorten `baseline_label` / `current_label` or the platform name. |
| Report looks fine in text but wrong on screen | You only checked the text. Turn the pages into images and look (Step 5). |

---

## Alternative: the original HTML/pandoc report

This is the skill's original pipeline. It turns `GEO-AUDIT-REPORT.md` straight into
a styled PDF with pandoc and Chrome, with no JSON payload. It is kept here so
nothing the original author built is lost. Use it when you want the HTML look, or
when Python and ReportLab are not available.

### Prerequisites

- **pandoc** — `brew install pandoc`
- **Google Chrome** — must be installed at `/Applications/Google Chrome.app/`

No Python dependencies. No ReportLab. No JSON data wrangling.

### How It Works

1. Read `GEO-AUDIT-REPORT.md` in the current directory (created by `/geo audit`)
2. Extract cover metadata from the report (brand name, domain, GEO score, date, locations)
3. Run `pandoc` with the bundled CSS + HTML template to produce a self-contained `GEO-REPORT.html`
4. Run Chrome headless to print the HTML to `GEO-REPORT.pdf`

The pandoc template (`~/.claude/skills/geo/templates/geo-report-template.html`) injects:
- A full-bleed dark navy cover section with the GEO score badge
- Per-section cover metadata (date, business type, locations, platform)
- JavaScript that runs inside Chrome before printing to color-code score cells and severity-tag finding sections

### Workflow

#### Step 1: Check for audit report

Look for `GEO-AUDIT-REPORT.md` in the current directory. If absent, tell the user to run `/geo audit <url>` first.

#### Step 2: Extract cover metadata from the report

Read the top of `GEO-AUDIT-REPORT.md` and extract:

| Field | Where to find it |
|---|---|
| `brand_name` | First H1 title (after "GEO Audit Report:") |
| `domain` | Second bold line (e.g. `**Domain:** alexamediasolutions.com`) |
| `geo_score` | Line matching `## Overall GEO Score: XX / 100` |
| `score_label` | Word after the score on that same line (e.g. "Poor", "Fair", "Good") |
| `date` | `**Audit Date:**` line |
| `business_type` | `**Business Type:**` line |
| `locations` | `**Locations:**` line |
| `platform` | `**CMS:**` line |

#### Step 3: Run pandoc

```bash
pandoc GEO-AUDIT-REPORT.md \
  --to html5 \
  --standalone \
  --embed-resources \
  --template ~/.claude/skills/geo/templates/geo-report-template.html \
  --css ~/.claude/skills/geo/templates/geo-report-style.css \
  --metadata title="GEO Audit Report — <brand_name>" \
  --metadata brand_name="<brand_name>" \
  --metadata domain="<domain>" \
  --metadata geo_score="<geo_score>" \
  --metadata score_label="<score_label>" \
  --metadata date="<date>" \
  --metadata business_type="<business_type>" \
  --metadata locations="<locations>" \
  --metadata platform="<platform>" \
  -o GEO-REPORT.html
```

Replace `<field>` placeholders with values extracted in Step 2. If a field is not found in the report, omit that `--metadata` flag — the template has sensible defaults.

#### Step 4: Run Chrome headless

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --headless=new \
  --disable-gpu \
  --no-sandbox \
  --print-to-pdf="$(pwd)/GEO-REPORT.pdf" \
  --print-to-pdf-no-header \
  --no-pdf-header-footer \
  --virtual-time-budget=5000 \
  "file://$(pwd)/GEO-REPORT.html"
```

#### Step 5: Report completion

Tell the user:
- `GEO-REPORT.pdf` was generated in the current directory
- File size
- Optionally: `open GEO-REPORT.pdf` to preview it

### What the PDF Contains

- **Cover page** — Dark navy gradient, brand name, domain, GEO score badge (colored by score), audit date, business type, locations, CMS platform
- **Score tables** — Cells containing `XX/100` are color-coded: ≥80 green, ≥65 blue, ≥50 amber, ≥35 orange, <35 red
- **Finding sections** — `h3` headings containing "Critical / High / Medium / Low" get severity-colored left-border callout blocks (red / orange / yellow / green)
- **Section page breaks** — Major sections (High Priority, 90-Day Roadmap, Component Score Summary, Generated Schema) break to new pages automatically
- **Code blocks** — JSON schema templates render with dark theme monospace styling
- **Page footer** — Brand name · GEO Audit · date + page numbers (via CSS `@page`)

### Customizing the Report

- **Colors / typography** — Edit `~/.claude/skills/geo/templates/geo-report-style.css`
- **Cover layout** — Edit `~/.claude/skills/geo/templates/geo-report-template.html`
- **Score thresholds for color-coding** — Edit the `scoreColor()` function in the template's `<script>` block
- **Which sections get page breaks** — Edit the `breakBefore` array in the template's `<script>` block

### Troubleshooting

| Problem | Fix |
|---|---|
| `pandoc: command not found` | `brew install pandoc` |
| Chrome not found | Check path: `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` |
| PDF is blank / empty | Increase `--virtual-time-budget` to 8000 |
| Cover metadata missing | Check GEO-AUDIT-REPORT.md has the standard header format |
| Fonts not loading | PDF is rendered offline; system fonts are used as fallback — this is expected |
