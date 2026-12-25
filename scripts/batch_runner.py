#!/usr/bin/env python3
"""
BoardStudy Batch Chapter Runner.

Processes an entire subject/folder of chapter PDFs from a CSV/YAML sheet
(or directory auto-discovery) with:
- Auto-extracted metadata when columns are omitted
- Auto-linked previous/next chapter URLs between consecutive chapters
- Parallel WebP rendering + featured banners + visual contact sheets
- Draft payload compilation + strict audit reporting
- Optional MCP execution plan export (`--emit-mcp`)
"""

from __future__ import annotations

import csv
import json
import os
import re
from typing import Any, Dict, List, Optional

import yaml

from scripts.audit_post import audit_post_content
from scripts.banner_generator import generate_featured_banner
from scripts.contact_sheet import generate_manifest_contact_sheet
from scripts.mcp_bridge import build_mcp_post_plan, build_mcp_upload_plan
from scripts.metadata_extractor import extract_pdf_metadata
from scripts.pdf_processor import process_pdf
from scripts.post_assembler import compile_post_payload


def _natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]


def _load_batch_rows(
    config_path: Optional[str] = None,
    source_dir: Optional[str] = None,
    grade: str = "",
    subject: str = "",
    category: str = "Notes (CBSE)",
) -> List[Dict[str, Any]]:
    if config_path:
        ext = os.path.splitext(config_path)[1].lower()
        with open(config_path, "r", encoding="utf-8") as f:
            if ext in (".yaml", ".yml"):
                data = yaml.safe_load(f) or []
                return data if isinstance(data, list) else data.get("chapters", [])
            return list(csv.DictReader(f))

    if not source_dir or not os.path.isdir(source_dir):
        raise ValueError("Provide either a CSV/YAML batch config or a valid PDF directory.")

    pdfs = [
        os.path.join(source_dir, fn)
        for fn in os.listdir(source_dir)
        if fn.lower().endswith(".pdf")
    ]
    pdfs.sort(key=_natural_key)

    rows: List[Dict[str, Any]] = []
    for idx, pdf in enumerate(pdfs, 1):
        meta = extract_pdf_metadata(pdf, max_pages=12)
        g = meta["guessed"]
        eff_grade = grade or g.get("grade") or "Class 11"
        eff_subject = subject or g.get("subject") or "Science"
        eff_ch_num = g.get("chapter_num") or str(idx)
        eff_chapter = g.get("chapter") or os.path.splitext(os.path.basename(pdf))[0]
        title = f"NCERT {eff_grade} {eff_subject} Chapter {eff_ch_num} {eff_chapter} Notes"
        rows.append({
            "pdf": pdf,
            "title": title,
            "grade": eff_grade,
            "subject": eff_subject,
            "chapter_num": eff_ch_num,
            "chapter": eff_chapter,
            "category": category,
            "topics": meta.get("topics_summary", ""),
            "slug": re.sub(r"[^a-zA-Z0-9]+", "-", title.lower()).strip("-"),
        })
    return rows


def run_batch(
    config_path: Optional[str] = None,
    source_dir: Optional[str] = None,
    output_dir: str = "dist/batch",
    grade: str = "",
    subject: str = "",
    category: str = "Notes (CBSE)",
    base_site_url: str = "https://boardstudy.in",
    dpi: int = 180,
    quality: int = 85,
    workers: Optional[int] = None,
    banner_style: str = "aurora",
    contact_sheet: bool = True,
    emit_mcp: bool = False,
) -> Dict[str, Any]:
    """Runs batch conversion & draft payload generation for multiple chapter PDFs."""
    rows = _load_batch_rows(config_path, source_dir, grade, subject, category)
    if not rows:
        raise ValueError("No chapter rows or PDFs found to process.")

    os.makedirs(output_dir, exist_ok=True)
    # Normalize slugs first so consecutive rows can auto-link prev/next URLs
    normalized: List[Dict[str, Any]] = []
    for i, r in enumerate(rows, 1):
        title = str(r["title"]).strip()
        slug = (r.get("slug") or re.sub(r"[^a-zA-Z0-9]+", "-", title.lower()).strip("-")).strip("/")
        normalized.append({
            **r,
            "title": title,
            "slug": slug,
            "url": f"{base_site_url.rstrip('/')}/{slug}/",
            "chapter_num": str(r.get("chapter_num") or i),
            "category": str(r.get("category") or category),
        })

    results: List[Dict[str, Any]] = []
    for i, row in enumerate(normalized):
        prev_row = normalized[i - 1] if i > 0 else None
        next_row = normalized[i + 1] if i < len(normalized) - 1 else None
        ch_dir = os.path.join(output_dir, row["slug"])

        manifest = process_pdf(
            pdf_path=row["pdf"],
            title=row["title"],
            output_dir=ch_dir,
            dpi=dpi,
            quality=quality,
            workers=workers,
        )
        manifest_path = os.path.join(ch_dir, "manifest.json")
        banner_path = os.path.join(ch_dir, "featured_banner.webp")
        generate_featured_banner(
            grade=row["grade"],
            subject=row["subject"],
            chapter_title=f"Chapter {row['chapter_num']}: {row['chapter']}",
            post_type="Solutions" if "solution" in row["category"].lower() else ("PYQ" if "pyq" in row["category"].lower() else "Notes"),
            style=banner_style,
            output_path=banner_path,
            pdf_path=row["pdf"],
        )

        cs_info = None
        if contact_sheet:
            cs_info = generate_manifest_contact_sheet(manifest_path, banner_path=banner_path)

        images = [
            {
                "id": p.get("attachment_id") or 0,
                "url": p.get("source_url") or "",
                "filename": p.get("filename", ""),
                "alt": p.get("alt_text", f"{row['title']} - Page {p['page_index']}"),
                "width": p.get("width", 1189),
                "height": p.get("height", 1754),
            }
            for p in manifest.get("pages", [])
        ]

        payload = compile_post_payload(
            title=row["title"],
            grade=row["grade"],
            subject=row["subject"],
            chapter_num=row["chapter_num"],
            chapter_name=row["chapter"],
            category_name=row["category"],
            uploaded_images=images,
            slug=row["slug"],
            prev_chapter_title=prev_row["title"] if prev_row else None,
            prev_chapter_url=prev_row["url"] if prev_row else None,
            next_chapter_title=next_row["title"] if next_row else None,
            next_chapter_url=next_row["url"] if next_row else None,
            chapter_topics=str(row.get("topics", "")),
            auto_link_neighbors=False,  # explicit batch neighbors take precedence
        )
        payload_path = os.path.join(ch_dir, "post_payload.json")
        with open(payload_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

        audit = audit_post_content(payload)
        entry: Dict[str, Any] = {
            "title": row["title"],
            "slug": row["slug"],
            "pages": len(images),
            "score": audit["score"],
            "passed": audit["passed"],
            "issues_count": len(audit["issues"]),
            "warnings_count": len(audit["warnings"]),
            "manifest_path": manifest_path,
            "banner_path": banner_path,
            "payload_path": payload_path,
            "contact_sheet": cs_info["output_path"] if cs_info else None,
            "blank_warnings": cs_info["blank_warnings"] if cs_info else [],
        }

        if emit_mcp:
            fb_id = int(row["filebird_folder_id"]) if row.get("filebird_folder_id") else None
            mcp_plan = {
                "upload_plan": build_mcp_upload_plan(manifest_path, filebird_folder_id=fb_id, banner_path=banner_path),
                "post_plan": build_mcp_post_plan(payload_path),
            }
            mcp_path = os.path.join(ch_dir, "mcp_plan.json")
            with open(mcp_path, "w", encoding="utf-8") as f:
                json.dump(mcp_plan, f, indent=2, ensure_ascii=False)
            entry["mcp_plan_path"] = mcp_path

        results.append(entry)

    report = {
        "total_chapters": len(results),
        "output_dir": os.path.abspath(output_dir),
        "chapters": results,
    }
    report_path = os.path.join(output_dir, "batch_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    report["report_path"] = report_path
    return report
