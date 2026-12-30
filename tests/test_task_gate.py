import os
import tempfile
import unittest

from scripts.task_gate import acquire_lock, check_lock, fetch_sheet_rows_csv, run_gate


HEADER = [
    "Task",
    "Deliverable Type",
    "File / Link",
    "Quality Bar / Must Include",
    "Priority",
    "Status",
    "Result Link",
    "Update / Notes",
    "Review Feedback",
]


class TestTaskGate(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.state_path = os.path.join(self.tmpdir.name, "state.json")
        self.lock_path = os.path.join(self.tmpdir.name, "runner.lock")

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_idle_when_no_todo_or_new_pdf(self):
        rows = [
            HEADER,
            ["Done task", "Site Fix", "https://boardstudy.in/?p=1", "", "Normal", "Ready to Review", "", "", ""],
        ]
        res = run_gate(
            state_path=self.state_path,
            lock_path=self.lock_path,
            sheet_fetcher=lambda *_: (True, rows, ""),
            drive_fetcher=lambda *_: (True, [], ""),
            now=1000.0,
        )
        self.assertEqual(res["status"], "idle")
        self.assertFalse(res["should_trigger"])

    def test_debounce_then_trigger_and_priority_sort(self):
        rows = [
            HEADER,
            ["Low task", "WP Draft Post", "", "", "Low", "To Do", "", "", ""],
            ["Fix rejected", "Google Doc Report", "", "", "Normal", "Needs Revision", "", "", "Add English check"],
            ["Half-typed", "WP Draft Post", "", "", "Urgent", "", "", "", ""],
        ]
        triggered = []

        def fake_trigger(model, prompt):
            triggered.append((model, prompt))
            return True, "enqueued"

        # First tick at t=1000: rows are debouncing (0s < 60s)
        r1 = run_gate(
            state_path=self.state_path,
            lock_path=self.lock_path,
            debounce_seconds=60,
            sheet_fetcher=lambda *_: (True, rows, ""),
            drive_fetcher=lambda *_: (True, [], ""),
            trigger_fn=fake_trigger,
            now=1000.0,
        )
        self.assertEqual(r1["status"], "idle")
        self.assertEqual(len(r1["debouncing_rows"]), 2)
        self.assertEqual(len(triggered), 0)

        # Second tick at t=1065: stable >= 60s -> triggers with Needs Revision first
        r2 = run_gate(
            state_path=self.state_path,
            lock_path=self.lock_path,
            debounce_seconds=60,
            sheet_fetcher=lambda *_: (True, rows, ""),
            drive_fetcher=lambda *_: (True, [], ""),
            trigger_fn=fake_trigger,
            now=1065.0,
        )
        self.assertEqual(r2["status"], "triggered")
        self.assertEqual([r["row"] for r in r2["ready_rows"]], [3, 2])
        self.assertEqual(len(triggered), 1)
        self.assertTrue(os.path.exists(self.lock_path))

    def test_lock_skips_overlap_and_clears_stale(self):
        acquire_lock(self.lock_path, "active", now=1000.0)
        locked, info = check_lock(self.lock_path, ttl_seconds=2700, now=1500.0)
        self.assertTrue(locked)
        self.assertEqual(info["age_seconds"], 500.0)

        r_skip = run_gate(
            state_path=self.state_path,
            lock_path=self.lock_path,
            lock_ttl_seconds=2700,
            sheet_fetcher=lambda *_: self.fail("should not query sheet while locked"),
            drive_fetcher=lambda *_: self.fail("should not query drive while locked"),
            now=1500.0,
        )
        self.assertEqual(r_skip["status"], "skipped_locked")

        # Stale lock (age > ttl) gets cleared automatically
        locked_after, _ = check_lock(self.lock_path, ttl_seconds=2700, now=4000.0)
        self.assertFalse(locked_after)
        self.assertFalse(os.path.exists(self.lock_path))

    def test_drive_pdf_dedup_and_stale_working(self):
        known_id = "1ABCDEFGHijklmnopQRSTU12345"
        new_id = "1ZZZZZZZZijklmnopQRSTU99999"
        rows = [
            HEADER,
            ["Existing", "WP Draft Post", f"https://drive.google.com/file/d/{known_id}/view", "", "Normal", "Done", "", "", ""],
            ["Stuck row", "Drive PDF Pack", "", "", "Normal", "Working", "", "", ""],
        ]
        pdfs = [
            {"id": known_id, "name": "already_in_sheet.pdf", "mimeType": "application/pdf"},
            {"id": new_id, "name": "new_chapter.pdf", "mimeType": "application/pdf"},
        ]

        # Tick 1 records working_since and pdf first_seen
        r1 = run_gate(
            state_path=self.state_path,
            lock_path=self.lock_path,
            debounce_seconds=60,
            stale_working_seconds=3600,
            dry_run=True,
            sheet_fetcher=lambda *_: (True, rows, ""),
            drive_fetcher=lambda *_: (True, pdfs, ""),
            now=1000.0,
        )
        self.assertEqual(r1["status"], "dry_run_skipped_remote_working")
        self.assertEqual(len(r1["debouncing_pdfs"]), 1)
        self.assertEqual(r1["debouncing_pdfs"][0]["id"], new_id)
        self.assertEqual(len(r1["stale_working"]), 0)

        # Tick 2 after >3600s: new PDF is ready, Working row flagged as stale
        r2 = run_gate(
            state_path=self.state_path,
            lock_path=self.lock_path,
            debounce_seconds=60,
            stale_working_seconds=3600,
            dry_run=True,
            sheet_fetcher=lambda *_: (True, rows, ""),
            drive_fetcher=lambda *_: (True, pdfs, ""),
            now=5000.0,
        )
        self.assertEqual(r2["status"], "dry_run_would_trigger")
        self.assertEqual([p["id"] for p in r2["ready_pdfs"]], [new_id])
        self.assertEqual([s["row"] for s in r2["stale_working"]], [3])

    def test_fetch_sheet_rows_csv_parses_and_guards_html(self):
        import io
        from unittest.mock import patch

        class _Resp:
            def __init__(self, body: bytes):
                self._b = body

            def read(self):
                return self._b

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        csv_bytes = ("Task,Deliverable Type,File / Link,Quality Bar,Priority,Status\n"
                     "Test row,WP Draft Post,,Check,Normal,To Do\n").encode("utf-8")
        with patch("scripts.task_gate.urllib.request.urlopen", return_value=_Resp(csv_bytes)):
            ok, rows, err = fetch_sheet_rows_csv("https://docs.google.com/spreadsheets/d/x/export?format=csv")
            self.assertTrue(ok)
            self.assertEqual(err, "")
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[1][5], "To Do")

        with patch("scripts.task_gate.urllib.request.urlopen", return_value=_Resp(b"<!DOCTYPE html><html>Login</html>")):
            ok, rows, err = fetch_sheet_rows_csv("https://docs.google.com/spreadsheets/d/x/export?format=csv")
            self.assertFalse(ok)
            self.assertIn("HTML login page", err)

    def test_reuse_conversation_persists_and_falls_back(self):
        from unittest.mock import MagicMock, patch
        from scripts.task_gate import _extract_conversation_id, _trigger_agentapi

        conv1 = "11111111-2222-3333-4444-555555555555"
        conv2 = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        self.assertEqual(_extract_conversation_id(f"Created conversation {conv1}"), conv1)
        self.assertEqual(_extract_conversation_id(f'{{"conversationId": "{conv2}"}}'), conv2)

        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            m = MagicMock()
            if cmd[1] == "send-message":
                m.returncode = 0
                m.stdout = "sent"
                m.stderr = ""
            else:
                m.returncode = 0
                m.stdout = f"Started {conv1}"
                m.stderr = ""
            return m

        with patch("scripts.task_gate.subprocess.run", side_effect=fake_run):
            ok1, _, id1 = _trigger_agentapi("flash", "hi", reuse_conversation=True, conversation_id="")
            self.assertTrue(ok1)
            self.assertEqual(id1, conv1)
            self.assertEqual(calls[0][1], "new-conversation")

            ok2, _, id2 = _trigger_agentapi("flash", "hi2", reuse_conversation=True, conversation_id=conv1)
            self.assertTrue(ok2)
            self.assertEqual(id2, conv1)
            self.assertEqual(calls[1][:5], ["agentapi", "send-message", "--as-user", "--model=flash", conv1])

        # Fallback to new-conversation if send-message fails
        calls.clear()

        def fake_run_fallback(cmd, **kwargs):
            calls.append(cmd)
            m = MagicMock()
            if cmd[1] == "send-message":
                m.returncode = 1
                m.stdout = ""
                m.stderr = "conversation not found"
            else:
                m.returncode = 0
                m.stdout = f"Started {conv2}"
                m.stderr = ""
            return m

        with patch("scripts.task_gate.subprocess.run", side_effect=fake_run_fallback):
            ok3, _, id3 = _trigger_agentapi("flash", "hi3", reuse_conversation=True, conversation_id=conv1)
            self.assertTrue(ok3)
            self.assertEqual(id3, conv2)
            self.assertEqual(calls[0][1], "send-message")
            self.assertEqual(calls[1][1], "new-conversation")

    def test_cross_device_lock_blocks_while_any_row_is_working(self):
        rows = [
            HEADER,
            ["Other device running", "WP Draft Post", "", "", "Normal", "Working", "", "", ""],
            ["Queued task", "WP Draft Post", "", "", "Urgent", "To Do", "", "", ""],
        ]
        triggered = []

        def fake_trigger(model, prompt):
            triggered.append((model, prompt))
            return True, "enqueued"

        # Tick 1 at t=1000: row 2 starts Working, row 3 starts debouncing
        r1 = run_gate(
            state_path=self.state_path,
            lock_path=self.lock_path,
            debounce_seconds=60,
            stale_working_seconds=3600,
            sheet_fetcher=lambda *_: (True, rows, ""),
            drive_fetcher=lambda *_: (True, [], ""),
            trigger_fn=fake_trigger,
            now=1000.0,
        )
        self.assertEqual(r1["status"], "skipped_remote_working")
        self.assertFalse(r1["should_trigger"])
        self.assertEqual(len(triggered), 0)

        # Tick 2 at t=1100: row 3 is debounced/ready, but row 2 is still actively Working (<3600s)
        r2 = run_gate(
            state_path=self.state_path,
            lock_path=self.lock_path,
            debounce_seconds=60,
            stale_working_seconds=3600,
            sheet_fetcher=lambda *_: (True, rows, ""),
            drive_fetcher=lambda *_: (True, [], ""),
            trigger_fn=fake_trigger,
            now=1100.0,
        )
        self.assertEqual(r2["status"], "skipped_remote_working")
        self.assertEqual([w["row"] for w in r2["active_working"]], [2])
        self.assertEqual(len(triggered), 0)

        # Tick 3 at t=5000: row 2 is now stale (>=3600s) -> lock releases and flags stale_working
        r3 = run_gate(
            state_path=self.state_path,
            lock_path=self.lock_path,
            debounce_seconds=60,
            stale_working_seconds=3600,
            sheet_fetcher=lambda *_: (True, rows, ""),
            drive_fetcher=lambda *_: (True, [], ""),
            trigger_fn=fake_trigger,
            now=5000.0,
        )
        self.assertEqual(r3["status"], "triggered")
        self.assertEqual([s["row"] for s in r3["stale_working"]], [2])
        self.assertEqual(len(triggered), 1)


if __name__ == "__main__":
    unittest.main()
