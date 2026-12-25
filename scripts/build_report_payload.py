#!/usr/bin/env python3
"""
Make the input for the PDF report from an audit data file.

    python3 build_report_payload.py GEO-AUDIT-DATA.json -o pdf-input.json
    python3 build_report_payload.py GEO-AUDIT-DATA.json --baseline <earlier data file>

The data file is checked first; nothing is written if it has problems. Without
-o the result is pdf-input.json beside the data file. With --baseline the PDF
becomes a progress report that compares the two audits.
Exit code: 0 done, 1 the data has problems, 2 a file could not be read or written.
"""

import argparse
import os
import re
import sys
import unicodedata
import urllib.parse

import build_fix_file
import geo_data

SCORE_STATEMENTS = (
    "As it stands, the site gives AI search engines little they can read, check and quote.",
    "The site gives AI search engines some of what they need to read, check and quote it.",
    "The site gives AI search engines most of what they need to read, check and quote it.",
)
METHOD_STATEMENT = (
    "each scored 0-100 by an AI assistant from what the audit found, so the scores are estimates")
PLATFORMS_STATEMENT = (
    "These scores estimate how ready your site is to be cited by each AI search platform. "
    "They are not a count of real citations. "
    "A score below 40 points to significant barriers on that platform.")
CRAWLERS_STATEMENT = (
    "Blocking AI crawlers prevents AI platforms from citing your content. "
    "The table below shows what your site's rules, and any test requests made, say about each one. "
    "A firewall can still treat the real crawler differently; its dashboard has the final answer.")
PASSED_THROUGH = ("executive_summary", "quick_wins", "medium_term", "strategic", "week_plan",
                  "recommended_fixes", "comparison_stats", "cover_callout")

_TAG = re.compile(r"<(/?)(b|i|u|br)\s*(/?)>", re.I)


def printable(text):
    """Text the report will print as it is written.

    The report reads its text as simple markup. A finding that mentions <title>
    would lose the word or stop the report, so such marks are turned into plain
    characters. Well-formed <b>, <i>, <u> and <br/> are kept.
    """
    text = "\n".join(geo_data.clean_lines(text))
    text = re.sub(r"&(?!(?:amp|lt|gt|quot|nbsp|#39);)(?=[A-Za-z#])", "&amp;", text)

    open_tags, well_formed = [], True
    for closing, name, _ in _TAG.findall(text):
        name = name.lower()
        if name == "br":
            continue
        if not closing:
            open_tags.append(name)
        elif not open_tags or open_tags.pop() != name:
            well_formed = False
    keep = well_formed and not open_tags

    def less_than(match):
        tag = _TAG.match(text, match.start())
        if tag and keep:
            is_break = tag.group(2).lower() == "br"
            if is_break == bool(tag.group(3)) and not (is_break and tag.group(1)):
                return "<"
        return "&lt;"
    return re.sub(r"<(?=[A-Za-z/!?])", less_than, text)


def _printable_all(value):
    if isinstance(value, str):
        return printable(value)
    if isinstance(value, list):
        return [_printable_all(item) for item in value]
    if isinstance(value, dict):
        return {printable(key): _printable_all(item) for key, item in value.items()}
    return value


def _numbered(text):
    return text.replace("&lt;", "&#60;").replace("&amp;", "&#38;")


def build_payload(data):
    """The renderer's input for data that has already been checked."""
    audit, scores = data["audit"], data["scores"]
    categories = scores["categories"]
    findings = [geo_data.resolve_finding(finding) for finding in data["findings"]]
    baseline = data.get("baseline") or {}
    carried = [key for key in geo_data.CATEGORY_WEIGHTS if categories[key]["carried_forward"]]

    payload = {
        "brand_name": geo_data.one_line(audit["brand_name"]),
        "url": audit["url"],
        "date": audit["date"],
        "geo_score": scores["overall"],
        "scores": {key: categories[key]["score"] for key in geo_data.CATEGORY_WEIGHTS},
        "platforms": {name: scores["platforms"][key]
                      for key, name in geo_data.PLATFORM_NAMES.items()},
        "crawler_access": {
            printable(geo_data.one_line(name)): {
                key: printable(row[key]) for key in ("status", "platform", "recommendation")}
            for name, row in data["crawler_access"].items()},
        "findings": [{
            # The report prints "low" with a green PASS label. A problem is not a pass,
            # so it goes in as NOTE. The fix file still says LOW.
            "severity": "medium" if finding["severity"] == "low" else finding["severity"],
            "title": printable(geo_data.one_line(finding["title"])),
            "description": printable(finding["description"]),
        } for finding in findings],
        "evidence_statement": geo_data.evidence_statement(findings, audit["date"], audit["url"]),
        # The report's own sentences here say more than an audit can measure.
        "score_statement": SCORE_STATEMENTS[(scores["overall"] >= 50) + (scores["overall"] >= 70)],
        "platforms_statement": PLATFORMS_STATEMENT,
        "crawlers_statement": CRAWLERS_STATEMENT,
        "method_statement": METHOD_STATEMENT,
        "scope_statement": printable(geo_data.scope_statement(
            audit, data["not_measured"], carried, baseline.get("label"), baseline.get("note"))),
    }
    for key in PASSED_THROUGH:
        if key in data:
            payload[key] = _printable_all(data[key])
    # The report prints these two in capitals, which would break a named mark.
    if "cover_callout" in payload:
        payload["cover_callout"]["headline"] = _numbered(payload["cover_callout"]["headline"])
    for fix in payload.get("recommended_fixes", []):
        fix["impact"] = _numbered(fix["impact"])
    for key in geo_data.CLIENT_KEYS:
        if data.get("client", {}).get(key) is not None:
            payload[key] = data["client"][key]
    # Earlier scores are compared only when there is a whole earlier audit.
    if baseline.get("overall") is not None:
        payload["baseline_score"] = baseline["overall"]
        payload["baseline_label"] = baseline["label"]
        payload["baseline_scores"] = {key: baseline["categories"][key]
                                      for key in geo_data.CATEGORY_WEIGHTS}
    return payload


def _stale_fix_file(data_path, record):
    """The path of a fix file beside the data that says something else, or None."""
    path = os.path.join(os.path.dirname(os.path.abspath(data_path)), "GEO-FIX-FILE.md")
    if not os.path.exists(path):
        return None

    def without_log(text):
        lines = [line.rstrip() for line in text.replace("\r\n", "\n").rstrip().split("\n")]
        if build_fix_file.LOG_START in lines and build_fix_file.LOG_END in lines:
            first = lines.index(build_fix_file.LOG_START)
            del lines[first:lines.index(build_fix_file.LOG_END) + 1]
        return lines

    now = without_log(build_fix_file.build_fix_file(record, []))
    return None if without_log(geo_data.read_text(path)) == now else path


def report_name(audit):
    """The PDF's file name: the business that was audited, never whoever prepared the report.
    Plain letters only, so that every computer and terminal can show and use it. A name with none
    of them gives way to the website's address."""
    def plain(text):
        text = unicodedata.normalize("NFKD", text.replace("/", "").replace("'", ""))
        text = text.encode("ascii", "ignore").decode("ascii")
        return re.sub(r"[^A-Za-z0-9]+", "-", text)[:60].strip("-")
    host = urllib.parse.urlsplit(audit["url"]).hostname or ""
    name = plain(audit["brand_name"])
    if not re.search("[A-Za-z]", name):
        name = plain(host) or name
    return "GEO-REPORT-%s-%s.pdf" % (name or "site", audit["date"])


def main(argv=None):
    geo_data.safe_output()
    parser = argparse.ArgumentParser(description="Make the PDF report's input.")
    parser.add_argument("data", help="the audit data file")
    parser.add_argument("-o", "--output", metavar="FILE",
                        help="where to write (default: pdf-input.json beside the data file)")
    parser.add_argument("--baseline", metavar="FILE", help="the earlier audit's data file")
    args = parser.parse_args(argv)
    output = args.output or os.path.join(os.path.dirname(os.path.abspath(args.data)),
                                         "pdf-input.json")
    for source in filter(None, (args.data, args.baseline)):
        if geo_data.same_file(output, source):
            print("ERROR: %s is an audit data file. Choose another name for the output."
                  % output, file=sys.stderr)
            return 2
    try:
        data, problems = geo_data.load_data(args.data), []
        record = data
        if args.baseline:
            data, problems = geo_data.with_baseline(data, geo_data.load_data(args.baseline))
        problems = problems + geo_data.validate(data, check_carried=not problems)
        if problems:
            geo_data.print_problems(args.data, problems)
            print("Nothing was written.", file=sys.stderr)
            return 1
        stale = _stale_fix_file(args.data, record)
        if stale:
            print("ERROR: %s does not match this data: it was made from other data, or by "
                  "another version of these scripts. Build the fix file again with build_fix_file.py, then this one. If "
                  "it belongs to an earlier audit, move it to the history folder first.\n"
                  "Nothing was written." % stale, file=sys.stderr)
            return 1
        payload = geo_data.stamp_payload(build_payload(data), record,
                                         os.path.basename(args.data))
        geo_data.write_text(output, geo_data.to_json(payload))
    except geo_data.DataFileError as exc:
        print(exc, file=sys.stderr)
        return 2
    print("Wrote %s: %d findings, score %d." % (output, len(data["findings"]),
                                                data["scores"]["overall"]))
    print("Name the PDF: %s" % report_name(data["audit"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
