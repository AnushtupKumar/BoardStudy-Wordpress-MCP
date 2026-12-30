import json
import os
import tempfile
import unittest

from scripts.aistudio_kb_builder import (
    build_formulas_prompt,
    build_syllabus_prompt,
    build_task_queue,
    latex_to_inner_mathml,
    merge_formula_entries,
    merge_syllabus_entries,
)


class TestAIStudioKBBuilder(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_build_task_queue(self):
        tasks = build_task_queue(["physics", "chemistry"], ["Class 11", "Class 12"], "both")
        self.assertEqual(len(tasks), 8)
        self.assertEqual(tasks[0]["key"], "syllabus:physics:class_11")
        self.assertEqual(tasks[1]["key"], "formulas:physics:class_11")

    def test_prompts_contain_schema(self):
        sp = build_syllabus_prompt("mathematics", "Class 12")
        self.assertIn('"chapters"', sp)
        self.assertIn("Class 12 Mathematics", sp)

        fp = build_formulas_prompt("physics", "Class 12")
        self.assertIn('"formulas"', fp)
        self.assertIn("latex2mathml", fp)

    def test_latex_to_inner_mathml(self):
        inner, errs = latex_to_inner_mathml(r"\frac{1}{f} = \frac{1}{v} - \frac{1}{u}")
        self.assertEqual(errs, [])
        self.assertTrue(inner.startswith("<mrow>"))
        self.assertNotIn("<math", inner)

    def test_merge_syllabus_dedup_and_sort(self):
        parsed = {
            "grade": "Class 12",
            "subject": "Mathematics",
            "chapters": [
                {"chapter_num": "2", "chapter": "Inverse Trigonometric Functions", "topics": ["Domain", "Range", "Principal Values", "Identities"]},
                {"chapter_num": "1", "chapter": "Relations and Functions", "topics": ["Types of Relations", "Types of Functions", "Composition", "Invertible"]},
            ],
        }
        r1 = merge_syllabus_entries("mathematics", parsed, syllabus_dir=self.tmpdir.name)
        self.assertEqual(r1["added"], 2)
        self.assertEqual(r1["total"], 2)

        # Re-merging updates in place without duplicating
        r2 = merge_syllabus_entries("mathematics", parsed, syllabus_dir=self.tmpdir.name)
        self.assertEqual(r2["added"], 0)
        self.assertEqual(r2["updated"], 2)
        self.assertEqual(r2["total"], 2)

        with open(os.path.join(self.tmpdir.name, "mathematics.json"), "r", encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual(saved[0]["chapter_num"], "1")
        self.assertEqual(saved[1]["chapter_num"], "2")

    def test_merge_formulas_validates_and_rejects_bad(self):
        parsed = {
            "formulas": {
                "Electrostatics": [
                    {"topic": "Coulomb's Law", "latex": r"F = k \frac{|q_1 q_2|}{r^2}", "desc": "Force between two point charges."},
                    {"topic": "Bad Braces", "latex": r"\frac{a}{b", "desc": "Broken formula should be rejected."},
                ]
            }
        }
        res = merge_formula_entries("physics", parsed, formulas_dir=self.tmpdir.name)
        self.assertEqual(res["added"], 1)
        self.assertEqual(res["rejected_count"], 1)
        self.assertEqual(res["total"], 1)

        # Duplicate topic is skipped
        res2 = merge_formula_entries("physics", parsed, formulas_dir=self.tmpdir.name)
        self.assertEqual(res2["added"], 0)
        self.assertEqual(res2["skipped_dup"], 1)


if __name__ == "__main__":
    unittest.main()
