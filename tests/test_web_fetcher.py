import os
import tempfile
import unittest
from unittest.mock import patch

from scripts.context_db import get_pending_files, init_db
from scripts.web_fetcher import (
    download_verified_pdf,
    extract_pdf_links,
    fetch_page_pdfs,
    is_bot_challenge,
)


class _FakeResp:
    def __init__(self, data: bytes, url: str):
        self._data = data
        self._url = url

    def read(self) -> bytes:
        return self._data

    def geturl(self) -> str:
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestWebFetcher(unittest.TestCase):
    def test_extract_pdf_links_and_dedup(self):
        html = """
        <html><body>
          <a href="files/2027/117_Physics.pdf">117 - Physics</a>
          <a href="/files/2027/117_Physics.pdf">Duplicate Physics</a>
          <a href="files/2027/118 Chemistry.pdf">118 - Chemistry</a>
          <a href="https://example.com/page.html">Not a PDF</a>
        </body></html>
        """
        links = extract_pdf_links(html, "https://biharboardonline.com/modelpaperinter.html")
        self.assertEqual(len(links), 2)
        self.assertEqual(links[0]["filename"], "117_Physics.pdf")
        self.assertEqual(links[1]["file_url"], "https://biharboardonline.com/files/2027/118%20Chemistry.pdf")

        filtered = extract_pdf_links(html, "https://biharboardonline.com/modelpaperinter.html", keyword="chem")
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["filename"], "118 Chemistry.pdf")

    def test_bot_challenge_detection(self):
        self.assertTrue(is_bot_challenge("<html><head><title>Just a moment...</title></head></html>"))
        self.assertTrue(is_bot_challenge('<script src="https://challenges.cloudflare.com/turnstile.js"></script>'))
        self.assertFalse(is_bot_challenge("<html><title>Model Papers</title></html>"))

    def test_fetch_page_pdfs_saves_to_sqlite(self):
        html = b'<html><a href="files/117_Physics.pdf">Physics</a></html>'
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "ctx.db")
            init_db(db_path)
            with patch("urllib.request.urlopen", return_value=_FakeResp(html, "https://example.com/index.html")):
                res = fetch_page_pdfs(
                    "https://example.com/index.html",
                    save_source_id="test-src",
                    board="Test Board",
                    grade="Class 12",
                    db_path=db_path,
                )
            self.assertTrue(res["ok"])
            self.assertEqual(res["saved_to_db"], 1)
            pending = get_pending_files("test-src", db_path=db_path)
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["filename"], "117_Physics.pdf")

    def test_download_verified_pdf_rejects_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "bad.pdf")
            with patch("urllib.request.urlopen", return_value=_FakeResp(b"<html>error</html>", "https://example.com/bad.pdf")):
                res = download_verified_pdf("https://example.com/bad.pdf", dest)
            self.assertEqual(res["status"], "not_pdf")
            self.assertFalse(os.path.exists(dest))

            good = os.path.join(tmp, "good.pdf")
            with patch("urllib.request.urlopen", return_value=_FakeResp(b"%PDF-1.7\ncontent", "https://example.com/good.pdf")):
                res2 = download_verified_pdf("https://example.com/good.pdf", good)
            self.assertEqual(res2["status"], "downloaded")
            self.assertTrue(os.path.exists(good))


if __name__ == "__main__":
    unittest.main()
