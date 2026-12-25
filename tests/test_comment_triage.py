#!/usr/bin/env python3
"""Unit tests for BoardStudy AI-Only Comment Triage (zero template replies)."""

import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import comment_triage


def _recent_iso(days_ago: float = 0.5) -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_ago)).isoformat()


class TestCommentTriage(unittest.TestCase):
    def test_classification_real_boardstudy_patterns(self):
        cases = [
            ({"content_raw": "renukasahu123@gmail.com"}, "hold_pii"),
            ({"content_raw": "Call me at +91 9876543210 for notes"}, "hold_pii"),
            ({"content_raw": 'What are the main points? <a href="https://spam.ac.id">click</a>'}, "spam"),
            ({"content_raw": "name should be hide"}, "hold_privacy"),
            ({"content_raw": "details should not be published"}, "hold_privacy"),
            ({"content_raw": "email adress should not be published"}, "hold_privacy"),
            ({"content_raw": "payment done money deducted but email not received"}, "hold_support"),
            ({"content_raw": "hii"}, "noise"),
            ({"content_raw": "Yes"}, "noise"),
            ({"content_raw": "thank-you so much best note"}, "thanks"),
            ({"content_raw": "s.s.t and science ka standard and basic dono"}, "pdf_request"),
            ({"content_raw": "कक्षा 12 इतिहास विषय के नोट्स की पिडीयप चाहिए"}, "pdf_request"),
            ({"content_raw": "pdf"}, "noise"),
            ({"content_raw": "What is the difference between enthalpy and entropy?"}, "doubt"),
            ({"content_raw": "please send class 10 maths pdf notes"}, "pdf_request"),
        ]
        for comment, expected in cases:
            cat, _ = comment_triage.classify_comment(comment)
            self.assertEqual(cat, expected, f"Failed for {comment!r}: got {cat}, expected {expected}")

    def test_zero_template_replies_queues_for_real_ai(self):
        comments = [
            {"id": 1, "post": 100, "author_name": "Renuka", "content_raw": "test@gmail.com", "status": "hold", "date_gmt": _recent_iso(0.2)},
            {"id": 2, "post": 100, "author_name": "Spam", "content_raw": 'Nice <a href="https://bad.example.com">link</a>', "status": "hold", "date_gmt": _recent_iso(0.3)},
            {"id": 3, "post": 100, "author_name": "Priya", "content_raw": "thank you so much best notes", "status": "hold", "date_gmt": _recent_iso(0.4)},
            {"id": 4, "post": 100, "author_name": "Old", "content_raw": "thank you old", "status": "hold", "date_gmt": _recent_iso(10)},
            {"id": 5, "post": 100, "author_name": "Aarav", "content_raw": "What is Gibbs free energy?", "status": "hold", "date_gmt": _recent_iso(0.5)},
            {"id": 6, "post": 100, "author_name": "Ankush", "content_raw": "मुझे कक्षा 12 के नोट्स चाहिए", "status": "hold", "date_gmt": _recent_iso(0.5)},
        ]
        rep = comment_triage.triage_comments(comments, since_days=3, max_replies=10)
        self.assertEqual(rep["spam_ids"], [2])
        self.assertEqual(rep["skipped_older_than_window"], 1)
        # No template replies allowed when no API key is passed — ALL go to needs_ai_reply
        self.assertEqual(rep["replies"], [])
        self.assertEqual([x["comment_id"] for x in rep["needs_ai_reply"]], [3, 5, 6])
        self.assertEqual(rep["needs_ai_reply"][2]["language"], "hindi")
        held_map = {h["comment_id"]: h["category"] for h in rep["held"]}
        self.assertEqual(held_map[1], "hold_pii")

        plan = comment_triage.build_mcp_triage_plan(rep)
        self.assertEqual(plan["summary"]["spam_count"], 1)
        self.assertEqual(plan["summary"]["ai_replies_ready"], 0)
        self.assertEqual(plan["summary"]["needs_ai_reply_count"], 3)
        self.assertEqual(plan["calls"][0]["tool"], "wp_bulk_moderate_comments")

    def test_all_categories_use_gemini_ai_when_key_present(self):
        comments = [
            {"id": 10, "post": 500, "author_name": "Aarav", "content_raw": "What is the First Law of Thermodynamics?", "status": "hold", "date_gmt": _recent_iso(0.1)},
            {"id": 11, "post": 500, "author_name": "Priya", "content_raw": "thank you best notes", "status": "hold", "date_gmt": _recent_iso(0.2)},
            {"id": 12, "post": 500, "author_name": "Riya", "content_raw": "send class 10 maths notes pdf", "status": "hold", "date_gmt": _recent_iso(0.2)},
        ]
        with patch.object(comment_triage, "http_json", return_value=({"output_text": "AI tailored reply."}, {})) as mock_http:
            rep = comment_triage.triage_comments(comments, post_titles={500: "Thermodynamics"}, gemini_api_key="test-key", since_days=3)
        self.assertEqual(len(rep["replies"]), 3)
        self.assertEqual(rep["needs_ai_reply"], [])
        self.assertEqual(mock_http.call_count, 3)
        for r in rep["replies"]:
            self.assertEqual(r["reply_source"], "gemini-3.8-flash")


if __name__ == "__main__":
    unittest.main()
