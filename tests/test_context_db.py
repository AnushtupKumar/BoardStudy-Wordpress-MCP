import os
import tempfile
import unittest

from scripts.context_db import (
    get_pending_files,
    get_resume_queue,
    init_db,
    list_sources,
    list_task_context,
    mark_file_uploaded,
    record_audit_findings,
    seed_verified_sources,
    upsert_source,
    upsert_source_files,
    upsert_task_context,
)


class TestContextDB(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_context.db")
        init_db(self.db_path)

    def tearDown(self):
        self.tmpdir.cleanup()

    def _seed_sample_source(self):
        upsert_source(
            source_id="sample-model-papers",
            board="Sample Board",
            grade="Class 12",
            resource_type="Model Paper",
            year="2027",
            index_url="https://example.com/papers",
            base_url="https://example.com/files/",
            access_status="direct_pdf",
            db_path=self.db_path,
        )
        upsert_source_files(
            "sample-model-papers",
            [
                ("Physics", "physics.pdf", "https://example.com/files/physics.pdf", "uploaded", "DRIVE_1", "FOLDER_1"),
                ("Chemistry", "chemistry.pdf", "https://example.com/files/chemistry.pdf", "pending", "", "FOLDER_1"),
                ("Maths", "maths.pdf", "https://example.com/files/maths.pdf", "pending", "", "FOLDER_1"),
                ("Biology", "biology.pdf", "https://example.com/files/biology.pdf", "pending", "", "FOLDER_1"),
                ("English", "english.pdf", "https://example.com/files/english.pdf", "pending", "", "FOLDER_1"),
            ],
            db_path=self.db_path,
        )

    def test_seed_idempotent_and_counts(self):
        r1 = seed_verified_sources(self.db_path)
        r2 = seed_verified_sources(self.db_path)
        self.assertEqual(r1["sources"], 2)
        self.assertEqual(r2["sources"], 2)

        blocked = list_sources(access_status="blocked_cloudflare", db_path=self.db_path)
        self.assertEqual(len(blocked), 1)
        broken = list_sources(access_status="redirect_broken", db_path=self.db_path)
        self.assertEqual(len(broken), 1)

    def test_mark_file_uploaded(self):
        self._seed_sample_source()
        before = len(get_pending_files("sample-model-papers", db_path=self.db_path))
        ok = mark_file_uploaded(
            "sample-model-papers",
            "chemistry.pdf",
            drive_file_id="DRIVE_CHEM_1",
            drive_folder_id="FOLDER_1",
            db_path=self.db_path,
        )
        self.assertTrue(ok)
        after = len(get_pending_files("sample-model-papers", db_path=self.db_path))
        self.assertEqual(after, before - 1)

    def test_task_context_upsert(self):
        upsert_task_context(
            3,
            "Batch Class 11 Chemistry",
            source_url="https://drive.google.com/drive/folders/abc",
            completed_task="Ch 1, Ch 2",
            remaining_task="Ch 3",
            status="Ready to Review",
            db_path=self.db_path,
        )
        rows = list_task_context(db_path=self.db_path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["remaining_task"], "Ch 3")

    def test_audit_findings_dedup(self):
        findings = [
            {
                "post_id": 101,
                "slug": "test-post",
                "severity": "high",
                "category": "audit_blocker",
                "message": "Missing alt text on 2 gallery images.",
            }
        ]
        first = record_audit_findings(findings, mark_queued=True, db_path=self.db_path)
        self.assertEqual(len(first), 1)

        second = record_audit_findings(findings, mark_queued=True, db_path=self.db_path)
        self.assertEqual(len(second), 0)

        # If a new issue appears and the old one disappears, only the new one returns
        findings_next = [
            {
                "post_id": 102,
                "slug": "other-post",
                "severity": "critical",
                "category": "audit_blocker",
                "message": "Unverified /download/ link.",
            }
        ]
        third = record_audit_findings(findings_next, mark_queued=True, db_path=self.db_path)
        self.assertEqual(len(third), 1)
        self.assertEqual(third[0]["post_id"], 102)

    def test_get_resume_queue(self):
        self._seed_sample_source()
        upsert_task_context(
            1,
            "Sample unfinished task",
            remaining_task="Finish remaining PDFs",
            status="In Progress",
            db_path=self.db_path,
        )
        record_audit_findings(
            [
                {
                    "post_id": 202,
                    "slug": "audit-low",
                    "severity": "low",
                    "category": "seo",
                    "message": "Short meta description.",
                },
                {
                    "post_id": 201,
                    "slug": "audit-critical",
                    "severity": "critical",
                    "category": "broken_link",
                    "message": "404 download link.",
                },
            ],
            mark_queued=False,
            db_path=self.db_path,
        )
        q = get_resume_queue(max_files_per_source=3, max_audit_items=5, db_path=self.db_path)
        self.assertEqual(q["summary"]["pending_source_count"], 1)
        self.assertEqual(q["summary"]["pending_files_total"], 4)
        self.assertEqual(len(q["pending_sources"][0]["next_batch"]), 3)
        self.assertEqual(q["summary"]["unfinished_tasks_count"], 1)
        self.assertEqual(q["summary"]["unqueued_audit_count"], 2)
        self.assertEqual(q["unqueued_audit_findings"][0]["severity"], "critical")


if __name__ == "__main__":
    unittest.main()
