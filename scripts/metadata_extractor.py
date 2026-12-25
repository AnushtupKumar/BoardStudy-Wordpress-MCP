#!/usr/bin/env python3
"""
BoardStudy PDF Chapter Metadata Extractor.

Extracts structured metadata directly from an educational PDF:
- Detected chapter number, chapter name, grade, subject, and suggested slug/title
- Key section headings (via PyMuPDF font-size / block analysis)
- Topic summary list suitable for `--topics`
- Candidate formula lines containing math/science symbols
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional

try:
    import pymupdf as fitz
except ImportError:
    import fitz

MATH_SYMBOLS = ("=", "Δ", "∑", "∫", "√", "±", "×", "÷", "→", "∝", "≤", "≥", "θ", "π", "λ", "μ", "Ω", "^")
SUBJECT_KEYWORDS = [
    ("social science", "Social Science"),
    ("chemistry", "Chemistry"),
    ("physics", "Physics"),
    ("mathematics", "Maths"),
    ("maths", "Maths"),
    ("biology", "Biology"),
    ("science", "Science"),
]


def _slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")


def _guess_from_filename_and_text(pdf_path: str, sample_text: str) -> Dict[str, Any]:
    fname = os.path.splitext(os.path.basename(pdf_path))[0]
    cleaned_name = re.sub(r"-[a-z0-9]{5,8}$", "", fname)  # strip random suffixes like -q1gdaj
    combined = f"{cleaned_name} {sample_text[:1500]}".lower()

    grade = None
    g_match = re.search(r"class\s*(\d+)", combined)
    if g_match:
        grade = f"Class {g_match.group(1)}"

    subject = None
    for kw, label in SUBJECT_KEYWORDS:
        if kw in combined:
            subject = label
            break

    chapter_num = None
    chapter_name = None
    ch_match = re.search(r"(?:ch(?:apter)?[\s.\-_]*)?(\d{1,2})[\s.\-_]+([A-Za-z][A-Za-z0-9\s,&'-]{2,60})", cleaned_name)
    if ch_match:
        chapter_num = ch_match.group(1)
        chapter_name = re.sub(r"[_\-]+", " ", ch_match.group(2)).strip(" .-")
    else:
        ch_t = re.search(r"chapter\s*(\d{1,2})[:\s.\-]+([A-Za-z][A-Za-z0-9\s,&'-]{2,60})", sample_text[:1000], re.IGNORECASE)
        if ch_t:
            chapter_num = ch_t.group(1)
            chapter_name = ch_t.group(2).splitlines()[0].strip(" .-")

    return {
        "grade": grade,
        "subject": subject,
        "chapter_num": chapter_num,
        "chapter": chapter_name,
    }


def extract_pdf_metadata(
    pdf_path: str,
    max_pages: int = 30,
    use_markdown: bool = False,
) -> Dict[str, Any]:
    """Extracts chapter metadata, headings, candidate topics, and formula lines from a PDF."""
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    scan_pages = min(total_pages, max_pages)

    headings: List[str] = []
    seen_headings = set()
    formulas: List[str] = []
    seen_formulas = set()
    text_samples: List[str] = []

    font_sizes: List[float] = []
    spans_cache: List[tuple[float, str]] = []

    try:
        for i in range(scan_pages):
            page = doc[i]
            txt = page.get_text("text") or ""
            if i < 4 and txt.strip():
                text_samples.append(txt[:2000])

            for line in txt.splitlines():
                lc = " ".join(line.split())
                if 4 <= len(lc) <= 100 and any(sym in lc for sym in MATH_SYMBOLS):
                    if lc not in seen_formulas and len(formulas) < 40:
                        seen_formulas.add(lc)
                        formulas.append(lc)

            try:
                pdict = page.get_text("dict")
                for b in pdict.get("blocks", []):
                    for ln in b.get("lines", []):
                        line_text = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                        max_sz = max((sp.get("size", 0.0) for sp in ln.get("spans", [])), default=0.0)
                        if max_sz > 0 and line_text:
                            font_sizes.append(max_sz)
                            if 3 <= len(line_text) <= 85:
                                spans_cache.append((max_sz, line_text))
            except Exception:
                continue
    finally:
        doc.close()

    # Determine heading threshold from font-size distribution
    if font_sizes:
        font_sizes.sort()
        median_sz = font_sizes[len(font_sizes) // 2]
        threshold = max(median_sz * 1.18, median_sz + 1.5)
        for sz, txt in spans_cache:
            if sz >= threshold:
                norm = " ".join(txt.split()).strip(" :-•")
                key = norm.lower()
                if (
                    len(norm) >= 4
                    and key not in seen_headings
                    and not norm.isdigit()
                    and "boardstudy" not in key
                ):
                    seen_headings.add(key)
                    headings.append(norm)
                    if len(headings) >= 25:
                        break

    sample_text = "\n".join(text_samples)
    guessed = _guess_from_filename_and_text(pdf_path, sample_text)

    title_parts = ["NCERT"]
    if guessed["grade"]:
        title_parts.append(guessed["grade"])
    if guessed["subject"]:
        title_parts.append(guessed["subject"])
    if guessed["chapter_num"]:
        title_parts.append(f"Chapter {guessed['chapter_num']}")
    if guessed["chapter"]:
        title_parts.append(guessed["chapter"])
    title_parts.append("Notes")
    suggested_title = " ".join(title_parts)

    result: Dict[str, Any] = {
        "pdf_path": os.path.abspath(pdf_path),
        "total_pages": total_pages,
        "scanned_pages": scan_pages,
        "guessed": guessed,
        "suggested_title": suggested_title,
        "suggested_slug": _slugify(suggested_title),
        "topics_summary": ", ".join(headings[:10]),
        "headings": headings,
        "candidate_formulas": formulas,
    }

    if use_markdown:
        try:
            import pymupdf4llm
            result["markdown_preview"] = pymupdf4llm.to_markdown(pdf_path, pages=list(range(min(3, total_pages))))[:6000]
        except Exception as e:
            result["markdown_error"] = str(e)

    return result
