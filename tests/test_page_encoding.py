"""Pages whose server does not declare a text encoding must still read correctly.

When the Content-Type header has no charset, requests falls back to ISO-8859-1, so a
UTF-8 dash or accent turns into garbage that would then be quoted in a client's report.
A real local server is used here, not a mock, because the fault is in the decoding itself.
"""
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))

import fetch_page  # noqa: E402
import llmstxt_generator  # noqa: E402
import citability_scorer  # noqa: E402

DASH = "\u2014"
PARA = "Caf\u00e9 Zo\u00eb answers calls day and night " + DASH + " " + "and books visits for people nearby. " * 12


def page(meta):
    return ("<!doctype html><html><head>%s<title>Caf\u00e9 %s Home</title>"
            "<meta name='description' content='Open %s always'></head>"
            "<body><h1>Caf\u00e9</h1><p>%s</p></body></html>" % (meta, DASH, DASH, PARA))


ROUTES = {
    # path: (content type sent, bytes sent)
    "/no-charset": ("text/html", page("<meta charset='UTF-8'>").encode("utf-8")),
    "/nothing-declared": ("text/html", page("").encode("utf-8")),
    "/header-charset": ("text/html; charset=utf-8", page("").encode("utf-8")),
    "/old-encoding": ("text/html", page("<meta charset='windows-1252'>").encode("cp1252")),
    "/undeclared-old": ("text/html", page("").encode("cp1252")),
    "/llms.txt": ("text/plain", ("# Caf\u00e9 %s Home\n\n> Open always\n" % DASH).encode("utf-8")),
    "/robots.txt": ("text/plain", ("# Caf\u00e9\nUser-agent: *\nAllow: /\n").encode("utf-8")),
}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        ctype, body = ROUTES.get(self.path, ("text/plain", b"missing"))
        self.send_response(200 if self.path in ROUTES else 404)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class TestPageEncoding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.base = "http://127.0.0.1:%d" % cls.server.server_port
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_page_text_is_read_correctly(self):
        for path in ("/no-charset", "/nothing-declared", "/header-charset", "/old-encoding"):
            with self.subTest(path=path):
                got = fetch_page.fetch_page(self.base + path)
                self.assertEqual(got["title"], "Caf\u00e9 %s Home" % DASH)
                self.assertEqual(got["description"], "Open %s always" % DASH)
                self.assertIn("Caf\u00e9 Zo\u00eb", got["text_content"])

    def test_undeclared_old_encoding_still_reads_accents(self):
        # Not valid UTF-8, so the reader must not force UTF-8 on it.
        self.assertIn("Caf\u00e9", fetch_page.fetch_page(self.base + "/undeclared-old")["title"])

    def test_robots_and_llms_files(self):
        self.assertIn("Caf\u00e9", fetch_page.fetch_robots_txt(self.base)["content"])
        self.assertIn(DASH, llmstxt_generator.validate_llmstxt(self.base)["content"])

    def test_quotability_scorer(self):
        self.assertIn("Zo\u00eb", repr(citability_scorer.analyze_page_citability(self.base + "/no-charset")))


if __name__ == "__main__":
    unittest.main()
