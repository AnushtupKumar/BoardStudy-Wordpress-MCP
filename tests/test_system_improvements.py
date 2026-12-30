#!/usr/bin/env python3
"""Unit tests for BoardStudy system improvements:
- SQLite unified state (`kv_state`, `cache_entries`, `run_telemetry`, `site_metrics`)
- `scripts/doctor.py`
- `scripts/playbook_ops.py` and `audit_post.py` playbook checks
- `scripts/roi_prioritizer.py`
- `task_gate.py` SQLite state + telemetry option
"""

import json
import os
import tempfile
import unittest

from scripts.audit_post import audit_post_content
from scripts.context_db import (
    db_integrity_check,
    get_cache_counts,
    get_kv_state,
    get_telemetry_summary,
    record_telemetry,
    set_kv_state,
    sync_json_cache_to_db,
)
from scripts.doctor import format_doctor_report, run_doctor
from scripts.playbook_ops import (
    check_deliverable_text,
    check_related_product,
    record_playbook_lesson,
)
from scripts.roi_prioritizer import get_roi_queue, ingest_site_metrics
from scripts.task_gate import run_gate


class TestSystemImprovements(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "test_context.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_kv_state_and_cache_sync(self):
        set_kv_state("task_gate_state", {"seen": {"r2": 123}}, db_path=self.db_path)
        loaded = get_kv_state("task_gate_state", db_path=self.db_path)
        self.assertEqual(loaded, {"seen": {"r2": 123}})
        self.assertIsNone(get_kv_state("missing_key", db_path=self.db_path))

        cache_file = os.path.join(self.tmp.name, "products.json")
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump({"products": [{"id": 101, "slug": "phy-12"}, {"id": 102, "slug": "chem-12"}]}, f)

        synced = sync_json_cache_to_db("products", cache_file, db_path=self.db_path)
        self.assertEqual(synced, 2)
        self.assertEqual(get_cache_counts(db_path=self.db_path), {"products": 2})

    def test_telemetry_and_integrity_check(self):
        record_telemetry("pipeline", "ok", duration_ms=420, quality_score=95, db_path=self.db_path)
        record_telemetry("pipeline", "fail", duration_ms=180, retries=1, error_message="boom", db_path=self.db_path)

        summary = get_telemetry_summary(command="pipeline", db_path=self.db_path)
        self.assertEqual(len(summary["recent"]), 2)
        agg = summary["summary"][0]
        self.assertEqual(agg["runs"], 2)
        self.assertEqual(agg["ok_count"], 1)
        self.assertEqual(agg["fail_count"], 1)
        self.assertEqual(agg["total_retries"], 1)

        check = db_integrity_check(self.db_path)
        self.assertTrue(check["ok"])
        self.assertEqual(check["integrity"], "ok")
        self.assertEqual(check["tables"]["run_telemetry"], 2)

    def test_playbook_checks_and_lesson_logging(self):
        self.assertTrue(check_deliverable_text("Uploaded 5 PDFs cleanly.")["ok"])
        bad = check_deliverable_text("Optional: download the PDFs later.\n{\"a\": 1}")
        self.assertFalse(bad["ok"])
        self.assertEqual(len(bad["issues"]), 2)

        self.assertIsNotNone(check_related_product(0))
        self.assertIsNotNone(check_related_product("TBD"))
        self.assertIsNone(check_related_product(4321))

        pb_path = os.path.join(self.tmp.name, "playbook.md")
        with open(pb_path, "w", encoding="utf-8") as f:
            f.write("# Playbook\n\n## 3. Learned Corrections Log\n")
        first = record_playbook_lesson("Verify PDF medium before uploading.", lesson_date="2026-12-28", playbook_path=pb_path)
        dup = record_playbook_lesson("Verify PDF medium before uploading.", lesson_date="2026-12-28", playbook_path=pb_path)
        self.assertTrue(first["added"])
        self.assertFalse(dup["added"])

    def test_audit_post_flags_placeholder_related_product_and_optional(self):
        post = {
            "title": "Class 10 Maths Chapter 1 Notes",
            "slug": "class-10-maths-chapter-1-notes",
            "status": "draft",
            "excerpt": "Complete handwritten Class 10 Maths Chapter 1 notes.",
            "featured_media": 99,
            "meta": {
                "rank_math_focus_keyword": "class 10 maths",
                "rank_math_description": "Download Class 10 Maths notes.",
                "related_product": 0,
            },
            "content": (
                "<!-- wp:paragraph --><p>First intro.</p><!-- /wp:paragraph -->"
                "<!-- wp:paragraph --><p>Optional: check answers later.</p><!-- /wp:paragraph -->"
                '<!-- wp:rank-math/toc-block {"title":"Table of Contents"} /-->'
            ),
        }
        report = audit_post_content(post)
        self.assertEqual(report["checks"]["related_product"], "FAIL")
        self.assertEqual(report["checks"]["playbook_rules"], "WARN")
        self.assertFalse(report["passed"])

    def test_roi_prioritizer_ranking(self):
        payload = {
            "posts": [
                {"id": 1, "slug": "high-traffic-no-bundle", "title": "Physics Ch 1", "seo_score": 55, "clicks": 120, "impressions": 2000},
                {"id": 2, "slug": "good-post", "title": "Chem Ch 2", "seo_score": 90, "clicks": 10, "related_product_id": 555},
            ],
            "errors_404": [
                {"uri": "/old-notes-link/", "hits": 25},
            ],
            "products": [
                {"id": 555, "slug": "combo-12", "name": "Class 12 Mega Combo", "revenue": 1990, "orders": 10},
            ],
        }
        counts = ingest_site_metrics(payload, db_path=self.db_path)
        self.assertEqual(counts, {"posts": 2, "seo_scores": 0, "errors_404": 1, "products": 1})

        queue = get_roi_queue(limit=5, db_path=self.db_path)
        self.assertEqual(queue[0]["title"], "Physics Ch 1")
        self.assertEqual(queue[0]["action"], "link_bundle")
        self.assertTrue(any(item["action"] == "fix_404" for item in queue))
        self.assertFalse(any(item["title"] == "Chem Ch 2" for item in queue))

    def test_doctor_runs_cleanly(self):
        from scripts.context_db import init_db
        init_db(self.db_path)
        report = run_doctor(db_path=self.db_path, with_tests=False)
        self.assertTrue(report["ok"])
        self.assertIn("physics", report["syllabus_chapters"])
        self.assertIn("chemistry", report["syllabus_chapters"])
        self.assertIn("biology", report["syllabus_chapters"])
        text = format_doctor_report(report)
        self.assertIn("BOARDSTUDY SYSTEM DOCTOR", text)

    def test_task_gate_sqlite_state_and_telemetry(self):
        rows = [
            ["Task", "Type", "Link", "Bar", "Priority", "Status"],
            ["Build notes", "Post", "", "Strict", "High", "To Do"],
        ]
        res = run_gate(
            sheet_fetcher=lambda _s, _r: (True, rows, ""),
            drive_fetcher=lambda _f, _l: (True, [], ""),
            state_path=os.path.join(self.tmp.name, "state.json"),
            lock_path=os.path.join(self.tmp.name, "gate.lock"),
            dry_run=True,
            use_sqlite_state=True,
            db_path=self.db_path,
            now=1000.0,
        )
        self.assertEqual(res["status"], "dry_run_idle")
        self.assertIsNotNone(get_kv_state("task_gate_state", db_path=self.db_path))
        tel = get_telemetry_summary(command="task_gate", db_path=self.db_path)
        self.assertEqual(tel["summary"][0]["runs"], 1)


if __name__ == "__main__":
    unittest.main()
