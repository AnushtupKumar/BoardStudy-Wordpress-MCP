#!/usr/bin/env python3
"""
BoardStudy Unified Content Vault.

Verifies, deduplicates (SHA-256), and indexes ALL BoardStudy content types in
SQLite `data/boardstudy_context.db` with FTS5 full-text search:
- `pdf_doc`   : Multi-page notes, solutions, PYQs, model papers.
- `mind_map`  : 1-page mind maps, cheat sheets, formula sheets (1-page PDF or image allowed!).
- `image`     : Diagrams, infographics, charts (auto-check dimensions + optional WebP).
- `web_page`  : Clean Markdown saved from official portals / Firecrawl.
- `quiz_mcq`  : Validated structured MCQ/quiz JSON sets.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from scripts.context_db import find_content_by_hash, upsert_content_item

VALID_TYPES = ("pdf_doc", "mind_map", "image", "web_page", "quiz_mcq")


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "item").lower()).strip("-")
    return s[:80] or "item"


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_pdf_file(path: str, *, allow_single_page: bool = True) -> Dict[str, Any]:
    """
    Verify a PDF using magic bytes + PyMuPDF page count & page-1 text preview.
    1-page PDFs are allowed by default so mind maps / formula sheets are never rejected!
    """
    if not os.path.exists(path):
        return {"ok": False, "error": f"File not found: {path}"}
    with open(path, "rb") as f:
        header = f.read(4)
    if header != b"%PDF":
        return {"ok": False, "error": "File does not start with %PDF header."}

    page_count = 0
    text_preview = ""
    try:
        import pymupdf as fitz

        doc = fitz.open(path)
        try:
            page_count = len(doc)
            if page_count > 0:
                text_preview = " ".join((doc[0].get_text("text") or "").split())[:1000]
        finally:
            doc.close()
    except Exception:
        # Fallback if PyMuPDF is unavailable
        page_count = 1

    if page_count < 1:
        return {"ok": False, "error": "PDF has 0 pages."}
    if page_count == 1 and not allow_single_page:
        return {"ok": False, "error": "PDF has only 1 page (rejected because allow_single_page=False)."}

    detected = "mind_map" if page_count == 1 else "pdf_doc"
    return {
        "ok": True,
        "detected_type": detected,
        "page_count": page_count,
        "size_bytes": os.path.getsize(path),
        "text_preview": text_preview,
    }


def verify_image_file(
    path: str,
    *,
    min_width: int = 200,
    min_height: int = 200,
    convert_webp_to: Optional[str] = None,
    quality: int = 85,
) -> Dict[str, Any]:
    """Validate image integrity + minimum resolution; optionally save optimized WebP."""
    if not os.path.exists(path):
        return {"ok": False, "error": f"Image not found: {path}"}
    try:
        from PIL import Image

        with Image.open(path) as img:
            img.verify()
        with Image.open(path) as img:
            width, height = img.size
            fmt = img.format or ""
            if width < min_width or height < min_height:
                return {
                    "ok": False,
                    "error": f"Image too small ({width}x{height} < {min_width}x{min_height}).",
                }
            out_path = path
            if convert_webp_to:
                os.makedirs(os.path.dirname(os.path.abspath(convert_webp_to)), exist_ok=True)
                rgb = img.convert("RGB") if img.mode not in ("RGB", "RGBA") else img
                rgb.save(convert_webp_to, format="WEBP", quality=quality, method=6)
                out_path = convert_webp_to
    except Exception as e:
        return {"ok": False, "error": f"Invalid image: {e}"}

    return {
        "ok": True,
        "detected_type": "image",
        "width": width,
        "height": height,
        "format": fmt,
        "output_path": out_path,
        "size_bytes": os.path.getsize(out_path),
    }


def verify_quiz_data(data: Any) -> Dict[str, Any]:
    """Validate structured MCQ/quiz list or dict({'questions': [...]}) payload."""
    questions = data if isinstance(data, list) else (data.get("questions") if isinstance(data, dict) else None)
    if not isinstance(questions, list) or not questions:
        return {"ok": False, "error": "Quiz JSON must be a non-empty list or {'questions': [...]}"}

    errors: List[str] = []
    preview_parts: List[str] = []
    for i, q in enumerate(questions, 1):
        if not isinstance(q, dict):
            errors.append(f"Q{i}: must be an object.")
            continue
        q_text = str(q.get("question") or q.get("q") or "").strip()
        options = q.get("options") or q.get("choices") or []
        answer = q.get("answer")
        if not q_text:
            errors.append(f"Q{i}: missing 'question'.")
        if not isinstance(options, list) or len(options) < 2:
            errors.append(f"Q{i}: 'options' must be a list with at least 2 items.")
        if answer is None or str(answer).strip() == "":
            errors.append(f"Q{i}: missing 'answer'.")
        if q_text and len(preview_parts) < 5:
            preview_parts.append(q_text)

    if errors:
        return {"ok": False, "error": "; ".join(errors[:5]), "error_count": len(errors)}
    return {
        "ok": True,
        "question_count": len(questions),
        "text_preview": " | ".join(preview_parts)[:1000],
    }


def ingest_local_file(
    path: str,
    *,
    content_type: str = "auto",
    title: str = "",
    board: str = "",
    grade: str = "",
    subject: str = "",
    year: str = "",
    source_url: str = "",
    allow_single_page: bool = True,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Verify, deduplicate, and index any local asset (PDF, mind map, image, Markdown, quiz JSON)."""
    if not os.path.exists(path):
        return {"ok": False, "error": f"File not found: {path}"}

    ext = os.path.splitext(path)[1].lower()
    sha = compute_sha256_file(path)
    existing = find_content_by_hash(sha, db_path=db_path)
    if existing:
        return {"ok": True, "duplicate": True, "item": existing}

    final_type = content_type
    meta: Dict[str, Any] = {}
    text_preview = ""

    if ext == ".pdf" or final_type in ("pdf_doc", "mind_map"):
        allow_1p = allow_single_page or final_type == "mind_map"
        v = verify_pdf_file(path, allow_single_page=allow_1p)
        if not v["ok"]:
            return v
        if final_type == "auto":
            final_type = v["detected_type"]
        meta = {"page_count": v["page_count"], "size_bytes": v["size_bytes"]}
        text_preview = v["text_preview"]
    elif ext in (".png", ".jpg", ".jpeg", ".webp") or final_type == "image":
        v = verify_image_file(path)
        if not v["ok"]:
            return v
        if final_type == "auto":
            final_type = "image"
        meta = {"width": v["width"], "height": v["height"], "format": v["format"], "size_bytes": v["size_bytes"]}
    elif ext == ".json" or final_type == "quiz_mcq":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        v = verify_quiz_data(data)
        if not v["ok"]:
            return v
        final_type = "quiz_mcq"
        meta = {"question_count": v["question_count"]}
        text_preview = v["text_preview"]
    elif ext in (".md", ".markdown", ".txt") or final_type == "web_page":
        with open(path, "r", encoding="utf-8") as f:
            text = f.read().strip()
        if len(text.split()) < 5:
            return {"ok": False, "error": "Web/text content appears too short (< 5 words)."}
        final_type = "web_page"
        meta = {"word_count": len(text.split())}
        text_preview = " ".join(text.split())[:1000]
    else:
        return {"ok": False, "error": f"Unsupported file extension '{ext}'. Pass --type explicitly."}

    final_title = title or os.path.splitext(os.path.basename(path))[0].replace("_", " ").strip()
    item = upsert_content_item(
        final_type,
        final_title,
        board=board,
        grade=grade,
        subject=subject,
        year=year,
        source_url=source_url,
        local_path=os.path.abspath(path),
        sha256=sha,
        meta_json=json.dumps(meta),
        text_preview=text_preview,
        db_path=db_path,
    )
    return {"ok": True, "duplicate": item.pop("duplicate", False), "item": item}


def save_web_content(
    markdown_text: str,
    *,
    title: str,
    source_url: str = "",
    board: str = "",
    grade: str = "",
    subject: str = "",
    year: str = "",
    outdir: str = "scratch/vault/web",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Save clean Markdown web content to disk and index in SQLite + FTS5."""
    clean = (markdown_text or "").strip()
    words = clean.split()
    if len(words) < 5:
        return {"ok": False, "error": "Web content too short (< 5 words)."}
    sha = compute_sha256_bytes(clean.encode("utf-8"))
    existing = find_content_by_hash(sha, db_path=db_path)
    if existing:
        return {"ok": True, "duplicate": True, "item": existing}

    os.makedirs(outdir, exist_ok=True)
    out_path = os.path.join(outdir, f"{_slugify(title)}.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(clean + "\n")

    item = upsert_content_item(
        "web_page",
        title,
        board=board,
        grade=grade,
        subject=subject,
        year=year,
        source_url=source_url,
        local_path=os.path.abspath(out_path),
        sha256=sha,
        meta_json=json.dumps({"word_count": len(words)}),
        text_preview=" ".join(words)[:1000],
        db_path=db_path,
    )
    return {"ok": True, "duplicate": item.pop("duplicate", False), "item": item}


def save_quiz_content(
    data: Any,
    *,
    title: str,
    source_url: str = "",
    board: str = "",
    grade: str = "",
    subject: str = "",
    year: str = "",
    outdir: str = "scratch/vault/quizzes",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate structured MCQ/quiz JSON, save to disk, and index in SQLite + FTS5."""
    v = verify_quiz_data(data)
    if not v["ok"]:
        return v
    payload_bytes = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
    sha = compute_sha256_bytes(payload_bytes)
    existing = find_content_by_hash(sha, db_path=db_path)
    if existing:
        return {"ok": True, "duplicate": True, "item": existing}

    os.makedirs(outdir, exist_ok=True)
    out_path = os.path.join(outdir, f"{_slugify(title)}.json")
    with open(out_path, "wb") as f:
        f.write(payload_bytes)

    item = upsert_content_item(
        "quiz_mcq",
        title,
        board=board,
        grade=grade,
        subject=subject,
        year=year,
        source_url=source_url,
        local_path=os.path.abspath(out_path),
        sha256=sha,
        meta_json=json.dumps({"question_count": v["question_count"]}),
        text_preview=v["text_preview"],
        db_path=db_path,
    )
    return {"ok": True, "duplicate": item.pop("duplicate", False), "item": item}
