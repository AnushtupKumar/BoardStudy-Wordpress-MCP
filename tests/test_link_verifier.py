import io
import json
import os
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

from scripts.link_verifier import (
    extract_urls_from_file,
    extract_urls_from_text,
    verify_urls,
)


class _FakeResponse:
    def __init__(self, url: str, status: int, content_type: str, body: bytes):
        self._url = url
        self.status = status
        self.headers = {"Content-Type": content_type}
        self._stream = io.BytesIO(body)

    def geturl(self):
        return self._url

    def read(self, n=-1):
        return self._stream.read(n)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _fake_urlopen(req, timeout=10.0):
    url = req.full_url
    if url.endswith("/ok"):
        return _FakeResponse(url, 200, "text/html", b"<html><body>Hello BoardStudy</body></html>")
    if url.endswith("/paper.pdf"):
        return _FakeResponse(url, 200, "application/pdf", b"%PDF-1.4\n%fake pdf content")
    if url.endswith("/cf"):
        raise urllib.error.HTTPError(
            url,
            403,
            "Forbidden",
            hdrs={"Content-Type": "text/html"},
            fp=io.BytesIO(b"<html><title>Just a moment...</title>turnstile</html>"),
        )
    if url.endswith("/missing"):
        raise urllib.error.HTTPError(
            url,
            404,
            "Not Found",
            hdrs={"Content-Type": "text/html"},
            fp=io.BytesIO(b"Not Found"),
        )
    raise urllib.error.URLError("unknown test url")


class TestLinkVerifier(unittest.TestCase):
    def test_extract_urls_from_text_and_file(self):
        md = (
            "See [Doc](https://example.com/a.pdf), "
            "also https://example.com/b.html. Duplicate: https://example.com/a.pdf!"
        )
        urls = extract_urls_from_text(md)
        self.assertEqual(urls, ["https://example.com/a.pdf", "https://example.com/b.html"])

        with tempfile.TemporaryDirectory() as td:
            jpath = os.path.join(td, "links.json")
            with open(jpath, "w", encoding="utf-8") as f:
                json.dump([{"file_url": "https://example.com/1.pdf"}, {"url": "https://example.com/2.pdf"}], f)
            self.assertEqual(
                extract_urls_from_file(jpath),
                ["https://example.com/1.pdf", "https://example.com/2.pdf"],
            )

    @patch("scripts.link_verifier.urllib.request.urlopen", side_effect=_fake_urlopen)
    def test_verify_urls_classifications(self, _mock_open):
        base = "https://boardstudy.test"
        report = verify_urls(
            [f"{base}/ok", f"{base}/paper.pdf", f"{base}/cf", f"{base}/missing"],
            timeout=5.0,
            workers=4,
        )
        s = report["summary"]
        self.assertEqual(s["total"], 4)
        self.assertEqual(s["ok"], 2)
        self.assertEqual(s["pdf"], 1)
        self.assertEqual(s["blocked"], 1)
        self.assertEqual(s["broken"], 1)

        by_url = {r["url"]: r for r in report["results"]}
        self.assertEqual(by_url[f"{base}/paper.pdf"]["classification"], "ok_pdf")
        self.assertEqual(by_url[f"{base}/cf"]["classification"], "blocked_bot_challenge")
        self.assertEqual(by_url[f"{base}/missing"]["classification"], "not_found")

    @patch("scripts.link_verifier.urllib.request.urlopen", side_effect=_fake_urlopen)
    def test_verify_urls_check_pdf_flag(self, _mock_open):
        base = "https://boardstudy.test"
        report = verify_urls([f"{base}/ok", f"{base}/paper.pdf"], check_pdf=True)
        self.assertEqual(report["summary"]["ok"], 1)
        self.assertEqual(report["results"][0]["classification"], "not_pdf")
        self.assertEqual(report["results"][1]["classification"], "ok_pdf")


if __name__ == "__main__":
    unittest.main()
