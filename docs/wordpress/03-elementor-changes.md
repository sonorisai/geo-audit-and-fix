# 03. Change a page built with Elementor

> **Not yet tested:** the templates in this folder have not been run on a live site. Try every template and step on a test or staging site first.

Goal: make one change on a page built with Elementor (for example turning a second `<h1>` heading into an `<h2>`), and prove it is live for both a visitor and a crawler.

The lesson: **a successful save is not proof the change is live.** A change can be written correctly, the site's API can reply `200`, and the page can still show the old version, because Elementor keeps its own copy of the finished page.

## 1. Measure before you change anything

1. Fetch the live page with a cache-buster (`?cb=` plus a new number) and count the thing you are about to fix. For example: "2 `<h1>` headings on this page."
2. Run the same count on a page that is known to be fine. For example: "1 `<h1>` on the home page." *Why:* this is the positive control. It proves your count works, so a later "fixed" result means something.
3. Write both numbers down with the date.

## 2. Make the change

**Option A: in the Elementor editor (recommended for most people).** Open the page with Elementor, select the element, change the setting (for a heading, its HTML tag), and update the page. Get the owner's yes first if a visitor could notice the change.

**Option B: through the API (only if your assistant is doing it and guide 01's test passed).** Elementor stores a page's layout as one large block of JSON data attached to the page, in a field named `_elementor_data`. (Not verified: whether your site exposes that field to the API. It depends on the site's setup. Read the page through the API with your login and check that the field is present before relying on it.) If you go this way:

1. **Save a snapshot** of the data before any change, to a file you keep.
2. **Check the starting state** and stop if it is not what you expect (for example: "the heading element exists and its tag is `h1`").
3. **Change one setting** in the parsed data, not with find-and-replace on the raw text.
4. **Prove the structure survived** (see "What counts as proof" below) before and after writing.

## 3. Clear the right caches

There can be three layers, and each can serve an old page:

1. **Elementor's own cache.** This is often the layer that matters after an API edit.
   - **By hand:** in the admin area, open Elementor's tools screen and use its option to regenerate or clear its generated files and data. (Not verified: the exact menu name and button label on your Elementor version. Look under **Elementor**, then **Tools**, and confirm on your screen.)
   - **Through the API:** some Elementor versions accept `DELETE /wp-json/elementor/v1/cache` from a logged-in administrator. **Not verified on every Elementor version.** If the call returns an error or a `404`, use the by-hand route instead, and check the result on the live page either way.
2. **A caching plugin**, if one is actually active. One that is installed but inactive does nothing when purged.
3. **The CDN or host cache** in front of the site.

To find which layer is serving the old page, work in this order:

1. Fetch with a cache-buster. If the reply's headers say the CDN did not serve it from its cache, the **CDN is not the cause**.
2. Compare the stored data with the snapshot. If the change is there, **the write did not fail**.
3. Save the page again. If nothing changes, ordinary save hooks are not enough.
4. Clear Elementor's cache, then fetch again with a new cache-buster.

## 4. Verify the way a visitor and a crawler each see it

1. **Visitor:** a private or incognito window, the page source, and a search for the thing you changed.
2. **Crawler:** your assistant fetches the raw HTML with a fresh cache-buster and runs the same count as step 1. Some fetch tools also run the page's JavaScript; say which one you used (raw HTML or rendered page).
3. **Every other page:** re-run the count on all the pages you counted before. Nothing else should have moved.

## What counts as proof

- **Proof:** the live HTML, fetched fresh after the cache clear, shows the new count (for example "1 `<h1>`"), the control page still shows its old count, and the other pages are unchanged.
- **Not proof:** a `200` reply, a "page updated" message, or reading the data back from the API.

For an API edit, also prove the structure of the layout data survived:

- Parse the data before and after, and compare the **elements**, not the text. The check is: the same number of elements before and after, none lost, none added, and exactly one setting changed (for example one heading's tag from `h1` to `h2`).
- Make the script stop with an error if the element count changes.
- **Do not use a text search over the data as proof.** Re-saving the data can change its spacing (for example adding spaces between the JSON parts) while the content stays the same, so a search pattern that assumes a particular spacing can report "not found" on data that is fine. Only a structural comparison of the parsed data is trustworthy.
- Before replacing a value (for example an email address), scan the page for **other** values of the same kind, so you do not overwrite something unrelated.

## Undo

- **Editor change:** use Elementor's revision history for the page, or change the setting back. (Not verified: where the revision history sits on your version. Confirm on your screen.)
- **API change:** write the snapshot back to the same field, clear Elementor's cache, then repeat the checks in step 4.

Keep snapshots somewhere permanent. A scratch folder that is wiped at the end of a session is not a backup.
