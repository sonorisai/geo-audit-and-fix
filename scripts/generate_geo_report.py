#!/usr/bin/env python3
"""
GEO-SEO PDF Report Generator (v2 — Locked Format)
Produces a polished, client-ready PDF with dark cover, donut arc score gauges,
horizontal bar charts, severity-coded findings, and prioritized action plan.

Usage:
    python3 generate_geo_report.py <payload.json> [output_file.pdf] [--brand <brand.json>]

    <payload.json> may be "-" to read the payload from standard input.

Preparer name (the "Prepared by" line on the cover and the last page):
    1. the payload key "prepared_by", else
    2. the "name" key in a brand settings file (brand.json), else
    3. the renderer STOPS with a message saying how to set it. It never prints
       a placeholder name into a report.

Brand settings file, first one found wins:
    --brand <path>  ->  brand.json next to the payload  ->  brand.json in the
    current folder  ->  <this script's folder>/../brand.json  ->
    <this script's folder>/../white-label/brand.json

Preparer logo (top right of the cover): payload "preparer_logo_path", else
"logo_path" in the brand file (a relative path is read from the brand file's
folder), else none. With no logo the cover sets the preparer name in type.

Design spec (LOCKED — do not change):
    - Dark #141414 cover page with ghost score watermark + teal #00C9B8 accents
    - 270-degree donut arc score gauge with rounded caps
    - Horizontal bar charts for category scores + platform readiness
    - 4-column stats row (GEO Score, Critical Issues, Warnings, Action Items)
    - Severity-coded findings (CRITICAL=red, WARNING=amber, PASS=green)
    - Week-by-week 30-day action plan + recommended fixes with impact ratings
    - Crawler access table with green/red status coloring
    - Header/footer: teal accent line, brand name, page numbers, "Confidential"
    - Color palette: INK #141414, TEAL #00C9B8, RED #D63A3A, AMBER #C47B1A, GREEN #1A9E6B
"""

import os
import sys
import re
import json
import math
from datetime import datetime

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib.colors import HexColor, white, black, Color
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT, TA_JUSTIFY
from reportlab.platypus import (
    BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, HRFlowable, KeepTogether, Flowable, NextPageTemplate
)
from reportlab.graphics.shapes import Drawing, Rect, String, Circle, Line, Wedge, Group
from reportlab.graphics import renderPDF
from reportlab.pdfgen import canvas as pdfcanvas

# ════════════════════════════════════════════════════════════════
# COLOR PALETTE — matches v4 HTML design
# ════════════════════════════════════════════════════════════════
INK       = HexColor("#141414")
TEAL      = HexColor("#00C9B8")
TEAL_DIM  = HexColor("#00a898")
CREAM     = HexColor("#F7F4EF")
PAPER     = HexColor("#FDFCFA")
RULE      = HexColor("#E0DBD3")
RED       = HexColor("#D63A3A")
AMBER     = HexColor("#C47B1A")
GREEN     = HexColor("#1A9E6B")
MUTED     = HexColor("#7A7268")
NAVY      = HexColor("#1a1a2e")
BLUE_ACC  = HexColor("#0f3460")
WHITE     = white
BLACK     = black
LIGHT_BG  = HexColor("#f5f3ef")
MED_BG    = HexColor("#ebe7e0")

W, H = letter  # 612 x 792 pts

# ════════════════════════════════════════════════════════════════
# COVER STANDARD
#   upper LEFT  = the client being audited
#   upper RIGHT = the preparer's mark + "Prepared by <preparer name>"
# Every report, every company, no exceptions.
# ════════════════════════════════════════════════════════════════
# Client logo fits inside this box, aspect preserved. The box is sized against
# PREPARER_MARK_PT so that every logo SHAPE (square lockup, wide horizontal
# lockup, boxy JPG) balances against the preparer mark opposite.
#
# Box size is NOT optical size. A wide lockup carries its visual weight in width,
# and a square mark loses part of its box to its own transparent margin, so two
# logos of equal height can differ a lot in visible area. Balance them by the
# area the artwork actually fills, not by height alone. These values leave the
# client logo slightly the larger of the two, because the report is about the
# client. 88 also keeps the mark's top edge 44pt from the page top.
LOGO_BOX = (140.0, 66.0)
PREPARER_MARK_PT = 88      # do NOT go below ~70 — a gradient mark stops reading

# Opaque logos ride a light chip, and the CHIP is what the eye reads as the logo's
# size. 56 + 2*10 pad keeps the chip no taller than the preparer mark, so the
# chip can never out-scale the mark opposite it.
OPAQUE_LOGO_BOX = (150.0, 56.0)
OPAQUE_CHIP_PAD = 10
OPAQUE_CHIP_RADIUS = 8
OPAQUE_CHIP_FILL = HexColor("#FAF8F4")   # warm off-white, not clinical pure white


CELL_PADDING = 16.0   # the renderer's tables use LEFTPADDING 8 + RIGHTPADDING 8
CELL_HEADROOM = 3.0   # pt of slack required beyond the measured string


def assert_cells_fit(rows, col_widths, font, size, label="table",
                     padding=CELL_PADDING, headroom=CELL_HEADROOM):
    """Fail the BUILD when a cell's unbreakable text is wider than its column.

    WHY THIS EXISTS. ReportLab clips, rather than wraps, a single token that is
    wider than its cell. "Google-Extended" measures 74.5pt in Helvetica-Bold 9;
    in a 90pt column with 8pt padding each side (74.0pt usable) it loses its
    last character and prints "Google-Extende".

    That defect is hard to catch by other means:

      * A reader sees "Google-Extende" and reads "Google-Extended", because
        people autocomplete a familiar word.
      * A text search of the whole document finds the full name in the prose
        elsewhere in the report, so a search-based check passes.

    A half-point overflow is invisible to eyes and to text search. The only thing
    that can see it is GEOMETRY -- measuring the string against the space it has.
    So this runs at build time, on the strings themselves, before anything is
    drawn, and it fails rather than warns: a clipped character in a client
    document is not a warning-grade event.

    It measures the longest UNBREAKABLE run in each cell, not the whole string.
    Prose is expected to wrap and wrapping is fine; the defect is a single token
    with nowhere to break. A hyphen is treated as a break opportunity because
    ReportLab may use it -- "Google-Extended" is checked whole anyway, since it
    demonstrably was NOT broken there.

    Extend this to any table whose cells are short labels rather than prose. It is
    deliberately not automatic: applying it to description columns would fail on
    long words that are meant to wrap, and a check that fires on correct input is
    the kind that gets switched off.
    """
    from reportlab.pdfbase.pdfmetrics import stringWidth

    problems = []
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            if cell is None or c >= len(col_widths):
                continue
            text = cell if isinstance(cell, str) else getattr(cell, "text", "")
            text = re.sub(r"<[^>]+>", "", str(text)).strip()
            if not text:
                continue
            avail = col_widths[c] - padding
            # Whole string first: it is what gets drawn when nothing breaks.
            for token in [text] + text.split(" "):
                w = stringWidth(token, font, size)
                if w > avail - headroom:
                    problems.append(
                        "  %s r%d c%d: %r needs %.1fpt, column gives %.1fpt "
                        "(%.1fpt short of the %.0fpt headroom)"
                        % (label, r, c, token, w, avail, avail - w, headroom))
                    break
    if problems:
        raise ValueError(
            "CELL OVERFLOW -- text would be clipped, not wrapped.\n%s\n"
            "Widen the column or shorten the string; see assert_cells_fit()."
            % "\n".join(problems))


def score_color(s):
    if s >= 80: return GREEN
    if s >= 60: return TEAL
    if s >= 40: return AMBER
    return RED

def score_label(s):
    if s >= 80: return "Excellent"
    if s >= 60: return "Good"
    if s >= 40: return "Below Average"
    return "Critical"

# ════════════════════════════════════════════════════════════════
# CUSTOM FLOWABLES
# ════════════════════════════════════════════════════════════════

class ScoreArc(Flowable):
    """Donut-arc score gauge — large, centered."""
    def __init__(self, score, size=160):
        Flowable.__init__(self)
        self.score = score
        self.size = size
        self.width = size
        self.height = size

    def draw(self):
        c = self.canv
        cx, cy = self.size / 2, self.size / 2
        r_outer = self.size / 2 - 4
        r_inner = r_outer - 18
        color = score_color(self.score)

        # Background track
        c.setStrokeColor(RULE)
        c.setLineWidth(18)
        c.arc(cx - r_outer + 9, cy - r_outer + 9, cx + r_outer - 9, cy + r_outer - 9, 135, 270)

        # Score arc. A zero sweep has nothing to draw, and ReportLab divides by
        # the extent, so a score of 0 skips the arc and keeps the two end caps.
        sweep = (self.score / 100) * 270
        c.setStrokeColor(color)
        c.setLineWidth(18)
        if sweep:
            c.arc(cx - r_outer + 9, cy - r_outer + 9, cx + r_outer - 9, cy + r_outer - 9, 135, sweep)

        # Cap circles at arc ends
        c.setFillColor(color)
        # Start cap at 135 degrees
        start_angle = math.radians(135)
        r_mid = (r_outer + r_inner) / 2
        sx = cx + r_mid * math.cos(start_angle)
        sy = cy + r_mid * math.sin(start_angle)
        c.circle(sx, sy, 9, fill=1, stroke=0)

        # End cap
        end_angle = math.radians(135 + sweep)
        ex = cx + r_mid * math.cos(end_angle)
        ey = cy + r_mid * math.sin(end_angle)
        c.circle(ex, ey, 9, fill=1, stroke=0)

        # Score number
        c.setFont("Helvetica-Bold", 42)
        c.setFillColor(INK)
        c.drawCentredString(cx, cy + 6, str(self.score))

        # /100 label
        c.setFont("Helvetica", 13)
        c.setFillColor(MUTED)
        c.drawCentredString(cx, cy - 16, "/ 100")


class HorizontalBar(Flowable):
    """Single horizontal progress bar with label and score."""
    def __init__(self, label, score, bar_width=320, bar_height=20, label_width=130):
        Flowable.__init__(self)
        self.label = label
        self.score = score
        self.bar_width = bar_width
        self.bar_height = bar_height
        self.label_width = label_width
        self.width = label_width + bar_width + 60
        self.height = bar_height + 6

    def _fit_label(self, c, text, max_w, base_size=10, min_size=6.5):
        """Fit the label inside the gutter WITHOUT moving the bar.

        Shrink the type first, then ellipsize. The bar origin stays pinned to
        label_width so every row starts at the same x — rows must stay visually
        comparable, so the label yields, never the data mark. Without this, a
        long baseline label (a date plus a note can run past 150pt in an 80pt
        gutter) overflows and is painted over by the bar.
        """
        size = base_size
        while size > min_size and c.stringWidth(text, "Helvetica", size) > max_w:
            size -= 0.25
        if c.stringWidth(text, "Helvetica", size) <= max_w:
            return text, size
        ell = "…"
        t = text
        while t and c.stringWidth(t + ell, "Helvetica", size) > max_w:
            t = t[:-1]
        return (t + ell if t else ""), size

    def draw(self):
        c = self.canv
        y = 3

        # Label — fitted to the gutter, leaving 4pt of air before the bar
        label, label_size = self._fit_label(c, self.label, max(0, self.label_width - 4))
        c.setFont("Helvetica", label_size)
        c.setFillColor(INK)
        c.drawString(0, y + 4, label)

        # Background bar
        bx = self.label_width
        c.setFillColor(MED_BG)
        c.roundRect(bx, y, self.bar_width, self.bar_height, 4, fill=1, stroke=0)

        # Score bar
        fill_w = max(4, (self.score / 100) * self.bar_width)
        c.setFillColor(score_color(self.score))
        c.roundRect(bx, y, fill_w, self.bar_height, 4, fill=1, stroke=0)

        # Score text
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(INK)
        c.drawString(bx + self.bar_width + 10, y + 4, f"{self.score}")


class SeverityBadge(Flowable):
    """Small colored badge for finding severity."""
    def __init__(self, text, color, badge_width=70):
        Flowable.__init__(self)
        self.text = text
        self.color = color
        self.badge_width = badge_width
        self.width = badge_width
        self.height = 18

    def draw(self):
        c = self.canv
        c.setFillColor(self.color)
        c.roundRect(0, 0, self.badge_width, 16, 3, fill=1, stroke=0)
        c.setFont("Helvetica-Bold", 8)
        c.setFillColor(WHITE)
        c.drawCentredString(self.badge_width / 2, 4, self.text.upper())


class TealRule(Flowable):
    """Teal accent rule line."""
    def __init__(self, width=500, thickness=2):
        Flowable.__init__(self)
        self.width = width
        self.rule_thickness = thickness
        self.height = thickness + 4

    def draw(self):
        c = self.canv
        c.setStrokeColor(TEAL)
        c.setLineWidth(self.rule_thickness)
        c.line(0, 2, self.width, 2)


# ════════════════════════════════════════════════════════════════
# PAGE TEMPLATES
# ════════════════════════════════════════════════════════════════

# ════════════════════════════════════════════════════════════════
# BRAND SETTINGS (who prepared the report)
# ════════════════════════════════════════════════════════════════

# Names that are placeholders, not a real preparer. The upstream white-label
# defaults, the example file and the help text all carry one; none may reach a
# cover. Compared after collapsing whitespace and lower-casing.
_PLACEHOLDER_PREPARER_NAMES = {"your agency", "your agency inc.", "your agency inc",
                               "your agency name", "your company name"}
# Filler words that stand in for a name not yet chosen (compared lower-case).
_PLACEHOLDER_FILLER_WORDS = {"tbd", "todo", "n/a", "none", "xxx"}
# A name that is entirely inside [...], {...} (including {{...}}) or <...>.
_WRAPPED_PLACEHOLDER_RE = re.compile(r"^(\[[^\[\]]*\]|\{+[^{}]*\}+|<[^<>]*>)$")

PREPARER_NOT_SET_MESSAGE = """\
ERROR: the preparer name is not set, so no report was made.

The cover and the last page say "Prepared by <name>". This renderer will not
print a made-up name there. Set your name in ONE of these two ways:

  1. Make a file called brand.json with your agency name in it:

         {
           "name": "Your Company Name",
           "logo_path": "your-logo.png"
         }

     "logo_path" is optional. A relative path is read from the folder the
     brand.json file is in.

     Put brand.json in the same folder as the payload file, or in the folder
     you run this command from, or pass its location with --brand <path>.

  2. Or add  "prepared_by": "Your Company Name"  to the payload JSON.
"""


class PreparerNotSet(Exception):
    """Raised when neither the payload nor a brand file names the preparer."""


class PayloadError(Exception):
    """Raised, before anything is drawn, for a payload value of the wrong type.

    The message is one plain line naming the key and what was expected. Every
    case refused here used to end in a traceback part-way through the build.
    """


# Keys the skill documents as required. A payload without most of them still
# renders (each has a default), so a missing key is reported once, not refused.
# Two are refused instead, because their default would be a made-up number:
# "geo_score" and "scores" (see check_payload_types).
REQUIRED_PAYLOAD_KEYS = ("brand_name", "url", "date", "geo_score", "scores",
                         "platforms", "crawler_access", "executive_summary",
                         "findings", "quick_wins")

SCORE_KEYS = ("ai_citability", "brand_authority", "content_eeat",
              "technical", "schema", "platform_optimization")


def _describe(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true/false"
    if isinstance(value, (int, float)):
        return "a number (%r)" % value
    if isinstance(value, str):
        return "text (%r)" % (value if len(value) <= 40 else value[:37] + "...")
    if isinstance(value, (list, tuple)):
        return "a list"
    if isinstance(value, dict):
        return "an object"
    return type(value).__name__


def _type_error(key, expected, value):
    return PayloadError('ERROR: payload key %s must be %s, got %s. No report was made.'
                        % (key, expected, _describe(value)))


def _is_number(value):
    # true/false are ints in Python, but a score of "true" is not a number.
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_score(label, value):
    """Refuse a score that is not a number from 0 to 100 (NaN is refused too)."""
    if not _is_number(value):
        raise _type_error(label, "a number from 0 to 100", value)
    if not 0 <= value <= 100:
        raise PayloadError('ERROR: payload key %s must be a number from 0 to 100, got %r. '
                           'No report was made.' % (label, value))


def check_payload_types(data):
    """Refuse, with one plain line, the value types that would crash the build.

    Only values that are certain to fail later are refused here; anything the
    renderer can draw is left alone, so a payload that renders keeps rendering
    exactly as before.
    """
    if not isinstance(data, dict):
        raise PayloadError("ERROR: the payload must be a JSON object ({...}), got %s. "
                           "No report was made." % _describe(data))

    def has(key):
        return key in data

    v = data.get("prepared_by")
    if v and not isinstance(v, str):
        raise _type_error('"prepared_by"', "text", v)
    for key in ("brand_name",):
        if has(key) and not isinstance(data[key], str):
            raise _type_error('"%s"' % key, "text", data[key])
    # The headline score is drawn on the cover, the gauge and the stat row; a
    # missing one would be drawn as a made-up 0, so it is refused, not defaulted.
    if not has("geo_score"):
        raise PayloadError('ERROR: payload key "geo_score" is missing; it must be a number '
                           'from 0 to 100. No report was made.')
    _check_score('"geo_score"', data["geo_score"])
    v = data.get("baseline_score")
    if v is not None:
        _check_score('"baseline_score"', v)

    # A category missing from "scores" (or from a non-empty "baseline_scores")
    # would be drawn on the breakdown page as a made-up 0, so all six are
    # required. An empty or absent "baseline_scores" draws no category
    # comparison at all, so nothing is invented and it is left alone.
    if not has("scores"):
        raise PayloadError('ERROR: payload key "scores" is missing; it must hold the six '
                           'category scores (%s), each a number from 0 to 100. '
                           'No report was made.' % ", ".join(SCORE_KEYS))
    for key in ("scores", "baseline_scores"):
        if not has(key):
            continue
        v = data[key]
        if key == "baseline_scores" and not v:
            continue
        if not isinstance(v, dict):
            raise _type_error('"%s"' % key, "an object of category scores", v)
        missing = [cat for cat in SCORE_KEYS if cat not in v]
        if missing:
            raise PayloadError('ERROR: payload key "%s" is missing the categor%s %s. Each of the '
                               'six categories needs a number from 0 to 100; a missing one would '
                               'be drawn as a made-up 0. No report was made.'
                               % (key, "y" if len(missing) == 1 else "ies",
                                  ", ".join('"%s"' % c for c in missing)))
        for cat in SCORE_KEYS:
            _check_score('"%s" > "%s"' % (key, cat), v[cat])

    if has("platforms"):
        v = data["platforms"]
        if not isinstance(v, dict):
            raise _type_error('"platforms"', "an object of {platform name: score}", v)
        for name, score in v.items():
            _check_score('"platforms" > "%s"' % name, score)

    v = data.get("crawler_access")
    if v and not isinstance(v, dict):
        raise _type_error('"crawler_access"', "an object of {crawler: {...}}", v)

    for key in ("findings", "recommended_fixes"):
        if not has(key):
            continue
        v = data[key]
        if v is None and key == "findings":
            raise _type_error('"findings"', "a list of {severity, title, description}", v)
        if not v:
            continue
        if not isinstance(v, list):
            raise _type_error('"%s"' % key, "a list of objects", v)
        for i, item in enumerate(v, 1):
            if not isinstance(item, dict):
                raise _type_error('"%s" item %d' % (key, i), "an object", item)
            for field in ("severity", "title"):
                if field in item and item[field] is not None and not isinstance(item[field], str):
                    raise _type_error('"%s" item %d > "%s"' % (key, i, field), "text",
                                      item[field])

    if has("date") and not isinstance(data["date"], str):
        raise _type_error('"date"', 'text ("YYYY-MM-DD")', data["date"])
    v = data.get("week_plan")
    if v and not isinstance(v, dict):
        raise _type_error('"week_plan"', "an object of {week title: [items]}", v)
    v = data.get("comparison_stats")
    if v and not isinstance(v, list):
        raise _type_error('"comparison_stats"', "a list of {metric, baseline, current}", v)
    v = data.get("cover_callout")
    if v and not isinstance(v, dict):
        raise _type_error('"cover_callout"', "an object {headline, body, accent}", v)

    if has("quick_wins"):
        v = data["quick_wins"]
        if v is None or isinstance(v, dict):
            raise _type_error('"quick_wins"', "a list", v)
        if isinstance(v, list):
            for i, item in enumerate(v, 1):
                if not isinstance(item, (str, dict)):
                    raise _type_error('"quick_wins" item %d' % i, "text or an object", item)
    for key in ("medium_term", "strategic"):
        if has(key) and data[key] is None:
            raise _type_error('"%s"' % key, "a list", None)

    for key in ("evidence_statement", "scope_statement", "score_statement",
                "platforms_statement", "crawlers_statement", "method_statement"):
        v = data.get(key)
        if v is None:
            continue
        if not isinstance(v, str) or not v.strip():
            raise _type_error('"%s"' % key, "non-empty text", v)


def warn_missing_required_keys(data):
    """Print ONE stderr line naming every required key the payload lacks."""
    missing = [k for k in REQUIRED_PAYLOAD_KEYS if k not in data]
    if missing:
        print("\n  *** REQUIRED KEYS MISSING from the payload: %s. The report is drawn "
              "with defaults in their place; add the keys before sending. ***\n"
              % ", ".join(missing), file=sys.stderr)


def find_brand_file(explicit=None, payload_dir=None):
    """Return the path of the brand settings file to use, or None.

    Order: an explicit path (e.g. --brand), brand.json next to the payload,
    brand.json in the current folder, <script folder>/../brand.json,
    <script folder>/../white-label/brand.json. An explicit path that does not
    exist is an error, not a silent fall-through: the caller asked for it.
    """
    if explicit:
        if not os.path.isfile(explicit):
            raise FileNotFoundError("brand file not found: %s" % explicit)
        return os.path.abspath(explicit)
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = []
    if payload_dir:
        candidates.append(os.path.join(payload_dir, "brand.json"))
    candidates.append(os.path.join(os.getcwd(), "brand.json"))
    candidates.append(os.path.join(here, "..", "brand.json"))
    candidates.append(os.path.join(here, "..", "white-label", "brand.json"))
    for cand in candidates:
        if os.path.isfile(cand):
            return os.path.abspath(cand)
    return None


def load_brand_settings(path):
    """Read a brand settings file into a plain dict; {} when path is None.

    Read directly rather than through white-label/brand_config.load_brand on
    purpose: load_brand fills an omitted "name" with a placeholder default, and
    this renderer must be able to tell "no name given" apart from a real name.
    Keys starting with "_" (such as "_comment") are ignored, as in load_brand.
    The folder the file lives in is kept under "_dir" so a relative logo_path
    can be resolved against it.
    """
    if not path:
        return {}
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    if not isinstance(raw, dict):
        raise ValueError("%s must hold a JSON object ({...}), got %s"
                         % (path, _describe(raw)))
    settings = {k: v for k, v in raw.items() if not str(k).startswith("_")}
    settings["_dir"] = os.path.dirname(os.path.abspath(path))
    return settings


def _is_placeholder_or_blank(name):
    """True when `name` is not text, is blank, or is a placeholder name.

    Placeholders: the names above, a filler word (TBD, TODO, N/A, NONE, XXX,
    any capitals), or a name wholly wrapped in brackets, braces or angle
    brackets ("[Your Name]", "{{NAME}}", "<name>"). A real name that only
    CONTAINS brackets, such as "Studio [North]", is kept.
    """
    if not isinstance(name, str) or not name.strip():
        return True
    flat = " ".join(name.split()).lower()
    if flat in _PLACEHOLDER_PREPARER_NAMES or flat in _PLACEHOLDER_FILLER_WORDS:
        return True
    return bool(_WRAPPED_PLACEHOLDER_RE.match(flat))


def _brand_preparer_name(brand):
    name = (brand or {}).get("name")
    if _is_placeholder_or_blank(name):
        return None
    return name.strip()


def _payload_preparer_name(value):
    """The payload's prepared_by, or None when it is blank or a placeholder.

    A real name is returned exactly as given, so its drawing is unchanged.
    """
    if _is_placeholder_or_blank(value):
        return None
    return value


def _default_preparer_mark(brand=None):
    """Return the preparer logo named in the brand settings, or None.

    The renderer does not search the disk for a mark. The logo comes from the payload ("preparer_logo_path", checked by the caller) or
    from "logo_path" in the brand file. A relative logo_path is read from the
    brand file's folder. With no logo, the cover falls back to the preparer
    name in type alone rather than failing.
    """
    brand = brand or {}
    logo = brand.get("logo_path")
    if not logo:
        return None
    if not isinstance(logo, str):
        raise PayloadError('ERROR: brand file key "logo_path" must be text (a file path), '
                           'got %s. No report was made.' % _describe(logo))
    if not os.path.isabs(logo) and brand.get("_dir"):
        logo = os.path.normpath(os.path.join(brand["_dir"], logo))
    if not os.path.exists(logo):
        print(f"\n  *** PREPARER LOGO NOT FOUND: {logo}\n"
              f"      the cover will show the preparer name without a logo ***\n",
              file=sys.stderr)
        return None
    return logo


def _get_branded_logo(logo_path, hex_color):
    """Recolor a white/single-color PNG to a brand color, preserving alpha.
    Cached next to original as <name>.<colorhex>.png so we only do it once."""
    import os
    if not logo_path or not os.path.exists(logo_path):
        return logo_path
    color_tag = hex_color.lstrip('#').lower()
    base, ext = os.path.splitext(logo_path)
    cached = f"{base}.{color_tag}{ext}"
    if os.path.exists(cached):
        return cached
    try:
        from PIL import Image
        img = Image.open(logo_path).convert('RGBA')
        h = hex_color.lstrip('#')
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        new_data = []
        for px in img.getdata():
            pr, pg, pb, pa = px
            if pa > 0:
                new_data.append((r, g, b, pa))
            else:
                new_data.append(px)
        img.putdata(new_data)
        img.save(cached)
        return cached
    except Exception:
        return logo_path


def cover_page(canvas, doc):
    """Dark cover page background."""
    canvas.saveState()
    # Full-page dark background
    canvas.setFillColor(INK)
    canvas.rect(0, 0, W, H, fill=1, stroke=0)

    # ── CLIENT logo, top-left ────────────────────────────────────────────────
    # Top-left is ALWAYS the client.
    # Sized to its true aspect ratio inside a box — client logos are often wide
    # horizontal lockups, and a small fixed square renders them postage-stamp small.
    #
    # THE LIGHT CHIP is not decoration. Client logos frequently arrive as JPGs with a
    # baked white background (no alpha), and mask='auto' cannot key that out. Keying
    # white programmatically is not an option either — logos contain white internally
    # (lettering, white areas of an illustration), so a global white->alpha punches
    # holes in the artwork. A light rounded panel is the lossless answer on a dark cover.
    logo_path = getattr(doc, 'logo_path', None)
    logo_color = getattr(doc, 'logo_color', None)
    if logo_path:
        try:
            import os as _os
            # RELATIVE PATHS: a payload written by a script may store the logo relative
            # to some project folder, so rendering from any other working directory
            # resolves to nothing and the logo vanishes. Resolve against the declared
            # base, then the payload's own directory, before giving up; the except
            # below then reports a logo that still cannot be found.
            if not _os.path.isabs(logo_path):
                for base in filter(None, [getattr(doc, 'asset_base', None),
                                          getattr(doc, 'payload_dir', None)]):
                    cand = _os.path.normpath(_os.path.join(base, logo_path))
                    if _os.path.exists(cand):
                        logo_path = cand
                        break
            if not _os.path.exists(logo_path):
                raise FileNotFoundError(logo_path)
            from PIL import Image as _PILImage
            _img = _PILImage.open(logo_path)
            iw, ih = _img.size

            # THE CHIP IS CONDITIONAL — this is the part that makes the layout universal.
            #   * Transparent logo (PNG w/ alpha, incl. white marks recoloured via
            #     logo_color): draw straight onto the dark cover. A chip would be wrong
            #     and a white-on-white logo would VANISH.
            #   * Opaque logo (JPG, flattened PNG): it carries a baked white background
            #     that mask='auto' cannot key out, so it needs the chip. Keying white
            #     programmatically is not an option — logos contain white internally.
            has_alpha = _img.mode in ("RGBA", "LA") or (
                _img.mode == "P" and "transparency" in _img.info)
            if has_alpha:
                a = _img.convert("RGBA").getchannel("A")
                has_alpha = a.getextrema()[0] < 250   # genuinely transparent pixels present

            render_path = _get_branded_logo(logo_path, logo_color) if logo_color else logo_path
            if has_alpha:
                # Aspect-fit into LOGO_BOX is THE DEFAULT for every client, so a new
                # company gets correct proportions with no per-payload tuning. A small
                # fixed square would crush stacked wordmarks to tiny type.
                # A payload may still pass logo_box [w, h] to override.
                #
                # WARNING: EDIT THIS FILE WITH A UTF-8-AWARE TOOL ONLY. Some editors
                # and shell round-trips read UTF-8 as a legacy code page and silently
                # corrupt every middot and em-dash (and may add a BOM). The damage is
                # invisible in the source and only shows as garbled separators on a
                # rendered cover.
                lbox = getattr(doc, 'logo_box', None) or LOGO_BOX
                bw, bh = float(lbox[0]), float(lbox[1])
                sc = min(bw / iw, bh / ih)
                dw, dh = iw * sc, ih * sc
                # Centre on the SAME band the preparer mark occupies. Derived from
                # PREPARER_MARK_PT, never restated as a literal, so changing the mark
                # size cannot leave the client logo off-centre.
                canvas.drawImage(render_path, 60, H - 132 + (PREPARER_MARK_PT - dh) / 2,
                                 width=dw, height=dh, mask='auto',
                                 preserveAspectRatio=True)
            else:
                # Opaque logos only: they would otherwise show as a white box on the
                # dark cover. Aspect-fitted inside OPAQUE_LOGO_BOX because these are
                # usually wide horizontal lockups.
                box_w, box_h = (getattr(doc, 'logo_box', None) or OPAQUE_LOGO_BOX)
                scale = min(box_w / iw, box_h / ih)
                dw, dh = iw * scale, ih * scale
                pad = OPAQUE_CHIP_PAD
                chip_h = dh + pad * 2
                # CENTRE the chip on the same optical line as the preparer mark.
                #
                # Do not put the chip's BOTTOM on H-132 (the mark's baseline): the
                # mark is PREPARER_MARK_PT tall and a chip is usually shorter, so a
                # bottom-aligned chip sits visibly low next to the mark. Centring on
                # the mark's band matches what the transparent branch above does.
                chip_x = 60.0
                chip_y = H - 132 + (PREPARER_MARK_PT - chip_h) / 2.0
                canvas.setFillColor(OPAQUE_CHIP_FILL)
                canvas.roundRect(chip_x, chip_y, dw + pad * 2, chip_h,
                                 OPAQUE_CHIP_RADIUS, fill=1, stroke=0)
                canvas.drawImage(render_path, chip_x + pad, chip_y + pad, width=dw, height=dh,
                                 mask='auto', preserveAspectRatio=True)
        except Exception as _e:
            # NEVER silent. A dropped client logo is invisible in a PDF nobody diffs.
            # The render still completes — a missing logo must not block a deliverable —
            # but it says so loudly enough to catch before the report goes out.
            import sys as _sys
            print(f"\n  *** CLIENT LOGO NOT RENDERED: {_e}\n"
                  f"      cover will be missing the top-left logo — fix before sending ***\n",
                  file=_sys.stderr)

    # ── PREPARER block, top-right ────────────────────────────────────────────
    # Preparer mark + "Prepared by". Right side, opposite the client — so the cover
    # reads "this report is ABOUT them, BY us" at a glance.
    # SIZE, not colour, is what makes a dark or gradient mark read on the #141414
    # cover: drawn small, colours close in value to the background blur into a
    # smudge. Do not shrink the mark below ~70pt.
    prep_name = getattr(doc, 'prepared_by', None)
    prep_logo = getattr(doc, 'preparer_logo_path', None)
    # Read from PREPARER_MARK_PT, never a literal, so the constant really controls
    # the mark it names. A constant the code does not read looks like a control
    # and is not one.
    mark = PREPARER_MARK_PT
    mark_x, mark_y = W - 60 - mark, H - 132
    if prep_logo:
        try:
            canvas.drawImage(prep_logo, mark_x, mark_y, width=mark, height=mark,
                             mask='auto', preserveAspectRatio=True)
        except Exception:
            pass
    if prep_name:
        # Right-aligned to the left of the mark, optically centred on it.
        text_right = (mark_x - 14) if prep_logo else (W - 60)
        centre_y = mark_y + mark / 2
        # Sized to hold its own against the mark without matching it — the mark
        # should lead, but not overpower. 8.5 / 15 keeps that balance.
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(HexColor("#8a8a8a"))
        canvas.drawRightString(text_right, centre_y + 9, "PREPARED BY")
        canvas.setFont("Helvetica-Bold", 15)
        canvas.setFillColor(HexColor("#F2EFE9"))
        canvas.drawRightString(text_right, centre_y - 12, prep_name)

    # Giant ghost score in background
    score = doc.geo_score if hasattr(doc, 'geo_score') else 36
    canvas.setFont("Helvetica-Bold", 320)
    canvas.setFillColor(HexColor("#1f1f1f"))
    canvas.drawRightString(W - 20, H * 0.35, str(score))

    # Bottom rule
    canvas.setStrokeColor(HexColor("#2a2a2a"))
    canvas.setLineWidth(0.5)
    canvas.line(60, 80, W - 60, 80)

    # Bottom-left meta
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(HexColor("#555555"))
    # The preparer has a prominent top-right block, so the cover footer is just the
    # confidentiality mark — repeating the name here would read as duplication.
    canvas.drawString(60, 58, "Confidential")
    canvas.drawString(60, 46, f"Generated {datetime.now().strftime('%B %d, %Y')}")

    # Bottom-right version
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(HexColor("#444444"))
    canvas.drawRightString(W - 60, 58, "v2  ·  2026")

    canvas.restoreState()


def content_page(canvas, doc):
    """Header/footer for content pages."""
    canvas.saveState()

    # Top accent line
    canvas.setStrokeColor(TEAL)
    canvas.setLineWidth(2)
    canvas.line(50, H - 36, W - 50, H - 36)

    # Header text
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(50, H - 30, "GEO + SEO AUDIT REPORT")

    brand = doc.brand_name if hasattr(doc, 'brand_name') else ""
    canvas.drawRightString(W - 50, H - 30, brand.upper())

    # Footer rule
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(50, 42, W - 50, 42)

    # Footer text
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(50, 28, "Confidential")
    canvas.drawCentredString(W / 2, 28, f"Page {doc.page}")
    date_str = doc.audit_date if hasattr(doc, 'audit_date') else ""
    canvas.drawRightString(W - 50, 28, date_str)

    canvas.restoreState()


# ════════════════════════════════════════════════════════════════
# STYLES
# ════════════════════════════════════════════════════════════════

def build_styles():
    s = {}

    s['cover_eyebrow'] = ParagraphStyle(
        'cover_eyebrow', fontName='Helvetica', fontSize=10,
        textColor=TEAL, spaceAfter=20, leading=12,
        tracking=3,
    )
    s['cover_title'] = ParagraphStyle(
        'cover_title', fontName='Helvetica-Bold', fontSize=44,
        textColor=WHITE, spaceAfter=12, leading=48,
    )
    s['cover_client'] = ParagraphStyle(
        'cover_client', fontName='Helvetica', fontSize=12,
        textColor=HexColor("#666666"), spaceAfter=40,
    )
    # NOTE: `tracking` is inert here — ReportLab's Paragraph ignores it (the cover eyebrow
    # fakes letterspacing with &nbsp; for exactly this reason). Not faking it on this label;
    # the spacing fix is the leading/spaceAfter below.
    s['cover_score_label'] = ParagraphStyle(
        'cover_score_label', fontName='Helvetica-Bold', fontSize=10,
        textColor=TEAL, leading=12, spaceAfter=8,
    )
    s['cover_score_sub'] = ParagraphStyle(
        'cover_score_sub', fontName='Helvetica', fontSize=12,
        textColor=HexColor("#9A9A9A"), leading=16, spaceAfter=0,
    )
    s['section_num'] = ParagraphStyle(
        'section_num', fontName='Helvetica', fontSize=9,
        textColor=TEAL, spaceAfter=4,
    )
    s['section_title'] = ParagraphStyle(
        'section_title', fontName='Helvetica-Bold', fontSize=22,
        textColor=INK, spaceAfter=8, leading=26,
    )
    s['subsection'] = ParagraphStyle(
        'subsection', fontName='Helvetica-Bold', fontSize=14,
        textColor=INK, spaceBefore=16, spaceAfter=6, leading=18,
    )
    s['body'] = ParagraphStyle(
        'body', fontName='Helvetica', fontSize=10,
        textColor=INK, spaceAfter=6, leading=15,
        alignment=TA_JUSTIFY,
    )
    s['body_light'] = ParagraphStyle(
        'body_light', fontName='Helvetica', fontSize=10,
        textColor=MUTED, spaceAfter=6, leading=15,
    )
    s['finding_title'] = ParagraphStyle(
        'finding_title', fontName='Helvetica-Bold', fontSize=10.5,
        textColor=INK, spaceAfter=2, leading=14,
    )
    s['finding_desc'] = ParagraphStyle(
        # 10/14 to match action_item and the front-half body copy. A smaller size
        # here would make every page from Key Findings onward a half-point smaller
        # than the pages before it — a step visible mid-document.
        'finding_desc', fontName='Helvetica', fontSize=10,
        textColor=MUTED, spaceAfter=8, leading=14,
        leftIndent=0,
    )
    s['action_item'] = ParagraphStyle(
        'action_item', fontName='Helvetica', fontSize=10,
        textColor=INK, spaceAfter=5, leading=14,
        leftIndent=20, bulletIndent=8,
    )
    s['action_head'] = ParagraphStyle(
        'action_head', fontName='Helvetica-Bold', fontSize=12,
        textColor=INK, spaceBefore=14, spaceAfter=4, leading=16,
    )
    s['action_sub'] = ParagraphStyle(
        'action_sub', fontName='Helvetica', fontSize=9,
        textColor=MUTED, spaceAfter=8,
    )
    s['week_title'] = ParagraphStyle(
        'week_title', fontName='Helvetica-Bold', fontSize=11,
        textColor=TEAL, spaceBefore=12, spaceAfter=4,
    )
    s['small'] = ParagraphStyle(
        'small', fontName='Helvetica', fontSize=8,
        textColor=MUTED, spaceAfter=4, leading=11,
    )
    s['disclaimer'] = ParagraphStyle(
        'disclaimer', fontName='Helvetica', fontSize=7.5,
        textColor=MUTED, spaceAfter=4, leading=10,
        alignment=TA_CENTER,
    )
    return s


# ════════════════════════════════════════════════════════════════
# REPORT BUILDER
# ════════════════════════════════════════════════════════════════

_BARE_AMPERSAND = re.compile(r"&(?!(?:[A-Za-z][A-Za-z0-9]*|#[0-9]+|#[xX][0-9A-Fa-f]+);)")


def _name_markup(text):
    """Make a plain name or web address safe inside marked-up text.

    ReportLab reads "&" as the start of a code, so "R&D Labs" would print as
    "R&D; Labs". An "&" that already starts a finished code (such as &amp;) is
    left alone.
    """
    return _BARE_AMPERSAND.sub("&amp;", str(text))


def generate_report(data, output_path, brand=None):
    """Render `data` (the payload dict) to a PDF at `output_path`.

    `brand` is the brand settings dict (see load_brand_settings). When it is
    None the brand file is looked up the same way the command line does,
    using data["_payload_dir"] as the payload's folder if set. Raises
    PreparerNotSet, before anything is written, when no preparer name exists.
    """
    check_payload_types(data)
    if brand is None:
        brand = load_brand_settings(find_brand_file(payload_dir=data.get("_payload_dir")))
    # Preparer name: payload first, then the brand file, else stop. Never a
    # placeholder, and never a blank name, wherever it comes from.
    prepared_by = _payload_preparer_name(data.get("prepared_by")) or _brand_preparer_name(brand)
    if not prepared_by:
        raise PreparerNotSet(PREPARER_NOT_SET_MESSAGE)
    warn_missing_required_keys(data)

    brand_name = data.get("brand_name", "Client")
    url = data.get("url", "")
    date = data.get("date", datetime.now().strftime("%Y-%m-%d"))
    geo_score = data.get("geo_score", 0)

    # ---- THE COMPOSITE MUST MATCH WHAT THE METHODOLOGY PAGE CLAIMS ------------------
    # The Methodology page states a weighted average with these exact weights. Without a
    # check, a payload builder that computes something else (a plain mean, say) produces
    # a report whose stated method contradicts its printed score.
    #
    # So the weights are the standard, and this validator enforces them. It does NOT
    # silently rewrite the headline number — it prints loudly, because a report whose
    # stated method contradicts its printed score is the defect, not the number.
    GEO_WEIGHTS = {"ai_citability": 0.25, "brand_authority": 0.20, "content_eeat": 0.20,
                   "technical": 0.15, "schema": 0.10, "platform_optimization": 0.10}
    _sc = data.get("scores") or {}
    if _sc and set(GEO_WEIGHTS) <= set(_sc):
        _exact = sum(_sc[k] * w for k, w in GEO_WEIGHTS.items())
        _weighted = round(_exact)
        # An exact half may be rounded either way; anything further off is a mismatch.
        if abs(geo_score - _exact) > 0.5 + 1e-6:
            import sys as _s
            print(f"\n  *** COMPOSITE MISMATCH: payload geo_score={geo_score} but the weighted "
                  f"average of the six dimensions is {_weighted}.\n"
                  f"      The Methodology page states a weighted average, so this report would "
                  f"describe a method it did not use.\n"
                  f"      Fix the payload (or the weights) before sending. ***\n", file=_s.stderr)
    elif _sc:
        import sys as _s
        print(f"\n  *** Cannot verify the composite: scores missing "
              f"{sorted(set(GEO_WEIGHTS) - set(_sc))} ***\n", file=_s.stderr)
    baseline_score = data.get("baseline_score", None)
    baseline_label = data.get("baseline_label", "Baseline")
    current_label = data.get("current_label", "Current")
    scores = data.get("scores", {})
    baseline_scores = data.get("baseline_scores", {})
    comparison_stats = data.get("comparison_stats", [])
    platforms = data.get("platforms", {})
    crawler_access = data.get("crawler_access", {})
    findings = data.get("findings", [])
    quick_wins = data.get("quick_wins", [])
    medium_term = data.get("medium_term", [])
    strategic = data.get("strategic", [])
    executive_summary = data.get("executive_summary", "")
    week_plan = data.get("week_plan", {})

    # Format date for display
    try:
        display_date = datetime.strptime(date, "%Y-%m-%d").strftime("%B %d, %Y")
    except:
        display_date = date

    # Doc setup with two page templates
    doc = BaseDocTemplate(
        output_path,
        pagesize=letter,
        topMargin=55,
        bottomMargin=65,
        leftMargin=60,
        rightMargin=60,
    )
    doc.geo_score = geo_score
    doc.baseline_score = baseline_score
    doc.brand_name = brand_name
    doc.audit_date = display_date
    doc.logo_path = data.get("logo_path", None)
    doc.logo_color = data.get("logo_color", None)
    doc.prepared_by = prepared_by
    doc.preparer_logo_path = data.get("preparer_logo_path") or _default_preparer_mark(brand)
    # Base for resolving a RELATIVE logo_path (see cover_page). Payloads may declare
    # asset_base; a calling script may also set _payload_dir to the payload's folder.
    doc.logo_box = data.get("logo_box")
    doc.asset_base = data.get("asset_base")
    doc.payload_dir = data.get("_payload_dir")

    frame_cover = Frame(60, 80, W - 120, H - 160, id='cover')
    frame_content = Frame(60, 65, W - 120, H - 120, id='content')

    doc.addPageTemplates([
        PageTemplate(id='Cover', frames=frame_cover, onPage=cover_page),
        PageTemplate(id='Content', frames=frame_content, onPage=content_page),
    ])

    st = build_styles()
    el = []  # elements

    usable_width = W - 120  # 492 pts

    # ─────────────────────────────────────────────────────────
    # COVER PAGE
    # ─────────────────────────────────────────────────────────
    el.append(Spacer(1, 60))
    # &nbsp; is load-bearing: ReportLab's Paragraph COLLAPSES consecutive whitespace,
    # so the wide gaps written as plain double/triple spaces rendered as single ones
    # and the eyebrow read "G E O + S E O A U D I T" — SEO and AUDIT run together.
    el.append(Paragraph(
        "G E O &nbsp;&nbsp;+&nbsp;&nbsp; S E O &nbsp;&nbsp;&nbsp;&nbsp; A U D I T",
        st['cover_eyebrow']))
    el.append(Paragraph(
        f"Generative Engine<br/>Optimization <font color='#00C9B8'>Report</font>",
        st['cover_title']
    ))
    # Brand-colored client + url (cream brand name, gold URL)
    brand_text_color = data.get("brand_text_color", "#EEE9DF")  # cream
    brand_accent_color = data.get("brand_accent_color", "#C79977")  # gold
    el.append(Paragraph(
        f"<font color='{brand_text_color}'><b>{_name_markup(brand_name)}</b></font>"
        f"  <font color='{brand_accent_color}'>·</font>  "
        f"<font color='{brand_accent_color}'>{_name_markup(url)}</font>",
        st['cover_client']
    ))

    el.append(Spacer(1, 20))

    # Score block on cover
    score_col = score_color(geo_score).hexval()
    # SPACING. leading exceeds fontSize and each line carries real space after it;
    # with leading equal to the 72pt size and no space after, the numeral, label and
    # band sentence crowd together with no room for descenders.
    #
    # The "/ 100" sits INSIDE the numeral's own paragraph so it shares the score's
    # baseline instead of dangling on the line below it.
    cover_score_style = ParagraphStyle(
        'cover_score_big', fontName='Helvetica-Bold', fontSize=72,
        textColor=score_color(geo_score), spaceAfter=12, leading=78,
    )
    el.append(Paragraph(
        f"{geo_score}<font size=22 color='#6A6A6A'>&nbsp;/&nbsp;100</font>",
        cover_score_style))
    el.append(Paragraph("GEO SCORE", st['cover_score_label']))
    el.append(Paragraph(f"{score_label(geo_score)} — {'Significant AI Visibility Gaps' if geo_score < 50 else 'Moderate AI Visibility' if geo_score < 70 else 'Strong AI Visibility'}", st['cover_score_sub']))

    # Delta subtitle (only if baseline provided)
    if baseline_score is not None:
        delta = geo_score - baseline_score
        delta_sign = "+" if delta >= 0 else ""
        delta_color = "#00C9B8" if delta >= 0 else "#D63A3A"
        # The word must match the direction: it said "Up from" even when the score fell.
        delta_word = "Up from" if delta > 0 else "Down from" if delta < 0 else "Unchanged from"
        el.append(Spacer(1, 6))
        el.append(Paragraph(
            f"<font color='#888888'>{delta_word}</font> <b>{baseline_score}/100</b> "
            f"<font color='#888888'>in {baseline_label}</font> &nbsp;&nbsp;"
            f"<font color='{delta_color}'><b>{delta_sign}{delta} points</b></font>",
            ParagraphStyle('cover_delta', fontName='Helvetica', fontSize=11,
                           textColor=HexColor("#cccccc"), alignment=TA_LEFT,
                           spaceAfter=0, leading=14)
        ))

    # ── OPTIONAL cover callout — renders ONLY when the payload sets `cover_callout`.
    # For a page-1 headline the score alone does not carry, such as a notable change
    # worth flagging even when the score moves little.
    #
    # DEFAULT-OFF BY CONSTRUCTION. A payload without the key takes none of this
    # branch, so its cover is identical to one drawn without the feature. The standard
    # template is not changed — this is an opt-in slot beside it.
    #
    # Copy lives in the PAYLOAD, never here, so wording is a per-report decision and
    # this renderer stays client-agnostic.
    callout = data.get("cover_callout") or {}
    if callout.get("headline"):
        accent = callout.get("accent", TEAL.hexval())
        cells = [Paragraph(
            callout["headline"].upper(),
            ParagraphStyle('cover_callout_h', fontName='Helvetica-Bold', fontSize=10.5,
                           textColor=HexColor(accent), alignment=TA_LEFT,
                           leading=14, spaceAfter=4)
        )]
        if callout.get("body"):
            cells.append(Paragraph(
                callout["body"],
                ParagraphStyle('cover_callout_b', fontName='Helvetica', fontSize=10,
                               textColor=HexColor("#D6D2CB"), alignment=TA_LEFT,
                               leading=14, spaceAfter=0)
            ))
        # 20pt gap: the cover crowds easily (see the score block spacing note
        # above). Give this real separation from the delta line.
        el.append(Spacer(1, 20))
        panel = Table([[cells]], colWidths=[usable_width * 0.78])
        # hAlign LEFT is REQUIRED, not cosmetic. ReportLab centres a Table narrower than
        # its frame, which would float this panel ~100pt right of the cover's left margin
        # while the title, score, GEO SCORE label and delta line all sit flush left.
        # Only a rasterised page shows this; the text layer extracts the same either way.
        panel.hAlign = 'LEFT'
        panel.setStyle(TableStyle([
            ('BACKGROUND',    (0, 0), (-1, -1), HexColor("#1C2422")),
            ('LINEBEFORE',    (0, 0), (0, -1), 3, HexColor(accent)),
            ('LEFTPADDING',   (0, 0), (-1, -1), 13),
            ('RIGHTPADDING',  (0, 0), (-1, -1), 13),
            ('TOPPADDING',    (0, 0), (-1, -1), 11),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 11),
            ('VALIGN',        (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        el.append(panel)

    el.append(NextPageTemplate('Content'))
    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 01 — EXECUTIVE SUMMARY
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("01", st['section_num']))
    el.append(Paragraph("Executive Summary", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 10))

    if executive_summary:
        el.append(Paragraph(executive_summary, st['body']))
    el.append(Spacer(1, 12))

    # Key stats row
    stat_data = [
        [
            Paragraph(f"<font size='28' color='{score_color(geo_score).hexval()}'><b>{geo_score}</b></font><br/><font size='8' color='#7A7268'>/ 100  GEO Score</font>", ParagraphStyle('stat', alignment=TA_CENTER, fontName='Helvetica', fontSize=10, leading=14)),
            Paragraph(f"<font size='28' color='#D63A3A'><b>{len([f for f in findings if f.get('severity') == 'critical'])}</b></font><br/><font size='8' color='#7A7268'>Critical Issues</font>", ParagraphStyle('stat2', alignment=TA_CENTER, fontName='Helvetica', fontSize=10, leading=14)),
            Paragraph(f"<font size='28' color='#C47B1A'><b>{len([f for f in findings if f.get('severity') == 'high'])}</b></font><br/><font size='8' color='#7A7268'>Warnings</font>", ParagraphStyle('stat3', alignment=TA_CENTER, fontName='Helvetica', fontSize=10, leading=14)),
            Paragraph(f"<font size='28' color='#00C9B8'><b>{len(quick_wins) + len(medium_term) + len(strategic)}</b></font><br/><font size='8' color='#7A7268'>Action Items</font>", ParagraphStyle('stat4', alignment=TA_CENTER, fontName='Helvetica', fontSize=10, leading=14)),
        ]
    ]
    stat_table = Table(stat_data, colWidths=[usable_width / 4] * 4)
    stat_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), LIGHT_BG),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 16),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 16),
        ('LINEAFTER', (0, 0), (-2, -1), 0.5, RULE),
        ('ROUNDEDCORNERS', [6, 6, 6, 6]),
    ]))
    el.append(stat_table)
    el.append(Spacer(1, 8))

    # Then vs Now comparison block (only if comparison_stats provided)
    if comparison_stats:
        el.append(Spacer(1, 14))
        el.append(Paragraph("Then vs. Now", st['subsection']))
        el.append(Spacer(1, 6))

        compare_header = [
            Paragraph("<b>Metric</b>", ParagraphStyle('ch1', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
            Paragraph(f"<b>{baseline_label}</b>", ParagraphStyle('ch2', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE, alignment=TA_CENTER)),
            Paragraph(f"<b>{current_label}</b>", ParagraphStyle('ch3', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE, alignment=TA_CENTER)),
        ]
        compare_rows = [compare_header]
        for row in comparison_stats:
            metric = row.get("metric", "")
            baseline_val = row.get("baseline", "")
            current_val = row.get("current", "")
            compare_rows.append([
                Paragraph(f"<b>{metric}</b>", ParagraphStyle('cm', fontName='Helvetica', fontSize=10, textColor=INK)),
                Paragraph(f"<font color='#7A7268'>{baseline_val}</font>", ParagraphStyle('cb', fontName='Helvetica', fontSize=10, textColor=MUTED, alignment=TA_CENTER)),
                Paragraph(f"<font color='#1A9E6B'><b>{current_val}</b></font>", ParagraphStyle('cc', fontName='Helvetica-Bold', fontSize=10, textColor=GREEN, alignment=TA_CENTER)),
            ])
        compare_table = Table(compare_rows, colWidths=[usable_width * 0.45, usable_width * 0.275, usable_width * 0.275])
        compare_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), INK),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
            ('GRID', (0, 0), (-1, -1), 0.5, RULE),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('LEFTPADDING', (0, 0), (-1, -1), 10),
            ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ]))
        el.append(compare_table)

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 02 — OVERALL GEO SCORE
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("02", st['section_num']))
    el.append(Paragraph("Overall GEO Score", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 16))

    # Gauge layout — dual gauges if baseline provided, else single centered
    if baseline_score is not None:
        # Dual gauge: baseline (left) → current (right) with delta in middle
        gauge_baseline = ScoreArc(baseline_score, size=130)
        gauge_current = ScoreArc(geo_score, size=130)
        delta = geo_score - baseline_score
        delta_sign = "+" if delta >= 0 else ""
        delta_color = GREEN if delta >= 0 else RED

        delta_para = Paragraph(
            f"<font size='28' color='{delta_color.hexval()}'><b>{delta_sign}{delta}</b></font><br/>"
            f"<font size='9' color='#7A7268'>POINTS</font>",
            ParagraphStyle('delta_mid', alignment=TA_CENTER, fontName='Helvetica-Bold', fontSize=24, leading=30)
        )

        baseline_label_para = Paragraph(
            f"<font color='#7A7268'><b>{baseline_label.upper()}</b></font>",
            ParagraphStyle('lbl_b', alignment=TA_CENTER, fontName='Helvetica-Bold', fontSize=9, textColor=MUTED, leading=12)
        )
        current_label_para = Paragraph(
            f"<font color='#1A9E6B'><b>{current_label.upper()}</b></font>",
            ParagraphStyle('lbl_c', alignment=TA_CENTER, fontName='Helvetica-Bold', fontSize=9, textColor=GREEN, leading=12)
        )

        col_w = usable_width / 3
        dual_table = Table([
            [baseline_label_para, "", current_label_para],
            [gauge_baseline, delta_para, gauge_current],
        ], colWidths=[col_w, col_w, col_w])
        dual_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, 0), 0),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
        ]))
        el.append(dual_table)

        el.append(Spacer(1, 8))
        el.append(Paragraph(
            f"<font color='{score_color(geo_score).hexval()}'><b>{score_label(geo_score)}</b></font>",
            ParagraphStyle('score_center', alignment=TA_CENTER, fontName='Helvetica-Bold', fontSize=14, textColor=INK, spaceAfter=4)
        ))
        el.append(Paragraph(
            f"{_name_markup(brand_name)} moved from <b>{score_label(baseline_score)} ({baseline_score}/100)</b> "
            f"to <b>{score_label(geo_score)} ({geo_score}/100)</b> — a {delta_sign}{delta}-point change over the {baseline_label} measurement window.",
            ParagraphStyle('score_desc', alignment=TA_CENTER, fontName='Helvetica', fontSize=10, textColor=MUTED, spaceAfter=16, leading=14)
        ))
    else:
        # Single centered gauge (original behavior)
        gauge = ScoreArc(geo_score, size=180)
        gauge_table = Table([[gauge]], colWidths=[usable_width])
        gauge_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        el.append(gauge_table)

        el.append(Spacer(1, 6))
        el.append(Paragraph(
            f"<font color='{score_color(geo_score).hexval()}'><b>{score_label(geo_score)}</b></font>",
            ParagraphStyle('score_center', alignment=TA_CENTER, fontName='Helvetica-Bold', fontSize=14, textColor=INK, spaceAfter=4)
        ))
        el.append(Paragraph(
            f"A score of {geo_score}/100 places {_name_markup(brand_name)} in the <b>{score_label(geo_score)}</b> range. "
            f"{data['score_statement'] if data.get('score_statement') else 'The site is largely invisible to AI-powered search engines.' if geo_score < 50 else 'The site has moderate visibility to AI search engines.' if geo_score < 70 else 'The site has strong AI search visibility.'}",
            ParagraphStyle('score_desc', alignment=TA_CENTER, fontName='Helvetica', fontSize=10, textColor=MUTED, spaceAfter=16, leading=14)
        ))

    # Score scale reference
    scale_data = [
        [
            Paragraph("<font color='#D63A3A'><b>0-39</b></font><br/><font size='7'>Critical</font>", ParagraphStyle('s1', alignment=TA_CENTER, fontSize=9, leading=12)),
            Paragraph("<font color='#C47B1A'><b>40-59</b></font><br/><font size='7'>Below Avg</font>", ParagraphStyle('s2', alignment=TA_CENTER, fontSize=9, leading=12)),
            Paragraph("<font color='#00C9B8'><b>60-79</b></font><br/><font size='7'>Good</font>", ParagraphStyle('s3', alignment=TA_CENTER, fontSize=9, leading=12)),
            Paragraph("<font color='#1A9E6B'><b>80-100</b></font><br/><font size='7'>Excellent</font>", ParagraphStyle('s4', alignment=TA_CENTER, fontSize=9, leading=12)),
        ]
    ]
    scale_table = Table(scale_data, colWidths=[usable_width / 4] * 4)
    scale_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, 0), HexColor("#fde8e8")),
        ('BACKGROUND', (1, 0), (1, 0), HexColor("#fef3e0")),
        ('BACKGROUND', (2, 0), (2, 0), HexColor("#e0f7f5")),
        ('BACKGROUND', (3, 0), (3, 0), HexColor("#dff5e9")),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
    ]))
    el.append(scale_table)
    el.append(Spacer(1, 20))

    # Category scores
    el.append(Paragraph("Category Breakdown", st['subsection']))
    el.append(Spacer(1, 6))

    category_map = {
        "AI Citability": ("ai_citability", scores.get("ai_citability", 0)),
        "Schema Markup": ("schema", scores.get("schema", 0)),
        "Brand Authority": ("brand_authority", scores.get("brand_authority", 0)),
        "Technical SEO": ("technical", scores.get("technical", 0)),
        "Content & E-E-A-T": ("content_eeat", scores.get("content_eeat", 0)),
        "Platform Optimization": ("platform_optimization", scores.get("platform_optimization", 0)),
    }

    if baseline_scores:
        # Dual-bar layout: baseline (muted) above, current (full color) below
        for label, (key, sc) in category_map.items():
            base_sc = baseline_scores.get(key, 0)
            delta = sc - base_sc
            delta_sign = "+" if delta >= 0 else ""
            delta_color = GREEN if delta >= 0 else RED

            row_para = Paragraph(
                f"<font size='10' color='#141414'><b>{label}</b></font> &nbsp;"
                f"<font size='8' color='{delta_color.hexval()}'><b>{delta_sign}{delta}</b></font>",
                ParagraphStyle('cat_lbl', fontName='Helvetica', fontSize=10, leading=12)
            )
            # Baseline bar (muted) above, current bar (full color) below.
            # KeepTogether so a page break can never strand the category header
            # at the foot of one page with its bars on the next.
            el.append(KeepTogether([
                row_para,
                Spacer(1, 2),
                HorizontalBar(f"  {baseline_label}", base_sc, bar_width=300, label_width=80, bar_height=8),
                HorizontalBar(f"  {current_label}", sc, bar_width=300, label_width=80, bar_height=14),
                Spacer(1, 8),
            ]))
    else:
        for label, (_, sc) in category_map.items():
            el.append(HorizontalBar(label, sc, bar_width=300, label_width=140))
            el.append(Spacer(1, 4))

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 03 — TOP 5 QUICK WINS
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("03", st['section_num']))
    el.append(Paragraph("Top 5 Quick Wins", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 12))

    for i, win in enumerate(quick_wins[:5], 1):
        text = win if isinstance(win, str) else win.get('action', '')
        num_style = ParagraphStyle('win_num', fontName='Helvetica-Bold', fontSize=24, textColor=TEAL, alignment=TA_CENTER, leading=28)
        desc_style = ParagraphStyle('win_desc', fontName='Helvetica', fontSize=10, textColor=INK, leading=14, spaceAfter=0)

        # Split title from description if " — " separator exists
        if " — " in text:
            parts = text.split(" — ", 1)
            title_text = parts[0]
            desc_text = parts[1] if len(parts) > 1 else ""
        elif "(" in text:
            title_text = text.split("(")[0].strip()
            desc_text = "(" + text.split("(", 1)[1] if "(" in text else ""
        else:
            title_text = text
            desc_text = ""

        title_style = ParagraphStyle('win_title', fontName='Helvetica-Bold', fontSize=11, textColor=INK, leading=14, spaceAfter=2)

        cell_content = [Paragraph(title_text, title_style)]
        if desc_text:
            cell_content.append(Paragraph(desc_text, ParagraphStyle('win_sub', fontName='Helvetica', fontSize=9, textColor=MUTED, leading=12)))

        row_data = [[
            Paragraph(str(i), num_style),
            cell_content
        ]]
        row_table = Table(row_data, colWidths=[40, usable_width - 50])
        row_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('LINEBELOW', (0, 0), (-1, -1), 0.5, RULE),
        ]))

        # Wrap multi-element cells
        if len(cell_content) > 1:
            inner = []
            for c in cell_content:
                inner.append(c)
            row_data2 = [[Paragraph(str(i), num_style), inner]]
            # ReportLab doesn't support list cells directly, use KeepTogether trick
            combined_para = Paragraph(
                f"<b>{title_text}</b><br/><font size='9' color='#7A7268'>{desc_text}</font>",
                ParagraphStyle('win_combined', fontName='Helvetica', fontSize=11, textColor=INK, leading=15, spaceAfter=0)
            )
            row_data = [[Paragraph(str(i), num_style), combined_para]]
            row_table = Table(row_data, colWidths=[40, usable_width - 50])
            row_table.setStyle(TableStyle([
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                ('LINEBELOW', (0, 0), (-1, -1), 0.5, RULE),
            ]))

        el.append(row_table)

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 04 — KEY FINDINGS
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("04", st['section_num']))
    el.append(Paragraph("Key Findings", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 10))

    severity_colors = {
        'critical': RED,
        'high': AMBER,
        'medium': TEAL,
        'low': GREEN,
        'pass': GREEN,
    }
    severity_labels = {
        'critical': 'CRITICAL',
        'high': 'WARNING',
        'medium': 'NOTE',
        'low': 'PASS',
        'pass': 'PASS',
    }

    for finding in findings:
        sev = finding.get("severity", "medium").lower()
        color = severity_colors.get(sev, MUTED)
        label = severity_labels.get(sev, sev.upper())
        title = finding.get("title", "")
        desc = finding.get("description", "")

        # Badge + title + desc as a KeepTogether block
        badge_style = ParagraphStyle(
            'badge_p', fontName='Helvetica-Bold', fontSize=8,
            textColor=WHITE, leading=10,
        )
        badge_bg_style = ParagraphStyle(
            'badge_bg', fontName='Helvetica-Bold', fontSize=8,
            textColor=WHITE, backColor=color,
            leading=12, spaceBefore=0, spaceAfter=2,
            leftIndent=4, rightIndent=4,
            borderPadding=(2, 6, 2, 6),
        )

        finding_block = []

        # Status dot + label line
        status_para = Paragraph(
            f"<font color='{color.hexval()}'>\u25cf</font>&nbsp;&nbsp;"
            f"<font color='{color.hexval()}'><b>{label}</b></font>",
            ParagraphStyle('sev_line', fontName='Helvetica-Bold', fontSize=9, textColor=color, spaceAfter=2, leading=12)
        )
        finding_block.append(status_para)
        finding_block.append(Paragraph(title, st['finding_title']))
        if desc:
            finding_block.append(Paragraph(desc, st['finding_desc']))
        finding_block.append(Spacer(1, 6))

        el.append(KeepTogether(finding_block))

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 05 — AI PLATFORM READINESS
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("05", st['section_num']))
    el.append(Paragraph("AI Platform Readiness", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 8))

    el.append(Paragraph(
        data.get("platforms_statement") or (
            "These scores reflect how likely your content is to be cited by each AI search platform. "
            "A score below 40 indicates significant barriers to citation on that platform."),
        st['body_light']
    ))
    el.append(Spacer(1, 12))

    for pname, pscore in platforms.items():
        el.append(HorizontalBar(pname, pscore, bar_width=280, label_width=150))
        el.append(Spacer(1, 6))

    el.append(Spacer(1, 16))

    # Platform table
    pt_header = [
        Paragraph("<b>AI Platform</b>", ParagraphStyle('pth', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
        Paragraph("<b>Score</b>", ParagraphStyle('pth2', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE, alignment=TA_CENTER)),
        Paragraph("<b>Status</b>", ParagraphStyle('pth3', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
    ]
    pt_data = [pt_header]
    for pname, pscore in platforms.items():
        sc = score_color(pscore)
        pt_data.append([
            Paragraph(pname, ParagraphStyle('ptc', fontName='Helvetica', fontSize=9, textColor=INK)),
            Paragraph(f"<font color='{sc.hexval()}'><b>{pscore}/100</b></font>", ParagraphStyle('ptc2', fontName='Helvetica-Bold', fontSize=9, alignment=TA_CENTER)),
            Paragraph(f"<font color='{sc.hexval()}'>{score_label(pscore)}</font>", ParagraphStyle('ptc3', fontName='Helvetica', fontSize=9)),
        ])

    pt = Table(pt_data, colWidths=[180, 80, usable_width - 260])
    pt.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), INK),
        ('BACKGROUND', (0, 1), (-1, -1), WHITE),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
        ('GRID', (0, 0), (-1, -1), 0.5, RULE),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
    ]))
    el.append(pt)

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 06 — AI CRAWLER ACCESS
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("06", st['section_num']))
    el.append(Paragraph("AI Crawler Access Status", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 8))

    el.append(Paragraph(
        data.get("crawlers_statement") or (
            "Blocking AI crawlers prevents AI platforms from citing your content. "
            "The table below shows which AI crawlers can currently access your site."),
        st['body_light']
    ))
    el.append(Spacer(1, 10))

    if crawler_access:
        cr_header = [
            Paragraph("<b>Crawler</b>", ParagraphStyle('crh', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
            Paragraph("<b>Platform</b>", ParagraphStyle('crh2', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
            Paragraph("<b>Status</b>", ParagraphStyle('crh3', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE, alignment=TA_CENTER)),
            Paragraph("<b>Recommendation</b>", ParagraphStyle('crh4', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
        ]
        cr_data = [cr_header]

        for cname, cinfo in crawler_access.items():
            if isinstance(cinfo, dict):
                status = cinfo.get("status", "Unknown")
                is_allowed = "ALLOW" in status.upper()
                status_color = GREEN if is_allowed else RED
                cr_data.append([
                    Paragraph(cname, ParagraphStyle('crc', fontName='Helvetica-Bold', fontSize=9, textColor=INK)),
                    Paragraph(cinfo.get("platform", ""), ParagraphStyle('crc2', fontName='Helvetica', fontSize=9, textColor=INK)),
                    Paragraph(f"<font color='{status_color.hexval()}'><b>{status}</b></font>", ParagraphStyle('crc3', fontName='Helvetica-Bold', fontSize=9, alignment=TA_CENTER)),
                    Paragraph(cinfo.get("recommendation", ""), ParagraphStyle('crc4', fontName='Helvetica', fontSize=8.5, textColor=MUTED, leading=11)),
                ])

        assert_cells_fit(
            [[r[0]] for r in cr_data[1:]], [108], "Helvetica-Bold", 9,
            label="crawler table, column 1 (agent name)")

        # Crawler column is 108pt.
        #
        # "Google-Extended" measures 74.5pt in Helvetica-Bold 9. A 90pt column with
        # 8pt padding each side leaves 74.0pt, so it would overflow by HALF A POINT
        # and ReportLab would clip the last character ("Google-Extende"). At 108pt
        # the longest standard name has ~17pt of headroom, and assert_cells_fit()
        # above stops the build if a payload's crawler name does not fit.
        cr = Table(cr_data, colWidths=[108, 80, 100, usable_width - 288])
        cr.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), INK),
            ('BACKGROUND', (0, 1), (-1, -1), WHITE),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
            ('GRID', (0, 0), (-1, -1), 0.5, RULE),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ]))
        el.append(cr)

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 07 — 30-DAY ACTION PLAN
    # ─────────────────────────────────────────────────────────
    el.append(Paragraph("07", st['section_num']))
    el.append(Paragraph("30-Day Action Plan", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 10))

    # Week-by-week plan
    weeks = week_plan if week_plan else {}

    if not weeks:
        # Build from quick_wins / medium_term / strategic
        el.append(Paragraph("Quick Wins (This Week)", st['action_head']))
        el.append(Paragraph("High impact, low effort — implement immediately.", st['action_sub']))
        for i, item in enumerate(quick_wins, 1):
            text = item if isinstance(item, str) else item.get('action', '')
            el.append(Paragraph(f"<b>{i}.</b>&nbsp;&nbsp;{text}", st['action_item']))

        el.append(Spacer(1, 8))
        el.append(Paragraph("Medium-Term Improvements (Weeks 2-3)", st['action_head']))
        el.append(Paragraph("Significant impact, moderate effort — content and technical changes.", st['action_sub']))
        for i, item in enumerate(medium_term, 1):
            text = item if isinstance(item, str) else item.get('action', '')
            el.append(Paragraph(f"<b>{i}.</b>&nbsp;&nbsp;{text}", st['action_item']))

        el.append(Spacer(1, 8))
        el.append(Paragraph("Strategic Initiatives (Week 4+)", st['action_head']))
        el.append(Paragraph("Long-term competitive advantage — ongoing investment.", st['action_sub']))
        for i, item in enumerate(strategic, 1):
            text = item if isinstance(item, str) else item.get('action', '')
            el.append(Paragraph(f"<b>{i}.</b>&nbsp;&nbsp;{text}", st['action_item']))
    else:
        for week_name, items in weeks.items():
            el.append(Paragraph(week_name, st['week_title']))
            for i, item in enumerate(items, 1):
                el.append(Paragraph(f"<b>{i}.</b>&nbsp;&nbsp;{item}", st['action_item']))

    el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # 08 — RECOMMENDED FIXES (detailed)
    # ─────────────────────────────────────────────────────────
    fixes = data.get("recommended_fixes", [])
    if fixes:
        el.append(Paragraph("08", st['section_num']))
        el.append(Paragraph("Recommended Fixes", st['section_title']))
        el.append(TealRule(usable_width))
        el.append(Spacer(1, 10))

        for i, fix in enumerate(fixes, 1):
            title = fix.get("title", "")
            desc = fix.get("description", "")
            impact = fix.get("impact", "High")

            impact_color = GREEN if impact.lower() == "high" else AMBER if impact.lower() == "medium" else MUTED

            fix_block = []
            fix_block.append(Paragraph(
                f"<font size='8' color='#7A7268'>Fix {i:02d} of {len(fixes):02d}</font>",
                ParagraphStyle('fix_idx', fontName='Helvetica', fontSize=8, textColor=MUTED, spaceAfter=2)
            ))
            fix_block.append(Paragraph(title, st['finding_title']))
            if desc:
                fix_block.append(Paragraph(desc, st['finding_desc']))
            fix_block.append(Paragraph(
                f"<font color='{impact_color.hexval()}'><b>{impact.upper()} IMPACT</b></font>",
                ParagraphStyle('impact_label', fontName='Helvetica-Bold', fontSize=8, textColor=impact_color, spaceAfter=8)
            ))
            fix_block.append(Spacer(1, 4))
            el.append(KeepTogether(fix_block))

        el.append(PageBreak())

    # ─────────────────────────────────────────────────────────
    # APPENDIX — METHODOLOGY
    # ─────────────────────────────────────────────────────────
    section_num = "09" if fixes else "08"
    el.append(Paragraph(section_num, st['section_num']))
    el.append(Paragraph("Appendix: Methodology", st['section_title']))
    el.append(TealRule(usable_width))
    el.append(Spacer(1, 10))

    # ⚠️ THIS PARAGRAPH IS A CLAIM ABOUT HOW THE SCORE WAS DERIVED. It is TRUE for payloads
    # built to this renderer's weights, and it must stay as written. Do not "fix" it.
    #
    # The guard that keeps it true is the COMPOSITE MISMATCH validator in
    # generate_report(), which prints loudly when a payload's geo_score does not match
    # the weighted average of its six category scores. It does not rewrite the headline
    # number, because in that case the defect is the contradiction, not the number.
    # A comment is a claim too: check any comment here against the code it sits in.
    el.append(Paragraph(
        f"This GEO audit was conducted on {display_date} analyzing <b>{_name_markup(url)}</b>. "
        "The analysis evaluated the website across six dimensions, "
        f"{data.get('method_statement') or 'each scored 0-100 against measured evidence'}: "
        "AI Citability &amp; Visibility (25%), Brand Authority Signals (20%), "
        "Content Quality &amp; E-E-A-T (20%), Technical Foundations (15%), Structured Data (10%), "
        "and Platform Optimization (10%). The overall GEO score is the weighted average of "
        "those six.",
        st['body']
    ))
    el.append(Spacer(1, 8))

    el.append(Paragraph(
        "<b>Platforms assessed:</b> Google AI Overviews, ChatGPT Web Search, Perplexity AI, "
        "Google Gemini, Bing Copilot",
        st['body']
    ))
    # Core Web Vitals is deliberately NOT listed: the collector gathers crawler access,
    # robots/llms/sitemap, schema and per-page content, and no field data. Citing a
    # standard the audit never applied is an unearned claim.
    el.append(Paragraph(
        "<b>Standards referenced:</b> Google Search Quality Rater Guidelines (Dec 2025), "
        "Schema.org specification, llms.txt emerging standard",
        st['body']
    ))
    # The default Scope sentence asserts direct measurement of everything. A run
    # where that is not true supplies its own words in "scope_statement".
    scope_text = data.get("scope_statement") or (
        "All findings derive from direct measurement of the live site on the "
        "date above — per-agent HTTP requests from an external IP, served HTML, browser-"
        "rendered content, and published robots.txt, llms.txt and sitemap files. Off-site "
        "signals (review corpus, directory coverage, press) and Core Web Vitals field data "
        "were not measured in this pass.")
    el.append(Paragraph(
        "<b>Scope:</b> " + scope_text,
        st['body']
    ))

    el.append(Spacer(1, 20))

    # Glossary
    el.append(Paragraph("Glossary", st['subsection']))
    el.append(Spacer(1, 6))

    glossary_data = [
        [Paragraph("<b>Term</b>", ParagraphStyle('gh', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE)),
         Paragraph("<b>Definition</b>", ParagraphStyle('gh2', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE))],
        ["GEO", "Generative Engine Optimization — optimizing content for AI search citation"],
        ["AIO", "AI Overviews — Google's AI-generated answer boxes in search results"],
        ["E-E-A-T", "Experience, Expertise, Authoritativeness, Trustworthiness"],
        ["JSON-LD", "JavaScript Object Notation for Linked Data — preferred structured data format"],
        ["llms.txt", "Proposed standard file for guiding AI systems about site content"],
        ["sameAs", "Schema.org property linking an entity to its profiles on other platforms"],
        ["CWV", "Core Web Vitals — Google's page experience metrics (LCP, INP, CLS)"],
    ]

    # Convert plain strings to Paragraphs for wrapping
    for i in range(1, len(glossary_data)):
        glossary_data[i] = [
            Paragraph(f"<b>{glossary_data[i][0]}</b>", ParagraphStyle('gc1', fontName='Helvetica-Bold', fontSize=9, textColor=INK)),
            Paragraph(glossary_data[i][1], ParagraphStyle('gc2', fontName='Helvetica', fontSize=9, textColor=INK, leading=12)),
        ]

    gt = Table(glossary_data, colWidths=[80, usable_width - 80])
    gt.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), INK),
        ('BACKGROUND', (0, 1), (-1, -1), WHITE),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
        ('GRID', (0, 0), (-1, -1), 0.5, RULE),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    el.append(gt)

    el.append(Spacer(1, 30))
    el.append(HRFlowable(width="100%", thickness=0.5, color=RULE, spaceAfter=8))
    # ATTESTATION, not a disclaimer. Two failure modes to avoid:
    #
    #   * A blanket hedge ("results should be validated with platform-specific
    #     testing") tells the reader not to rely on the report, and is false when the
    #     work was in fact checked.
    #   * Over-explaining: restating the Scope paragraph that already sits higher on
    #     this page, or asserting the report's own credibility. State what was done and
    #     invite the check.
    #
    # Part of the report genuinely is judgement — the 0-100 category scores and the
    # platform readiness figures are a model, not measurements — and the Scope paragraph
    # names what was out of scope. So the scope disclosure stays in the Methodology block
    # and this line does one job: sign the work, in words that are true for the run
    # (see "evidence_statement" below). It is set at 8.5pt in #4A4A4A rather than 7.5pt
    # muted, because an attestation typeset as fine print reads as fine print.
    # The default closing line asserts every finding was measured directly. A run
    # where that is not true supplies its own words in "evidence_statement".
    evidence_text = data.get("evidence_statement") or (
        f"Every finding in this report was measured directly against the live site on "
        f"{display_date} — not estimated, and not drawn from benchmark data. "
        f"The method is set out in full in the Methodology appendix so that any finding "
        f"here can be independently verified.")
    el.append(Paragraph(
        evidence_text,
        ParagraphStyle('attestation', fontName='Helvetica', fontSize=8.5,
                       textColor=HexColor("#4A4A4A"), leading=12,
                       alignment=TA_CENTER, spaceAfter=8)
    ))
    el.append(Spacer(1, 4))
    el.append(Paragraph(
        f"<b>{_name_markup(brand_name)}</b> · GEO + SEO Audit · {_name_markup(url)} · {display_date}<br/>"
        f"Prepared by {_name_markup(prepared_by)} · Confidential",
        st['disclaimer']
    ))

    # ─────────────────────────────────────────────────────────
    # BUILD
    # ─────────────────────────────────────────────────────────
    doc.build(el)
    return output_path


# ════════════════════════════════════════════════════════════════
# CLI
# ════════════════════════════════════════════════════════════════

def _split_brand_arg(argv):
    """Pull an optional --brand <path> / --brand=<path> out of argv.

    Everything else stays positional, so the original
    `<payload.json> [output.pdf]` call works exactly as before.
    """
    brand_path, rest, i = None, [], 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--brand":
            if i + 1 >= len(argv):
                print("ERROR: --brand needs a path to a brand.json file", file=sys.stderr)
                sys.exit(2)
            brand_path = argv[i + 1]
            i += 2
            continue
        if arg.startswith("--brand="):
            brand_path = arg.split("=", 1)[1]
            i += 1
            continue
        rest.append(arg)
        i += 1
    return brand_path, rest


DEBUG_ENV_VAR = "GEO_REPORT_DEBUG"


def _one_line(exc):
    """`Type: message` on a single line, for an ERROR line."""
    text = " ".join(str(exc).split())
    return "%s: %s" % (type(exc).__name__, text) if text else type(exc).__name__


def _file_state(path):
    try:
        st = os.stat(path)
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def _remove_partial_output(path, before):
    """Delete `path` if this run created or changed it (a half-written PDF)."""
    after = _file_state(path)
    if after is not None and after != before:
        try:
            os.remove(path)
        except OSError:
            pass


def main(argv):
    debug = os.environ.get(DEBUG_ENV_VAR, "").strip() not in ("", "0")
    if "--debug" in argv:
        debug = True
        argv = [a for a in argv if a != "--debug"]
    brand_arg, args = _split_brand_arg(argv)
    if len(args) < 1:
        print("Usage: python3 generate_geo_report.py <payload.json> [output.pdf] "
              "[--brand <brand.json>] [--debug]")
        return 1

    input_path = args[0]
    output_file = args[1] if len(args) > 1 else "GEO-REPORT.pdf"

    try:
        if input_path == "-":
            data = json.loads(sys.stdin.read())
            payload_dir = None
        else:
            with open(input_path, encoding='utf-8') as f:
                data = json.load(f)
            payload_dir = os.path.dirname(os.path.abspath(input_path))
    except ValueError as e:   # json.JSONDecodeError is a ValueError
        print(f"ERROR: the payload is not valid JSON: {e}. No report was made.", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"ERROR: could not read the payload file {input_path}: {_one_line(e)}. "
              "No report was made.", file=sys.stderr)
        return 2

    # The report and the fix file come from one data file. Refuse an input that no longer matches it.
    beside_data = payload_dir and os.path.exists(os.path.join(payload_dir, "GEO-AUDIT-DATA.json"))
    if beside_data or (isinstance(data, dict) and "built_from" in data):
        import geo_data
        problem = geo_data.payload_problem(data, payload_dir)
        if problem:
            print(f"ERROR: {input_path} was not used: {problem} No report was made.",
                  file=sys.stderr)
            return 2

    try:
        brand = load_brand_settings(find_brand_file(explicit=brand_arg, payload_dir=payload_dir))
    except (OSError, ValueError) as e:   # missing file, not valid JSON, not an object
        print(f"ERROR: could not read the brand settings file: {' '.join(str(e).split())}",
              file=sys.stderr)
        return 2

    before = _file_state(output_file)
    try:
        result = generate_report(data, output_file, brand=brand)
    except PreparerNotSet as e:
        print(str(e), file=sys.stderr)
        return 2
    except PayloadError as e:
        print(str(e), file=sys.stderr)
        return 2
    except Exception as e:
        _remove_partial_output(output_file, before)
        if debug:
            raise
        print(f"ERROR: the report could not be drawn ({_one_line(e)}). No report was made. "
              f"Fix the payload value it points to, or run again with --debug (or set "
              f"{DEBUG_ENV_VAR}=1) to see the full error.", file=sys.stderr)
        return 2
    print(f"Report generated: {result}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
