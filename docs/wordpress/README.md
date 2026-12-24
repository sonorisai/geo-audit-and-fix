# Fixing what the audit found on a WordPress site

> **Not yet tested:** the templates in this folder have not been run on a live site. Try every template and step on a test or staging site first.

The audit tells you what is wrong. This folder helps you fix it on a WordPress site, including a site that belongs to someone else.

The guides cover getting safe access to a site, deploying a small code snippet and proving it is live, changing a page built with Elementor, and fixing page titles, with the checks that catch a change that failed without any warning.

## Who it is for

- **You**, if you are not a developer and want to follow along step by step.
- **Your AI assistant**, which will carry out most of the steps. Point it at the guide you are working on and ask it to follow that guide.

## What is in this folder

| File | What it covers |
|---|---|
| `01-connect-to-a-wordpress-site.md` | Getting safe access, storing the password, and a first read-only test. |
| `02-deploy-a-code-snippet-safely.md` | Adding a small piece of PHP code to the site, checking it really went live, and undoing it. |
| `03-elementor-changes.md` | Changing a page built with Elementor, and proving the change is live. |
| `04-page-titles.md` | Finding and fixing page titles where the brand name appears twice. |
| `snippets/` | Four blank code templates: business schema, FAQ schema, FAQ content with schema, and an `llms.txt` file. |

## Read it in this order

1. This page, including the list below.
2. `01-connect-to-a-wordpress-site.md`. Do the test before anything else.
3. Whichever guide matches the fix you need: `02`, `03` or `04`.
4. `snippets/README.md`, before you paste any template.

## Before you touch someone else's site

1. **Get your own login.** Ask the owner to invite you as a user with your own administrator account. Avoid a shared password where you can. Your own account can be removed later without changing anyone else's password.
2. **Have a backup.** Take one, or get written confirmation that the host keeps one you can restore from.
3. **Pick a quiet time.** Never work on the live site at a busy hour for the business.
4. **The owner sees it first.** Nothing a visitor can see goes live until the owner has looked at it and said yes.
5. **Never type a password into an AI chat.** Store it as described in guide 01. Your assistant only needs the name of the place it is stored.

## Two habits that run through every guide

- **A success message is not proof.** A "saved" message in WordPress, or a `200` reply from the site's API, only means the request was accepted. Proof is the change showing up on the live page, fetched fresh.
- **Label what you know.** The audit uses four words for evidence: *measured*, *search-based*, *assumed* and *could not verify*. Use the same words when you report a fix. "Live and checked in page source" is measured. "I clicked save" is assumed.
