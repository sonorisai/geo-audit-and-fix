<?php
/**
 * GEO - FAQ schema for pages that ALREADY show questions and answers
 *
 * NOT YET TESTED
 *   This template has not been run on a live site. Try it on a test or
 *   staging site first.
 *
 * WHAT IT DOES
 *   On each page you list, adds a FAQPage JSON-LD block to the <head>. It adds
 *   no visible content. Use it only where the page already shows the same
 *   questions and answers to visitors. For a page with no FAQ yet, use
 *   03-faq-content-with-schema.php instead.
 *
 * TRUTH RULE
 *   Never fill a credential, licence number, review, rating or award unless the
 *   business owner has confirmed it is true and current. Copy each question and
 *   answer word for word from the visible page. Schema must describe what a
 *   visitor can see; do not add answers that are not on the page.
 *
 * PLACEHOLDERS TO FILL (replace the whole {{...}}, braces included)
 *   {{SITE_URL}}     Home page address, no trailing slash: https://example.com
 *   {{PAGE_SLUG_1}}  The page's slug (last part of its address, e.g. services),
 *                    or the special value __front_page__ for the home page
 *   {{PAGE_URL_1}}   That page's full address, with trailing slash
 *   {{QUESTION_1}}   A question exactly as shown on the page
 *   {{ANSWER_1}}     Its answer exactly as shown on the page
 *   Copy a question/answer pair for more questions, and copy the whole page
 *   block for more pages. Delete any you do not use.
 *   PHP text: inside single quotes, write an apostrophe as \'
 *
 * SAFETY CATCH
 *   While any {{...}} is left on the current page's entry, this prints only an
 *   HTML comment "geoaf: faq schema skipped" and no schema.
 *
 * WHERE TO PASTE
 *   A code-snippets plugin, as a PHP snippet, location "Run everywhere".
 *   Leave out the "<?php" line above if the plugin already supplies it.
 *   Its "about" link points to {{SITE_URL}}/#organization, the id used by
 *   01-business-and-person-schema.php. Deploy that one first, or the link
 *   points at nothing.
 *
 * HOW TO VERIFY
 *   On each listed page: private window, view page source, search for
 *   "@type": "FAQPage"  and for the first few words of {{QUESTION_1}}.
 *   Then fetch with ?cb=<new number> and search the raw HTML the same way.
 *   Negative check: a page NOT in the list must not contain "FAQPage" from
 *   this snippet.
 *
 * HOW TO REMOVE
 *   Deactivate the snippet, purge all caches, re-check the source: the
 *   FAQPage block should be gone. Delete the snippet when sure.
 */

add_action( 'wp_head', 'geoaf_faq_schema', 100 );

function geoaf_faq_schema() {
    $site = '{{SITE_URL}}';

    $pages = array(
        '{{PAGE_SLUG_1}}' => array(
            'url'  => '{{PAGE_URL_1}}',
            'faqs' => array(
                array(
                    'q' => '{{QUESTION_1}}',
                    'a' => '{{ANSWER_1}}',
                ),
            ),
        ),
    );

    $entry = null;
    foreach ( $pages as $slug => $data ) {
        $is_match = ( '__front_page__' === $slug ) ? is_front_page() : is_page( $slug );
        if ( $is_match ) {
            $entry = $data;
            break;
        }
    }

    if ( null === $entry ) {
        return;
    }

    $main_entity = array();
    foreach ( $entry['faqs'] as $faq ) {
        $main_entity[] = array(
            '@type'          => 'Question',
            'name'           => $faq['q'],
            'acceptedAnswer' => array(
                '@type' => 'Answer',
                'text'  => $faq['a'],
            ),
        );
    }

    $schema = array(
        '@context'   => 'https://schema.org',
        '@type'      => 'FAQPage',
        '@id'        => $entry['url'] . '#faqpage',
        'url'        => $entry['url'],
        'about'      => array( '@id' => $site . '/#organization' ),
        'mainEntity' => $main_entity,
    );

    $json = wp_json_encode( $schema, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_HEX_TAG | JSON_PRETTY_PRINT );

    if ( false === $json || false !== strpos( $json, '{{' ) ) {
        echo "\n<!-- geoaf: faq schema skipped (unfilled placeholder or encoding error) -->\n";
        return;
    }

    echo "\n<script type=\"application/ld+json\">\n" . $json . "\n</script>\n";
}
