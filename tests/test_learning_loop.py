#!/usr/bin/env python3
"""Unit tests for the self-improving learning loop (`scripts/learning_loop.py`)."""

import os
import tempfile
import unittest

from scripts.context_db import (
    get_category_feedback_weights,
    list_suggestions,
    record_audit_findings,
    record_telemetry,
    resolve_suggestion,
    upsert_site_metric,
    upsert_source,
)
from scripts.learning_loop import (
    approve_and_optionally_promote,
    format_suggestions_brief,
    generate_suggestions,
)


class TestLearningLoop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "learn.db")
        self.pb_path = os.path.join(self.tmp.name, "playbook.md")
        with open(self.pb_path, "w", encoding="utf-8") as f:
            f.write("# Playbook\n\n## 3. Learned Corrections Log\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_generates_deduped_suggestions_across_loops(self):
        record_audit_findings(
            [
                {"post_id": 10, "slug": "p1", "severity": "high", "category": "missing_alt", "message": "No alt"},
                {"post_id": 11, "slug": "p2", "severity": "high", "category": "missing_alt", "message": "No alt"},
            ],
            db_path=self.db_path,
        )
        record_telemetry("upload", "fail", duration_ms=500, retries=1, error_message="403", db_path=self.db_path)
        record_telemetry("upload", "fail", duration_ms=600, retries=1, error_message="403", db_path=self.db_path)
        upsert_site_metric(
            "post:99",
            post_id=99,
            slug="high-traffic",
            title="Class 12 Physics Notes",
            seo_score=50,
            traffic_clicks=150,
            impressions=2500,
            db_path=self.db_path,
        )
        upsert_source(
            "test-src",
            "CBSE",
            "Class 12",
            "Model Paper",
            "https://example.com/index.html",
            db_path=self.db_path,
        )

        first = generate_suggestions(db_path=self.db_path, min_repeat=2)
        self.assertGreaterEqual(first["created"], 3)
        cats = {s["category"] for s in first["top_suggestions"]}
        self.assertIn("rule_promotion", cats)
        self.assertIn("reliability", cats)
        self.assertIn("site_roi", cats)

        # Re-running updates without duplicating
        second = generate_suggestions(db_path=self.db_path, min_repeat=2)
        self.assertEqual(second["created"], 0)

        brief = format_suggestions_brief(second["top_suggestions"])
        self.assertIn("PROACTIVE SUGGESTIONS BRIEF", brief)

    def test_feedback_weights_and_playbook_promotion(self):
        record_telemetry("upload", "fail", retries=2, db_path=self.db_path)
        record_telemetry("upload", "fail", retries=2, db_path=self.db_path)
        res = generate_suggestions(db_path=self.db_path, min_repeat=2)
        sug_id = res["top_suggestions"][0]["id"]
        cat = res["top_suggestions"][0]["category"]

        promoted = approve_and_optionally_promote(
            sug_id,
            promote_lesson=True,
            db_path=self.db_path,
            playbook_path=self.pb_path,
        )
        self.assertTrue(promoted["ok"])
        self.assertTrue(promoted["promoted"]["added"])
        with open(self.pb_path, "r", encoding="utf-8") as f:
            self.assertIn("upload", f.read())

        weights = get_category_feedback_weights(db_path=self.db_path)
        self.assertGreater(weights[cat], 1.0)

        # Dismissing keeps it dismissed across re-generation
        upsert_site_metric("post:50", post_id=50, title="Old Post", traffic_clicks=100, db_path=self.db_path)
        res2 = generate_suggestions(db_path=self.db_path)
        roi_item = [s for s in res2["top_suggestions"] if s["category"] == "site_roi"][0]
        resolve_suggestion(roi_item["id"], "dismissed", db_path=self.db_path)

        generate_suggestions(db_path=self.db_path)
        pending_keys = {s["suggestion_key"] for s in list_suggestions(status="pending", db_path=self.db_path)}
        self.assertNotIn(roi_item["suggestion_key"], pending_keys)
        self.assertLess(get_category_feedback_weights(db_path=self.db_path)["site_roi"], 1.0)


if __name__ == "__main__":
    unittest.main()
