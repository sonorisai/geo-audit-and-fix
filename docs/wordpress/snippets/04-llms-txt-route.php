<?php
/**
 * GEO - Serve /llms.txt from a snippet
 *
 * NOT YET TESTED
 *   This template has not been run on a live site. Try it on a test or
 *   staging site first.
 *
 * WHAT IT DOES
 *   When anyone requests https://example.com/llms.txt (your address), this
 *   answers with a plain-text summary of the site for AI tools, in the
 *   llms.txt format (https://llmstxt.org/). No file is uploaded to the server
 *   and no other page is affected.
 *   The layout below matches what this toolkit's generator produces:
 *     python scripts/llmstxt_generator.py https://example.com generate
 *   You can run that, check and correct its draft, and paste the result in
 *   place of the text between the LLMS markers. The generator's contact email
 *   is a guess built from the domain: replace it with the real one.
 *
 * TRUTH RULE
 *   Never fill a credential, licence number, review, rating or award unless the
 *   business owner has confirmed it is true and current. Every fact in this
 *   file should also appear on the site itself.
 *
 * PLACEHOLDERS TO FILL (replace the whole {{...}}, braces included)
 *   {{BUSINESS_NAME}}            Public brand name
 *   {{ONE_SENTENCE_DESCRIPTION}} What the business does, for whom, where
 *   {{SERVICE_NAME_1}} {{SERVICE_URL_1}} {{SERVICE_SUMMARY_1}}
 *                                One line per service (copy or delete lines)
 *   {{PAGE_TITLE_1}} {{PAGE_URL_1}}
 *                                Key pages: about, contact, and so on (copy or delete)
 *   {{SITE_URL}}                 Home page address: https://example.com
 *   {{CONTACT_EMAIL}}            The public contact email shown on the site
 *   {{PHONE_DISPLAY}}            Phone as people write it locally
 *   {{LAST_UPDATED}}             Date you last checked this text, YYYY-MM-DD
 *   Delete any line you cannot fill truthfully.
 *   The text sits between two LLMS marker lines. Keep the closing LLMS; line
 *   at the very start of its line, with nothing before it.
 *
 * SAFETY CATCH
 *   While any {{...}} is left, this does nothing and /llms.txt behaves as
 *   before (usually a "not found" page).
 *
 * WHERE TO PASTE
 *   A code-snippets plugin, as a PHP snippet, location "Run everywhere".
 *   Leave out the "<?php" line above if the plugin already supplies it.
 *   If a real llms.txt file already sits in the site's root folder, the web
 *   server normally sends that file and this snippet never runs: decide which
 *   one you want. This checks for the path /llms.txt exactly, so it suits a
 *   site installed at the root of its domain.
 *
 * HOW TO VERIFY
 *   Open https://example.com/llms.txt?cb=<new number> (your address) in a
 *   private window. Expect: plain text starting with "# " and your business
 *   name, status 200, and a Content-Type header of text/plain.
 *   Some browsers download the file instead of showing it; that is fine.
 *   A "not found" page means the snippet is off, a placeholder is left, or
 *   the cache is old: purge and try a new cb number.
 *   A blank page means an error: deactivate the snippet.
 *   You can also run:  python scripts/llmstxt_generator.py https://example.com validate
 *
 * HOW TO REMOVE
 *   Deactivate the snippet, purge all caches, then request /llms.txt with a
 *   new cb number: it should no longer return this text. Delete when sure.
 */

add_action( 'init', 'geoaf_serve_llms_txt', 1 );

function geoaf_serve_llms_txt() {
    $request_uri = isset( $_SERVER['REQUEST_URI'] ) ? $_SERVER['REQUEST_URI'] : '';
    $path        = parse_url( $request_uri, PHP_URL_PATH );

    if ( '/llms.txt' !== $path ) {
        return;
    }

    $body = <<<'LLMS'
# {{BUSINESS_NAME}}
> {{ONE_SENTENCE_DESCRIPTION}}

## Products & Services
- [{{SERVICE_NAME_1}}]({{SERVICE_URL_1}}): {{SERVICE_SUMMARY_1}}

## Company
- [{{PAGE_TITLE_1}}]({{PAGE_URL_1}})

## Contact
- Website: {{SITE_URL}}
- Email: {{CONTACT_EMAIL}}
- Phone: {{PHONE_DISPLAY}}

Last updated: {{LAST_UPDATED}}
LLMS;

    if ( false !== strpos( $body, '{{' ) ) {
        return;
    }

    while ( ob_get_level() > 0 ) {
        ob_end_clean();
    }

    status_header( 200 );
    header( 'Content-Type: text/plain; charset=UTF-8' );
    header( 'X-Robots-Tag: index, follow' );
    header( 'Cache-Control: public, max-age=86400' );

    echo $body . "\n";
    exit;
}
