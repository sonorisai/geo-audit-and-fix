<?php
/**
 * GEO - FAQ section (visible content) + matching FAQ schema
 *
 * NOT YET TESTED
 *   This template has not been run on a live site. Try it on a test or
 *   staging site first.
 *
 * WHAT IT DOES
 *   On each page you list, adds a visible "Frequently Asked Questions" section
 *   to the end of the page body (simple open/close rows, no JavaScript), and a
 *   matching FAQPage JSON-LD block. Both are built from the same list.
 *   The schema is printed only on a request where the visible section was
 *   actually added to the page. If the theme or page builder never runs the
 *   normal page content (some page-builder templates do not), neither the
 *   section nor the schema appears, so the schema never describes questions
 *   a visitor cannot see.
 *   Because the page body is built after the <head>, the schema is printed
 *   near the end of the page (just before </body>), not in the <head>. A theme
 *   that never calls wp_footer shows the section with no schema; that is the
 *   safe direction, but check for it.
 *   Page builders differ: check where the section lands on yours.
 *
 * TRUTH RULE
 *   Never fill a credential, licence number, review, rating or award unless the
 *   business owner has confirmed it is true and current. This adds content
 *   visitors will read: the owner approves every question and answer before
 *   it goes live.
 *
 * PLACEHOLDERS TO FILL (replace the whole {{...}}, braces included)
 *   {{SITE_URL}}     Home page address, no trailing slash: https://example.com
 *   {{PAGE_SLUG_1}}  The page's slug (last part of its address, e.g. services)
 *   {{PAGE_URL_1}}   That page's full address, with trailing slash
 *   {{QUESTION_1}}   A question, approved by the owner
 *   {{ANSWER_1}}     Its answer, approved by the owner (plain text; HTML is shown as text)
 *   Copy a question/answer pair for more questions, and copy the whole page
 *   block for more pages. Delete any you do not use.
 *   PHP text: inside single quotes, write an apostrophe as \'
 *   Do not list a page that already shows its own FAQ section; use
 *   02-faq-schema.php for that page instead.
 *
 * SAFETY CATCH
 *   While any {{...}} is left on the current page's entry, or in {{SITE_URL}},
 *   this adds nothing to the page and prints only an HTML comment
 *   "geoaf: faq content skipped". With no visible section there is no schema.
 *
 * WHERE TO PASTE
 *   A code-snippets plugin, as a PHP snippet, location "Run everywhere".
 *   Leave out the "<?php" line above if the plugin already supplies it.
 *   Its "about" link points to {{SITE_URL}}/#organization, the id used by
 *   01-business-and-person-schema.php. Deploy that one first.
 *
 * HOW TO VERIFY
 *   Visible: open each listed page in a private window and scroll to the end
 *   of the content: the "Frequently Asked Questions" heading and your rows.
 *   Source: search the page source for  geoaf-faq-section  (the section's
 *   class) and for  "@type": "FAQPage". Both must be present, or neither.
 *   Then fetch with ?cb=<new number> and search the raw HTML the same way.
 *   Negative check: pages NOT in the list must contain neither.
 *
 * HOW TO REMOVE
 *   Deactivate the snippet, purge all caches, re-check: the section and the
 *   FAQPage block should both be gone. Delete the snippet when sure.
 */

function geoaf_faq_content_data() {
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

    foreach ( $pages as $slug => $data ) {
        if ( is_page( $slug ) ) {
            return $data;
        }
    }
    return null;
}

function geoaf_faq_content_has_placeholder( $data ) {
    $flat = wp_json_encode( $data );
    return ( false === $flat || false !== strpos( $flat, '{{' ) );
}

// Remembers, for this request only, the FAQ data whose visible section was output.
function geoaf_faq_content_rendered( $data = null ) {
    static $rendered = null;
    if ( null !== $data ) {
        $rendered = $data;
    }
    return $rendered;
}

add_filter( 'the_content', 'geoaf_faq_content_html', 100 );

function geoaf_faq_content_html( $content ) {
    if ( ! is_singular( 'page' ) || ! in_the_loop() || ! is_main_query() ) {
        return $content;
    }
    if ( null !== geoaf_faq_content_rendered() ) {
        return $content; // Already added once on this request.
    }

    $data = geoaf_faq_content_data();
    if ( ! $data ) {
        return $content;
    }
    if ( geoaf_faq_content_has_placeholder( $data ) || false !== strpos( '{{SITE_URL}}', '{{' ) ) {
        return $content . "\n<!-- geoaf: faq content skipped (unfilled placeholder) -->\n";
    }

    $html  = '<section class="geoaf-faq-section" style="max-width:900px;margin:48px auto;padding:32px 24px;">';
    $html .= '<h2 style="margin:0 0 24px;text-align:center;">Frequently Asked Questions</h2>';
    foreach ( $data['faqs'] as $faq ) {
        $html .= '<details style="border-bottom:1px solid #dddddd;padding:16px 0;">';
        $html .= '<summary style="cursor:pointer;font-weight:600;">' . esc_html( $faq['q'] ) . '</summary>';
        $html .= '<div style="padding:12px 0 4px;line-height:1.6;">' . esc_html( $faq['a'] ) . '</div>';
        $html .= '</details>';
    }
    $html .= '</section>';

    geoaf_faq_content_rendered( $data );

    return $content . $html;
}

add_action( 'wp_footer', 'geoaf_faq_content_schema', 100 );

function geoaf_faq_content_schema() {
    $site = '{{SITE_URL}}';

    // Only the data whose visible section was actually output on this request.
    $data = geoaf_faq_content_rendered();
    if ( null === $data ) {
        return;
    }

    $main_entity = array();
    foreach ( $data['faqs'] as $faq ) {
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
        '@id'        => $data['url'] . '#faqpage',
        'url'        => $data['url'],
        'about'      => array( '@id' => $site . '/#organization' ),
        'mainEntity' => $main_entity,
    );

    $json = wp_json_encode( $schema, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_HEX_TAG | JSON_PRETTY_PRINT );

    if ( false === $json || false !== strpos( $json, '{{' ) ) {
        echo "\n<!-- geoaf: faq content schema skipped (unfilled placeholder or encoding error) -->\n";
        return;
    }

    echo "\n<script type=\"application/ld+json\">\n" . $json . "\n</script>\n";
}
