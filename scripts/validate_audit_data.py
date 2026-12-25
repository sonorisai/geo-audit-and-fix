#!/usr/bin/env python3
"""
Check an audit data file before anything is made from it.

    python3 validate_audit_data.py GEO-AUDIT-DATA.json
    python3 validate_audit_data.py GEO-AUDIT-DATA.json --baseline <earlier data file>

Prints every problem in plain words, with the finding it belongs to.
Exit code: 0 the file is sound, 1 it has problems, 2 it could not be read.
"""

import argparse
import datetime
import sys

import geo_data


def main(argv=None):
    geo_data.safe_output()
    parser = argparse.ArgumentParser(description="Check an audit data file.")
    parser.add_argument("data", help="the audit data file")
    parser.add_argument("--baseline", metavar="FILE",
                        help="the earlier audit's data file, for a repeat audit")
    args = parser.parse_args(argv)
    problems = []
    try:
        data = geo_data.load_data(args.data)
        if args.baseline:
            data, problems = geo_data.with_baseline(data, geo_data.load_data(args.baseline))
        problems = problems + geo_data.validate(data, check_carried=not problems)
        # Checked here only, where the file is made: elsewhere it may already be tomorrow.
        today = datetime.date.today().isoformat()
        audit = data.get("audit") if isinstance(data, dict) else None
        date = audit.get("date") if isinstance(audit, dict) else None
        if geo_data.is_date(date) and date > today:
            problems.append("audit: date is %s, but this computer's clock says %s. Use the "
                            "computer's date." % (date, today))
    except geo_data.DataFileError as exc:
        print(exc, file=sys.stderr)
        return 2
    if problems:
        geo_data.print_problems(args.data, problems)
        return 1
    count = len(data["findings"])
    print("%s is sound: %d finding%s, no problems." % (args.data, count,
                                                       "" if count == 1 else "s"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
