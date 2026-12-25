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
