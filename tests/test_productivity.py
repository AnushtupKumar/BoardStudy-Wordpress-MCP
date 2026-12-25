#!/usr/bin/env python3
"""
Tests for all 9 BoardStudy productivity features:
1. MCP Bridge (`--emit-mcp` & `sync --from-json`)
2. Batch Chapter Runner (`batch_runner.py`)
3. PDF Metadata Extractor (`metadata_extractor.py`)
4. Auto-Link Prev/Next & Duplicate Detection (`posts_index.py`)
5. Content-Hash Media Deduplication (`media_dedup.py`)
6. External Formula Library & LaTeX/MathML Validators (`math_builder.py`)
7. Product Preview Screenshot Picker & Demo PDF (`product_preview.py`)
8. Site Health Auditor & Fix Queue (`site_auditor.py`)
9. Visual Smoke-Check Contact Sheet (`contact_sheet.py`)
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pymupdf
from PIL import Image

from scripts import (
    batch_runner,
    contact_sheet,
    math_builder,
    mcp_bridge,
    media_dedup,
    metadata_extractor,
    post_assembler,
    posts_index,
    product_preview,
    site_auditor,
)


def _create_sample_pdf(path: str, pages_spec: list[dict]) -> str:
    doc = pymupdf.open()
    for spec in pages_spec:
        page = doc.new_page(width=595, height=842)
        if spec.get("heading"):
            page.insert_text((50, 80), spec["heading"], fontsize=22)
        if spec.get("body"):
            page.insert_text((50, 140), spec["body"], fontsize=12)
        if spec.get("rect"):
            page.draw_rect(pymupdf.Rect(50, 220, 450, 420), color=(0, 0, 1), width=2)
            page.draw_circle((250, 320), 60, color=(1, 0, 0), width=2)
    doc.save(path)
    doc.close()
    return path


class TestProductivityFeatures(unittest.TestCase):
    def test_mcp_bridge_upload_post_product_plans_and_sync(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest_path = os.path.join(tmp, "manifest.json")
            with open(manifest_path, "w") as f:
                json.dump({
                    "title": "Test Chapter",
                    "pages": [
                        {"page_index": 1, "filename": "p1.webp", "file_path": "/tmp/p1.webp", "size": 100, "sha256": "abc", "alt_text": "P1", "status": "pending", "attachment_id": None},
                        {"page_index": 2, "filename": "p2.webp", "file_path": "/tmp/p2.webp", "size": 200, "sha256": "def", "alt_text": "P2", "status": "uploaded", "attachment_id": 55, "source_url": "https://boardstudy.in/p2.webp"},
                    ],
                }, f)

            up = mcp_bridge.build_mcp_upload_plan(manifest_path, filebird_folder_id=247)
            self.assertEqual(up["pending_uploads_count"], 1)
            self.assertEqual(up["reused_uploads_count"], 1)
            self.assertEqual(up["filebird_assign"]["arguments"]["body"]["folderId"], 247)

            payload_path = os.path.join(tmp, "post.json")
            with open(payload_path, "w") as f:
                json.dump({"title": "T", "slug": "t", "status": "draft", "content": "<p>hi</p>", "excerpt": "ex", "categories": [69], "meta": {}}, f)
            pp = mcp_bridge.build_mcp_post_plan(payload_path)
            self.assertEqual(pp["tool"], "wp_create_post")
            self.assertEqual(pp["arguments"]["status"], "draft")

            # Test sync_from_json for folders, products, and posts
            data_dir = os.path.join(tmp, "data")
            f_json = os.path.join(tmp, "folders.json")
            with open(f_json, "w") as f:
                json.dump({"tree": [{"id": 1, "title": "Root", "children": []}]}, f)
            res_f = mcp_bridge.sync_from_json("folders", f_json, data_dir=data_dir)
            self.assertEqual(res_f["root_nodes"], 1)

            p_json = os.path.join(tmp, "products.json")
            with open(p_json, "w") as f:
                json.dump([{"id": 900, "name": "Class 10 Physics Notes", "permalink": "https://boardstudy.in/download/p/", "sale_price": "99", "regular_price": "349"}], f)
            res_p = mcp_bridge.sync_from_json("products", p_json, data_dir=data_dir)
            self.assertEqual(res_p["count"], 1)

            po_json = os.path.join(tmp, "posts.json")
            with open(po_json, "w") as f:
                json.dump([{"id": 10, "title": {"rendered": "NCERT Class 11 Chemistry Chapter 4 Chemical Bonding Notes"}, "slug": "ch4", "link": "https://boardstudy.in/ch4/", "status": "publish"}], f)
            res_po = mcp_bridge.sync_from_json("posts", po_json, data_dir=data_dir)
            self.assertEqual(res_po["count"], 1)

    def test_media_dedup_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store_path = os.path.join(tmp, "media_hashes.json")
            m1 = os.path.join(tmp, "m1.json")
            with open(m1, "w") as f:
                json.dump({"pages": [{"page_index": 1, "sha256": "hash123", "attachment_id": 777, "source_url": "https://boardstudy.in/777.webp", "status": "uploaded"}]}, f)
            added = media_dedup.record_uploaded_manifest(m1, store_path=store_path, filebird_folder_id=247)
            self.assertEqual(added, 1)

            m2 = os.path.join(tmp, "m2.json")
            with open(m2, "w") as f:
                json.dump({"pages": [
                    {"page_index": 1, "sha256": "hash123", "attachment_id": None, "source_url": None, "status": "pending"},
                    {"page_index": 2, "sha256": "hash999", "attachment_id": None, "source_url": None, "status": "pending"},
                ]}, f)
            reused, total = media_dedup.apply_dedup_to_manifest(m2, store_path=store_path)
            self.assertEqual((reused, total), (1, 2))
            with open(m2) as f:
                updated = json.load(f)
            self.assertEqual(updated["pages"][0]["attachment_id"], 777)
            self.assertEqual(updated["pages"][0]["status"], "uploaded")
            self.assertEqual(updated["pages"][1]["status"], "pending")

    def test_posts_index_autolink_and_duplicate_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            idx_path = os.path.join(tmp, "posts_index.json")
            posts_index.save_posts_index([
                {"id": 1, "title": "NCERT Class 11 Chemistry Chapter 4 Chemical Bonding Notes", "slug": "ch4", "url": "https://boardstudy.in/ch4/", "status": "publish", "grade": "class 11", "subject": "chemistry", "chapter_num": 4},
                {"id": 2, "title": "NCERT Class 11 Chemistry Chapter 6 Equilibrium Notes", "slug": "ch6", "url": "https://boardstudy.in/ch6/", "status": "publish", "grade": "class 11", "subject": "chemistry", "chapter_num": 6},
            ], path=idx_path)

            adj = posts_index.find_adjacent_chapters("Class 11", "Chemistry", 5, path=idx_path)
            self.assertEqual(adj["prev"]["id"], 1)
            self.assertEqual(adj["next"]["id"], 2)

            payload = post_assembler.compile_post_payload(
                title="NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes",
                grade="Class 11",
                subject="Chemistry",
                chapter_num="5",
                chapter_name="Thermodynamics",
                posts_index_path=idx_path,
            )
            self.assertIn("https://boardstudy.in/ch4/", payload["content"])
            self.assertIn("https://boardstudy.in/ch6/", payload["content"])

            dupes = posts_index.find_duplicate_posts(grade="Class 11", subject="Chemistry", chapter_num=4, path=idx_path)
            self.assertEqual(len(dupes), 1)
            self.assertEqual(dupes[0]["match_reason"], "same_grade_subject_chapter")

    def test_external_formula_library_and_validators(self):
        self.assertIn("thermodynamics", math_builder.VERIFIED_FORMULAS)
        self.assertIn("optics", math_builder.VERIFIED_FORMULAS)
        self.assertIn("genetics", math_builder.VERIFIED_FORMULAS)
        self.assertIn("coordinate_geometry", math_builder.VERIFIED_FORMULAS)

        # Every stored formula must pass LaTeX + MathML XML checks
        for key, items in math_builder.VERIFIED_FORMULAS.items():
            for item in items:
                self.assertEqual(math_builder.verify_formula_accuracy(item["latex"]), [], f"Bad LaTeX in {key}")
                self.assertEqual(math_builder.verify_mathml_xml(item.get("mathml", "")), [], f"Bad MathML in {key}")

        # Negative tests for validators
        self.assertTrue(math_builder.verify_formula_accuracy(r"\frac{a{b}"))
        self.assertTrue(math_builder.verify_formula_accuracy(r"\left(\frac{a}{b}"))
        self.assertTrue(math_builder.verify_formula_accuracy(r"\begin{align*}a=b"))
        self.assertTrue(math_builder.verify_mathml_xml("<mrow><mi>x</mrow"))

    def test_pdf_metadata_extractor(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = _create_sample_pdf(
                os.path.join(tmp, "5.-Thermodynamics-abc123.pdf"),
                [
                    {"heading": "First Law of Thermodynamics", "body": "Class 11 Chemistry\nDelta U = q + w\nΔH = ΔU + ΔngRT"},
                    {"heading": "Entropy and Gibbs Energy", "body": "ΔG = ΔH - TΔS"},
                ],
            )
            meta = metadata_extractor.extract_pdf_metadata(pdf)
            self.assertEqual(meta["guessed"]["chapter_num"], "5")
            self.assertEqual(meta["guessed"]["grade"], "Class 11")
            self.assertEqual(meta["guessed"]["subject"], "Chemistry")
            self.assertTrue(any("Thermodynamics" in h for h in meta["headings"]))
            self.assertTrue(len(meta["candidate_formulas"]) >= 2)

    def test_product_preview_picker_and_demo_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = _create_sample_pdf(
                os.path.join(tmp, "sample_physics.pdf"),
                [
                    {"heading": "Cover", "body": ""},
                    {"heading": "Blank Page", "body": ""},
                    {"heading": "Optics Ray Diagrams", "body": "1/f = 1/v - 1/u " * 10, "rect": True},
                    {"heading": "Join Telegram", "body": "Subscribe to our YouTube channel!"},
                    {"heading": "Lens Combinations", "body": "P = 1/f = P1 + P2 " * 10, "rect": True},
                ],
            )
            previews = product_preview.extract_product_previews(pdf, os.path.join(tmp, "prev"), count=2)
            self.assertEqual(len(previews), 2)
            self.assertEqual(previews[0]["width"], 900)
            self.assertEqual(previews[0]["height"], 1282)
            # Flyer page 4 must NOT be selected
            self.assertNotIn(4, [p["pdf_page"] for p in previews])
            demo = product_preview.copy_demo_chapter_pdf(pdf, os.path.join(tmp, "demos"), "Physics")
            self.assertTrue(os.path.exists(demo))

    def test_contact_sheet_flags_blank_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            blank = os.path.join(tmp, "blank.png")
            rich = os.path.join(tmp, "rich.png")
            Image.new("RGB", (200, 280), (255, 255, 255)).save(blank)
            img = Image.new("RGB", (200, 280), (255, 255, 255))
            from PIL import ImageDraw
            d = ImageDraw.Draw(img)
            d.rectangle([20, 20, 180, 240], fill=(30, 64, 175))
            img.save(rich)

            out = os.path.join(tmp, "grid.webp")
            info = contact_sheet.build_contact_sheet([("Page 1", blank), ("Page 2", rich)], out, columns=2)
            self.assertTrue(os.path.exists(info["output_path"]))
            self.assertEqual(info["blank_warnings"], ["Page 1"])

    def test_batch_runner_autolinks_consecutive_chapters(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "chapters")
            os.makedirs(src)
            _create_sample_pdf(os.path.join(src, "1._Units.pdf"), [{"heading": "Units and Measurements", "body": "SI units: m, kg, s"}])
            _create_sample_pdf(os.path.join(src, "2._Motion.pdf"), [{"heading": "Motion in a Straight Line", "body": "v = u + at"}])

            out = os.path.join(tmp, "out")
            rep = batch_runner.run_batch(
                source_dir=src,
                output_dir=out,
                grade="Class 11",
                subject="Physics",
                dpi=72,
                workers=1,
                emit_mcp=True,
            )
            self.assertEqual(rep["total_chapters"], 2)
            p1_path = rep["chapters"][0]["payload_path"]
            p2_path = rep["chapters"][1]["payload_path"]
            with open(p1_path) as f:
                p1 = json.load(f)
            with open(p2_path) as f:
                p2 = json.load(f)
            # Chapter 1 links forward to Chapter 2; Chapter 2 links back to Chapter 1
            self.assertIn(rep["chapters"][1]["slug"], p1["content"])
            self.assertIn(rep["chapters"][0]["slug"], p2["content"])
            self.assertTrue(os.path.exists(rep["chapters"][0]["mcp_plan_path"]))
            self.assertTrue(os.path.exists(rep["chapters"][0]["contact_sheet"]))

    def test_site_auditor_flags_bad_download_link_and_missing_meta(self):
        with tempfile.TemporaryDirectory() as tmp:
            export_path = os.path.join(tmp, "export.json")
            with open(export_path, "w") as f:
                json.dump([
                    {
                        "id": 42,
                        "title": {"rendered": "NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes"},
                        "slug": "ncert-class-11-chemistry-chapter-5-thermodynamics-notes",
                        "status": "publish",
                        "content": {
                            "rendered": (
                                '<!-- wp:paragraph --><p>One.</p><!-- /wp:paragraph -->'
                                '<!-- wp:paragraph --><p>Two.</p><!-- /wp:paragraph -->'
                                '<!-- wp:rank-math/toc-block {"title":"Table of Contents"} /-->'
                                '<a href="https://boardstudy.in/download/non-existent-bundle/">Buy</a>'
                            )
                        },
                        "excerpt": {"rendered": ""},
                        "featured_media": 0,
                        "meta": {},
                    }
                ], f)
            rep = site_auditor.audit_site_export(export_path)
            self.assertEqual(rep["posts_audited"], 1)
            msgs = [x["message"] for x in rep["fix_queue"]]
            self.assertTrue(any("non-existent-bundle" in m for m in msgs))
            self.assertTrue(any("featured_media" in m for m in msgs))
            self.assertTrue(any("related_product" in m for m in msgs))


if __name__ == "__main__":
    unittest.main()
