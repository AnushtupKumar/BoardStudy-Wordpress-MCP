#!/usr/bin/env python3
"""
BoardStudy Product Preview Screenshot Picker & Demo PDF Extractor.

Scores pages in educational PDFs by visual richness (drawings, embedded images,
math symbols, text density — skipping blank/cover/flyer pages), renders the
top N sample pages as 900x1282 WebP gallery previews, and optionally extracts
a clean free sample demo PDF (first chapter).
"""

from __future__ import annotations

import os
import re
import shutil
from typing import Any, Dict, List, Optional

try:
    import pymupdf as fitz
except ImportError:
    import fitz

import numpy as np
from PIL import Image

from scripts.pdf_processor import is_promotional_page


def _score_page(page: Any, page_idx: int, total_pages: int) -> float:
    """Scores a page for product-gallery showcase value (higher = richer)."""
    txt = page.get_text("text") or ""
    if is_promotional_page(txt):
        return -1000.0
    # Slightly penalize cover/last page if multi-page
    if total_pages >= 4 and (page_idx == 0 or page_idx == total_pages - 1):
        penalty = 15.0
    else:
        penalty = 0.0

    # Render tiny grayscale thumb to measure ink/content density (works on scanned handwritten PDFs!)
    pix = page.get_pixmap(matrix=fitz.Matrix(0.35, 0.35), alpha=False)
    arr = np.asarray(Image.frombytes("RGB", [pix.width, pix.height], pix.samples).convert("L"), dtype=np.float32)
    std = float(arr.std())
    drawings = len(page.get_drawings())
    images = len(page.get_images())
    math_hits = len(re.findall(r"[=Δ∑∫√±×÷→∝≤≥θπλμΩ^]", txt))
    if std < 4.5 and drawings == 0 and images == 0 and len(txt.strip()) < 20:
        return -500.0  # truly blank page

    non_white_ratio = float(np.mean(arr < 235.0))

    # Sweet spot for handwritten/typed notes is ~8%–45% ink coverage
    density_bonus = 25.0 if 0.08 <= non_white_ratio <= 0.48 else (10.0 * non_white_ratio)
    text_bonus = min(len(txt) / 80.0, 20.0)
    return density_bonus + min(drawings * 0.4, 30.0) + min(images * 12.0, 24.0) + min(math_hits * 1.5, 20.0) + text_bonus + min(std * 0.3, 18.0) - penalty


def extract_product_previews(
    pdf_path: str,
    output_dir: str,
    count: int = 3,
    target_width: int = 900,
    target_height: int = 1282,
    quality: int = 80,
    prefix: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Extracts the top `count` visually richest pages from a PDF as 900x1282 WebP previews."""
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    os.makedirs(output_dir, exist_ok=True)
    stem = prefix or re.sub(r"[^a-zA-Z0-9]+", "-", os.path.splitext(os.path.basename(pdf_path))[0].lower()).strip("-")

    doc = fitz.open(pdf_path)
    total = len(doc)
    scored: List[tuple[float, int]] = []
    try:
        for i in range(total):
            scored.append((_score_page(doc[i], i, total), i))
        scored.sort(key=lambda t: (-t[0], t[1]))

        chosen: List[int] = []
        for sc, idx in scored:
            if sc <= -100:
                continue
            # Prefer spaced-out pages so gallery samples feel diverse
            if all(abs(idx - c) >= 2 for c in chosen) or len(scored) <= count:
                chosen.append(idx)
            if len(chosen) >= count:
                break
        if len(chosen) < count:
            for sc, idx in scored:
                if sc > -100 and idx not in chosen:
                    chosen.append(idx)
                if len(chosen) >= count:
                    break

        outputs: List[Dict[str, Any]] = []
        for rank, page_idx in enumerate(sorted(chosen), 1):
            page = doc[page_idx]
            rect = page.rect
            scale = min(target_width / max(rect.width, 1), target_height / max(rect.height, 1))
            pix = page.get_pixmap(matrix=fitz.Matrix(scale * 1.25, scale * 1.25), alpha=False)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            img.thumbnail((target_width, target_height), Image.Resampling.LANCZOS)

            canvas = Image.new("RGB", (target_width, target_height), (255, 255, 255))
            canvas.paste(img, ((target_width - img.width) // 2, (target_height - img.height) // 2))

            fname = f"{stem}-preview-{rank:02d}-p{page_idx + 1}.webp"
            out_path = os.path.join(output_dir, fname)
            canvas.save(out_path, "WEBP", quality=quality)

            outputs.append({
                "rank": rank,
                "pdf_page": page_idx + 1,
                "filename": fname,
                "file_path": os.path.abspath(out_path),
                "width": target_width,
                "height": target_height,
                "size_bytes": os.path.getsize(out_path),
            })
    finally:
        doc.close()
    return outputs


def copy_demo_chapter_pdf(pdf_path: str, output_dir: str, subject: str) -> str:
    """Copies the representative chapter PDF as a free public demo (`sample_<subject>.pdf`)."""
    os.makedirs(output_dir, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", subject.lower()).strip("_") or "demo"
    dest = os.path.join(output_dir, f"sample_{slug}.pdf")
    shutil.copy2(pdf_path, dest)
    return os.path.abspath(dest)


def generate_catalog_previews(
    catalog: Dict[str, List[Dict[str, Any]]],
    output_dir: str,
    count_per_subject: int = 3,
    include_demo_pdf: bool = True,
) -> Dict[str, Dict[str, Any]]:
    """Generates product gallery preview screenshots & optional demo PDF for every subject in a scanned catalog."""
    results: Dict[str, Dict[str, Any]] = {}
    for subj, chapters in catalog.items():
        if not chapters:
            continue
        # Pick the largest/richest chapter (or first) as representative sample
        sample_ch = max(chapters, key=lambda c: c.get("size_mb", 0))
        pdf_path = sample_ch.get("path") or sample_ch.get("file_path")
        if not pdf_path or not os.path.exists(pdf_path):
            continue
        subj_dir = os.path.join(output_dir, "previews", re.sub(r"[^a-zA-Z0-9]+", "_", subj.lower()).strip("_"))
        previews = extract_product_previews(pdf_path, subj_dir, count=count_per_subject)
        demo_pdf = copy_demo_chapter_pdf(pdf_path, os.path.join(output_dir, "demos"), subj) if include_demo_pdf else None
        results[subj] = {
            "source_pdf": pdf_path,
            "previews": previews,
            "demo_pdf": demo_pdf,
        }
    return results
