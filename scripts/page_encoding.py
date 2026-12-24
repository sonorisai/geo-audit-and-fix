"""Decode a fetched page the way a browser would.

When a server sends "Content-Type: text/html" with no charset, requests assumes
ISO-8859-1 and a UTF-8 dash or accent comes out as garbage, even when the page itself
declares UTF-8. Order used here: the charset in the header, then UTF-8 if the bytes are
valid UTF-8, then the page's own declaration, then Windows-1252.
"""

import codecs
import re

_META_CHARSET = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9_:.-]+)""", re.I)


def with_page_encoding(response):
    """Set response.encoding when the server did not declare one; return the response."""
    body = getattr(response, "content", None)
    headers = getattr(response, "headers", None)
    if not isinstance(body, bytes) or headers is None:
        return response
    if "charset=" in str(headers.get("Content-Type", "")).lower():
        return response
    encoding = "utf-8" if _is_utf8(body) else "cp1252"
    declared = _META_CHARSET.search(body[:4096])
    if declared and encoding != "utf-8":
        try:
            name = codecs.lookup(declared.group(1).decode("ascii")).name
            # Browsers read a page labelled Latin-1 or ASCII as Windows-1252.
            if name not in ("iso8859-1", "ascii", "utf-8"):
                body.decode(name)
                encoding = name
        except (LookupError, UnicodeDecodeError):
            pass
    response.encoding = encoding
    return response


def _is_utf8(body):
    try:
        body.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False
