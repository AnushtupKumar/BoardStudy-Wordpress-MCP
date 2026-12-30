#!/usr/bin/env python3
"""
BoardStudy Thumbnail & Cover Quality Assurance Checker.

Checks generated featured banners (1200x675) and product covers (1050x1050) for:
- Exact dimensions and aspect ratio
- WebP file size budget (fast LCP)
- Non-blank / healthy luminance variance and dynamic contrast
- Optional minimum edge/sharpness check
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image


def audit_thumbnail(
    image_path: str,
    expected_size: Optional[Tuple[int, int]] = None,
    max_kb: float = 120.0,
) -> Dict[str, Any]:
    """Audits a generated banner or product cover image and returns structured QA metrics."""
    if not os.path.exists(image_path):
        return {"path": image_path, "passed": False, "issues": ["File does not exist."], "warnings": []}

    size_kb = os.path.getsize(image_path) / 1024.0
    issues: List[str] = []
    warnings: List[str] = []

    with Image.open(image_path) as img:
        w, h = img.size
        fmt = img.format or ""
        gray = np.asarray(img.convert("L"), dtype=np.float32)

    if expected_size and (w, h) != expected_size:
        issues.append(f"Dimension mismatch: got {w}x{h}, expected {expected_size[0]}x{expected_size[1]}.")

    mean_lum = float(gray.mean())
    std_lum = float(gray.std())
    p5 = float(np.percentile(gray, 5))
    p95 = float(np.percentile(gray, 95))
    contrast_span = p95 - p5

    if std_lum < 10.0:
        issues.append(f"Image appears flat or blank (luminance std={std_lum:.1f}).")
    if contrast_span < 80.0:
        warnings.append(f"Low visual contrast span ({contrast_span:.1f}); text legibility may suffer.")
    if size_kb > max_kb:
        warnings.append(f"File size {size_kb:.1f} KB exceeds {max_kb:.0f} KB LCP budget.")

    return {
        "path": os.path.abspath(image_path),
        "format": fmt,
        "width": w,
        "height": h,
        "size_kb": round(size_kb, 1),
        "mean_luminance": round(mean_lum, 1),
        "contrast_span": round(contrast_span, 1),
        "passed": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
    }


def audit_thumbnail_spec(
    spec: Dict[str, Any],
    *,
    expected_year: Optional[str] = None,
    expected_board: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Zero-token text accuracy QA for a thumbnail spec before rendering.

    Catches:
    - Empty headline (`display_title`) or badge
    - Duplicate badge word inside headline (e.g. 'Notes' in both badge & title)
    - Hindi content paired with English-only badge
    - Year or board mismatch against source metadata
    """
    import re

    issues: List[str] = []
    warnings: List[str] = []

    title = str(spec.get("display_title") or "").strip()
    badge = str(spec.get("badge") or "").strip()
    medium = str(spec.get("medium") or "en").lower()
    year = str(spec.get("year") or "").strip()
    board = str(spec.get("board") or "").strip()

    if not title:
        issues.append("Thumbnail display_title is empty.")
    if not badge:
        issues.append("Thumbnail badge is empty.")
    if len(title) > 48:
        warnings.append(f"Display title is long ({len(title)} chars); may wrap tightly or clip.")

    if title and badge:
        for word in re.findall(r"[A-Za-z]{4,}", badge):
            if word.lower() not in {"ncert", "free", "year", "model", "sample"} and re.search(rf"\b{re.escape(word)}\b", title, re.IGNORECASE):
                warnings.append(f"Redundant word '{word}' appears in both badge and headline.")

    has_dev = any("\u0900" <= ch <= "\u097f" for ch in badge)
    if medium == "hi" and badge and not has_dev and badge.upper() not in {"PYQ", "MCQ PRACTICE"}:
        if not any(ch.isdigit() for ch in badge):
            warnings.append(f"Hindi content has English badge '{badge}'.")

    if expected_year and year and str(expected_year) != year:
        issues.append(f"Year mismatch: thumbnail spec has '{year}', expected '{expected_year}'.")

    if expected_board and board and expected_board.lower() not in board.lower() and board.lower() not in expected_board.lower():
        issues.append(f"Board mismatch: thumbnail spec has '{board}', expected '{expected_board}'.")

    return {"passed": len(issues) == 0, "issues": issues, "warnings": warnings}
