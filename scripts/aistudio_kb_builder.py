#!/usr/bin/env python3
"""
BoardStudy Automated Knowledge-Base Builder via Google AI Studio Web UI.

Fills `data/syllabus/<subject>.json` and `data/formulas/<subject>.json` at scale
using your logged-in Google Chrome + `agent-browser` session on Google AI Studio
(zero API key, zero API rate limits, zero LLM subagent quota burn).

Features:
- Resumable progress tracker (`scratch/aistudio/kb_progress.json`)
- Strict JSON prompt templates for NCERT Class 9-12 syllabus & formulas
- Automatic LaTeX backslash repair for AI Studio DOM copy quirks
- Automatic verified inner MathML generation via `latex2mathml`
- Mathematical syntax + MathML XML validation via `scripts.math_builder`
- Safe deduplicating merges (preserves all existing entries)
- Supports `--dry-run`, `--check-chrome`, `--launch-chrome`, and `--import-file`
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from scripts.aistudio_agent_runner import (
    DEFAULT_DEVTOOLS_PORT_FILE,
    _ab,
    _find_ref,
    _install_clipboard_hook,
    _read_clipboard,
    _snapshot,
    _wait_for_generation,
    ensure_chrome_connected,
)
from scripts.aistudio_bridge import parse_json_response
from scripts.math_builder import verify_formula_accuracy, verify_mathml_xml

SYLLABUS_DIR = os.path.join(_ROOT_DIR, "data", "syllabus")
FORMULAS_DIR = os.path.join(_ROOT_DIR, "data", "formulas")
STAGING_DIR = os.path.join(_ROOT_DIR, "scratch", "aistudio")
DEFAULT_PROGRESS_PATH = os.path.join(STAGING_DIR, "kb_progress.json")

SUBJECT_DISPLAY: Dict[str, str] = {
    "physics": "Physics",
    "chemistry": "Chemistry",
    "mathematics": "Mathematics",
    "biology": "Biology",
}

DEFAULT_SUBJECTS = ("physics", "chemistry", "mathematics", "biology")
DEFAULT_GRADES = ("Class 9", "Class 10", "Class 11", "Class 12")


def _slug_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").strip().lower()).strip("_")


def _strip_outer_math_tag(mathml: str) -> str:
    """Extracts inner XML from `<math ...>...</math>` to match data/formulas/*.json."""
    s = (mathml or "").strip()
    m = re.match(r"^<math\b[^>]*>(.*)</math>$", s, flags=re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else s


def latex_to_inner_mathml(latex: str) -> Tuple[str, List[str]]:
    """Converts LaTeX to verified inner MathML using `latex2mathml`."""
    try:
        from latex2mathml.converter import convert as l2m_convert
    except ImportError as exc:
        return "", [f"latex2mathml not installed: {exc}"]

    try:
        full_mathml = l2m_convert(latex)
    except Exception as exc:
        return "", [f"latex2mathml conversion failed: {exc}"]

    inner = _strip_outer_math_tag(full_mathml)
    xml_errors = verify_mathml_xml(inner)
    if xml_errors:
        return "", xml_errors
    return inner, []


def build_syllabus_prompt(subject: str, grade: str) -> str:
    subj_name = SUBJECT_DISPLAY.get(subject.lower(), subject.title())
    scope_note = (
        "For Class 9 & Class 10, include the NCERT Science chapters that belong strictly to "
        f"{subj_name}."
        if grade in ("Class 9", "Class 10") and subj_name in ("Physics", "Chemistry", "Biology")
        else f"Include ALL official latest NCERT {grade} {subj_name} chapters."
    )
    return (
        f"Return ONLY a valid JSON object (no markdown commentary outside the JSON code block) "
        f"listing the complete latest NCERT syllabus for {grade} {subj_name}.\n"
        f"{scope_note}\n\n"
        f"Use this exact JSON schema:\n"
        f"```json\n"
        f"{{\n"
        f'  "grade": "{grade}",\n'
        f'  "subject": "{subj_name}",\n'
        f'  "chapters": [\n'
        f"    {{\n"
        f'      "grade": "{grade}",\n'
        f'      "subject": "{subj_name}",\n'
        f'      "chapter_num": "1",\n'
        f'      "chapter": "Exact NCERT Chapter Name",\n'
        f'      "topics": [\n'
        f'        "Key Topic 1",\n'
        f'        "Key Topic 2",\n'
        f'        "Key Topic 3",\n'
        f'        "Key Topic 4"\n'
        f"      ]\n"
        f"    }}\n"
        f"  ]\n"
        f"}}\n"
        f"```\n"
        f"Rules:\n"
        f"- 4 to 6 crisp, accurate topic names per chapter.\n"
        f"- No fluff, no duplicate chapters, exact NCERT chapter numbers and titles.\n"
        f"- Output valid JSON only."
    )


def build_formulas_prompt(subject: str, grade: str) -> str:
    subj_name = SUBJECT_DISPLAY.get(subject.lower(), subject.title())
    extra_bio = (
        "For Biology, include quantitative relations, indices, equations, and ratios "
        "(e.g., Hardy-Weinberg, logistic/exponential growth, biodiversity, respiratory quotient, "
        "Nernst/osmotic water potential, ECG/cardiac output, Mendalian ratios, etc.).\n"
        if subj_name == "Biology"
        else ""
    )
    return (
        f"Return ONLY a valid JSON object (inside one ```json``` code block, no extra prose) "
        f"containing comprehensive, exam-verified formulas and equations for NCERT {grade} {subj_name}.\n"
        f"{extra_bio}"
        f"Use this exact JSON schema (keys are lowercase snake_case chapter/topic slugs):\n"
        f"```json\n"
        f"{{\n"
        f'  "grade": "{grade}",\n'
        f'  "subject": "{subj_name}",\n'
        f'  "formulas": {{\n'
        f'    "chapter_slug": [\n'
        f"      {{\n"
        f'        "topic": "Short Exact Formula Name",\n'
        f'        "latex": "E = mc^2",\n'
        f'        "desc": "One crisp factual sentence defining variables and condition."\n'
        f"      }}\n"
        f"    ]\n"
        f"  }}\n"
        f"}}\n"
        f"```\n"
        f"Rules:\n"
        f"- Cover EVERY major formula across ALL {grade} {subj_name} chapters (aim for 5-10 formulas per chapter where applicable).\n"
        f"- Properly double-escape backslashes inside JSON strings (e.g., `\\\\frac{{a}}{{b}}`).\n"
        f"- Keep LaTeX clean and KaTeX/latex2mathml compatible (avoid custom macros or `\\displaystyle`).\n"
        f"- Every formula must be mathematically verified with correct signs and units/conditions in `desc`.\n"
        f"- Do NOT include a `mathml` field; it is generated locally and XML-validated.\n"
        f"- Output valid JSON only."
    )


def _load_json(path: str, default: Any) -> Any:
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def merge_syllabus_entries(
    subject: str,
    parsed: Dict[str, Any],
    *,
    syllabus_dir: str = SYLLABUS_DIR,
) -> Dict[str, Any]:
    """Validates and merges AI Studio syllabus JSON into `data/syllabus/<subject>.json`."""
    chapters = parsed.get("chapters")
    if not isinstance(chapters, list) or not chapters:
        raise ValueError("Syllabus JSON must contain a non-empty 'chapters' array.")

    subj_key = subject.lower()
    default_subj = SUBJECT_DISPLAY.get(subj_key, subject.title())
    default_grade = str(parsed.get("grade", "")).strip()

    target_path = os.path.join(syllabus_dir, f"{subj_key}.json")
    existing: List[Dict[str, Any]] = _load_json(target_path, [])
    if not isinstance(existing, list):
        existing = []

    index_map: Dict[Tuple[str, str, str], int] = {}
    for i, item in enumerate(existing):
        key = (
            str(item.get("grade", "")).strip().lower(),
            str(item.get("subject", "")).strip().lower(),
            str(item.get("chapter_num", "")).strip().lower(),
        )
        index_map[key] = i

    added = 0
    updated = 0
    skipped = 0

    for ch in chapters:
        if not isinstance(ch, dict):
            skipped += 1
            continue
        grade = str(ch.get("grade") or default_grade).strip()
        subj_val = str(ch.get("subject") or default_subj).strip()
        ch_num = str(ch.get("chapter_num") or "").strip()
        ch_name = str(ch.get("chapter") or "").strip()
        raw_topics = ch.get("topics") or []
        topics = [str(t).strip() for t in raw_topics if str(t).strip()] if isinstance(raw_topics, list) else []

        if not grade or not ch_num or not ch_name or not topics:
            skipped += 1
            continue

        entry = {
            "grade": grade,
            "subject": subj_val,
            "chapter_num": ch_num,
            "chapter": ch_name,
            "topics": topics,
        }
        key = (grade.lower(), subj_val.lower(), ch_num.lower())
        if key in index_map:
            existing[index_map[key]] = entry
            updated += 1
        else:
            index_map[key] = len(existing)
            existing.append(entry)
            added += 1

    # Stable sort by grade number then chapter number
    def _sort_key(item: Dict[str, Any]) -> Tuple[int, int, str]:
        g_m = re.search(r"\d+", str(item.get("grade", "")))
        c_m = re.search(r"\d+", str(item.get("chapter_num", "")))
        return (int(g_m.group(0)) if g_m else 99, int(c_m.group(0)) if c_m else 999, str(item.get("chapter", "")))

    existing.sort(key=_sort_key)
    _save_json(target_path, existing)

    return {
        "path": target_path,
        "added": added,
        "updated": updated,
        "skipped": skipped,
        "total": len(existing),
    }


def merge_formula_entries(
    subject: str,
    parsed: Dict[str, Any],
    *,
    formulas_dir: str = FORMULAS_DIR,
) -> Dict[str, Any]:
    """Validates formulas, generates MathML, and merges into `data/formulas/<subject>.json`."""
    raw_groups = parsed.get("formulas")
    if not isinstance(raw_groups, dict) or not raw_groups:
        raise ValueError("Formulas JSON must contain a non-empty 'formulas' object.")

    subj_key = subject.lower()
    target_path = os.path.join(formulas_dir, f"{subj_key}.json")
    existing: Dict[str, List[Dict[str, Any]]] = _load_json(target_path, {})
    if not isinstance(existing, dict):
        existing = {}

    added = 0
    skipped_dup = 0
    rejected: List[Dict[str, Any]] = []

    for raw_group, items in raw_groups.items():
        if not isinstance(items, list):
            continue
        group_key = _slug_key(str(raw_group)) or "general"
        bucket = existing.setdefault(group_key, [])
        seen_topics = {str(x.get("topic", "")).strip().lower() for x in bucket if isinstance(x, dict)}

        for item in items:
            if not isinstance(item, dict):
                continue
            topic = str(item.get("topic") or "").strip()
            latex = str(item.get("latex") or "").strip()
            desc = str(item.get("desc") or "").strip()

            if not topic or not latex or not desc:
                rejected.append({"group": group_key, "topic": topic, "errors": ["missing topic/latex/desc"]})
                continue

            if topic.lower() in seen_topics:
                skipped_dup += 1
                continue

            errors = verify_formula_accuracy(latex)
            if errors:
                rejected.append({"group": group_key, "topic": topic, "latex": latex, "errors": errors})
                continue

            inner_mathml, mml_errors = latex_to_inner_mathml(latex)
            if mml_errors:
                rejected.append({"group": group_key, "topic": topic, "latex": latex, "errors": mml_errors})
                continue

            bucket.append({
                "topic": topic,
                "latex": latex,
                "mathml": inner_mathml,
                "desc": desc,
            })
            seen_topics.add(topic.lower())
            added += 1

    _save_json(target_path, existing)
    total_formulas = sum(len(v) for v in existing.values() if isinstance(v, list))

    return {
        "path": target_path,
        "added": added,
        "skipped_dup": skipped_dup,
        "rejected_count": len(rejected),
        "rejected_samples": rejected[:5],
        "groups": len(existing),
        "total": total_formulas,
    }


def _send_prompt_and_wait(session: str, prompt: str, max_wait: int = 300) -> Tuple[bool, str, int]:
    """Starts a new AI Studio chat, fills the prompt, clicks Run, and copies the raw text."""
    snap = _snapshot(session)
    new_chat = _find_ref(snap, r'- button "New chat" \[ref=(e\d+)\]')
    if new_chat:
        _ab(session, "click", new_chat, timeout=30)
        time.sleep(1.5)
        snap = _snapshot(session)

    box_ref = _find_ref(snap, r'- textbox "Enter a prompt" \[ref=(e\d+)\]')
    if not box_ref:
        return False, "Could not locate AI Studio prompt textbox.", 0
    _ab(session, "fill", box_ref, prompt, timeout=30)
    time.sleep(0.6)

    snap = _snapshot(session)
    run_ref = _find_ref(snap, r'- button "Run Ctrl" \[ref=(e\d+)\]')
    if not run_ref:
        return False, "Could not locate enabled Run button.", 0
    _ab(session, "click", run_ref, timeout=30)
    time.sleep(1.5)

    res = _wait_for_generation(session, max_wait=max_wait)
    elapsed = int(res.get("elapsed", 0))
    if not res.get("ok"):
        return False, str(res.get("error", "generation_failed")), elapsed

    raw_text = _copy_raw_json_from_last_turn(session, res["snapshot"])
    if not raw_text.strip():
        return False, "Captured empty response from AI Studio.", elapsed
    return True, raw_text, elapsed


def _copy_raw_json_from_last_turn(session: str, snap: str) -> str:
    """Captures raw JSON from the last AI Studio model turn.

    Reads directly from the last turn's `<code>`/`<pre>` block first (zero clipboard
    or menu flakiness), then falls back to Copy-as-markdown hook, OS clipboard, and
    turn `textContent`.
    """
    # 1. Direct DOM extraction from last model turn's code block (most reliable)
    direct_js = (
        "(() => {"
        " const turns = document.querySelectorAll('ms-chat-turn');"
        " if (!turns.length) return '';"
        " const last = turns[turns.length - 1];"
        " const blocks = Array.from(last.querySelectorAll('pre code, pre, ms-code-block code, ms-code-block'));"
        " let best = '';"
        " for (const b of blocks) {"
        "   const txt = (b.textContent || '').trim();"
        "   if (txt.includes('{') && txt.includes('}') && txt.length > best.length) best = txt;"
        " }"
        " if (best) return best;"
        " const tc = (last.textContent || '').trim();"
        " return (tc.includes('{') && tc.includes('}')) ? tc : '';"
        "})()"
    )
    for _ in range(3):
        dp = _ab(session, "eval", direct_js, timeout=20)
        if dp.returncode == 0 and dp.stdout.strip():
            raw_out = dp.stdout.strip()
            try:
                decoded = json.loads(raw_out)
                if isinstance(decoded, str) and "{" in decoded and "}" in decoded:
                    return decoded
            except Exception:
                if "{" in raw_out and "}" in raw_out:
                    return raw_out
        time.sleep(0.8)

    # 2. Copy-as-markdown button + clipboard hook fallback
    _install_clipboard_hook(session)

    if 'menuitem "Copy as markdown"' in snap or 'menuitem "Copy markdown"' in snap:
        md_ref = _find_ref(snap, r'- menuitem "Copy (?:as )?markdown" \[ref=(e\d+)\]')
        if md_ref:
            _ab(session, "click", md_ref, timeout=30)
            time.sleep(0.8)
    else:
        opts = re.findall(r'- button "Open options" \[expanded=false, ref=(e\d+)\]', snap)
        if opts:
            _ab(session, "click", f"@{opts[-1]}", timeout=30)
            time.sleep(0.7)
            menu_snap = _snapshot(session)
            md_ref = _find_ref(menu_snap, r'- menuitem "Copy (?:as )?markdown" \[ref=(e\d+)\]')
            if md_ref:
                _ab(session, "click", md_ref, timeout=30)
                time.sleep(0.9)
            else:
                _ab(session, "press", "Escape", timeout=15)

    p = _ab(session, "eval", "window.__bs_last_md || ''", timeout=30)
    if p.returncode == 0 and p.stdout.strip():
        out = p.stdout.strip()
        try:
            decoded = json.loads(out)
        except Exception:
            decoded = out
        if isinstance(decoded, str) and "{" in decoded and "}" in decoded:
            return decoded

    # 3. OS clipboard fallback
    clip = _read_clipboard()
    if clip and "{" in clip and "}" in clip:
        return clip

    return ""


def build_task_queue(
    subjects: List[str],
    grades: List[str],
    mode: str,
) -> List[Dict[str, str]]:
    modes = ("syllabus", "formulas") if mode == "both" else (mode,)
    tasks: List[Dict[str, str]] = []
    for subj in subjects:
        subj_key = subj.strip().lower()
        for grade in grades:
            for kind in modes:
                key = f"{kind}:{subj_key}:{_slug_key(grade)}"
                tasks.append({
                    "key": key,
                    "kind": kind,
                    "subject": subj_key,
                    "grade": grade,
                })
    return tasks


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Populate data/syllabus/*.json and data/formulas/*.json via Google AI Studio Web UI"
    )
    parser.add_argument("--session", default="aistudio")
    parser.add_argument("--subjects", default=",".join(DEFAULT_SUBJECTS), help="Comma-separated subjects")
    parser.add_argument("--grades", default=",".join(DEFAULT_GRADES), help="Comma-separated grades")
    parser.add_argument("--mode", choices=("syllabus", "formulas", "both"), default="both")
    parser.add_argument("--limit", type=int, default=0, help="Max pending tasks to run (0 = all)")
    parser.add_argument("--max-wait", type=int, default=300, help="Max seconds per AI Studio generation")
    parser.add_argument("--progress", default=DEFAULT_PROGRESS_PATH)
    parser.add_argument("--dry-run", action="store_true", help="Show queued tasks & prompt preview without Chrome")
    parser.add_argument("--check-chrome", action="store_true", help="Check Chrome DevTools connection only")
    parser.add_argument("--auto-connect", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--launch-chrome", action="store_true")
    parser.add_argument("--launch-wait", type=int, default=20)
    parser.add_argument("--import-file", default="", help="Manually import a saved AI Studio JSON/text response")
    parser.add_argument("--import-kind", choices=("syllabus", "formulas"), default="formulas")
    parser.add_argument("--import-subject", default="")
    parser.add_argument("--force", action="store_true", help="Re-run tasks even if marked done in progress JSON")
    args = parser.parse_args()

    # Manual import mode (zero Chrome required)
    if args.import_file:
        if not args.import_subject:
            print("Error: --import-subject is required with --import-file", file=sys.stderr)
            sys.exit(2)
        with open(args.import_file, "r", encoding="utf-8") as f:
            raw = f.read()
        parsed = parse_json_response(raw)
        if args.import_kind == "syllabus":
            res = merge_syllabus_entries(args.import_subject, parsed)
        else:
            res = merge_formula_entries(args.import_subject, parsed)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return

    subjects = [s.strip().lower() for s in args.subjects.split(",") if s.strip()]
    grades = [g.strip() for g in args.grades.split(",") if g.strip()]
    all_tasks = build_task_queue(subjects, grades, args.mode)

    progress: Dict[str, Any] = _load_json(args.progress, {"done": {}, "failed": {}})
    done_map: Dict[str, Any] = progress.setdefault("done", {})

    pending = [t for t in all_tasks if args.force or t["key"] not in done_map]
    if args.limit > 0:
        pending = pending[: args.limit]

    if args.dry_run:
        sample = pending[0] if pending else None
        out = {
            "total_tasks": len(all_tasks),
            "pending_tasks": len(pending),
            "already_done": len(all_tasks) - len([t for t in all_tasks if t["key"] not in done_map]),
            "queue": [t["key"] for t in pending],
            "sample_prompt": (
                build_syllabus_prompt(sample["subject"], sample["grade"])
                if sample and sample["kind"] == "syllabus"
                else (build_formulas_prompt(sample["subject"], sample["grade"]) if sample else "")
            ),
        }
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return

    conn = ensure_chrome_connected(
        args.session,
        auto_connect=args.auto_connect and not args.check_chrome,
        launch_chrome=args.launch_chrome,
        launch_wait=args.launch_wait,
        port_file=DEFAULT_DEVTOOLS_PORT_FILE,
    )
    if args.check_chrome:
        print(json.dumps(conn, indent=2))
        sys.exit(0 if conn["ok"] else 1)
    if not conn["ok"]:
        print(f"✗ Chrome pre-flight failed: {conn['error']}", file=sys.stderr)
        sys.exit(2)

    os.makedirs(STAGING_DIR, exist_ok=True)
    completed = 0
    for idx, task in enumerate(pending, start=1):
        key = task["key"]
        kind = task["kind"]
        subj = task["subject"]
        grade = task["grade"]
        prompt = build_syllabus_prompt(subj, grade) if kind == "syllabus" else build_formulas_prompt(subj, grade)

        print(f"\n[{idx}/{len(pending)}] {key} ...")
        raw_path = os.path.join(STAGING_DIR, f"kb_raw_{_slug_key(key)}.txt")
        success = False
        last_err = ""

        for attempt in (1, 2):
            eff_prompt = prompt if attempt == 1 else (
                f"{prompt}\n\nIMPORTANT: Your previous reply could not be parsed cleanly. "
                f"Return ONLY one valid JSON object inside a single ```json code block."
            )
            ok, payload, elapsed = _send_prompt_and_wait(args.session, eff_prompt, max_wait=args.max_wait)
            if not ok:
                last_err = payload
                print(f"  ! Attempt {attempt} failed: {payload} ({elapsed}s)")
                continue

            with open(raw_path, "w", encoding="utf-8") as f:
                f.write(payload)

            try:
                parsed = parse_json_response(payload)
                if kind == "syllabus":
                    summary = merge_syllabus_entries(subj, parsed)
                else:
                    summary = merge_formula_entries(subj, parsed)
                done_map[key] = {"summary": summary, "raw_path": os.path.relpath(raw_path, _ROOT_DIR), "elapsed_s": elapsed}
                progress.get("failed", {}).pop(key, None)
                _save_json(args.progress, progress)
                print(f"  ✓ Merged {key} ({elapsed}s): added={summary['added']} total={summary['total']}")
                success = True
                completed += 1
                break
            except Exception as exc:
                last_err = str(exc)
                print(f"  ! Attempt {attempt} parse/merge failed: {exc}")

        if not success:
            progress.setdefault("failed", {})[key] = {"error": last_err, "raw_path": os.path.relpath(raw_path, _ROOT_DIR)}
            _save_json(args.progress, progress)
            print(f"  ✗ Skipped {key} after 2 attempts: {last_err}")

        time.sleep(1.5)

    print(f"\nDone! Completed {completed}/{len(pending)} task(s). Progress saved to {args.progress}")


if __name__ == "__main__":
    main()
