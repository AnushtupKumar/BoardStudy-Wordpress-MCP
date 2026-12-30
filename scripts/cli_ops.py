#!/usr/bin/env python3
"""
Modular CLI subcommands for BoardStudy system operations (`scripts/cli_ops.py`).

Keeps `scripts/boardstudy.py` from growing further while adding:
- `doctor`      : one-command health check (deps, .env, SQLite, queue, caches, syllabus, tests)
- `prioritize`  : live-site ROI queue from SQLite `site_metrics`
- `playbook`    : check deliverable notes against playbook rules & record new lessons
- `ops`         : SQLite cache sync, telemetry summary, and site-metrics ingestion
"""

from __future__ import annotations

import json
import sys
from typing import Any

from scripts.context_db import (
    get_cache_counts,
    get_category_feedback_weights,
    get_telemetry_summary,
    list_suggestions,
    resolve_suggestion,
    sync_default_caches,
)
from scripts.doctor import format_doctor_report, run_doctor
from scripts.learning_loop import (
    approve_and_optionally_promote,
    format_suggestions_brief,
    generate_suggestions,
)
from scripts.playbook_ops import check_deliverable_text, record_playbook_lesson
from scripts.roi_prioritizer import get_roi_queue, ingest_site_metrics_file


def register_ops_commands(subparsers: Any) -> None:
    """Attach `doctor`, `prioritize`, `playbook`, and `ops` subcommands."""

    # 1. ./boardstudy doctor [--tests] [--json]
    p_doc = subparsers.add_parser(
        "doctor",
        help="Run system health & pre-flight check (deps, .env, SQLite, queue, syllabus, tests)",
    )
    p_doc.add_argument("--db", default=None, help="Override SQLite DB path")
    p_doc.add_argument("--tests", action="store_true", help="Also run the full unittest suite")
    p_doc.add_argument("--json", action="store_true", help="Output structured JSON")

    def cmd_doctor(args):
        report = run_doctor(db_path=args.db, with_tests=args.tests)
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print(format_doctor_report(report))
        sys.exit(0 if report["ok"] else 1)

    p_doc.set_defaults(func=cmd_doctor)

    # 2. ./boardstudy prioritize [--limit N] [--json]
    p_prio = subparsers.add_parser(
        "prioritize",
        help="Show highest-ROI site updates from SQLite site_metrics",
    )
    p_prio.add_argument("--db", default=None, help="Override SQLite DB path")
    p_prio.add_argument("--limit", type=int, default=20, help="Max items to return")
    p_prio.add_argument("--json", action="store_true", help="Output structured JSON")

    def cmd_prioritize(args):
        queue = get_roi_queue(limit=args.limit, db_path=args.db)
        if args.json:
            print(json.dumps(queue, indent=2, ensure_ascii=False))
            return
        if not queue:
            print("No site metrics recorded yet. Run: ./boardstudy ops sync-metrics <export.json>")
            return
        print(f"Top {len(queue)} ROI Site Priorities:")
        for idx, item in enumerate(queue, 1):
            reasons = "; ".join(item["reasons"])
            print(f"  {idx:2d}. [score={item['roi_score']:3d}] ({item['action']}) {item['title']} — {reasons}")

    p_prio.set_defaults(func=cmd_prioritize)

    # 3. ./boardstudy playbook <check|record>
    p_pb = subparsers.add_parser(
        "playbook",
        help="Check deliverable text against playbook rules or log a new lesson",
    )
    pb_subs = p_pb.add_subparsers(dest="pb_command", required=True)

    pb_chk = pb_subs.add_parser("check", help="Validate text/file against Rules #3 and #6")
    pb_chk.add_argument("--text", default="", help="Inline text to check")
    pb_chk.add_argument("--file", default="", help="Path to text/markdown file to check")
    pb_chk.add_argument("--context", default="deliverable", help="Label for error output")
    pb_chk.add_argument("--json", action="store_true", help="Output structured JSON")

    def cmd_pb_check(args):
        text = args.text
        if args.file:
            with open(args.file, "r", encoding="utf-8") as f:
                text = f.read()
        result = check_deliverable_text(text, context=args.context)
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        elif result["ok"]:
            print("✓ Playbook check passed.")
        else:
            for issue in result["issues"]:
                print(f"✗ {issue}")
        sys.exit(0 if result["ok"] else 1)

    pb_chk.set_defaults(func=cmd_pb_check)

    pb_rec = pb_subs.add_parser("record", help="Append a dated lesson to data/editorial_playbook.md")
    pb_rec.add_argument("lesson", help="Concise lesson learned from Needs Revision")
    pb_rec.add_argument("--date", default=None, help="Optional YYYY-MM-DD override")
    pb_rec.add_argument("--json", action="store_true", help="Output structured JSON")

    def cmd_pb_record(args):
        result = record_playbook_lesson(args.lesson, lesson_date=args.date)
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        elif result["added"]:
            print(f"✓ Recorded lesson ({result['date']}): {result['lesson']}")
        else:
            print(f"Skipped duplicate lesson: {result['lesson']}")

    pb_rec.set_defaults(func=cmd_pb_record)

    # 4. ./boardstudy ops <sync-caches|telemetry|sync-metrics>
    p_ops = subparsers.add_parser(
        "ops",
        help="SQLite unified cache sync, telemetry reports, and site metrics import",
    )
    ops_subs = p_ops.add_subparsers(dest="ops_command", required=True)

    o_sync = ops_subs.add_parser("sync-caches", help="Sync JSON caches & task_gate_state into SQLite")
    o_sync.add_argument("--db", default=None, help="Override SQLite DB path")
    o_sync.add_argument("--json", action="store_true", help="Output structured JSON")

    def cmd_sync_caches(args):
        synced = sync_default_caches(db_path=args.db)
        totals = get_cache_counts(db_path=args.db)
        payload = {"synced": synced, "totals": totals}
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"✓ Synced JSON caches into SQLite: {synced}")

    o_sync.set_defaults(func=cmd_sync_caches)

    o_tel = ops_subs.add_parser("telemetry", help="Show execution telemetry summary from SQLite")
    o_tel.add_argument("--db", default=None, help="Override SQLite DB path")
    o_tel.add_argument("--command", default=None, help="Filter by command name")
    o_tel.add_argument("--limit", type=int, default=20, help="Max recent rows")
    o_tel.add_argument("--json", action="store_true", help="Output structured JSON")

    def cmd_telemetry(args):
        report = get_telemetry_summary(limit=args.limit, command=args.command, db_path=args.db)
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return
        if not report["summary"]:
            print("No telemetry runs recorded yet.")
            return
        print("Telemetry Summary by Command:")
        for row in report["summary"]:
            print(
                f"  - {row['command']}: {row['runs']} run(s), "
                f"{row['ok_count']} ok / {row['fail_count']} fail, "
                f"avg {row['avg_duration_ms']} ms"
            )

    o_tel.set_defaults(func=cmd_telemetry)

    o_met = ops_subs.add_parser("sync-metrics", help="Import Rank Math / WooCommerce JSON metrics into SQLite")
    o_met.add_argument("input_json", help="Path to metrics export JSON")
    o_met.add_argument("--db", default=None, help="Override SQLite DB path")
    o_met.add_argument("--json", action="store_true", help="Output structured JSON")

    def cmd_sync_metrics(args):
        counts = ingest_site_metrics_file(args.input_json, db_path=args.db)
        if args.json:
            print(json.dumps(counts, indent=2, ensure_ascii=False))
        else:
            print(f"✓ Imported site metrics into SQLite: {counts}")

    o_met.set_defaults(func=cmd_sync_metrics)

    # 5. ./boardstudy suggest <generate|list|approve|dismiss>
    p_sug = subparsers.add_parser(
        "suggest",
        help="Self-improving learning loop: generate, review, approve, or dismiss suggestions",
    )
    sug_subs = p_sug.add_subparsers(dest="sug_command", required=True)

    s_gen = sug_subs.add_parser("generate", help="Analyze SQLite signals and queue ranked suggestions")
    s_gen.add_argument("--db", default=None, help="Override SQLite DB path")
    s_gen.add_argument("--min-repeat", type=int, default=2, help="Minimum repeats for pattern suggestions")
    s_gen.add_argument("--json", action="store_true", help="Output structured JSON")

    def cmd_sug_gen(args):
        res = generate_suggestions(db_path=args.db, min_repeat=args.min_repeat)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return
        print(f"✓ Generated suggestions: {res['created']} new, {res['updated']} refreshed.")
        print(format_suggestions_brief(res["top_suggestions"]))

    s_gen.set_defaults(func=cmd_sug_gen)

    s_list = sug_subs.add_parser("list", help="List ranked suggestions and feedback weights")
    s_list.add_argument("--db", default=None, help="Override SQLite DB path")
    s_list.add_argument("--status", default="pending", choices=["pending", "approved", "dismissed", "all"])
    s_list.add_argument("--limit", type=int, default=15)
    s_list.add_argument("--json", action="store_true", help="Output structured JSON")

    def cmd_sug_list(args):
        items = list_suggestions(status=args.status, limit=args.limit, db_path=args.db)
        if args.json:
            weights = get_category_feedback_weights(db_path=args.db)
            print(json.dumps({"weights": weights, "suggestions": items}, indent=2, ensure_ascii=False))
            return
        print(format_suggestions_brief(items))

    s_list.set_defaults(func=cmd_sug_list)

    s_app = sug_subs.add_parser("approve", help="Approve a suggestion (optionally promote to playbook)")
    s_app.add_argument("id", type=int, help="Suggestion ID")
    s_app.add_argument("--db", default=None, help="Override SQLite DB path")
    s_app.add_argument("--promote-lesson", action="store_true", help="Append approved item to data/editorial_playbook.md")
    s_app.add_argument("--json", action="store_true", help="Output structured JSON")

    def cmd_sug_app(args):
        res = approve_and_optionally_promote(args.id, promote_lesson=args.promote_lesson, db_path=args.db)
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        elif res["ok"]:
            extra = " (promoted to playbook)" if (res.get("promoted") and res["promoted"].get("added")) else ""
            print(f"✓ Approved suggestion #{args.id}{extra}.")
        else:
            print(f"✗ {res['error']}")
            sys.exit(1)

    s_app.set_defaults(func=cmd_sug_app)

    s_dis = sug_subs.add_parser("dismiss", help="Dismiss a noisy/unwanted suggestion (lowers category weight)")
    s_dis.add_argument("id", type=int, help="Suggestion ID")
    s_dis.add_argument("--db", default=None, help="Override SQLite DB path")
    s_dis.add_argument("--json", action="store_true", help="Output structured JSON")

    def cmd_sug_dis(args):
        item = resolve_suggestion(args.id, "dismissed", db_path=args.db)
        if args.json:
            print(json.dumps({"ok": item is not None, "suggestion": item}, indent=2, ensure_ascii=False))
        elif item:
            print(f"✓ Dismissed suggestion #{args.id}. Category '{item['category']}' weight updated.")
        else:
            print(f"✗ Suggestion ID {args.id} not found.")
            sys.exit(1)

    s_dis.set_defaults(func=cmd_sug_dis)
