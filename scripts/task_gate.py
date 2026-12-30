#!/usr/bin/env python3
"""
BoardStudy Deterministic Task Gate Script (zero external deps, stdlib only).

Runs cheaply on a short cron (e.g., every 3 minutes) via Antigravity's scheduler:
- Enforces single-flight lockfile so overlapping runs never collide (with stale-lock recovery).
- Reads `BoardStudy Task Queue` (read-only) via `gsheets` CLI and `BoardStudy Inbox` via `gdrive` CLI.
- Debounces newly added/edited `To Do` / `Needs Revision` rows and Drive PDFs so multi-user edits
  settle before triggering an AI run.
- Flags stale `Working` rows stuck longer than `--stale-working-seconds`.
- Exits 0 with ZERO LLM tokens when nothing is ready.
- Only invokes `agentapi new-conversation` when at least one ready item is found (and not `--dry-run`).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SHEET_ID = "1dU6bh-XE9x1s-WVS_acusK9Tw5ehw7Y5irTzpQ8rWHM"
DEFAULT_SHEET_RANGE = "Sheet1!A1:I200"
DEFAULT_DRIVE_FOLDER_ID = "1hyuprXzPMj44x-JwOUZlw6EaMpK2e-Ht"
DEFAULT_STATE_PATH = os.path.join(ROOT_DIR, "scratch", "task_gate_state.json")
DEFAULT_LOCK_PATH = os.path.join(ROOT_DIR, "scratch", "task_runner.lock")
DEFAULT_MODEL = "gemini-helium-medium"

TRIGGER_STATUSES = {"to do", "needs revision"}
PRIORITY_RANK = {"urgent": 0, "high": 0, "normal": 1, "low": 2}
DRIVE_ID_RE = re.compile(r"[A-Za-z0-9_-]{20,}")
UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)


def _extract_conversation_id(output: str) -> str:
    """Extract a conversation UUID from `agentapi new-conversation` output."""
    text = (output or "").strip()
    if not text:
        return ""
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            for key in ("conversationId", "conversation_id", "id"):
                val = parsed.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
            conv = parsed.get("conversation")
            if isinstance(conv, dict) and isinstance(conv.get("id"), str):
                return conv["id"].strip()
    except (json.JSONDecodeError, ValueError):
        pass
    match = UUID_RE.search(text)
    return match.group(0) if match else ""


def _trigger_agentapi(
    model: str,
    prompt: str,
    *,
    reuse_conversation: bool = False,
    conversation_id: str = "",
) -> Tuple[bool, str, str]:
    """Invoke agentapi, reusing an existing conversation via send-message --as-user when enabled."""
    if reuse_conversation and conversation_id:
        try:
            proc = subprocess.run(
                [
                    "agentapi",
                    "send-message",
                    "--as-user",
                    f"--model={model}",
                    conversation_id,
                    prompt,
                ],
                capture_output=True,
                text=True,
                timeout=30,
                cwd=ROOT_DIR,
            )
            msg = (proc.stdout or proc.stderr or "").strip()
            if proc.returncode == 0:
                return True, msg or f"reused {conversation_id}", conversation_id
        except Exception:
            pass
        # Fall through to new-conversation if the saved conversation no longer exists.

    try:
        proc = subprocess.run(
            ["agentapi", "new-conversation", f"--model={model}", "--", prompt],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=ROOT_DIR,
        )
        msg = (proc.stdout or proc.stderr or "").strip()
        new_id = _extract_conversation_id(msg)
        return proc.returncode == 0, msg, new_id
    except Exception as e:
        return False, str(e), ""


def _cell(row: List[Any], idx: int) -> str:
    if idx < 0 or idx >= len(row) or row[idx] is None:
        return ""
    return str(row[idx]).strip()


def _row_hash(row_num: int, row: List[Any]) -> str:
    relevant = [
        str(row_num),
        _cell(row, 0),  # Task
        _cell(row, 1),  # Deliverable Type
        _cell(row, 2),  # File / Link
        _cell(row, 3),  # Quality Bar / Must Include
        _cell(row, 4),  # Priority
        _cell(row, 5),  # Status
        _cell(row, 8),  # Review Feedback
    ]
    payload = "\x1f".join(relevant).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def _extract_drive_ids_from_sheet(rows: List[List[Any]]) -> set[str]:
    known: set[str] = set()
    for row in rows[1:]:
        for col_idx in (2, 7):  # File / Link (C), Update / Notes (H)
            text = _cell(row, col_idx)
            if not text:
                continue
            for match in DRIVE_ID_RE.findall(text):
                known.add(match)
    return known


def _load_json_file(path: str, default: Dict[str, Any]) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else dict(default)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return dict(default)


def _save_json_file(path: str, data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def check_lock(lock_path: str, ttl_seconds: int, now: float) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """Return (is_locked, lock_info). Automatically removes stale locks older than ttl_seconds."""
    if not os.path.exists(lock_path):
        return False, None
    info = _load_json_file(lock_path, {})
    started_at = float(info.get("started_at") or os.path.getmtime(lock_path))
    age = now - started_at
    if age < ttl_seconds:
        info["age_seconds"] = round(age, 1)
        return True, info
    try:
        os.remove(lock_path)
    except OSError:
        pass
    return False, None


def acquire_lock(lock_path: str, reason: str, now: float) -> None:
    _save_json_file(
        lock_path,
        {
            "pid": os.getpid(),
            "started_at": now,
            "reason": reason,
            "host": socket.gethostname(),
        },
    )


def _run_json_cmd(cmd: List[str], timeout: float = 30.0) -> Tuple[bool, Any, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=ROOT_DIR,
        )
    except FileNotFoundError:
        return False, None, f"CLI not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return False, None, f"Command timed out: {' '.join(cmd[:3])}"
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        return False, None, err or f"Exit {proc.returncode}"
    try:
        return True, json.loads(proc.stdout or "[]"), ""
    except json.JSONDecodeError as e:
        return False, None, f"Invalid JSON from {cmd[0]}: {e}"


def fetch_sheet_rows_csv(csv_url: str, timeout: float = 15.0) -> Tuple[bool, List[List[Any]], str]:
    """Fetch Sheet rows directly from a Google Sheets CSV export URL (0 OAuth/CLI needed)."""
    req = urllib.request.Request(csv_url, headers={"User-Agent": "BoardStudy-TaskGate/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        return False, [], f"CSV fetch failed: {e}"
    # Guard against Google login HTML page when sheet is not link-shared
    if raw.lstrip().lower().startswith(("<!doctype html", "<html")):
        return False, [], "CSV URL returned HTML login page (enable 'Anyone with link: Viewer' or use gsheets/service account)"
    rows = [row for row in csv.reader(io.StringIO(raw))]
    return True, rows, ""


def fetch_sheet_rows(sheet_id: str, sheet_range: str) -> Tuple[bool, List[List[Any]], str]:
    ok, data, err = _run_json_cmd(["gsheets", "readonly", "read", sheet_id, sheet_range, "--json"])
    if not ok:
        return False, [], err
    if isinstance(data, dict):
        rows = data.get("values", [])
    elif isinstance(data, list):
        rows = data
    else:
        rows = []
    return True, rows, ""


def fetch_drive_pdfs(folder_id: str, max_items: int = 50) -> Tuple[bool, List[Dict[str, Any]], str]:
    ok, data, err = _run_json_cmd(
        ["gdrive", "readonly", "ls", folder_id, "--max", str(max_items), "--json"]
    )
    if not ok:
        return False, [], err
    items = data if isinstance(data, list) else (data.get("files", []) if isinstance(data, dict) else [])
    pdfs = []
    for it in items:
        if not isinstance(it, dict):
            continue
        mime = str(it.get("mimeType") or "").lower()
        name = str(it.get("name") or "")
        if mime == "application/pdf" or name.lower().endswith(".pdf"):
            pdfs.append(it)
    return True, pdfs, ""


def evaluate_gate(
    rows: List[List[Any]],
    drive_pdfs: List[Dict[str, Any]],
    state: Dict[str, Any],
    *,
    now: float,
    debounce_seconds: int = 60,
    stale_working_seconds: int = 3600,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Pure evaluation logic (easy to unit test).

    Cross-device single-flight lock:
    If ANY row in the shared Google Sheet currently has Status='Working' and is
    NOT stale (age < stale_working_seconds), suppress triggering on this device
    so two devices never run automation at the same time.

    Returns (report_dict, next_state_dict).
    """
    prev_rows: Dict[str, Dict[str, Any]] = dict(state.get("seen_rows") or {})
    prev_pdfs: Dict[str, float] = dict(state.get("seen_pdfs") or {})
    prev_working: Dict[str, float] = dict(state.get("working_since") or {})

    next_rows: Dict[str, Dict[str, Any]] = {}
    next_pdfs: Dict[str, float] = {}
    next_working: Dict[str, float] = {}

    ready_rows: List[Dict[str, Any]] = []
    debouncing_rows: List[Dict[str, Any]] = []
    active_working: List[Dict[str, Any]] = []
    stale_working: List[Dict[str, Any]] = []

    for row_num, row in enumerate(rows[1:], start=2):
        task = _cell(row, 0)
        status = _cell(row, 5).lower()
        if not task:
            continue

        if status == "working":
            rk = str(row_num)
            since = float(prev_working.get(rk, now))
            next_working[rk] = since
            age = now - since
            info = {
                "row": row_num,
                "task": task,
                "working_seconds": round(age, 1),
            }
            if age >= stale_working_seconds:
                info["stuck_seconds"] = info["working_seconds"]
                stale_working.append(info)
            else:
                active_working.append(info)
            continue

        if status not in TRIGGER_STATUSES:
            continue

        rk = str(row_num)
        rhash = _row_hash(row_num, row)
        prev = prev_rows.get(rk)
        if prev and prev.get("hash") == rhash:
            first_seen = float(prev.get("first_seen_at", now))
        else:
            first_seen = now
        next_rows[rk] = {"hash": rhash, "first_seen_at": first_seen}

        age = now - first_seen
        entry = {
            "row": row_num,
            "task": task,
            "deliverable_type": _cell(row, 1),
            "priority": _cell(row, 4) or "Normal",
            "status": _cell(row, 5),
            "hash": rhash,
            "stable_seconds": round(age, 1),
        }
        if age >= debounce_seconds:
            ready_rows.append(entry)
        else:
            debouncing_rows.append(entry)

    # Sort: Needs Revision first, then Urgent > Normal > Low, then row order
    ready_rows.sort(
        key=lambda r: (
            0 if r["status"].lower() == "needs revision" else 1,
            PRIORITY_RANK.get(r["priority"].lower(), 1),
            r["row"],
        )
    )

    known_drive_ids = _extract_drive_ids_from_sheet(rows)
    ready_pdfs: List[Dict[str, Any]] = []
    debouncing_pdfs: List[Dict[str, Any]] = []

    for pdf in drive_pdfs:
        fid = str(pdf.get("id") or "").strip()
        name = str(pdf.get("name") or "").strip()
        if not fid or fid in known_drive_ids:
            continue
        first_seen = float(prev_pdfs.get(fid, now))
        next_pdfs[fid] = first_seen
        age = now - first_seen
        entry = {"id": fid, "name": name, "stable_seconds": round(age, 1)}
        if age >= debounce_seconds:
            ready_pdfs.append(entry)
        else:
            debouncing_pdfs.append(entry)

    blocked_by_active_working = bool(active_working)
    should_trigger = (not blocked_by_active_working) and bool(ready_rows or ready_pdfs)
    next_state = {
        "last_checked_at": now,
        "seen_rows": next_rows,
        "seen_pdfs": next_pdfs,
        "working_since": next_working,
    }
    if state.get("conversation_id"):
        next_state["conversation_id"] = str(state["conversation_id"]).strip()
    report = {
        "should_trigger": should_trigger,
        "blocked_by_remote_working": blocked_by_active_working,
        "active_working": active_working,
        "ready_rows": ready_rows,
        "debouncing_rows": debouncing_rows,
        "ready_pdfs": ready_pdfs,
        "debouncing_pdfs": debouncing_pdfs,
        "stale_working": stale_working,
        "total_sheet_rows": max(0, len(rows) - 1),
        "total_drive_pdfs": len(drive_pdfs),
    }
    return report, next_state


def build_agent_prompt(report: Dict[str, Any], sheet_id: str, drive_folder_id: str) -> str:
    row_nums = [str(r["row"]) for r in report.get("ready_rows", [])]
    pdf_names = [p["name"] for p in report.get("ready_pdfs", [])]
    stale = report.get("stale_working", [])
    parts = [
        f"Run the BoardStudy Human-Level Task Sheet & Drive Automation inside `{ROOT_DIR}`.",
        "Always follow GEMINI.md, data/editorial_playbook.md, and .agents/skills/boardstudy-task-ops/SKILL.md strictly.",
        "For media uploads, prefer `./boardstudy upload --manifest ... --workers 4 --filebird-folder <folder_id>` (REST API via `.env`) over MCP `wp_upload_media`.",
        f"Targets: Sheet `{sheet_id}` (`Sheet1!A1:I200`, `'AI Context'!A1:H200`), Drive Inbox `{drive_folder_id}`.",
    ]
    if row_nums:
        parts.append(f"Gate detected ready Sheet row(s): {', '.join(row_nums)}.")
    if pdf_names:
        parts.append(f"Gate detected new Drive Inbox PDF(s): {', '.join(pdf_names[:10])}.")
    if stale:
        stale_desc = ", ".join(f"Row {s['row']}" for s in stale)
        parts.append(f"ALERT — stale 'Working' row(s) detected: {stale_desc}. Flag clearly in your summary.")
    parts.extend(
        [
            "For `YouTube Study Pack` tasks (or YouTube URLs/playlists), use `./boardstudy aistudio run` via connected Chrome + `agent-browser`, then verify every file with `./boardstudy aistudio audit-md` (0 failures required — never save DOM innerText).",
            "Execute Step 0 (Pre-flight: editorial playbook, `./boardstudy queue --json`, recent `Review Feedback`, write-permission check),",
            "Step 1 (Intake + lock chosen rows as `Working`),",
            "Step 2 (3-Role loop: Planner -> Executor -> MANDATORY `invoke_subagent` `QA Deliverable Reviewer`),",
            "and Step 3 (Update Sheet `A:I`, `'AI Context'!A:H`, `./boardstudy db log-task`, and remove `scratch/task_runner.lock` when finished).",
        ]
    )
    return "\n".join(parts)


def run_gate(
    *,
    sheet_id: str = DEFAULT_SHEET_ID,
    sheet_range: str = DEFAULT_SHEET_RANGE,
    csv_url: str = "",
    drive_folder_id: str = DEFAULT_DRIVE_FOLDER_ID,
    skip_drive: bool = False,
    state_path: str = DEFAULT_STATE_PATH,
    lock_path: str = DEFAULT_LOCK_PATH,
    debounce_seconds: int = 60,
    lock_ttl_seconds: int = 2700,
    stale_working_seconds: int = 3600,
    model: str = DEFAULT_MODEL,
    reuse_conversation: bool = False,
    conversation_id: str = "",
    dry_run: bool = False,
    no_state: bool = False,
    use_sqlite_state: bool = False,
    db_path: Optional[str] = None,
    sheet_fetcher: Callable[[str, str], Tuple[bool, List[List[Any]], str]] = fetch_sheet_rows,
    drive_fetcher: Callable[[str, int], Tuple[bool, List[Dict[str, Any]], str]] = fetch_drive_pdfs,
    trigger_fn: Optional[Callable[[str, str], Tuple[bool, str]]] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    t0 = time.monotonic()
    ts = time.time() if now is None else now

    def _record(status: str, err: str = "", meta: Optional[Dict[str, Any]] = None) -> None:
        if not use_sqlite_state:
            return
        try:
            if ROOT_DIR not in sys.path:
                sys.path.insert(0, ROOT_DIR)
            from scripts.context_db import record_telemetry

            record_telemetry(
                "task_gate",
                "ok" if status in {"idle", "triggered", "dry_run_idle", "dry_run_would_trigger", "skipped_locked"} else status,
                duration_ms=int((time.monotonic() - t0) * 1000),
                error_message=err,
                meta=meta or {"gate_status": status},
                db_path=db_path,
            )
        except Exception:
            pass

    locked, lock_info = check_lock(lock_path, lock_ttl_seconds, ts)
    if locked:
        _record("skipped_locked")
        return {
            "status": "skipped_locked",
            "should_trigger": False,
            "lock": lock_info,
        }

    if csv_url and sheet_fetcher is fetch_sheet_rows:
        ok_s, rows, err_s = fetch_sheet_rows_csv(csv_url)
    else:
        ok_s, rows, err_s = sheet_fetcher(sheet_id, sheet_range)
    if not ok_s:
        _record("error_sheet", err_s)
        return {"status": "error_sheet", "should_trigger": False, "error": err_s}

    if skip_drive:
        ok_d, pdfs, err_d = True, [], ""
    else:
        ok_d, pdfs, err_d = drive_fetcher(drive_folder_id, 50)
    if not ok_d:
        # Don't block Sheet tasks if Drive listing temporarily fails
        pdfs = []
        drive_warning = err_d
    else:
        drive_warning = ""

    state: Dict[str, Any]
    if use_sqlite_state:
        if ROOT_DIR not in sys.path:
            sys.path.insert(0, ROOT_DIR)
        from scripts.context_db import get_kv_state

        state = get_kv_state("task_gate_state", default=None, db_path=db_path)
        if state is None:
            state = _load_json_file(state_path, {})
    else:
        state = _load_json_file(state_path, {})
    report, next_state = evaluate_gate(
        rows,
        pdfs,
        state,
        now=ts,
        debounce_seconds=debounce_seconds,
        stale_working_seconds=stale_working_seconds,
    )
    if drive_warning:
        report["drive_warning"] = drive_warning

    if not no_state:
        _save_json_file(state_path, next_state)
        if use_sqlite_state:
            try:
                from scripts.context_db import set_kv_state

                set_kv_state("task_gate_state", next_state, db_path=db_path)
            except Exception:
                pass

    if dry_run:
        if report.get("blocked_by_remote_working"):
            report["status"] = "dry_run_skipped_remote_working"
        else:
            report["status"] = "dry_run_would_trigger" if report["should_trigger"] else "dry_run_idle"
        _record(report["status"], meta={"ready_rows": len(report["ready_rows"]), "ready_pdfs": len(report["ready_pdfs"])})
        return report

    if report.get("blocked_by_remote_working"):
        report["status"] = "skipped_remote_working"
        _record("skipped_remote_working", meta={"active_working": len(report.get("active_working", []))})
        return report

    if not report["should_trigger"]:
        report["status"] = "idle"
        _record("idle")
        return report

    prompt = build_agent_prompt(report, sheet_id, drive_folder_id)
    reason = f"rows={[r['row'] for r in report['ready_rows']]}, pdfs={len(report['ready_pdfs'])}"
    acquire_lock(lock_path, reason, ts)

    active_conv_id = conversation_id.strip() or str(next_state.get("conversation_id") or "").strip()
    new_conv_id = ""
    if trigger_fn is not None:
        ok_t, msg_t = trigger_fn(model, prompt)
        new_conv_id = _extract_conversation_id(msg_t) or active_conv_id
    else:
        ok_t, msg_t, new_conv_id = _trigger_agentapi(
            model,
            prompt,
            reuse_conversation=reuse_conversation,
            conversation_id=active_conv_id,
        )

    if not ok_t:
        try:
            os.remove(lock_path)
        except OSError:
            pass
        report["status"] = "trigger_failed"
        report["error"] = msg_t
        return report

    if reuse_conversation and new_conv_id and not no_state:
        next_state["conversation_id"] = new_conv_id
        _save_json_file(state_path, next_state)
        if use_sqlite_state:
            try:
                from scripts.context_db import set_kv_state

                set_kv_state("task_gate_state", next_state, db_path=db_path)
            except Exception:
                pass
    if reuse_conversation and new_conv_id:
        report["conversation_id"] = new_conv_id

    report["status"] = "triggered"
    report["trigger_output"] = msg_t
    return report


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="BoardStudy deterministic Sheet + Drive task gate")
    parser.add_argument("--sheet-id", default=DEFAULT_SHEET_ID)
    parser.add_argument("--sheet-range", default=DEFAULT_SHEET_RANGE)
    parser.add_argument("--csv-url", default="", help="Optional public CSV export URL (0 OAuth/CLI needed)")
    parser.add_argument("--drive-folder", default=DEFAULT_DRIVE_FOLDER_ID)
    parser.add_argument("--skip-drive", action="store_true", help="Check Sheet only (avoids Drive API rate limits)")
    parser.add_argument("--state-path", default=DEFAULT_STATE_PATH)
    parser.add_argument("--lock-path", default=DEFAULT_LOCK_PATH)
    parser.add_argument("--debounce", type=int, default=60, help="Seconds a row/PDF must remain unchanged")
    parser.add_argument("--lock-ttl", type=int, default=2700, help="Stale lock expiration in seconds")
    parser.add_argument("--stale-working", type=int, default=3600, help="Alert threshold for Working rows")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument(
        "--reuse-conversation",
        action="store_true",
        help="Continue the same conversation via agentapi send-message --as-user (persists conversation_id in state)",
    )
    parser.add_argument(
        "--conversation-id",
        default="",
        help="Explicit conversation ID to reuse when --reuse-conversation is set",
    )
    parser.add_argument("--dry-run", action="store_true", help="Report decision without invoking agentapi")
    parser.add_argument("--no-state", action="store_true", help="Do not write debounce state file")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args(argv)

    result = run_gate(
        sheet_id=args.sheet_id,
        sheet_range=args.sheet_range,
        csv_url=args.csv_url,
        drive_folder_id=args.drive_folder,
        skip_drive=args.skip_drive,
        state_path=args.state_path,
        lock_path=args.lock_path,
        debounce_seconds=args.debounce,
        lock_ttl_seconds=args.lock_ttl,
        stale_working_seconds=args.stale_working,
        model=args.model,
        reuse_conversation=args.reuse_conversation,
        conversation_id=args.conversation_id,
        dry_run=args.dry_run,
        no_state=args.no_state,
    )
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(
            f"[task_gate] status={result['status']} trigger={result.get('should_trigger')} "
            f"ready_rows={len(result.get('ready_rows', []))} "
            f"debouncing_rows={len(result.get('debouncing_rows', []))} "
            f"ready_pdfs={len(result.get('ready_pdfs', []))} "
            f"debouncing_pdfs={len(result.get('debouncing_pdfs', []))} "
            f"stale_working={len(result.get('stale_working', []))}"
        )
    if result["status"] in ("error_sheet", "trigger_failed"):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
