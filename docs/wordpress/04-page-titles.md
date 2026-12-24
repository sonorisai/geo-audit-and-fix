# 04. Page titles: find a doubled brand name and fix it

> **Not yet tested:** the templates in this folder have not been run on a live site. Try every template and step on a test or staging site first.

Goal: find pages whose `<title>` shows the brand name twice, report the count honestly, and fix each page without breaking the others.

The title is the line a search result shows, and the name an AI engine tends to quote when it cites a page. A title that spends its first 60 characters on the brand twice gets cut off before the useful part.

## How the doubling happens

SEO plugins build each page's title from a **template**. A common template takes the page's own title and adds a separator and the site name at the end. (In Yoast SEO, for example, that ending is written `%%sep%% %%sitename%%`.)

If someone also typed the brand into the page's own SEO title, the result is:

`Contact Example Co | Book a visit - Example Co`

The page's own part contains the brand once, and the template adds it a second time.

## 1. Measure, with a denominator

1. Have your assistant fetch every page in the sitemap (raw HTML, cache-buster on) and pull out the text inside `<title>`.
2. For each page record: the title, its length in characters, and how many times the brand appears.
3. **Positive control:** pick one page whose title has the brand exactly once and confirm the count reads `1` for it. *Why:* it proves the counting works, so the `2`s are real.
4. State the result with its denominator, in this form: **"N of M pages show the brand twice; K of M titles are over 60 characters (measured, raw HTML, date)."** Never "most pages" and never a bare number.

Also note which pages have the brand **only** from the template (once, at the end). You will need that list in step 3.

## 2. Work out which part is the template

Compare each title with the per-page SEO title stored for it.

- If the ending (for example ` - Example Co`) appears on every page, including pages whose own SEO title does not contain it, that ending comes from the **template**.
- If the brand also appears in the middle of the title, that part was typed into the **page's own SEO title**.

The tempting shortcut is "remove the ending from the global template". Check first: some pages may get their only mention of the brand from that template ending, and changing the template would remove the brand from those pages entirely.

## 3. Fix the page, leave the template alone

For each doubled page, edit the **page's own SEO title** and take the brand out of it. The template then adds the brand once, at the end, as it does for every other page.

- Example: `Contact Example Co | Book a visit` becomes `Contact Us | Book a visit`. The finished title reads `Contact Us | Book a visit - Example Co`.
- Aim for under 60 characters for the finished title, including the template's ending.
- Get the owner's yes on the new wording. Titles are visible in search results.

Where to edit it: in most SEO plugins the per-page title is in the plugin's box on the page's edit screen. (Not verified: the exact location on your plugin and version. Confirm on your screen.) Some SEO plugins offer no API route for writing the per-page title, so plan for doing these edits in the admin screens unless you have confirmed an API route on your site.

Change the global template only if you have checked every page's title with the new template, and none loses its only brand mention.

## 4. Verify

1. Purge the caches (see guide 02, step 7).
2. Re-run the step 1 measurement on **every** page, not only the ones you edited.
3. Report it the same way, with the before and after: "0 of M pages show the brand twice (was N of M); every page still shows the brand at least once (measured, raw HTML, date)."

## Undo

Put the old per-page title back. Keep a list of the old titles from step 1 so you can.
