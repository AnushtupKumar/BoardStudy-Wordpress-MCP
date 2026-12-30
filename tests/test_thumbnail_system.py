#!/usr/bin/env python3
"""Unit tests for zero-token thumbnail classification, profiles, rendering, and QA."""

import os
import tempfile
import unittest

from scripts.banner_generator import generate_featured_banner
from scripts.content_classifier import build_thumbnail_spec, classify_content
from scripts.thumbnail_qa import audit_thumbnail, audit_thumbnail_spec


class TestThumbnailSystem(unittest.TestCase):
    def test_classifies_all_major_content_types(self):
        cases = [
            ("Class 11 Chemistry Chapter 5 Thermodynamics Notes", "notes", "aurora", "NCERT NOTES"),
            ("Class 10 Maths Chapter 1 Real Numbers NCERT Solutions", "solutions", "studio", "NCERT SOLUTIONS"),
            ("CBSE Class 12 Physics Previous Year Question Paper 2025", "pyq", "royal", "PYQ 2025"),
            ("Bihar Board Class 12 Economics Model Paper 2027", "model_paper", "royal", "MODEL PAPER 2027"),
            ("Class 12 Biology Mind Map Principles of Inheritance", "mind_map", "aurora", "MIND MAP"),
            ("JEE Physics Formula Sheet PDF Free Download", "formula_sheet", "aurora", "FORMULA SHEET"),
            ("Class 10 Science Chapter 1 MCQ Quiz Objective Questions", "mcq_quiz", "studio", "MCQ PRACTICE"),
        ]
        for title, expected_type, expected_style, expected_badge in cases:
            classified = classify_content(title=title)
            spec = build_thumbnail_spec(classified)
            self.assertEqual(classified["content_type"], expected_type, title)
            self.assertEqual(spec["style"], expected_style, title)
            self.assertEqual(spec["badge"], expected_badge, title)
            qa = audit_thumbnail_spec(spec)
            self.assertTrue(qa["passed"], f"{title}: {qa}")

    def test_hindi_medium_uses_devanagari_copy(self):
        classified = classify_content(title="कक्षा 12 भौतिक विज्ञान मॉडल पेपर 2027")
        spec = build_thumbnail_spec(classified)
        self.assertEqual(classified["medium"], "hi")
        self.assertEqual(classified["content_type"], "model_paper")
        self.assertIn("मॉडल पेपर", spec["badge"])
        self.assertTrue(audit_thumbnail_spec(spec)["passed"])

    def test_thumbnail_qa_catches_year_and_board_mismatch(self):
        spec = build_thumbnail_spec(classify_content(title="Bihar Board Class 12 Physics Model Paper 2027"))
        qa = audit_thumbnail_spec(spec, expected_year="2026", expected_board="CBSE")
        self.assertFalse(qa["passed"])
        self.assertEqual(len(qa["issues"]), 2)

    def test_auto_banner_renders_distinct_styles(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes_out = os.path.join(tmp, "notes.webp")
            sol_out = os.path.join(tmp, "solutions.webp")
            pyq_out = os.path.join(tmp, "pyq.webp")

            generate_featured_banner(
                grade="",
                subject="",
                chapter_title="Class 11 Chemistry Chapter 5 Thermodynamics Notes",
                output_path=notes_out,
                auto_classify=True,
                supersample=1,
            )
            generate_featured_banner(
                grade="",
                subject="",
                chapter_title="Class 10 Maths Chapter 1 Real Numbers NCERT Solutions",
                output_path=sol_out,
                auto_classify=True,
                supersample=1,
            )
            generate_featured_banner(
                grade="",
                subject="",
                chapter_title="Bihar Board Class 12 Physics Model Paper 2027",
                output_path=pyq_out,
                auto_classify=True,
                supersample=1,
            )

            for path in (notes_out, sol_out, pyq_out):
                qa = audit_thumbnail(path, expected_size=(1200, 675), max_kb=120.0)
                self.assertTrue(qa["passed"], qa)

            # Confirm studio (light) vs aurora (dark) luminance differs clearly
            notes_qa = audit_thumbnail(notes_out, expected_size=(1200, 675))
            sol_qa = audit_thumbnail(sol_out, expected_size=(1200, 675))
            self.assertGreater(sol_qa["mean_luminance"] - notes_qa["mean_luminance"], 80.0)


if __name__ == "__main__":
    unittest.main()
