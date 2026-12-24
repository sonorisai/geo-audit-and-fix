# GEO Audit Measurement Rules

> **Why this file exists.** An audit is only worth what its measurements are worth. Each rule below closes one way an audit can report something with confidence and still be wrong: a bot-challenge page scored as the site, a "missing" tag that was really present, a month-over-month change hidden by the wrong baseline.
> **The one idea behind every rule:** a missing or unverified result is never reported as a pass, and never reported as a failure of the site either. "Could not verify" is a valid finding, and often the most honest one.
> **Who must follow it:** the person running the audit, the orchestrating skill, and every helper agent. When a rule here and an older instruction elsewhere disagree, this file wins.
> **How to use it:** read it once before the first audit; then apply the section that matches the stage you are in.
> **The fastest test of any finding:** could you show the reader the exact page, header, or count that proves it?

---

## The four evidence words

Every finding, every score input, and every claim in a report carries exactly one of these labels.

| Word | Meaning | Example |
|---|---|---|
| **measured** | Seen directly on the live site during this run. | "The homepage `<head>` has no meta description (measured, rendered DOM, this run)." |
| **search-based** | Inferred from search results. A search that found nothing is **not** proof that the thing does not exist. | "No third-party review profile appeared in the first page of results (search-based)." |
| **assumed** | Taken from context, an earlier report, or a reasonable default, and not checked this run. | "Hosting is on a CDN (assumed from the `Server` header; not confirmed)." |
| **could not verify** | The check was attempted and could not be completed. Say why. | "Indexing status: could not verify; the site served a bot-challenge to every fetch." |

A finding with no label is treated as **assumed**. A score built only from assumed or could-not-verify inputs must say so next to the score.

---

## Before you score anything

### Rule 1. Confirm you reached the real site
Before scoring any page, prove the fetch returned the real website and not a bot-protection challenge page. A challenge page looks like a broken site: no content, no schema, and a `noindex`.

**How to apply it.** Treat the fetch as a challenge if you see any of these:
- HTTP status **403** or **503** on a page that should be public;
- a `cf-mitigated: challenge` response header (or a similar header from another firewall);
- body text such as **"Just a moment"**, "Checking your browser", `challenge-platform`, or `cf_chl`;
- a very small body (a few KB, a handful of words) for a page that should be full;
- a bare `<meta name="robots" content="noindex,nofollow">` with almost nothing else on the page.

If challenged, do not score that page. Apply Rule 2. If every attempt is challenged, report the page as **could not verify** and say the site sits behind bot protection.

**Why it matters.** A challenge page scored as the site makes a healthy site look broken, and the error repeats on every run until someone checks, so a wrong score can persist for a long time without anyone noticing.

### Rule 2. Try other crawler identities, and record the trail
Detecting a challenge is not enough; you must try to get past it honestly, then say how you got the page you scored.

**How to apply it.** Re-fetch in this order until one returns real HTML (a real `<title>`, real body text): a normal browser user-agent, then an AI crawler user-agent such as `ClaudeBot`, then another such as `PerplexityBot`. Write down each attempt and its result (status, size, challenged yes/no). If all are challenged, stop and report **could not measure** for that page. Never fall back to scoring the challenge page.

**Why it matters.** A collector that detects the challenge but still keeps the challenge page as its measurement shows the warning and ships the wrong score anyway.

### Rule 3. Verify with a different identity that was itself let through
When you confirm a page with a second fetch, the second fetch must use a different user-agent from the first, and it must itself have reached the real site.

**How to apply it.** Before comparing two fetches, apply Rule 1 to the second one too. If the second fetch was challenged, the comparison is void; say **could not verify**.

**Why it matters.** If the second fetch is challenged as well, the check compares one challenge page with another and calls the result confirmed.

### Rule 4. State the measurement mode
Raw server HTML and the browser-rendered page can give very different results. Every report must say which one each finding came from.

**How to apply it.** Label findings **raw HTML** (what a crawler that runs no JavaScript sees) or **rendered DOM** (after JavaScript runs). Put one line in the report's method section stating the mode used for each category. Some fetch tools report raw-HTML values (for example a robots meta) even when they also render the page; check which one your tool returns.

**Why it matters.** The same site can score very differently in the two modes, and without the label nobody can tell which number a report means.

---

## While you measure

### Rule 5. Score a `noindex` only when it is in the HTTP header or `<head>`
The robots meta tag is meant to sit in the page `<head>`. A `noindex` can also turn up in the page body, for example one that a third-party embed (a chat widget, a booking or form embed) injects at runtime.

**How to apply it.** Note where each robots directive sits: HTTP header (`X-Robots-Tag`), `<head>`, or `<body>`. Where it sits is a measured fact; report it. Score only header and `<head>` directives. Report a body-level one as a low-priority note, labelled "effect on indexing not verified", then apply Rule 6. What a search engine does with a `noindex` outside the `<head>` is not established by this audit: before making any claim about indexing, either way, confirm it in the search engine's own console (for example the URL Inspection tool in Google Search Console).

**Why it matters.** Scoring a body-level tag as a full block can report a site as de-indexed when it is not; claiming the tag is harmless without checking can be just as wrong.

### Rule 6. Check what is really indexed before any indexing penalty
What a single fetch shows is not what search engines have indexed.

**How to apply it.** Before applying any indexing penalty, check reality: Search Console URL Inspection (measured, if you have access), or failing that a `site:example.com` search (search-based, and weaker). If the pages are indexed, apply no indexing penalty, and report the tag you found and where it sits. Do not state why the search engine indexed the page anyway unless its console says so.

**Why it matters.** A site can be fully indexed while every fetch shows a `noindex` (for example a challenge page's tag), and an audit that skips this check reports a block that does not exist.

### Rule 7. A spoofed user-agent cannot prove a real crawler is blocked
Firewalls identify real crawlers by IP address and reverse DNS, not by the user-agent string. A probe that only pretends to be a crawler will often be challenged even when the real crawler is let in.

**How to apply it.** Report exactly what you saw: "challenged on a spoofed-user-agent probe". Do not write "GPTBot is blocked" (or any named crawler) on that evidence. Send the reader to the firewall dashboard (Rule 8) for the definitive answer. A `Disallow` in robots.txt is different: that is a measured block of that crawler's permission.

**Why it matters.** A spoofed probe can be refused while the real crawler is let in, so a "blocked" finding on that evidence can be simply false.

### Rule 8. Settle crawler access in the firewall dashboard
The owner's firewall or CDN dashboard is the only place that shows whether real AI crawlers are allowed. Give the reader that short check instead of an unprovable claim.

**How to apply it.** In the recommendation, tell the site owner to open their firewall or CDN bot settings and check: (1) whether verified bots and AI crawlers are allowed or challenged; (2) that AI *retrieval* crawlers (the ones that fetch pages to answer a user's question) are allowed, even if they choose to block AI *training* crawlers; (3) that `facebookexternalhit` is allowed if they want link previews. For robots.txt content injected by the CDN itself, see the managed robots.txt step in `geo-crawlers` (`~/.claude/skills/geo-crawlers/SKILL.md`); do not repeat it here.

**Why it matters.** Without it, a report either guesses at crawler blocking or leaves it out, and the owner has no way to settle the question.

### Rule 9. No "missing" finding without a positive control
A finding that something is absent ("0 of N pages have a meta description") is really a claim that your detector works. Prove it first.

**How to apply it.**
- Before any "0 of N", "missing" or "not present" finding, run the same detector on a page you know has the thing. If it does not find it there, the detector is broken: fix it, and do not report the absence.
- Parse HTML attributes with a parser; never assume attributes appear in a particular order.
- Write any re-check differently from the original check, so the two do not share the same mistake.
- Before searching for a phrase in extracted PDF or page text, collapse line breaks and repeated spaces.

**Why it matters.** A broken detector reports "missing" on every page, and the result looks like a serious finding. For example, a pattern that expects `name=` before `content=` misses every meta tag written the other way round.

### Rule 10. Empty `alt` text is often correct; name the images and the denominator
Decorative images should have an empty `alt=""`. Counting them as failures inflates the problem.

**How to apply it.** Separate decorative images (empty `alt` is correct) from content images with no `alt` attribute at all. Before prescribing work, list the specific images that need text. Always state the denominator, in the form "N of M content images have no alt attribute (measured, raw HTML)", not "alt-text gap".

**Why it matters.** Without the split and the denominator, the gap looks far larger than it is and the work prescribed is out of proportion.

### Rule 11. Search-result order is not a ranking
The order in which a search API returns results is not a search engine's ranking for a real user.

**How to apply it.** Never write "ranks #1 for ..." from a search API's ordering. A ranking claim needs a real search-engine results check, labelled with date, location and device, or Search Console position data. Otherwise say "appeared in the results" (search-based).

**Why it matters.** A ranking taken from search-API order can be contradicted by the first manual check.

---

## When you compare one month with another

### Rule 12. The baseline is the prior period, not the prior run
A progress report compares this period with the end of the previous period. Comparing with whatever ran last week hides the real change.

**How to apply it.** Use the last completed audit of the previous reporting period (for a monthly report: the previous month's end-of-month audit) as the baseline. Label it by the period alone, for example "baseline: March". If no audit exists for the previous period, say so and do not show a delta.

**Why it matters.** Two runs a few days apart can show no change while the real month-over-month change is large.

### Rule 13. Say what was carried forward
If a dimension was not re-measured this run, its score is carried from an earlier run, and the report must say so.

**How to apply it.** Next to any carried score write "carried from <period>, not re-measured". A run that re-measured only some categories is a partial run; say which.

**Why it matters.** Some scores (off-site ones, for example) need a separate sweep; without the label, a partial run looks like a complete fresh audit.

### Rule 14. A score that moved because the method was fixed is a correction, not progress
When a score changes because the measurement was fixed, report it as a correction, not as improvement the site earned.

**How to apply it.** Write "correction: earlier scores were affected by <cause>; this change is not site work." Where possible, restate the earlier figure on the corrected method so the trend stays honest.

**Why it matters.** A jump caused by a measurement error disappearing is easy to present as a win the owner did not earn.

---

## When you write the report

### Rule 15. Recompute the composite score; warn, do not rewrite
The composite GEO score is a weighted average (25 / 20 / 20 / 15 / 10 / 10; see `geo-audit`). Recompute it from the category scores before the report goes out.

**How to apply it.** Recalculate from the category scores. If your result differs from the headline score by more than rounding, stop and show a clear warning. Do not silently replace the number; the mismatch is the defect to explain.

**Why it matters.** If the method text and the arithmetic are never cross-checked, a wrong headline score can go out unnoticed.

### Rule 16. Name what was not measured; never cite a standard you did not apply
Do not list a standard or metric as part of the method unless this run actually measured it.

**How to apply it.** Add a short **Scope** paragraph: what was measured, how, and what was **not** measured (for example "Core Web Vitals field data was not measured; speed notes are estimates (assumed)"). Estimates of a metric are labelled assumed, never presented as the metric.

**Why it matters.** Citing a standard the run never measured tells the reader something was checked that was not.

### Rule 17. Sign the work instead of hedging it, but only with true words
A footer like "results should be validated with platform-specific testing" undermines a report that was in fact checked. Replace it with a plain statement of what was done.

**How to apply it.** If, and only if, every finding was measured directly against the live site, use: "Every finding in this report was measured directly against the live site on <date>. The method is set out in the Methodology section so any finding can be checked independently." If some findings are search-based or assumed, say that instead, in the same plain tone. Put the scope caveat once, in the method section.

**Why it matters.** A boilerplate disclaimer tells the reader the report may not be reliable, and can itself be false about how the work was done.

### Rule 18. Never claim a method the run did not use
Every description of the method, in the report or in a covering email, must match what the run actually did.

**How to apply it.** Before sending, read the method sentences against the run log: fetch tool, user-agent, raw or rendered, logged-in or not, dates. Change the sentence, not the facts.

**Why it matters.** A method sentence written from memory (for example "used site credentials" when the run used a crawler user-agent) misstates how the evidence was gathered.

---

## When you recommend a fix

### Rule 19. Check the source of truth before "fixing" business data
An audit that finds a mismatch in business details does not know which side is right.

**How to apply it.** Before recommending a change to business details (hours, name, address, phone, services), compare against the owner's own source of truth (the owner, signage, official records). State which value is correct and how you know. If you cannot tell, say **could not verify** and ask.

**Why it matters.** A mismatch only shows that two sources disagree. Recommending a change without checking can "fix" a value that was right and leave the wrong one in place.

### Rule 20. When the checker is wrong, fix the checker, not the site
If a finding turns out to be a false positive, the defect is in the audit.

**How to apply it.** Re-check a surprising finding on the live page before prescribing work. If the site is fine, withdraw the finding, record why, and fix or flag the check that produced it so it does not recur.

**Why it matters.** Otherwise the owner is sent to fix something that is already correct, and the same false finding returns on the next run.

### Rule 21. "Confirmed correct, leave alone" needs its own re-check
A mark that says something was checked and is fine is a claim like any other, and it goes stale.

**How to apply it.** Give every "confirmed correct" mark a date and an evidence label. Re-check it each cycle before relying on it; a mark older than the current period counts as assumed.

**Why it matters.** Listings and profiles change outside the audit's view, so an item marked clean can be wrong by the next cycle.

---

## Rule index

| Rule | Short name | Mainly governs |
|---|---|---|
| 1 | Confirm you reached the real site | geo-technical skill and agent; every agent that fetches |
| 2 | Try other crawler identities, record the trail | geo-technical skill and agent |
| 3 | Verify with a different, unchallenged identity | geo-technical agent |
| 4 | State the measurement mode | all agents; geo-audit report |
| 5 | Score `noindex` only in the header or `<head>`; report where it sits | geo-technical skill and agent |
| 6 | Check real indexing before any indexing penalty | geo-technical skill and agent |
| 7 | Spoofed user-agent cannot prove a block | geo-technical, geo-ai-visibility, geo-crawlers |
| 8 | Settle crawler access in the firewall dashboard | geo-ai-visibility agent, geo-crawlers |
| 9 | No "missing" finding without a positive control | all agents, especially geo-schema and geo-content |
| 10 | Empty `alt` is often correct; state the denominator | geo-content, geo-technical |
| 11 | Search-result order is not a ranking | geo-platform-analysis, geo-ai-visibility |
| 12 | Baseline is the prior period | geo-compare |
| 13 | Say what was carried forward | geo-compare, geo-audit report |
| 14 | Method fix = correction, not progress | geo-compare, geo-audit report |
| 15 | Recompute the composite; warn, do not rewrite | geo-audit, geo-report |
| 16 | Name what was not measured | geo-audit report, geo-technical |
| 17 | Sign the work with true words | geo-audit report, geo-report |
| 18 | Never claim a method the run did not use | geo-audit report, covering emails |
| 19 | Check the source of truth before fixing business data | geo-audit action plan, geo-schema |
| 20 | Fix the checker, not the site | all agents; geo-audit action plan |
| 21 | Re-check "confirmed correct" marks | geo-compare, geo-audit action plan |
