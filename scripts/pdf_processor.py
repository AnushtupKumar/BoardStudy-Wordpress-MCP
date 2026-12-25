#!/usr/bin/env python3
"""
BoardStudy PDF Processor
Renders PDF pages into optimized WebP images (parallelized + cached),
detects flyer/ad pages, and generates the canonical unified manifest.json.
"""

import argparse
import hashlib
import json
import os
import re
from concurrent.futures import ProcessPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

try:
    import pymupdf as fitz
except ImportError:
    import fitz

from PIL import Image

FLYER_SIGNALS = [
    "exam ki tayari",
    "topper's notes",
    "trusted by 10,000+",
    "trusted by 1300+",
    "trusted by students",
    "trusted by lakhs",
    "join telegram",
    "subscribe to our youtube",
    "whatsapp group",
    "follow us on instagram",
    "download app now",
    "buy full course",
]


def is_promotional_page(page_text: str) -> bool:
    """Detects promotional flyers or social media advertisements."""
    t = page_text.lower()
    return any(sig in t for sig in FLYER_SIGNALS)


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _render_chunk(
    args: Tuple[str, str, str, str, List[Tuple[int, int]], int, int, bool]
) -> List[Dict[str, Any]]:
    """Worker that renders a slice of PDF pages into WebP images."""
    pdf_path, output_dir, slug, title, items, dpi, quality, force = args
    doc = fitz.open(pdf_path)
    zoom = dpi / 72.0
    mat = fitz.Matrix(zoom, zoom)
    results: List[Dict[str, Any]] = []

    try:
        for content_idx, page_num in items:
            img_filename = f"{slug}_page-{content_idx:04d}.webp"
            img_path = os.path.join(output_dir, img_filename)

            if not force and os.path.exists(img_path) and os.path.getsize(img_path) > 0:
                with Image.open(img_path) as existing:
                    width, height = existing.size
            else:
                page = doc[page_num]
                pix = page.get_pixmap(matrix=mat, alpha=False)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                img.save(img_path, "WEBP", quality=quality)
                width, height = pix.width, pix.height

            size_bytes = os.path.getsize(img_path)
            sha256 = _sha256_file(img_path)
            results.append({
                "page_index": content_idx,
                "page_num": content_idx,
                "original_pdf_page": page_num + 1,
                "filename": img_filename,
                "file_path": os.path.abspath(img_path),
                "width": width,
                "height": height,
                "size": size_bytes,
                "size_bytes": size_bytes,
                "sha256": sha256,
                "alt_text": f"{title} - Page {content_idx}",
                "title": f"{title}_page-{content_idx:04d}",
                "status": "pending",
                "attachment_id": None,
                "source_url": None,
            })
    finally:
        doc.close()
    return results


def process_pdf(
    pdf_path: str,
    title: str,
    output_dir: Optional[str] = None,
    dpi: int = 180,
    quality: int = 85,
    skip_first: Optional[bool] = None,
    skip_last: Optional[bool] = None,
    page_range: Optional[str] = None,
    workers: Optional[int] = None,
    force: bool = False,
) -> Dict[str, Any]:
    """
    Renders PDF pages into WebP images and generates the canonical manifest.json.
    """
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    slug = re.sub(r"[^a-zA-Z0-9]+", "-", title.strip().lower()).strip("-")
    if not output_dir:
        output_dir = os.path.join(os.path.dirname(os.path.abspath(pdf_path)), f"processed_{slug}")

    os.makedirs(output_dir, exist_ok=True)
    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    print(f"Loaded PDF '{pdf_path}': {total_pages} total pages.")

    if page_range:
        parts = page_range.split("-")
        start = int(parts[0]) - 1
        end = int(parts[1]) if len(parts) > 1 else start + 1
        target_page_indices = list(range(max(0, start), min(total_pages, end)))
    else:
        first_page_text = doc[0].get_text() if total_pages > 0 else ""
        auto_skip_first = is_promotional_page(first_page_text) if skip_first is None else skip_first

        last_page_text = doc[total_pages - 1].get_text() if total_pages > 1 else ""
        auto_skip_last = is_promotional_page(last_page_text) if skip_last is None else skip_last

        start_idx = 1 if auto_skip_first else 0
        end_idx = total_pages - 1 if auto_skip_last else total_pages
        target_page_indices = list(range(start_idx, end_idx))
    doc.close()

    indexed_pages = [(idx, pnum) for idx, pnum in enumerate(target_page_indices, 1)]
    print(f"Processing {len(indexed_pages)} content pages (excluding cover/flyers)...")

    num_workers = workers if workers is not None else min(os.cpu_count() or 1, 4)
    if num_workers <= 1 or len(indexed_pages) < 4:
        manifest_pages = _render_chunk(
            (pdf_path, output_dir, slug, title, indexed_pages, dpi, quality, force)
        )
    else:
        chunk_size = (len(indexed_pages) + num_workers - 1) // num_workers
        chunks = [
            (pdf_path, output_dir, slug, title, indexed_pages[i:i + chunk_size], dpi, quality, force)
            for i in range(0, len(indexed_pages), chunk_size)
        ]
        manifest_pages = []
        try:
            with ProcessPoolExecutor(max_workers=num_workers) as pool:
                for res in pool.map(_render_chunk, chunks):
                    manifest_pages.extend(res)
        except (PermissionError, OSError):
            # Fallback to single-process in restricted environments
            manifest_pages = _render_chunk(
                (pdf_path, output_dir, slug, title, indexed_pages, dpi, quality, force)
            )
        manifest_pages.sort(key=lambda p: p["page_index"])

    manifest = {
        "schema_version": 2,
        "title": title,
        "post_title": title,
        "slug": slug,
        "pdf_path": os.path.abspath(pdf_path),
        "source_dir": os.path.abspath(output_dir),
        "total_pdf_pages": total_pages,
        "content_pages_count": len(manifest_pages),
        "total_files": len(manifest_pages),
        "dpi": dpi,
        "quality": quality,
        "pages": manifest_pages,
    }

    manifest_path = os.path.join(output_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"Successfully processed {len(manifest_pages)} pages into '{output_dir}'.")
    print(f"Manifest written to '{manifest_path}'.")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="BoardStudy PDF to WebP Converter")
    parser.add_argument("pdf", help="Path to PDF file")
    parser.add_argument("--title", required=True, help="Post title")
    parser.add_argument("--outdir", default=None, help="Output directory")
    parser.add_argument("--dpi", type=int, default=180, help="Rendering DPI (default 180)")
    parser.add_argument("--quality", type=int, default=85, help="WebP quality (default 85)")
    parser.add_argument("--pages", default=None, help="Page range (e.g. '2-54')")
    parser.add_argument("--skip-first", action=argparse.BooleanOptionalAction, default=None, help="Skip first page (or --no-skip-first)")
    parser.add_argument("--skip-last", action=argparse.BooleanOptionalAction, default=None, help="Skip last page (or --no-skip-last)")
    parser.add_argument("--workers", type=int, default=None, help="Parallel worker count")
    parser.add_argument("--force", action="store_true", help="Re-render even if WebP exists")
    args = parser.parse_args()

    process_pdf(
        pdf_path=args.pdf,
        title=args.title,
        output_dir=args.outdir,
        dpi=args.dpi,
        quality=args.quality,
        skip_first=args.skip_first,
        skip_last=args.skip_last,
        page_range=args.pages,
        workers=args.workers,
        force=args.force,
    )


if __name__ == "__main__":
    main()
