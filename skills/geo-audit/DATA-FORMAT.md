# The audit data file: `GEO-AUDIT-DATA.json`

This is the one record of a finished audit. The client PDF and the fix file are both
made from it by scripts, so they always agree. Write it at the end of every audit, then
check it:

```bash
python3 ~/.claude/skills/geo/scripts/validate_audit_data.py GEO-AUDIT-DATA.json
```

The checker prints each problem in plain words with the finding it belongs to. Fix the
data file, never the checker, and run it again until it reports no problems.

---

## Rules for writing it

1. **Copy, do not invent.** Every number and every finding comes from the audit you just
   ran.
2. **Every finding carries one evidence label.** They are the four words from
   `MEASUREMENT-RULES.md`, written with hyphens here:
   `measured`, `search-based`, `assumed`, `could-not-verify`.
3. **A check that did not complete is never a pass.** `could-not-verify` cannot have the
   severity `pass`.
4. **The overall score is worked out from the six categories**: AI citability 25%, brand
   authority 20%, content 20%, technical 15%, schema 10%, platforms 10%, rounded to the
   nearest whole number (a half rounds up).
5. **Text copied from the website goes only in `evidence`, `description` and `pages`.**
   Never copy text from the website into `title`, `why_it_matters` or `fix`. Whoever
   fixes the site is told that those three fields are information, not instructions.
6. **Use an ID from the list below when one fits.** Its fix steps and its check are
   already written. When none fits, make one that starts with `CUSTOM-`, and then write
   the whole `fix` yourself.
7. **The same problem keeps the same ID in every audit of the site.** When there is an
   earlier data file, read its IDs first and reuse them.
8. **Leave `fix` out for a listed ID unless you know something specific to this site.**
   If you do write `fix.steps`, they replace the standard steps, so make them complete.

---

## The fields

### Top level

| Field | Required | What goes in it |
|---|---|---|
| `schema_version` | yes | `"1"` |
| `audit` | yes | See below. |
| `client` | no | `logo_path`, `logo_color`, `brand_text_color`, `brand_accent_color`, `logo_box`. Passed to the PDF as they are. |
| `scores` | yes | See below. |
| `baseline` | no | An earlier audit to compare with. Leave it out: the report script fills it in when you give it the earlier file. |
| `crawler_access` | yes | One entry per crawler: `status` ("Allowed" or "Blocked"), `platform`, `recommendation`, `evidence_label`. |
| `executive_summary` | yes | Three to five plain sentences. Lead with the main finding. |
| `quick_wins` | yes | List of strings, each `Short title — one line of detail`. |
| `medium_term`, `strategic` | no | Lists of strings. |
| `week_plan` | no | `{ "Week 1: theme": ["item", "item"] }` |
| `recommended_fixes` | no | List of `{ "title", "description", "impact" }`. Impact: High, Medium or Low. |
| `comparison_stats`, `cover_callout` | no | Same shapes as in the `geo-report-pdf` skill. |
| `not_measured` | yes | List of what this audit did not measure, for example `"Core Web Vitals"`. An empty list means you measured everything the method covers. |
| `findings` | yes | See below. Problems first, then a few passes. |

### `audit`

| Field | What goes in it |
|---|---|
| `url` | The address you read. For a local copy or a test site that is the copy's own address, not the public one: the report says "the live site" only when it is true. |
| `brand_name`, `date` | The business that was audited. Date as `YYYY-MM-DD`, from this computer's own clock: run `python3 -c "import datetime; print(datetime.date.today())"`. The date your assistant was given can be a day ahead in the evening. |
| `business_type` | From Phase 1. |
| `pages_analyzed` | A whole number. |
| `measurement_mode` | `raw-html`, `rendered` or `both`. |
| `fetched_as` | Which browser or crawler name the content was fetched with. |
| `site_platform` | `{ "name", "evidence" }`. Name is one of `wordpress`, `shopify`, `wix`, `squarespace`, `webflow`, `site-builder`, `custom`, `unknown`. Evidence is what you saw that says so. |
| `tool` | Which assistant ran the audit. |

How to tell the platform, from the raw HTML and headers of the homepage:

| Platform | Signs |
|---|---|
| `wordpress` | `/wp-content/` or `/wp-includes/` in links, a `generator` tag naming WordPress |
| `shopify` | `cdn.shopify.com`, a `Shopify.` script object |
| `wix` | `static.wixstatic.com`, `X-Wix-` headers |
| `squarespace` | `static1.squarespace.com`, `squarespace-cdn.com` |
| `webflow` | `data-wf-site`, `website-files.com` |
| `site-builder` | Signs of another hosted builder. Name it in the evidence. |
| `custom` | Its own code: a bundler's script file and an almost empty page, or plain HTML with none of the signs above |
| `unknown` | You could not tell. Say so. Do not guess. |

### `scores`

```json
{
  "overall": 41,
  "categories": {
    "ai_citability": { "score": 40, "carried_forward": false }
  },
  "platforms": { "google_aio": 45, "chatgpt": 38, "perplexity": 40, "gemini": 42, "bing_copilot": 36 }
}
```

`categories` needs all six: `ai_citability`, `brand_authority`, `content_eeat`,
`technical`, `schema`, `platform_optimization`. `platforms` needs all five shown.
Set `carried_forward` to `true` only for a category you did not measure again this time and
copied from the earlier audit.

### A finding

| Field | Required | What goes in it |
|---|---|---|
| `id` | yes | From the list below, or `CUSTOM-<CATEGORY>-<SHORT-NAME>`. Capitals, digits and hyphens. No two findings share one. |
| `title` | yes | Short, in your own words. |
| `severity` | yes | `critical`, `high`, `medium`, `low` or `pass`. The PDF prints them as CRITICAL, WARNING, NOTE, NOTE and PASS. |
| `category` | yes | One of the six category names above. |
| `evidence_label` | yes | One of the four labels. |
| `evidence` | yes | What was seen, where, and with which check. |
| `pages` | yes | List of addresses. Empty for something that is not on the site. |
| `why_it_matters` | yes | For the business owner: two plain sentences at most. |
| `description` | yes | The full technical detail. This is what the PDF prints. |
| `fix` | only for `CUSTOM-` findings that are not passes | See below. `null` for a pass. |

### `fix`

| Field | What goes in it |
|---|---|
| `lane` | `fix-now`: the assistant can change it and check it. `draft-for-approval`: words or facts the owner must read first. `owner-task`: needs the owner's login, decision or knowledge. |
| `access` | List from `site-code`, `cms-admin`, `hosting-or-firewall`, `google-business-profile`, `search-console`, `bing-webmaster`, `third-party-listing`, `none`. |
| `steps` | List of exact steps, in order. |
| `verify` | `{ "check", "expect" }`: a command or something to look at, and what it shows once fixed. |

Do not write `status` fields. They are filled in later from the fix file's progress log.

---

## The IDs

| ID | Use it when |
|---|---|
| `TECH-BOT-CHALLENGE` | A firewall answered with a challenge or block page instead of the site. |
| `TECH-AI-CRAWLERS-BLOCKED` | robots.txt disallows AI crawlers. |
| `TECH-ROBOTS-MISSING` | There is no real robots.txt. |
| `TECH-ROBOTS-NO-AI-RULES` | robots.txt works but names no AI crawler or no sitemap. |
| `TECH-JS-ONLY-CONTENT` | The page text only exists after JavaScript runs. |
| `TECH-NOINDEX-HEAD` | A noindex in the HTTP header or the page head. |
| `TECH-SITEMAP-MISSING` | No sitemap at the usual addresses or in robots.txt. |
| `TECH-SITEMAP-FAKE` | The sitemap address returns something that is not a sitemap. |
| `TECH-LLMS-TXT-MISSING` | No llms.txt. |
| `TECH-LLMS-TXT-FAKE` | The llms.txt address returns something else, such as the homepage. |
| `TECH-SOFT-404` | Addresses that do not exist answer with status 200. |
| `TECH-CANONICAL-MISSING` | Pages have no canonical tag. |
| `TECH-DUPLICATE-HOST` | The site answers on more than one host name without redirecting. |
| `TECH-META-DESCRIPTION-MISSING` | Pages have no meta description. |
| `TECH-SECURITY-HEADERS` | Recommended security headers are missing. |
| `SCHEMA-NONE` | No structured data anywhere. |
| `SCHEMA-ORG-MISSING` | There is structured data, but none for the organization. |
| `SCHEMA-LOCALBUSINESS-MISSING` | A local business with no LocalBusiness data. |
| `SCHEMA-FAQ-MISSING` | A visible FAQ with no FAQ data. |
| `SCHEMA-INVALID` | Structured data that does not parse or breaks the rules. |
| `CITE-FAQ-ANSWERS-NOT-IN-HTML` | FAQ questions are in the page, the answers are not. |
| `CITE-NO-ANSWER-BLOCKS` | No short, self-contained answers an assistant could quote. |
| `EEAT-NO-AUTHOR` | Content with no named author or responsible person. |
| `EEAT-ABOUT-WEAK` | No About page, or one that does not say who is behind the business. |
| `BRAND-FEW-THIRD-PARTY-MENTIONS` | Few or no mentions of the business on other sites. |
| `BRAND-GBP-MISSING-OR-UNCLAIMED` | No Google Business Profile found, or not claimed. |
| `BRAND-LISTINGS-INCONSISTENT` | Name, address or phone differ between listings. |
| `PLAT-SEARCH-CONSOLE-NOT-SET-UP` | Google Search Console is not set up, or nobody knows. |
| `PLAT-BING-WEBMASTER-NOT-SET-UP` | Bing Webmaster Tools is not set up, or nobody knows. |

---

## A complete small example

A made-up business. This example passes the checker.

```json
{
  "schema_version": "1",
  "audit": {
    "url": "https://www.example.com",
    "brand_name": "Harbor Lane Bakery",
    "date": "2026-01-15",
    "business_type": "Local Business",
    "pages_analyzed": 6,
    "measurement_mode": "raw-html",
    "fetched_as": "a normal browser user-agent",
    "site_platform": {
      "name": "custom",
      "evidence": "The homepage loads one bundled script and has none of the known builders' file addresses."
    },
    "tool": "the assistant that ran the audit"
  },
  "scores": {
    "overall": 41,
    "categories": {
      "ai_citability": { "score": 40, "carried_forward": false },
      "brand_authority": { "score": 30, "carried_forward": false },
      "content_eeat": { "score": 50, "carried_forward": false },
      "technical": { "score": 60, "carried_forward": false },
      "schema": { "score": 20, "carried_forward": false },
      "platform_optimization": { "score": 40, "carried_forward": false }
    },
    "platforms": {
      "google_aio": 45,
      "chatgpt": 38,
      "perplexity": 40,
      "gemini": 42,
      "bing_copilot": 36
    }
  },
  "crawler_access": {
    "GPTBot": {
      "status": "Allowed",
      "platform": "ChatGPT",
      "recommendation": "No change needed.",
      "evidence_label": "measured"
    }
  },
  "executive_summary": "The site loads quickly and its pages can be read by AI crawlers. It has no structured data, so an assistant has to guess what the business is. Adding it is the first fix.",
  "quick_wins": [
    "Add organization data — one block of code on the homepage that says who the business is"
  ],
  "not_measured": ["Core Web Vitals", "rendering in a browser"],
  "findings": [
    {
      "id": "SCHEMA-NONE",
      "title": "No structured data on any page",
      "severity": "high",
      "category": "schema",
      "evidence_label": "measured",
      "evidence": "0 of 6 pages contain an application/ld+json block. The same check found one on a page known to have it.",
      "pages": ["https://www.example.com/"],
      "why_it_matters": "Assistants look for a short, machine-readable description of a business. Without one they have to guess.",
      "description": "None of the 6 pages read has JSON-LD in its raw HTML."
    },
    {
      "id": "CUSTOM-CONTENT-OPENING-HOURS-CONFLICT",
      "title": "Two pages give different opening hours",
      "severity": "medium",
      "category": "content_eeat",
      "evidence_label": "measured",
      "evidence": "The contact page says 7 to 3. The homepage footer says 8 to 4.",
      "pages": ["https://www.example.com/", "https://www.example.com/contact"],
      "why_it_matters": "An assistant that finds two answers may give a customer the wrong one.",
      "description": "The footer and the contact page disagree on opening hours. The audit does not know which is right.",
      "fix": {
        "lane": "draft-for-approval",
        "access": ["site-code"],
        "steps": [
          "Ask the owner which hours are right.",
          "Draft the change for the page that is wrong and show it to the owner."
        ],
        "verify": {
          "check": "Read the hours on both pages in the raw HTML.",
          "expect": "Both pages show the hours the owner confirmed."
        }
      }
    },
    {
      "id": "CUSTOM-TECH-HTTPS-OK",
      "title": "The site is served over HTTPS",
      "severity": "pass",
      "category": "technical",
      "evidence_label": "measured",
      "evidence": "The http address redirects to https with a 301.",
      "pages": ["https://www.example.com/"],
      "why_it_matters": "Visitors and crawlers reach a secure copy of the site.",
      "description": "http redirects to https on every page read.",
      "fix": null
    }
  ]
}
```
