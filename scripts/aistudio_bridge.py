#!/usr/bin/env python3
"""
BoardStudy Google AI Studio Playground Bridge (Zero-API-Limit Workflow).

Prepares compact, strict-JSON prompts for Google AI Studio Playground (web UI)
and imports/validates Playground responses straight into BoardStudy's local stores:
  - `data/syllabus/<subject>.json`  (clean human-readable chapter topics)
  - `scratch/aistudio/formulas_*.json`  (staged LaTeX formulas, syntax-checked)
  - Content Vault (`save_quiz_content`)  (validated MCQs indexed in SQLite + FTS5)
  - Extraction report (`ai_verified: true`)  (clears the audit anomaly gate)

Never generates AI blog prose — extracts strictly factual structured study data.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

from scripts.content_vault import save_quiz_content
from scripts.math_builder import verify_formula_accuracy
from scripts.metadata_extractor import mark_extraction_verified

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SYLLABUS_DIR = os.path.join(_ROOT_DIR, "data", "syllabus")
_STAGING_DIR = os.path.join(_ROOT_DIR, "scratch", "aistudio")


def _slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")


def _extract_youtube_id(url: str) -> Optional[str]:
    if not url:
        return None
    patterns = (
        r"(?:v=|youtu\.be/|youtube\.com/shorts/|youtube\.com/embed/)([A-Za-z0-9_-]{11})",
    )
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return None


def _escape_latex_backslashes(text: str) -> str:
    """Repairs single-escaped LaTeX commands (e.g. \\text, \\times, \\frac, \\sqrt) from DOM copy."""
    # Match `"latex": "..."` values and double-escape single backslashes inside them.
    def _fix_latex_val(m: re.Match) -> str:
        prefix, val, suffix = m.group(1), m.group(2), m.group(3)
        # First collapse accidental double-escapes, then double-escape every backslash.
        val = val.replace("\\\\", "\\").replace("\\", "\\\\")
        return f"{prefix}{val}{suffix}"

    return re.sub(r'("latex"\s*:\s*")((?:\\.|[^"\\])*)(")', _fix_latex_val, text)


def parse_json_response(raw_text: str) -> Dict[str, Any]:
    """Robustly parses JSON from an AI Studio Playground reply (strips code fences/chatter)."""
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Empty response text.")

    # 1. Try fenced ```json ... ``` or ``` ... ``` block first
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    candidate = fence.group(1).strip() if fence else text

    def _try_loads(s: str) -> Dict[str, Any]:
        try:
            return json.loads(s)
        except json.JSONDecodeError:
            return json.loads(_escape_latex_backslashes(s))

    try:
        parsed = _try_loads(candidate)
    except json.JSONDecodeError:
        # 2. Fallback: slice from first '{' to last '}'
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("Could not locate a JSON object in the response.")
        parsed = _try_loads(candidate[start : end + 1])

    if not isinstance(parsed, dict):
        raise ValueError("Parsed JSON must be an object ({...}).")
    return parsed


def build_youtube_markdown_prompt(
    url: str,
    *,
    grade: str = "",
    subject: str = "",
    chapter_num: str = "",
    chapter: str = "",
    lang: str = "en",
) -> str:
    """Builds an exhaustive, full-content Markdown + LaTeX extraction prompt for AI Studio Playground."""
    meta_hints = []
    if grade:
        meta_hints.append(f"Grade: {grade}")
    if subject:
        meta_hints.append(f"Subject: {subject}")
    if chapter_num:
        meta_hints.append(f"Chapter Number: {chapter_num}")
    if chapter:
        meta_hints.append(f"Chapter Name: {chapter}")
    hints_block = ("\nKnown context: " + " | ".join(meta_hints)) if meta_hints else ""

    lang_note = (
        "Write explanations in Hindi (Devanagari) with standard English/LaTeX math symbols."
        if lang.lower().startswith("hi")
        else (
            "Write explanations in clear bilingual English + Hindi where helpful, with standard LaTeX math."
            if lang.lower().startswith("bi")
            else "Write in clear, concise, factual English."
        )
    )

    return f"""Extract the FULL, COMPLETE, EXHAUSTIVE educational content of this YouTube video into well-structured Markdown: {url}{hints_block}
Do NOT summarize or skip anything — "full" means EVERY concept, definition, theorem, example, exercise question, sub-part, step-by-step solution, calculation, proof, shortcut, and exam tip covered in the video.
{lang_note}

Formatting requirements:
- Output clean, well-structured Markdown (`#`, `##`, `###`, tables, numbered lists, callout blockquotes for tips/warnings).
- Use proper LaTeX math everywhere: inline `$...$` and display `$$...$$`.
- Include timestamps (e.g. `[MM:SS]`) on major sections and each exercise question.
- For EVERY question/example solved in the video:
  1. Write the complete question statement.
  2. Show every single algebraic/arithmetic step cleanly in LaTeX (do not skip steps).
  3. State the final answer clearly in bold.
- At the end, include:
  - A **Complete Formula & Theorem Cheat Sheet** (Markdown table with LaTeX)
  - **Common Mistakes & Board Exam Tips** mentioned by the teacher
  - **Key Takeaways** checklist
- Do NOT write generic filler/intro fluff. Keep it 100% grounded in what is actually taught in the video."""


def build_youtube_prompt(
    url: str,
    *,
    grade: str = "",
    subject: str = "",
    chapter_num: str = "",
    chapter: str = "",
    lang: str = "en",
    max_mcqs: int = 8,
) -> str:
    """Builds a strict-JSON extraction prompt for a YouTube video in AI Studio Playground."""
    meta_hints = []
    if grade:
        meta_hints.append(f"Grade: {grade}")
    if subject:
        meta_hints.append(f"Subject: {subject}")
    if chapter_num:
        meta_hints.append(f"Chapter Number: {chapter_num}")
    if chapter:
        meta_hints.append(f"Chapter Name: {chapter}")
    hints_block = ("\nKnown context: " + " | ".join(meta_hints)) if meta_hints else ""

    lang_note = (
        "Output topics, key_points, and MCQs in Hindi (Devanagari) with standard English/LaTeX symbols for formulas."
        if lang.lower().startswith("hi")
        else (
            "Output topics and key_points in bilingual English + Hindi (short), and standard LaTeX for formulas."
            if lang.lower().startswith("bi")
            else "Output strictly in concise, factual English."
        )
    )

    return f"""Analyze this YouTube educational video carefully: {url}{hints_block}

Return ONLY a valid JSON object (no intro, no markdown prose, no blog fluff).
{lang_note}
If something is NOT explicitly present in the video, omit it or use an empty list — do NOT invent facts.

Exact JSON schema:
{{
  "source_url": "{url}",
  "title": "Concise factual video title",
  "grade": "e.g. Class 11 (or empty string if unclear)",
  "subject": "e.g. Chemistry (or empty string if unclear)",
  "chapter_num": "e.g. 5 (or empty string if unclear)",
  "chapter": "e.g. Thermodynamics (or empty string if unclear)",
  "topics": [
    "Exact ordered topic/subtopic name covered in the video"
  ],
  "key_points": [
    {{"timestamp": "MM:SS", "point": "One crisp factual takeaway or definition"}}
  ],
  "formulas": [
    {{"name": "Formula name", "latex": "\\\\Delta U = q + w", "note": "Short condition/units"}}
  ],
  "mcqs": [
    {{
      "question": "Clear exam-style question grounded in the video",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "answer": "Option A",
      "explanation": "One-sentence factual explanation"
    }}
  ]
}}

Limits: up to 15 topics, 12 key_points, 15 formulas, {max_mcqs} mcqs."""


def build_verify_prompt(report: Dict[str, Any]) -> str:
    """Builds a compact anomaly-verification prompt from an extraction report (saves tokens)."""
    checklist = "\n".join(f"- {item}" for item in (report.get("review_checklist") or []))
    formulas = report.get("candidate_formulas") or []
    sample_formulas = "\n".join(f"- {f}" for f in formulas[:12]) or "- (none)"
    return f"""You are a strict QA verifier for an NCERT educational publishing pipeline.
Review ONLY the extracted metadata and flagged anomalies below. Do NOT write blog prose.

Checklist:
{checklist}

Sample extracted formulas:
{sample_formulas}

Return ONLY a valid JSON object matching this exact schema:
{{
  "ai_verified": true,
  "corrected_title": "Keep or fix title",
  "corrected_topics": ["Clean topic 1", "Clean topic 2"],
  "fixed_formulas": [{{"raw": "...", "latex": "...", "note": "..."}}],
  "verification_note": "One crisp sentence summarizing what was checked/corrected"
}}"""


def _merge_syllabus_entry(
    *,
    grade: str,
    subject: str,
    chapter_num: str,
    chapter: str,
    topics: List[str],
    syllabus_dir: str = _SYLLABUS_DIR,
) -> Optional[str]:
    if not (grade and subject and topics and (chapter_num or chapter)):
        return None
    os.makedirs(syllabus_dir, exist_ok=True)
    path = os.path.join(syllabus_dir, f"{_slugify(subject)}.json")
    existing: List[Dict[str, Any]] = []
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, list):
                existing = [item for item in loaded if isinstance(item, dict)]
        except Exception:
            existing = []

    new_entry = {
        "grade": grade,
        "subject": subject,
        "chapter_num": str(chapter_num),
        "chapter": chapter,
        "topics": topics,
    }

    replaced = False
    for i, item in enumerate(existing):
        same_grade = str(item.get("grade", "")).strip().lower() == grade.lower()
        same_subj = str(item.get("subject", "")).strip().lower() == subject.lower()
        same_num = chapter_num and str(item.get("chapter_num", "")).strip() == str(chapter_num)
        same_name = chapter and str(item.get("chapter", "")).strip().lower() == chapter.lower()
        if same_grade and same_subj and (same_num or same_name):
            existing[i] = new_entry
            replaced = True
            break
    if not replaced:
        existing.append(new_entry)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(existing, f, indent=2, ensure_ascii=False)
    return path


def import_youtube_response(
    raw_text: str,
    *,
    source_url: str = "",
    grade: str = "",
    subject: str = "",
    chapter_num: str = "",
    chapter: str = "",
    save_syllabus: bool = True,
    save_quiz: bool = True,
    output_path: Optional[str] = None,
    dry_run: bool = False,
    syllabus_dir: str = _SYLLABUS_DIR,
    staging_dir: str = _STAGING_DIR,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Validates and imports an AI Studio YouTube extraction JSON into BoardStudy stores."""
    data = parse_json_response(raw_text)

    eff_url = source_url or str(data.get("source_url") or "").strip()
    eff_title = str(data.get("title") or "").strip()
    eff_grade = grade or str(data.get("grade") or "").strip()
    eff_subject = subject or str(data.get("subject") or "").strip()
    eff_ch_num = str(chapter_num or data.get("chapter_num") or "").strip()
    eff_chapter = chapter or str(data.get("chapter") or "").strip()

    topics = [str(t).strip() for t in (data.get("topics") or []) if str(t).strip()]
    key_points = data.get("key_points") if isinstance(data.get("key_points"), list) else []
    formulas = data.get("formulas") if isinstance(data.get("formulas"), list) else []
    mcqs = data.get("mcqs") if isinstance(data.get("mcqs"), list) else []

    formula_warnings: List[str] = []
    for fm in formulas:
        if isinstance(fm, dict) and fm.get("latex"):
            errs = verify_formula_accuracy(str(fm["latex"]))
            formula_warnings.extend(errs)

    vid_id = _extract_youtube_id(eff_url) or _slugify(eff_title or eff_chapter or "youtube")[:32]
    saved_files: Dict[str, Any] = {}

    normalized = {
        "source_url": eff_url,
        "video_id": vid_id,
        "title": eff_title,
        "grade": eff_grade,
        "subject": eff_subject,
        "chapter_num": eff_ch_num,
        "chapter": eff_chapter,
        "topics": topics,
        "key_points": key_points,
        "formulas": formulas,
        "mcqs": mcqs,
        "formula_warnings": formula_warnings,
    }

    if not dry_run:
        os.makedirs(staging_dir, exist_ok=True)
        out_file = output_path or os.path.join(staging_dir, f"youtube_{vid_id}.json")
        os.makedirs(os.path.dirname(os.path.abspath(out_file)), exist_ok=True)
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(normalized, f, indent=2, ensure_ascii=False)
        saved_files["summary_json"] = out_file

        if formulas:
            fm_path = os.path.join(staging_dir, f"formulas_{vid_id}.json")
            with open(fm_path, "w", encoding="utf-8") as f:
                json.dump(
                    {"chapter": eff_chapter or eff_title, "source_url": eff_url, "formulas": formulas},
                    f,
                    indent=2,
                    ensure_ascii=False,
                )
            saved_files["staged_formulas"] = fm_path

        if save_syllabus and topics and eff_grade and eff_subject and (eff_ch_num or eff_chapter):
            syl_path = _merge_syllabus_entry(
                grade=eff_grade,
                subject=eff_subject,
                chapter_num=eff_ch_num,
                chapter=eff_chapter,
                topics=topics,
                syllabus_dir=syllabus_dir,
            )
            if syl_path:
                saved_files["syllabus_json"] = syl_path

        if save_quiz and mcqs:
            quiz_title = eff_title or f"{eff_grade} {eff_subject} {eff_chapter} MCQs".strip() or f"YouTube {vid_id} MCQs"
            qres = save_quiz_content(
                mcqs,
                title=quiz_title,
                source_url=eff_url,
                grade=eff_grade,
                subject=eff_subject,
                db_path=db_path,
            )
            saved_files["quiz_vault"] = qres

    return {
        "ok": True,
        "dry_run": dry_run,
        "video_id": vid_id,
        "title": eff_title,
        "counts": {
            "topics": len(topics),
            "key_points": len(key_points),
            "formulas": len(formulas),
            "mcqs": len(mcqs),
        },
        "formula_warnings": formula_warnings,
        "saved": saved_files,
    }


def import_verify_response(
    raw_text: str,
    report_path: str,
    *,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Applies an AI Studio verification JSON reply to an extraction report."""
    reply = parse_json_response(raw_text)
    with open(report_path, "r", encoding="utf-8") as f:
        report = json.load(f)

    note = str(reply.get("verification_note") or "Verified via Google AI Studio Playground").strip()
    verified = mark_extraction_verified(report, note=note)

    if reply.get("corrected_title"):
        verified["suggested_title"] = str(reply["corrected_title"]).strip()
    if isinstance(reply.get("corrected_topics"), list) and reply["corrected_topics"]:
        topics = [str(t).strip() for t in reply["corrected_topics"] if str(t).strip()]
        verified["verified_topics"] = topics
        verified["topics_summary"] = ", ".join(topics[:10])
        verified["topics_source"] = "ai_verified"
    if isinstance(reply.get("fixed_formulas"), list):
        verified["fixed_formulas"] = reply["fixed_formulas"]

    out_path = output_path or report_path
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(verified, f, indent=2, ensure_ascii=False)

    return {
        "ok": True,
        "output_path": out_path,
        "ai_verified": verified["ai_verified"],
        "verification_note": note,
        "topics_summary": verified.get("topics_summary", ""),
    }
