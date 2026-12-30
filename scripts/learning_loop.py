#!/usr/bin/env python3
"""
BoardStudy Self-Improving Learning Loop (`scripts/learning_loop.py`).

Runs 0-token deterministic analyzers over SQLite signals:
1. Failure / Revision -> Rule Promotion (`audit_findings`, `task_context`, `run_telemetry`)
2. Live Site Performance -> ROI Action (`site_metrics` via `roi_prioritizer`)
3. Execution Telemetry -> Bottleneck & Token Saver (`run_telemetry`)
4. Syllabus Coverage Gaps (`source_files` / `content_items` vs `data/syllabus/*.json`)

Applies learned category weights based on the user's past `approved`/`dismissed`
decisions so helpful suggestion categories rise and noisy ones drop.
"""

from __future__ import annotations

import glob
import os
from collections import Counter
from typing import Any, Dict, List, Optional

from scripts.context_db import (
    DEFAULT_DB_PATH,
    _connect,
    get_category_feedback_weights,
    get_resume_queue,
    get_telemetry_summary,
    init_db,
    list_suggestions,
    resolve_suggestion,
    upsert_suggestion,
)
from scripts.playbook_ops import record_playbook_lesson
from scripts.roi_prioritizer import get_roi_queue

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _covered_syllabus_subjects() -> set:
    pattern = os.path.join(ROOT_DIR, "data", "syllabus", "*.json")
    return {os.path.splitext(os.path.basename(p))[0].lower() for p in glob.glob(pattern)}


def generate_suggestions(
    *,
    db_path: Optional[str] = None,
    min_repeat: int = 2,
) -> Dict[str, Any]:
    """
    Analyze SQLite DB and generate/refresh ranked improvement suggestions.
    Returns counts and top pending suggestions.
    """
    resolved_db = db_path or DEFAULT_DB_PATH
    init_db(resolved_db)
    weights = get_category_feedback_weights(db_path=resolved_db)
    created = 0
    updated = 0

    def _emit(key: str, category: str, title: str, action: str, base_score: int, evidence: Dict[str, Any]) -> None:
        nonlocal created, updated
        w = weights.get(category, 1.0)
        weighted = int(round(base_score * w))
        res = upsert_suggestion(
            key,
            category,
            title,
            action,
            evidence=evidence,
            impact_score=weighted,
            db_path=resolved_db,
        )
        if res["created"]:
            created += 1
        else:
            updated += 1

    # Loop 1A: Resume Queue pending PDFs & unfinished tasks
    queue = get_resume_queue(db_path=resolved_db)
    for src in queue.get("pending_sources", []):
        pending = src.get("pending_count", 0)
        if pending > 0:
            _emit(
                key=f"queue:{src['source_id']}",
                category="queue_drain",
                title=f"Drain {pending} pending PDF(s) from {src['source_id']}",
                action=f"Run `./boardstudy fetch download --source {src['source_id']}` and upload to Drive.",
                base_score=65 + min(25, pending * 2),
                evidence={"source_id": src["source_id"], "pending_count": pending, "next_batch": src.get("next_batch", [])[:3]},
            )

    # Loop 1B: Repeated unresolved audit findings -> promote to hard check / playbook rule
    with _connect(resolved_db) as conn:
        audit_cats = conn.execute(
            """
            SELECT category, COUNT(*) AS cnt, GROUP_CONCAT(post_id, ',') AS post_ids
            FROM audit_findings
            WHERE resolved = 0
            GROUP BY category
            HAVING COUNT(*) >= ?
            """,
            (min_repeat,),
        ).fetchall()
    for row in audit_cats:
        cat = str(row["category"])
        cnt = int(row["cnt"])
        _emit(
            key=f"rule_promote:audit:{cat}",
            category="rule_promotion",
            title=f"Repeated audit issue '{cat}' ({cnt} posts) — promote to hard check",
            action=f"Add an automated pre-publish assertion for '{cat}' and record a lesson with `./boardstudy playbook record`.",
            base_score=70 + min(25, cnt * 5),
            evidence={"audit_category": cat, "count": cnt, "sample_post_ids": str(row["post_ids"] or "").split(",")[:5]},
        )

    # Loop 2: Live-site ROI performance suggestions
    roi_items = get_roi_queue(limit=10, db_path=resolved_db)
    for item in roi_items:
        _emit(
            key=f"roi:{item['post_key']}",
            category="site_roi",
            title=f"[{item['action']}] {item['title']}",
            action="; ".join(item["reasons"]) or f"Execute {item['action']}",
            base_score=min(98, int(item["roi_score"])),
            evidence=item,
        )

    # Loop 3: Execution telemetry bottlenecks & repeated failures
    tel = get_telemetry_summary(limit=50, db_path=resolved_db)
    for agg in tel.get("summary", []):
        cmd = str(agg["command"])
        fails = int(agg["fail_count"] or 0)
        retries = int(agg["total_retries"] or 0)
        avg_ms = float(agg["avg_duration_ms"] or 0.0)
        if fails >= min_repeat or retries >= min_repeat:
            _emit(
                key=f"telemetry_fail:{cmd}",
                category="reliability",
                title=f"Command '{cmd}' has {fails} failure(s) and {retries} retry(s)",
                action=f"Inspect `./boardstudy ops telemetry --command {cmd}` and add pre-flight guard or fallback.",
                base_score=75 + min(20, (fails + retries) * 3),
                evidence=agg,
            )
        elif avg_ms >= 15000:
            _emit(
                key=f"telemetry_slow:{cmd}",
                category="performance",
                title=f"Command '{cmd}' averages {avg_ms/1000:.1f}s per run",
                action=f"Profile or cache intermediate outputs for '{cmd}' to speed up runs.",
                base_score=55,
                evidence=agg,
            )

    # Loop 4: Missing syllabus JSON coverage for frequent subjects in content_items
    covered = _covered_syllabus_subjects()
    with _connect(resolved_db) as conn:
        subj_rows = conn.execute(
            "SELECT subject, COUNT(*) AS cnt FROM content_items WHERE subject != '' GROUP BY subject"
        ).fetchall()
    missing_counter: Counter = Counter()
    for r in subj_rows:
        s = str(r["subject"]).strip().lower()
        canonical = "mathematics" if s in {"math", "maths"} else s
        if canonical not in covered and s not in covered:
            missing_counter[canonical] += int(r["cnt"])
    for subj, cnt in missing_counter.most_common(3):
        if cnt >= min_repeat:
            _emit(
                key=f"syllabus_gap:{subj}",
                category="syllabus_coverage",
                title=f"Add data/syllabus/{subj}.json ({cnt} indexed item(s) uncovered)",
                action=f"Create `data/syllabus/{subj}.json` so extraction and QA stay 0-token and accurate.",
                base_score=58 + min(20, cnt * 3),
                evidence={"subject": subj, "content_items_count": cnt},
            )

    pending = list_suggestions(status="pending", limit=15, db_path=resolved_db)
    return {
        "created": created,
        "updated": updated,
        "pending_count": len(pending),
        "weights": weights,
        "top_suggestions": pending,
    }


def approve_and_optionally_promote(
    suggestion_id: int,
    *,
    promote_lesson: bool = False,
    db_path: Optional[str] = None,
    playbook_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Approve a suggestion and optionally append it to `editorial_playbook.md`."""
    item = resolve_suggestion(suggestion_id, "approved", db_path=db_path)
    if not item:
        return {"ok": False, "error": f"Suggestion ID {suggestion_id} not found."}
    promoted = None
    if promote_lesson:
        lesson = f"{item['title']} — {item['action']}"
        promoted = record_playbook_lesson(lesson, playbook_path=playbook_path)
    return {"ok": True, "suggestion": item, "promoted": promoted}


def format_suggestions_brief(items: List[Dict[str, Any]]) -> str:
    """Render ranked suggestions as a crisp human-readable brief."""
    if not items:
        return "No pending suggestions. Run `./boardstudy suggest generate` after adding metrics/runs."
    lines = [
        "=" * 68,
        f"BOARDSTUDY PROACTIVE SUGGESTIONS BRIEF ({len(items)} item(s))",
        "=" * 68,
    ]
    for s in items:
        lines.append(
            f"  #{s['id']} [score={s['impact_score']:3d} | {s['category']} | {s['status']}] {s['title']}"
        )
        lines.append(f"       → {s['action']}")
    lines.append("=" * 68)
    lines.append("Approve: ./boardstudy suggest approve <id> [--promote-lesson]")
    lines.append("Dismiss: ./boardstudy suggest dismiss <id>")
    return "\n".join(lines)
