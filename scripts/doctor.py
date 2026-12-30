#!/usr/bin/env python3
"""
BoardStudy Health & Pre-Flight Doctor (`./boardstudy doctor`).

Checks environment readiness, SQLite integrity, syllabus/formula coverage,
cache files, Resume Queue backlog, git status, and (optionally) unit tests.
Never prints secret values from `.env`.
"""

from __future__ import annotations

import glob
import importlib
import json
import os
import subprocess
import sys
from typing import Any, Dict, List, Optional

from scripts.context_db import (
    DEFAULT_DB_PATH,
    db_integrity_check,
    get_cache_counts,
    get_resume_queue,
)

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_KEYS = ("WP_SITE_URL", "WP_USER", "WP_APP_PASSWORD", "WC_CK", "WC_CS")


def _check_python_deps() -> Dict[str, Any]:
    modules = {
        "fitz": "PyMuPDF (PDF rendering)",
        "PIL": "Pillow (banner/image processing)",
        "requests": "requests (optional REST client)",
    }
    status: Dict[str, Any] = {}
    for mod, desc in modules.items():
        try:
            importlib.import_module(mod)
            status[mod] = {"ok": True, "description": desc}
        except Exception:
            status[mod] = {"ok": False, "description": desc}
    return status


def _check_env_keys() -> Dict[str, Any]:
    env_path = os.path.join(ROOT_DIR, ".env")
    present_file = os.path.exists(env_path)
    configured: Dict[str, bool] = {k: bool(os.environ.get(k)) for k in ENV_KEYS}
    if present_file:
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    stripped = line.strip()
                    if not stripped or stripped.startswith("#") or "=" not in stripped:
                        continue
                    key, val = stripped.split("=", 1)
                    key = key.strip()
                    if key in configured and val.strip():
                        configured[key] = True
        except Exception:
            pass
    return {
        "env_file_exists": present_file,
        "mode": "rest+mcp" if (configured["WP_SITE_URL"] and configured["WP_APP_PASSWORD"]) else "mcp-only",
        "keys_configured": configured,
    }


def _check_json_dir_coverage(subdir: str) -> Dict[str, int]:
    pattern = os.path.join(ROOT_DIR, "data", subdir, "*.json")
    coverage: Dict[str, int] = {}
    for path in sorted(glob.glob(pattern)):
        name = os.path.splitext(os.path.basename(path))[0]
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                coverage[name] = len(data)
            elif isinstance(data, dict):
                coverage[name] = len(data)
            else:
                coverage[name] = 0
        except Exception:
            coverage[name] = -1
    return coverage


def _check_git_status() -> Dict[str, Any]:
    try:
        res = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ROOT_DIR,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode != 0:
            return {"ok": False, "dirty_count": 0, "files": []}
        lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
        return {"ok": True, "dirty_count": len(lines), "files": lines[:25]}
    except Exception:
        return {"ok": False, "dirty_count": 0, "files": []}


def _run_unit_tests() -> Dict[str, Any]:
    res = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        timeout=120,
    )
    tail = (res.stdout + "\n" + res.stderr).strip().splitlines()[-10:]
    return {
        "ok": res.returncode == 0,
        "returncode": res.returncode,
        "summary_lines": tail,
    }


def run_doctor(
    *,
    db_path: Optional[str] = None,
    with_tests: bool = False,
) -> Dict[str, Any]:
    """Run comprehensive BoardStudy health check and return structured report."""
    resolved_db = db_path or DEFAULT_DB_PATH
    deps = _check_python_deps()
    env = _check_env_keys()
    db_check = db_integrity_check(resolved_db)
    queue = get_resume_queue(db_path=resolved_db)
    syllabus = _check_json_dir_coverage("syllabus")
    formulas = _check_json_dir_coverage("formulas")
    caches = get_cache_counts(db_path=resolved_db) if db_check["ok"] else {}
    git_state = _check_git_status()

    warnings: List[str] = []
    blockers: List[str] = []

    if not db_check["ok"]:
        blockers.append(f"SQLite integrity check failed: {db_check['integrity']}")
    for mod in ("fitz", "PIL"):
        if not deps[mod]["ok"]:
            blockers.append(f"Missing required Python dependency: {mod}")
    if queue["summary"]["pending_files_total"] > 0:
        warnings.append(
            f"Resume Queue has {queue['summary']['pending_files_total']} pending PDF file(s)."
        )
    if queue["summary"]["unfinished_tasks_count"] > 0:
        warnings.append(
            f"SQLite tracks {queue['summary']['unfinished_tasks_count']} task row(s) with remaining work."
        )
    if git_state["ok"] and git_state["dirty_count"] > 0:
        warnings.append(f"Git working tree has {git_state['dirty_count']} modified/untracked file(s).")
    if not caches:
        warnings.append("SQLite cache_entries is empty. Run `./boardstudy db sync-caches`.")
    for subj, cnt in syllabus.items():
        if cnt < 0:
            blockers.append(f"Invalid JSON in data/syllabus/{subj}.json")
    for subj, cnt in formulas.items():
        if cnt < 0:
            blockers.append(f"Invalid JSON in data/formulas/{subj}.json")

    tests_result = None
    if with_tests:
        tests_result = _run_unit_tests()
        if not tests_result["ok"]:
            blockers.append("Unit test suite failed.")

    ok = len(blockers) == 0
    return {
        "ok": ok,
        "python": sys.version.split()[0],
        "deps": deps,
        "env": env,
        "db": db_check,
        "caches": caches,
        "queue_summary": queue["summary"],
        "syllabus_chapters": syllabus,
        "formulas_entries": formulas,
        "git": git_state,
        "tests": tests_result,
        "warnings": warnings,
        "blockers": blockers,
    }


def format_doctor_report(report: Dict[str, Any]) -> str:
    """Render doctor report as concise human-readable text."""
    badge = "✓ HEALTHY" if report["ok"] else "✗ ISSUES FOUND"
    lines = [
        "=" * 64,
        f"BOARDSTUDY SYSTEM DOCTOR — {badge}",
        "=" * 64,
        f"Python:         {report['python']}",
        f"Auth Mode:      {report['env']['mode']} (.env: {'yes' if report['env']['env_file_exists'] else 'no'})",
        f"SQLite DB:      {report['db']['integrity']} ({report['db']['path']})",
        f"Resume Queue:   {report['queue_summary']['pending_files_total']} pending PDF(s), "
        f"{report['queue_summary']['unfinished_tasks_count']} unfinished task(s), "
        f"{report['queue_summary']['unqueued_audit_count']} unqueued audit(s)",
        f"Syllabus JSON:  {report['syllabus_chapters']}",
        f"Formulas JSON:  {report['formulas_entries']}",
        f"SQLite Caches:  {report['caches'] or 'empty (run db sync-caches)'}",
        f"Git Tree:       {report['git']['dirty_count']} dirty file(s)",
    ]
    if report["tests"] is not None:
        t_badge = "PASS" if report["tests"]["ok"] else "FAIL"
        summary = report["tests"]["summary_lines"][-1] if report["tests"]["summary_lines"] else ""
        lines.append(f"Unit Tests:     {t_badge} {summary}")
    if report["blockers"]:
        lines.append("-" * 64)
        lines.append("BLOCKERS:")
        for b in report["blockers"]:
            lines.append(f"  ✗ {b}")
    if report["warnings"]:
        lines.append("-" * 64)
        lines.append("WARNINGS:")
        for w in report["warnings"]:
            lines.append(f"  ! {w}")
    lines.append("=" * 64)
    return "\n".join(lines)
