#!/usr/bin/env python3
"""
BoardStudy Executable Playbook Ops (`scripts/playbook_ops.py`).

Turns prose rules from `data/editorial_playbook.md` into hard, automatable checks
and provides a deduplicated logger for recording new lessons from `Needs Revision`.
"""

from __future__ import annotations

import os
import re
from datetime import date
from typing import Any, Dict, List, Optional

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PLAYBOOK_PATH = os.path.join(ROOT_DIR, "data", "editorial_playbook.md")

OPTIONAL_OFFLOAD_RE = re.compile(r"\boptional\s*:", re.IGNORECASE)
PLACEHOLDER_VALUES = {"", "0", "none", "null", "tbd", "todo", "n/a", "placeholder"}
RAW_JSON_LEAK_RE = re.compile(r"\{\s*\"[a-zA-Z0-9_]+\"\s*:")
TRACEBACK_RE = re.compile(r"Traceback \(most recent call last\):")


def check_deliverable_text(text: str, *, context: str = "deliverable") -> Dict[str, Any]:
    """
    Validate human-facing notes or deliverable text against editorial playbook rules.
    Flags:
    - 'Optional:' offloading prose (Rule #3)
    - Raw JSON dumps / stack traces in human-facing notes (Rule #6)
    """
    issues: List[str] = []
    if not text:
        return {"ok": True, "issues": []}

    if OPTIONAL_OFFLOAD_RE.search(text):
        issues.append(
            f"Playbook Rule #3 violation in {context}: contains 'Optional:' offload phrasing. "
            "Either complete the step now or record it in remaining_task."
        )
    if RAW_JSON_LEAK_RE.search(text):
        issues.append(
            f"Playbook Rule #6 violation in {context}: raw JSON detected in human-facing text."
        )
    if TRACEBACK_RE.search(text):
        issues.append(
            f"Playbook Rule #6 violation in {context}: raw Python traceback detected in human-facing text."
        )
    return {"ok": len(issues) == 0, "issues": issues}


def check_related_product(value: Any) -> Optional[str]:
    """Return an error string if `related_product` is set to a placeholder value."""
    if value is None:
        return None
    raw = str(value).strip().lower()
    if raw in PLACEHOLDER_VALUES:
        return (
            f"Placeholder related_product value '{value}' detected. "
            "Link a valid live WooCommerce product ID or leave unset."
        )
    return None


def record_playbook_lesson(
    lesson: str,
    *,
    lesson_date: Optional[str] = None,
    playbook_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Append a dated correction under `## 3. Learned Corrections Log` in the playbook.
    Deduplicates by normalized substring match so repeated lessons are skipped cleanly.
    """
    path = playbook_path or DEFAULT_PLAYBOOK_PATH
    cleaned = " ".join((lesson or "").strip().splitlines())
    if not cleaned:
        raise ValueError("Lesson text cannot be empty.")

    if not os.path.exists(path):
        raise FileNotFoundError(f"Playbook not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    if cleaned.lower() in content.lower():
        return {"added": False, "reason": "duplicate", "path": path, "lesson": cleaned}

    stamp = lesson_date or date.today().isoformat()
    entry = f"- *({stamp})* {cleaned}\n"

    if content.endswith("\n"):
        updated = content + entry
    else:
        updated = content + "\n" + entry

    with open(path, "w", encoding="utf-8") as f:
        f.write(updated)

    return {"added": True, "date": stamp, "path": path, "lesson": cleaned}
