<?php
/**
 * GEO - Sitewide business + person schema (JSON-LD)
 *
 * NOT YET TESTED
 *   This template has not been run on a live site. Try it on a test or
 *   staging site first.
 *
 * WHAT IT DOES
 *   Adds one <script type="application/ld+json"> block to the <head> of every
 *   page. It describes the business (a schema.org LocalBusiness, or a more
 *   specific type) and one key person (owner, founder or lead practitioner).
 *   It links the two only in the ways you confirm below.
 *
 * TRUTH RULE
 *   Never fill a credential, licence number, review, rating or award unless the
 *   business owner has confirmed it is true and current. This template has no
 *   slot for ratings or credentials on purpose. If you add a credential later,
 *   check it against the issuing body's public register first, and match on
 *   the type of licence, not the number alone.
 *
 * PLACEHOLDERS TO FILL (replace the whole {{...}}, braces included)
 *   {{SITE_URL}}             Home page address, no trailing slash: https://example.com
 *   {{BUSINESS_TYPE}}        A schema.org type, e.g. LocalBusiness or a more specific subtype
 *   {{BUSINESS_NAME}}        Public brand name, exactly as on the site and listings
 *   {{BUSINESS_DESCRIPTION}} One or two plain sentences: what, for whom, where
 *   {{LOGO_URL}}             Full address of the logo image
 *   {{PHONE_E164}}           Phone in international form: +, country code, number, no spaces
 *   {{CONTACT_EMAIL}}        The public contact email shown on the site
 *   {{STREET_ADDRESS}} {{CITY}} {{REGION}} {{POSTAL_CODE}} {{COUNTRY_CODE}}
 *   {{AREA_SERVED_1}}        A town or area served (copy the line for more, delete extras)
 *   {{SAME_AS_URL_1}}        An official profile of the business elsewhere (copy or delete lines)
 *   {{PERSON_SLUG}}          Short id for the person, lower case, e.g. jane-doe
 *   {{PERSON_NAME}}          Full name as shown on the site
 *   {{PERSON_JOB_TITLE}}     e.g. Owner
 *   {{PERSON_DESCRIPTION}}   One sentence, facts only
 *   {{PERSON_PAGE_URL}}      The site's page about this person
 *   {{PERSON_IMAGE_URL}}     A photo of this person on the site
 *   {{PERSON_SAME_AS_URL_1}} An official profile of the person elsewhere (copy or delete)
 *   Delete any line you cannot fill truthfully. Do not leave a guess.
 *
 * OPTIONAL PLACEHOLDERS (left unfilled, their block is left out of the schema)
 *   {{OPENING_DAYS_1}}       Days these hours apply to, in English, separated by
 *                            commas, e.g. Monday, Tuesday, Wednesday
 *   {{OPENS_1}} {{CLOSES_1}} Opening and closing time, 24-hour form, e.g. 09:00 and 17:00
 *                            Copy the whole hours block in the code (and number it _2)
 *                            for a second set of hours, for example a shorter Saturday.
 *                            If any of the three is unfilled, or a day name is not
 *                            recognised, that hours block is left out.
 *   {{PERSON_IS_FOUNDER}}    yes  only if the owner confirms this person founded the business
 *   {{PERSON_WORKS_FOR_BUSINESS}}
 *                            yes  only if the owner confirms this person works for it
 *   Anything other than the exact word yes (including leaving the placeholder)
 *   leaves that link out.
 *
 * SAFETY CATCH
 *   While any required {{...}} is left, this prints only an HTML comment
 *   "geoaf: business schema skipped" and no schema. An optional block that is
 *   left unfilled is dropped, and an HTML comment "geoaf: ... omitted" says so.
 *   No {{...}} text is ever printed inside the schema.
 *
 * WHERE TO PASTE
 *   A code-snippets plugin, as a PHP snippet, location "Run everywhere".
 *   Leave out the "<?php" line above if the plugin already supplies it.
 *   Check first that no other plugin (an SEO plugin, for example) already prints
 *   business schema; if one does, decide which one stays.
 *   PHP text: inside single quotes, write an apostrophe as \'
 *
 * HOW TO VERIFY
 *   Private window, view page source, search for:  {{SITE_URL}}/#organization
 *   (with your real address), inside a <script type="application/ld+json"> block.
 *   Then fetch with ?cb=<new number> and search the raw HTML the same way.
 *   Search also for  geoaf:  to see whether any optional block was omitted.
 *   Optional: paste the page address into a structured-data testing tool.
 *
 * HOW TO REMOVE
 *   Deactivate the snippet, purge all caches, re-check the source: the
 *   #organization block should be gone. Delete the snippet when sure.
 */

add_action( 'wp_head', 'geoaf_business_schema', 99 );

function geoaf_business_is_filled( $value ) {
    return is_string( $value ) && '' !== trim( $value ) && false === strpos( $value, '{{' );
}

function geoaf_business_hours_block( $days_text, $opens, $closes ) {
    $valid_days = array( 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday' );

    if ( ! geoaf_business_is_filled( $days_text ) || ! geoaf_business_is_filled( $opens ) || ! geoaf_business_is_filled( $closes ) ) {
        return null;
    }

    $days = array();
    foreach ( explode( ',', $days_text ) as $day ) {
        $day = ucfirst( strtolower( trim( $day ) ) );
        if ( ! in_array( $day, $valid_days, true ) ) {
            return null;
        }
        $days[] = $day;
    }

    return array(
        '@type'     => 'OpeningHoursSpecification',
        'dayOfWeek' => $days,
        'opens'     => trim( $opens ),
        'closes'    => trim( $closes ),
    );
}

function geoaf_business_schema() {
    $site = '{{SITE_URL}}';
    $org_id    = $site . '/#organization';
    $person_id = $site . '/#person-{{PERSON_SLUG}}';
    $omitted   = array();

    $business = array(
        '@type'       => '{{BUSINESS_TYPE}}',
        '@id'         => $org_id,
        'name'        => '{{BUSINESS_NAME}}',
        'description' => '{{BUSINESS_DESCRIPTION}}',
        'url'         => $site . '/',
        'logo'        => array(
            '@type' => 'ImageObject',
            'url'   => '{{LOGO_URL}}',
        ),
        'image'       => '{{LOGO_URL}}',
        'telephone'   => '{{PHONE_E164}}',
        'email'       => '{{CONTACT_EMAIL}}',
        'address'     => array(
            '@type'           => 'PostalAddress',
            'streetAddress'   => '{{STREET_ADDRESS}}',
            'addressLocality' => '{{CITY}}',
            'addressRegion'   => '{{REGION}}',
            'postalCode'      => '{{POSTAL_CODE}}',
            'addressCountry'  => '{{COUNTRY_CODE}}',
        ),
        'areaServed'  => array(
            array( '@type' => 'Place', 'name' => '{{AREA_SERVED_1}}' ),
        ),
        'sameAs'      => array(
            '{{SAME_AS_URL_1}}',
        ),
    );

    // Optional: opening hours. Copy this block (and number it _2) for a second set.
    $hours = array();
    $block = geoaf_business_hours_block( '{{OPENING_DAYS_1}}', '{{OPENS_1}}', '{{CLOSES_1}}' );
    if ( null !== $block ) {
        $hours[] = $block;
    } else {
        $omitted[] = 'opening hours block 1 omitted (unfilled placeholder or unrecognised day)';
    }
    if ( ! empty( $hours ) ) {
        $business['openingHoursSpecification'] = $hours;
    }

    $person = array(
        '@type'       => 'Person',
        '@id'         => $person_id,
        'name'        => '{{PERSON_NAME}}',
        'jobTitle'    => '{{PERSON_JOB_TITLE}}',
        'description' => '{{PERSON_DESCRIPTION}}',
        'url'         => '{{PERSON_PAGE_URL}}',
        'image'       => '{{PERSON_IMAGE_URL}}',
        'sameAs'      => array(
            '{{PERSON_SAME_AS_URL_1}}',
        ),
    );

    // Optional: the person's relationship to the business. Only an exact "yes" adds a link.
    if ( 'yes' === trim( '{{PERSON_IS_FOUNDER}}' ) ) {
        $business['founder'] = array( '@id' => $person_id );
    } else {
        $omitted[] = 'founder link omitted (not confirmed yes)';
    }
    if ( 'yes' === trim( '{{PERSON_WORKS_FOR_BUSINESS}}' ) ) {
        $person['worksFor'] = array( '@id' => $org_id );
    } else {
        $omitted[] = 'worksFor link omitted (not confirmed yes)';
    }

    $schema = array(
        '@context' => 'https://schema.org',
        '@graph'   => array( $business, $person ),
    );

    $json = wp_json_encode( $schema, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_HEX_TAG | JSON_PRETTY_PRINT );

    if ( false === $json || false !== strpos( $json, '{{' ) ) {
        echo "\n<!-- geoaf: business schema skipped (unfilled placeholder or encoding error) -->\n";
        return;
    }

    foreach ( $omitted as $note ) {
        echo "\n<!-- geoaf: " . esc_html( $note ) . " -->";
    }

    echo "\n<script type=\"application/ld+json\">\n" . $json . "\n</script>\n";
}
