#!/usr/bin/env python3
"""
PDF to WordPress Content & Media Preprocessor for BoardStudy (bstudy.in)
Extracts PDF pages as optimized WebP images, extracts text content,
and prepares structured Gutenberg block data matching the site's layout.
"""

import os
import sys
import json
import re
import argparse
import uuid
from pathlib import Path

try:
    import pymupdf  # PyMuPDF
    from PIL import Image
except ImportError:
    print("Error: Required libraries not found. Run using .venv/bin/python3", file=sys.stderr)
    sys.exit(1)


def generate_slug(title: str) -> str:
    """Generate a clean, SEO-friendly permalink slug."""
    slug = title.lower()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug


def convert_pdf_to_webp(
    pdf_path: str,
    output_dir: str,
    slug: str,
    title: str,
    dpi: int = 180,
    quality: int = 85,
    start_page: int = 1,
    end_page: int = None
) -> list[dict]:
    """
    Render PDF pages into optimized WebP images.
    Returns list of metadata dicts for each image.
    """
    os.makedirs(output_dir, exist_ok=True)
    doc = pymupdf.open(pdf_path)
    images_meta = []
    total_doc_pages = len(doc)
    
    start_idx = max(0, start_page - 1)
    end_idx = min(total_doc_pages, end_page) if end_page else total_doc_pages

    print(f"[*] Processing pages {start_idx + 1} to {end_idx} of {total_doc_pages} from: {pdf_path}")

    for idx in range(start_idx, end_idx):
        page = doc[idx]
        note_page_num = (idx - start_idx) + 1
        pix = page.get_pixmap(dpi=dpi)

        filename = f"{slug}_page-{note_page_num:04d}.webp"
        file_path = os.path.join(output_dir, filename)

        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        img.save(file_path, "WEBP", quality=quality, method=6)

        file_size = os.path.getsize(file_path)
        alt_text = f"{title} - Page {note_page_num}"
        img_title = f"{title}_page-{note_page_num:04d}"

        images_meta.append({
            "page": note_page_num,
            "doc_page": idx + 1,
            "filename": filename,
            "file_path": os.path.abspath(file_path),
            "width": pix.width,
            "height": pix.height,
            "file_size": file_size,
            "alt_text": alt_text,
            "title": img_title
        })
        print(f"    [+] Page {note_page_num} (doc page {idx+1}) saved: {filename} ({file_size / 1024:.1f} KB)")

    doc.close()
    return images_meta


def extract_pdf_text_summary(pdf_path: str) -> dict:
    """Extract raw text and key headings from the PDF for content drafting."""
    doc = pymupdf.open(pdf_path)
    full_text = []
    pages_text = []

    for idx, page in enumerate(doc):
        text = page.get_text("text").strip()
        pages_text.append({"page": idx + 1, "text": text})
        if text:
            full_text.append(text)

    doc.close()
    combined_text = "\n\n".join(full_text)

    # Simple heuristic to extract candidate formulas or lines with mathematical symbols
    math_candidates = []
    lines = combined_text.splitlines()
    for line in lines:
        line_clean = line.strip()
        if any(sym in line_clean for sym in ["=", "+", "-", "×", "÷", "√", "^", "\\", "π", "∑", "∫"]):
            if len(line_clean) > 3 and len(line_clean) < 120:
                math_candidates.append(line_clean)

    return {
        "page_count": len(pages_text),
        "pages_text": pages_text,
        "combined_text": combined_text,
        "math_candidates": math_candidates[:30]  # top 30 candidate formulas
    }


def build_uagb_gallery_block(uploaded_images: list[dict]) -> str:
    """
    Build Spectra (Ultimate Addons for Gutenberg) Image Gallery block markup.
    `uploaded_images` must contain: id, url, width, height, alt_text
    """
    block_id = uuid.uuid4().hex[:8]
    media_gallery = []
    media_ids = []

    for img in uploaded_images:
        m_id = img["id"]
        media_ids.append(m_id)
        url = img["url"]
        alt = img.get("alt_text", "")
        w = img.get("width", 1172)
        h = img.get("height", 1686)

        media_gallery.append({
            "sizes": {
                "thumbnail": {"height": 150, "width": 150, "url": url, "orientation": "portrait"},
                "medium": {"height": 300, "width": 208, "url": url, "orientation": "portrait"},
                "large": {"height": 1024, "width": 710, "url": url, "orientation": "portrait"},
                "full": {"url": url, "height": h, "width": w, "orientation": "portrait"}
            },
            "mime": "image/webp",
            "type": "image",
            "subtype": "webp",
            "id": m_id,
            "url": url,
            "alt": alt,
            "link": url,
            "caption": ""
        })

    gallery_json = {
        "block_id": block_id,
        "classMigrate": True,
        "readyToRender": True,
        "mediaGallery": media_gallery,
        "mediaIDs": media_ids,
        "feedLayout": "masonry",
        "imageDisplayCaption": False,
        "galleryImageSize": "full",
        "galleryImageSizeTablet": "full",
        "galleryImageSizeMobile": "full",
        "columnsDesk": 1,
        "columnsTab": 1,
        "columnsMob": 1,
        "imageEnableZoom": False,
        "imageBorderTopWidth": 2,
        "imageBorderLeftWidth": 2,
        "imageBorderRightWidth": 2,
        "imageBorderBottomWidth": 2,
        "imageBorderStyle": "solid"
    }

    block_comment = f'<!-- wp:uagb/image-gallery {json.dumps(gallery_json, separators=(",", ":"))} /-->'
    return block_comment


def main():
    parser = argparse.ArgumentParser(description="Convert PDF to WordPress WebP images and layout data.")
    parser.add_argument("pdf_path", help="Path to input PDF file")
    parser.add_argument("--title", help="Full Post Title (e.g. 'NCERT Class 9 Maths Chapter 7 Triangles Notes')")
    parser.add_argument("--slug", help="Custom permalink slug")
    parser.add_argument("--output-dir", help="Output directory for generated images")
    parser.add_argument("--dpi", type=int, default=180, help="Image DPI (default 180)")
    parser.add_argument("--quality", type=int, default=85, help="WebP quality (default 85)")
    parser.add_argument("--start-page", type=int, default=1, help="Start page (1-based, default 1)")
    parser.add_argument("--end-page", type=int, default=None, help="End page (1-based, default end)")

    args = parser.parse_args()

    pdf_file = Path(args.pdf_path).resolve()
    if not pdf_file.exists():
        print(f"Error: File not found: {pdf_file}", file=sys.stderr)
        sys.exit(1)

    title = args.title or pdf_file.stem
    slug = args.slug or generate_slug(title)
    output_dir = args.output_dir or str(pdf_file.parent / f"processed_{slug}")

    print(f"=== BOARDSTUDY PDF PREPROCESSOR ===")
    print(f"Title : {title}")
    print(f"Slug  : {slug}")
    print(f"Output: {output_dir}")

    # 1. Convert pages to WebP
    images_meta = convert_pdf_to_webp(
        str(pdf_file),
        output_dir,
        slug=slug,
        title=title,
        dpi=args.dpi,
        quality=args.quality,
        start_page=args.start_page,
        end_page=args.end_page
    )

    # 2. Extract text & math cues
    text_summary = extract_pdf_text_summary(str(pdf_file))

    # 3. Save summary manifest
    manifest = {
        "title": title,
        "slug": slug,
        "pdf_source": str(pdf_file),
        "total_pages": len(images_meta),
        "images": images_meta,
        "math_candidates": text_summary["math_candidates"],
        "sample_text": text_summary["combined_text"][:2000]
    }

    manifest_path = os.path.join(output_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    print(f"\n[✓] Manifest generated: {manifest_path}")
    print(f"[✓] {len(images_meta)} WebP images ready for upload.")


if __name__ == "__main__":
    main()

