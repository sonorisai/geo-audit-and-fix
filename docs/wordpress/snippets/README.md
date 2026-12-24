# Snippet templates

> **Not yet tested:** these templates have not been run on a live site. Try every template on a test or staging site first.

Four blank PHP templates for a code-snippets plugin on WordPress. Fill the placeholders, then deploy with the routine in `../02-deploy-a-code-snippet-safely.md`.

## The list

| File | What it adds | Visible to visitors? | Output signature to search for |
|---|---|---|---|
| `01-business-and-person-schema.php` | Business + key person schema (JSON-LD) in the `<head>` of every page. | No | `/#organization` with your site address |
| `02-faq-schema.php` | FAQ schema in the `<head>` of pages that already show questions and answers. | No | `"@type": "FAQPage"` and your first question |
| `03-faq-content-with-schema.php` | A visible FAQ section plus matching FAQ schema (near the end of the page) on pages that have none. The schema appears only when the section did. | **Yes** | `geoaf-faq-section` and `"@type": "FAQPage"` |
| `04-llms-txt-route.php` | Serves a plain-text `/llms.txt` summary of the site. | Only at that address | Plain text starting `# ` and your business name at `/llms.txt` |

Deploy `01` first: `02` and `03` link their FAQ schema to the business through the id `{{SITE_URL}}/#organization`, which `01` creates.

## Rules for filling them

- **Never fill a credential, licence number, review, rating or award** unless the business owner has confirmed it is true and current. Never publish a licence, registration or credential number unless the owner has confirmed it against the issuing body's public record, matching on the licence type, not the number alone. The templates deliberately have no slot for one.
- **Facts come from the business, not from the audit.** An audit can only show that two sources disagree, not which one is right. Check hours, phone and address against the business's own sign, listings and visible website before you fill them.
- **Delete a line rather than guess.** Optional parts (opening hours, and how the person relates to the business) are left out of the schema when you leave them unfilled.
- **Apostrophes:** inside single quotes, write `\'` (for example `'We\'re open'`).
- **Safety catch:** every template checks for a leftover `{{`. If a required placeholder is left, it outputs nothing except, in most cases, an HTML comment beginning `geoaf:` in the page source. In `01`, an optional block left unfilled is dropped and a `geoaf:` comment says which. `04` simply does nothing, so `/llms.txt` behaves as before. No `{{...}}` text is ever printed into the page.
- **Function names** all start with `geoaf_`, so they will not clash with other code. Do not deploy the same template twice: two snippets defining the same function name cause a PHP error.
- **Schema text is encoded safely.** Every JSON-LD block is printed with `JSON_HEX_TAG`, so a `<` or `>` in your text (for example `</script>` inside an answer) cannot break out of the script block.

## Placeholders

| Placeholder | Used in | What to put |
|---|---|---|
| `{{SITE_URL}}` | 01, 02, 03, 04 | Home page address with no trailing slash, e.g. `https://example.com` |
| `{{BUSINESS_TYPE}}` | 01 | A schema.org type: `LocalBusiness`, or a more specific subtype that fits |
| `{{BUSINESS_NAME}}` | 01, 04 | The public brand name, exactly as on the site and listings |
| `{{BUSINESS_DESCRIPTION}}` | 01 | One or two plain sentences: what, for whom, where |
| `{{LOGO_URL}}` | 01 | Full address of the logo image |
| `{{PHONE_E164}}` | 01 | Phone in international form: `+`, the country code, then the number, no spaces |
| `{{CONTACT_EMAIL}}` | 01, 04 | The public contact email shown on the site |
| `{{STREET_ADDRESS}}` | 01 | Street line of the public address |
| `{{CITY}}` | 01 | Town or city |
| `{{REGION}}` | 01 | State, county or region |
| `{{POSTAL_CODE}}` | 01 | Postal or ZIP code |
| `{{COUNTRY_CODE}}` | 01 | Two-letter country code, e.g. `US` |
| `{{OPENING_DAYS_1}}` | 01 | Optional. Days these hours apply to, in English, separated by commas, e.g. `Monday, Tuesday`. Left unfilled, or with a day name it does not recognise, the hours block is left out |
| `{{OPENS_1}}`, `{{CLOSES_1}}` | 01 | Optional. Opening and closing time, 24-hour form, e.g. `09:00`, `17:00`. Copy the hours block (numbered `_2`) for other hours |
| `{{AREA_SERVED_1}}` | 01 | A town or area served; copy the line for more |
| `{{SAME_AS_URL_1}}` | 01 | An official profile of the business on another site; copy or delete |
| `{{PERSON_SLUG}}` | 01 | Short lower-case id for the person, e.g. `jane-doe` |
| `{{PERSON_NAME}}` | 01 | The person's full name as shown on the site |
| `{{PERSON_JOB_TITLE}}` | 01 | e.g. `Owner` |
| `{{PERSON_DESCRIPTION}}` | 01 | One sentence, facts only |
| `{{PERSON_PAGE_URL}}` | 01 | The site's page about this person |
| `{{PERSON_IMAGE_URL}}` | 01 | A photo of this person on the site |
| `{{PERSON_SAME_AS_URL_1}}` | 01 | An official profile of the person on another site; copy or delete |
| `{{PERSON_IS_FOUNDER}}` | 01 | Optional. `yes` only if the owner confirms this person founded the business. Anything else leaves the founder link out |
| `{{PERSON_WORKS_FOR_BUSINESS}}` | 01 | Optional. `yes` only if the owner confirms this person works for the business. Anything else leaves the link out |
| `{{PAGE_SLUG_1}}` | 02, 03 | The page's slug (last part of its address). In `02` only, `__front_page__` means the home page |
| `{{PAGE_URL_1}}` | 02, 03, 04 | The page's full address, with trailing slash |
| `{{QUESTION_1}}`, `{{ANSWER_1}}` | 02, 03 | In `02`: copied word for word from the visible page. In `03`: new text the owner has approved |
| `{{ONE_SENTENCE_DESCRIPTION}}` | 04 | What the business does, for whom, where |
| `{{SERVICE_NAME_1}}`, `{{SERVICE_URL_1}}`, `{{SERVICE_SUMMARY_1}}` | 04 | One line per service: name, page address, short summary |
| `{{PAGE_TITLE_1}}` | 04 | Title of a key page (about, contact); used with `{{PAGE_URL_1}}` |
| `{{PHONE_DISPLAY}}` | 04 | Phone written the way people write it locally |
| `{{LAST_UPDATED}}` | 04 | The date you last checked the text, `YYYY-MM-DD` |

The `_1` placeholders are the first of a list. Copy the line or block for a second item and number it `_2`, or replace the placeholders directly; the numbers only help you keep track.

The schema fields follow the toolkit's own examples in `schema/local-business.json` and `schema/organization.json`; look there for more optional fields. The `/llms.txt` layout follows `scripts/llmstxt_generator.py`.

## A PHP error can take the site down

A snippet is real code that runs on every page load. One typo (a missing quote, a missing `;`, an unescaped apostrophe) can produce a PHP error that breaks pages, or shows a blank screen, possibly including the admin screens.

Two things to know:

- A snippets plugin can switch a snippet off by itself after a PHP error on activation, sometimes without any message. Always check the snippet is still on after saving, and check the live page.
- Not verified: how to recover with your snippets plugin if the admin screens themselves stop working. Look it up in that plugin's own documentation before you start.

So, before you paste anything:

1. **Confirm the recovery route for the specific snippets plugin you are using**, from that plugin's own documentation, and write it down where you can reach it without the website.
2. **Make sure someone can reach the site's files or hosting panel** (the owner or the host), in case the admin screens become unreachable.
3. **Have a backup** you can restore (see the folder's main `README.md`).
4. **Test on a staging copy first.**

WordPress itself (since version 5.2) tries to catch fatal errors: it can show an error message instead of the broken page and send a recovery link to the site's admin email address. Treat that as a last resort, not a plan. You may not have access to that inbox.

## Not included

A snippet that removes an unwanted robots tag from the finished page is deliberately left out: that approach has not been shown to work. If the audit finds a stray `noindex`, first record where it sits (HTTP header, `<head>` or page body), then follow the audit's measurement rules (Rules 5 and 6) before making any claim about indexing.
