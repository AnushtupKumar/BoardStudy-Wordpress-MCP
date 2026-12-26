import json
import os
import tempfile
import unittest

import pymupdf as fitz
from PIL import Image

from scripts.content_vault import (
    ingest_local_file,
    save_quiz_content,
    save_web_content,
    verify_quiz_data,
)
from scripts.context_db import init_db, search_content


class TestContentVault(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "vault.db")
        init_db(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def _make_pdf(self, name: str, pages: int, text: str) -> str:
        path = os.path.join(self.tmp.name, name)
        doc = fitz.open()
        for i in range(pages):
            p = doc.new_page()
            p.insert_text((72, 72), f"{text} page {i + 1}")
        doc.save(path)
        doc.close()
        return path

    def test_one_page_mind_map_allowed_and_multipage_pdf_detected(self):
        mm_path = self._make_pdf("thermo_mindmap.pdf", 1, "Thermodynamics Mind Map")
        r_mm = ingest_local_file(mm_path, grade="Class 11", subject="Chemistry", db_path=self.db)
        self.assertTrue(r_mm["ok"])
        self.assertEqual(r_mm["item"]["content_type"], "mind_map")

        # Re-ingesting identical bytes detects duplicate via SHA-256
        r_dup = ingest_local_file(mm_path, db_path=self.db)
        self.assertTrue(r_dup["ok"])
        self.assertTrue(r_dup["duplicate"])

        notes_path = self._make_pdf("electrostatics.pdf", 3, "Electrostatics Notes")
        r_doc = ingest_local_file(notes_path, grade="Class 12", subject="Physics", db_path=self.db)
        self.assertTrue(r_doc["ok"])
        self.assertEqual(r_doc["item"]["content_type"], "pdf_doc")

    def test_image_ingest_and_tiny_rejection(self):
        good = os.path.join(self.tmp.name, "diagram.png")
        Image.new("RGB", (400, 300), color="white").save(good)
        r = ingest_local_file(good, title="Cell Diagram", subject="Biology", db_path=self.db)
        self.assertTrue(r["ok"])
        self.assertEqual(r["item"]["content_type"], "image")

        tiny = os.path.join(self.tmp.name, "icon.png")
        Image.new("RGB", (32, 32), color="white").save(tiny)
        r_bad = ingest_local_file(tiny, db_path=self.db)
        self.assertFalse(r_bad["ok"])

    def test_quiz_validation_and_web_save_with_fts_search(self):
        bad_q = [{"question": "What is SI unit of force?", "options": ["Newton", "Joule"]}]
        self.assertFalse(verify_quiz_data(bad_q)["ok"])

        good_q = [
            {
                "question": "What is the SI unit of force?",
                "options": ["Newton", "Joule", "Watt", "Pascal"],
                "answer": "Newton",
            }
        ]
        rq = save_quiz_content(
            good_q,
            title="Class 12 Physics Force MCQs",
            board="CBSE",
            grade="Class 12",
            subject="Physics",
            outdir=os.path.join(self.tmp.name, "quizzes"),
            db_path=self.db,
        )
        self.assertTrue(rq["ok"])
        self.assertEqual(rq["item"]["content_type"], "quiz_mcq")

        rw = save_web_content(
            "# Bihar Board Class 12 Syllabus\nDetailed chapter-wise exam pattern and marking scheme for 2027.",
            title="BSEB Class 12 Physics Syllabus 2027",
            board="Bihar Board",
            grade="Class 12",
            subject="Physics",
            outdir=os.path.join(self.tmp.name, "web"),
            db_path=self.db,
        )
        self.assertTrue(rw["ok"])
        self.assertEqual(rw["item"]["content_type"], "web_page")

        hits = search_content("syllabus 2027", content_type="web_page", db_path=self.db)
        self.assertEqual(len(hits), 1)
        self.assertIn("Syllabus", hits[0]["title"])

        quiz_hits = search_content("force", content_type="quiz_mcq", db_path=self.db)
        self.assertEqual(len(quiz_hits), 1)


if __name__ == "__main__":
    unittest.main()
