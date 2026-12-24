# 02. Deploy a code snippet safely

> **Not yet tested:** the templates in this folder have not been run on a live site. Try every template and step on a test or staging site first.

Goal: add a small piece of PHP to the site (for example one of the templates in `snippets/`), prove it is live, and know how to take it out again.

This routine assumes the site uses a code-snippets plugin: a plugin that stores small pieces of PHP in the database and runs them, so you never edit theme files. The labels below are written for the plugin called Code Snippets. Other snippet plugins, and other versions, use different labels. (Not verified: the exact labels on your version. Confirm them on your screen.)

## Before you start

- Read `snippets/README.md`, especially the part about a PHP error taking a site down.
- Fill every `{{PLACEHOLDER}}` in the template. The templates refuse to output anything while a placeholder is left, so a missed one shows up as "nothing appeared", not as a broken page.
- Get the owner's yes for anything a visitor can see (for example the FAQ content template).
- Try it on a staging copy of the site first.

## Deploy: numbered steps

1. **Open the snippets screen.** In the admin area: **Snippets**, then **Add New**.
2. **Name it so you can find it later.** Use one prefix for every snippet in this project, for example `GEO - Business schema`. *Why:* later you will need to find and check all of them in one search.
3. **Leave the first line alone.** The code box may already contain `<?php` on line 1, locked. If your code also starts with `<?php`, remove it from what you paste and paste from line 2 onwards. *Why:* the plugin supplies that line itself and blocks you from deleting it; a second one breaks the snippet.
4. **Leave the settings at their defaults** unless the template header says otherwise: type **PHP**, location **Run everywhere**, priority **10**. *Why:* the templates decide for themselves which pages they act on.
5. **Click Save and Activate.**
6. **Check it is still active.** Go back to the full list of snippets and look at its on/off switch. *Why:* a snippets plugin can switch a snippet off by itself after a PHP error on activation, and may not show a message. "I activated it" can be true and the snippet still be off.
7. **Purge every cache layer.** This usually means the CDN or host cache, and any caching plugin. Some hosts add their own purge button to WordPress. *Why:* without a purge, the database has the change but the cache keeps serving the old page. The symptom is "I activated it but I don't see it."
   - Watch for a caching plugin that is **installed but inactive**. Its purge button does nothing, because the plugin is not actually caching; the real cache may be a CDN in front of the site.
   - A purge button inside WordPress may only clear what its plugin tells the CDN to clear. Step 9 covers that.
8. **Check like a visitor.** Open the page in a private or incognito window, view the page source (Ctrl+U on Windows, Option+Cmd+U in Chrome on a Mac), and search it (Ctrl+F or Cmd+F) for the **output signature** given in the template's header. *Why:* PHP function names never appear in a page. Searching the source for `geoaf_` finds nothing even when the snippet works perfectly. You can only see what the code prints.
9. **Check like a crawler.** Have your assistant fetch the page with a cache-buster on the end, such as `https://example.com/page/?cb=1234` (a new number each time), and search the raw HTML for the same signature. *Why:* the extra `?cb=` makes most CDNs fetch a fresh copy from the site instead of serving a stored one, so external fetches do not keep getting old HTML after a WordPress-side purge. If the fetch gets a firewall page instead of the site, that check is *could not verify*, not a fail; see guide 01.
10. **Run a negative check.** Open a page the snippet should **not** touch and confirm the signature is absent there. *Why:* it proves the snippet is scoped correctly, and that your search would have noticed a difference.
11. **Write it down.** Snippet name, date, pages checked, signature found, and the evidence word: "measured, page source, private window and cache-busted fetch".

## If it did not work

Work through these in order:

1. Is the snippet still switched on? (Step 6.)
2. Did you purge, and did you check with a fresh cache-buster number? (Steps 7 and 9.)
3. Is a placeholder left? The templates print an HTML comment starting `geoaf:` in the page source when they skip themselves for that reason. Search the source for `geoaf:`.
4. Does another plugin already output the same thing? (For example an SEO plugin that already prints business schema.) Two copies can conflict; decide which one stays.

**A snippet that runs is not a snippet that works.** A snippet can be deployed, reported as active, and change nothing in the page. Count a fix, and any score improvement you expect from it, only after you have seen its effect in the live HTML.

## Undo

1. **Snippets**, then the list of all snippets.
2. Switch the snippet **off** (deactivate). Do not delete it yet.
3. Purge every cache layer again.
4. Re-check the page source with a fresh cache-buster. The signature should now be gone.
5. Delete the snippet only once you are sure you will not want it back.

If the site shows an error and you cannot reach the admin screens, see "A PHP error can take the site down" in `snippets/README.md`.

## Small things that cost time

- **Apostrophes in PHP text.** Inside single quotes, write an apostrophe as `\'` (for example `'We\'re open'`), or the snippet will fail. The templates' header comments repeat this.
- **Page targeting.** To act on one page, the templates use the page's address name (its slug, the last part of the URL), not its title or number. *Why:* a slug survives a page being renamed.
- **JSON-LD formatting.** The templates print schema with `wp_json_encode` and the flags `JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_HEX_TAG`. The first two keep web addresses and special characters (dashes, accented letters) readable. `JSON_HEX_TAG` writes `<` and `>` as `\u003C` and `\u003E`, so text such as `</script>` inside an answer cannot end the script block early.
