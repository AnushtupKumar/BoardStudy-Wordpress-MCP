#!/usr/bin/env python3
"""
Unit tests verifying BoardStudy harness correctness, security boundaries,
manifest interoperability, SEO/audit gates, and template routing.
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import (
    audit_post,
    bulk_uploader,
    gallery_builder,
    math_builder,
    media_manager,
    pdf_processor,
    post_assembler,
    product_generator,
    templates,
    wp_client,
)


class TestTemplatesRouting(unittest.TestCase):
    def test_solution_hindi_reachable(self):
        p1, p2 = templates.get_intro_paragraphs("Solution (Hindi)", "Class 10", "Maths", "1", "Real Numbers")
        self.assertIn("समाधान", p1)
        self.assertIn("सॉल्यूशंस", p1)

    def test_solution_english_routing(self):
        p1, _ = templates.get_intro_paragraphs("Solutions (English)", "Class 12", "Physics", "1", "Electric Charges")
        self.assertIn("Solutions are provided", p1)
        self.assertIn("Physics", p1)

    def test_neet_notes_not_captured_by_cbse(self):
        p1, _ = templates.get_intro_paragraphs("NEET Notes", "Class 11", "Biology", "1", "Living World")
        self.assertIn("NEET", p1)

    def test_pyq_english_and_hindi(self):
        p1_en, _ = templates.get_intro_paragraphs("PYQ", "Class 10", "Maths", "1", "2025", pyq_year="2025")
        self.assertIn("PYQ 2025", p1_en)
        p1_hi, _ = templates.get_intro_paragraphs("PYQ (Hindi)", "Class 10", "गणित", "1", "2025", pyq_year="2025")
        self.assertIn("PYQ", p1_hi)

    def test_bihar_board_routing(self):
        p1, _ = templates.get_intro_paragraphs("Bihar Board", "Class 12", "Chemistry", "1", "Solid State")
        self.assertIn("Bihar Board", p1)

    def test_hindi_excerpt_subjects(self):
        ex_chem = templates.get_post_excerpt("Class 11", "Chemistry", "5", "Thermodynamics", "Notes (Hindi)")
        self.assertIn("रसायन विज्ञान", ex_chem)
        ex_phy = templates.get_post_excerpt("Class 12", "Physics", "1", "Electrostatics", "Notes (Hindi)")
        self.assertIn("भौतिकी", ex_phy)
        ex_sst = templates.get_post_excerpt("Class 10", "Social Science", "1", "Nationalism", "Notes (Hindi)")
        self.assertIn("सामाजिक विज्ञान", ex_sst)

    def test_empty_chapter_navigation_omitted(self):
        self.assertEqual(templates.get_chapter_navigation_block(), "")
        nav = templates.get_chapter_navigation_block(next_chapter_title="Ch 2", next_chapter_url="https://boardstudy.in/ch2/")
        self.assertIn("Chapter Navigation", nav)
        self.assertIn("Ch 2", nav)


class TestProductMatchingAndStorage(unittest.TestCase):
    def test_class_12_physics_and_chemistry_exact_match(self):
        self.assertEqual(post_assembler.find_related_product("Class 12", "Physics")["id"], 8235)
        self.assertEqual(post_assembler.find_related_product("Class 12", "Chemistry")["id"], 8251)

    def test_jee_physics_selected_for_jee_context(self):
        self.assertEqual(post_assembler.find_related_product("JEE Class 12", "Physics")["id"], 153029)
        self.assertEqual(post_assembler.find_related_product("Class 11", "Chemistry", category="JEE")["id"], 153030)

    def test_social_science_does_not_match_science(self):
        self.assertEqual(post_assembler.find_related_product("Class 10", "Social Science")["id"], 83021)
        self.assertEqual(post_assembler.find_related_product("Class 10", "सामाजिक विज्ञान")["id"], 104997)
        self.assertEqual(post_assembler.find_related_product("Class 10", "Science")["id"], 18420)

    def test_product_storage_separation_and_exam_copy(self):
        fake_catalog = {
            "Physics": [{"index": 1, "title": "Optics", "size_mb": 2.0, "size_str": "2.0 MB"}],
            "Biology": [{"index": 1, "title": "Cell", "size_mb": 1.5, "size_str": "1.5 MB"}],
            "Chemistry": [{"index": 1, "title": "Thermo", "size_mb": 1.8, "size_str": "1.8 MB"}],
        }
        specs = product_generator.build_product_catalog_spec(fake_catalog, exam="NEET", grade="Class 11 & 12")
        self.assertTrue(len(specs) == 4)
        for p in specs:
            # Paid ZIPs MUST be in protected woocommerce_uploads/
            self.assertIn("/wp-content/uploads/woocommerce_uploads/", p["download_url"])
            # Free demos MUST NOT be in protected woocommerce_uploads/
            for m in p["meta_data"]:
                if m["key"].startswith("product_demo_link_"):
                    self.assertNotIn("woocommerce_uploads", m["value"]["url"])
                    self.assertIn("/wp-content/uploads/demos/", m["value"]["url"])
            # NEET copy must NOT claim engineering/IITian mentors
            self.assertNotIn("engineering entrance", p["long_desc"].lower())
            self.assertNotIn("iitian", p["long_desc"].lower())
        # Bundle acronym should be PCB, not PCM
        self.assertIn("PCB", json.dumps(specs[0]["meta_data"]).upper())

    def test_publish_payload_includes_slug(self):
        captured = {}

        def fake_http_json(url, method="GET", payload=None, headers=None, timeout=20, **kw):
            captured["payload"] = payload
            return {"id": 999, "permalink": "https://boardstudy.in/download/test/"}, {}

        with patch.object(wp_client, "http_json", side_effect=fake_http_json):
            ok = product_generator.publish_products_via_api(
                products=[{
                    "sku": "TST-1",
                    "slug": "jee-physics-notes-1-chapters",
                    "name": "Test Product",
                    "regular_price": 349,
                    "sale_price": 99,
                    "short_desc": "Short",
                    "long_desc": "Long",
                }],
                consumer_key="ck_test",
                consumer_secret="cs_test",
            )
        self.assertTrue(ok)
        self.assertEqual(captured["payload"]["slug"], "jee-physics-notes-1-chapters")


class TestMathAndGalleryAndPostAssembler(unittest.TestCase):
    def test_math_block_html_escaping(self):
        block = math_builder.make_math_block(r"a < b & c > d")
        self.assertIn("a &lt; b &amp; c &gt; d", block)
        self.assertIn('<annotation encoding="application/x-tex">a &lt; b &amp; c &gt; d</annotation>', block)

    def test_raw_latex_collision_detector(self):
        html_ok = math_builder.make_math_block(r"\frac{a}{b}") + "\n<p>Plain prose only.</p>"
        self.assertEqual(math_builder.find_raw_latex_collisions(html_ok), [])
        html_bad = r"<p>The ratio is \frac{a}{b} for all terms.</p>"
        self.assertIn(r"\frac", math_builder.find_raw_latex_collisions(html_bad))

    def test_gallery_dynamic_mime_and_upload_validation(self):
        g_png = gallery_builder.build_spectra_gallery_block([
            {"id": 10, "url": "https://boardstudy.in/a.png", "alt": "Page 1"}
        ])
        self.assertIn('"mime":"image/png"', g_png)
        self.assertIn('"subtype":"png"', g_png)
        with self.assertRaises(ValueError):
            gallery_builder.build_spectra_gallery_block(
                [{"id": 0, "url": "", "alt": "Page 1"}],
                require_uploaded=True,
            )

    def test_draft_status_strictly_enforced(self):
        with self.assertRaises(ValueError):
            post_assembler.compile_post_payload(
                "NCERT Class 10 Maths Notes", "Class 10", "Maths", "1", "Real Numbers", status="publish"
            )
        allowed = post_assembler.compile_post_payload(
            "NCERT Class 10 Maths Notes", "Class 10", "Maths", "1", "Real Numbers", status="publish", allow_publish=True
        )
        self.assertEqual(allowed["status"], "publish")

    def test_socket_getaddrinfo_not_monkeypatched(self):
        self.assertNotEqual(getattr(socket.getaddrinfo, "__name__", ""), "force_ipv6")


class TestManifestInteropAndAudit(unittest.TestCase):
    def test_manifest_interoperability(self):
        with tempfile.TemporaryDirectory() as tmp:
            img_path = os.path.join(tmp, "sample_page-0001.png")
            from PIL import Image
            Image.new("RGB", (100, 140), (255, 255, 255)).save(img_path, "PNG")
            out_m = os.path.join(tmp, "manifest.json")
            manifest = bulk_uploader.prepare_upload_manifest(tmp, "Test Notes", out_m)
            self.assertIn("pages", manifest)
            key, entries = bulk_uploader.get_manifest_entries(manifest)
            self.assertEqual(key, "pages")
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["width"], 100)
            self.assertEqual(entries[0]["height"], 140)
            # Legacy `items` manifest also supported
            key_legacy, entries_legacy = bulk_uploader.get_manifest_entries({"items": [{"page_num": 1}]})
            self.assertEqual(key_legacy, "items")
            self.assertEqual(len(entries_legacy), 1)

    def test_audit_passes_clean_payload_and_fails_blockers(self):
        clean = post_assembler.compile_post_payload(
            title="NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes",
            grade="Class 11",
            subject="Chemistry",
            chapter_num="5",
            chapter_name="Thermodynamics",
            category_name="Notes (CBSE)",
            uploaded_images=[{
                "id": 1234,
                "url": "https://boardstudy.in/wp-content/uploads/2026/12/p1.webp",
                "alt": "NCERT Class 11 Chemistry Chapter 5 Thermodynamics Notes - Page 1",
                "width": 1000,
                "height": 1400,
            }],
            featured_media_id=999,
            slug="ncert-class-11-chemistry-chapter-5-thermodynamics-notes",
        )
        rep = audit_post.audit_post_content(clean)
        self.assertTrue(rep["passed"], rep["issues"])
        self.assertEqual(rep["score"], 100)

        # CLI audit returns non-zero on blocker
        bad = dict(clean)
        bad["status"] = "publish"
        bad["content"] = bad["content"] + r" <!-- wp:paragraph --><p>Let us delve into \frac{a}{b}</p><!-- /wp:paragraph -->"
        rep_bad = audit_post.audit_post_content(bad)
        self.assertFalse(rep_bad["passed"])
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump(bad, tf)
            bad_path = tf.name
        try:
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "boardstudy.py"), "audit", bad_path, "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            parsed = json.loads(proc.stdout)
            self.assertFalse(parsed["passed"])
        finally:
            os.unlink(bad_path)

    def test_flyer_detector_no_false_positive_on_plain_trusted_by(self):
        self.assertFalse(pdf_processor.is_promotional_page("This theorem is trusted by mathematicians."))
        self.assertTrue(pdf_processor.is_promotional_page("Join Telegram channel for updates!"))

    def test_media_manager_explicit_urllib_parse(self):
        self.assertIn("parse", dir(media_manager.urllib))


if __name__ == "__main__":
    unittest.main()
