#!/usr/bin/env python3
"""BoardStudy content, PDF, banner, build, audit, pipeline, batch & sync CLI commands."""

#!/usr/bin/env python3
"""
BoardStudy Master CLI Tool (MCP-first, zero-.env required inside Antigravity).
Unified tool for PDF conversion, metadata extraction, contact sheets, banners,
templates, batch runs, Gutenberg assembly, audits, MCP plans, and WooCommerce products.
"""

import argparse
import json
import os
import sys

# Ensure project root is in python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.wp_client import assign_filebird_folder, get_wc_credentials, get_wp_credentials, load_dotenv
from scripts.pdf_processor import process_pdf
from scripts.banner_generator import generate_featured_banner
from scripts.contact_sheet import generate_manifest_contact_sheet
from scripts.metadata_extractor import extract_metadata, extract_pdf_metadata, mark_extraction_verified
from scripts.aistudio_bridge import (
    build_verify_prompt,
    build_youtube_markdown_prompt,
    build_youtube_prompt,
    import_verify_response,
    import_youtube_response,
)
from scripts.templates import get_intro_paragraphs, get_post_excerpt
from scripts.math_builder import list_formulas, verify_formula_accuracy, verify_mathml_xml
from scripts.post_assembler import compile_post_payload
from scripts.posts_index import find_duplicate_posts
from scripts.audit_post import audit_post_content, format_audit_report
from scripts.comment_triage import build_mcp_triage_plan, run_live_triage, triage_comments
from scripts.site_auditor import audit_site_export
from scripts.web_fetcher import download_source_pending, download_verified_pdf, fetch_page_pdfs
from scripts.link_verifier import extract_urls_from_file, verify_urls
from scripts.context_db import (
    DEFAULT_DB_PATH,
    get_pending_files,
    get_resume_queue,
    init_db,
    list_content_items,
    list_sources,
    list_task_context,
    mark_file_uploaded,
    record_audit_findings,
    search_content,
    seed_verified_sources,
    upsert_source,
    upsert_task_context,
)
from scripts.content_vault import (
    VALID_TYPES as VAULT_TYPES,
    ingest_local_file,
    save_quiz_content,
    save_web_content,
)
from scripts.media_dedup import apply_dedup_to_manifest, record_uploaded_manifest
from scripts.mcp_bridge import (
    build_mcp_post_plan,
    build_mcp_product_plan,
    build_mcp_upload_plan,
    sync_from_json,
)
from scripts.media_manager import (
    get_media_stats,
    print_stats_report,
    audit_media_alt_tags,
    inspect_post_media,
    search_filebird_folders,
    create_filebird_folder,
    get_filebird_tree,
)
from scripts.bulk_uploader import get_manifest_entries, prepare_upload_manifest, run_bulk_upload
from scripts.batch_runner import run_batch
from scripts.product_preview import generate_catalog_previews
from scripts.product_generator import (
    generate_product_cover,
    scan_notes_catalog,
    build_product_catalog_spec,
    generate_woocommerce_csv,
    package_product_zips,
    publish_products_via_api,
    sync_products_catalog,
    build_all_products,
)


def _load_manifest_images(manifest_path: str, title: str):
    with open(manifest_path, "r", encoding="utf-8") as f:
        m = json.load(f)
    _, entries = get_manifest_entries(m)
    images = []
    for idx, p in enumerate(entries, 1):
        page_num = p.get("page_index") or p.get("page_num") or idx
        images.append({
            "id": p.get("attachment_id") or 0,
            "url": p.get("source_url") or "",
            "filename": p.get("filename", ""),
            "alt": p.get("alt_text", f"{title} - Page {page_num}"),
            "width": p.get("width", 1189),
            "height": p.get("height", 1754),
        })
    return images


def cmd_process(args):
    manifest = process_pdf(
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
    if args.contact_sheet:
        mpath = os.path.join(manifest["source_dir"], "manifest.json")
        cs = generate_manifest_contact_sheet(mpath)
        manifest["contact_sheet"] = cs
    if args.json:
        print(json.dumps(manifest, indent=2))
    else:
        print(f"✓ Converted {manifest['content_pages_count']} pages into WebP format.")


def cmd_extract(args):
    data = extract_metadata(
        args.source,
        max_pages=args.max_pages,
        use_markdown=args.markdown,
        ocr=args.ocr,
        lang=args.lang,
        max_ocr_pages=args.max_ocr_pages,
    )
    if args.mark_verified:
        data = mark_extraction_verified(data, note=args.verify_note or "Reviewed via CLI")
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    print("=" * 65)
    print(f"METADATA EXTRACTION ({data['source_type'].upper()}): {os.path.basename(args.source)} ({data['total_pages']} pages)")
    print("=" * 65)
    print(f"Suggested Title: {data['suggested_title']}")
    print(f"Suggested Slug:  {data['suggested_slug']}")
    print(f"Guessed Fields:  {data['guessed']}")
    print(f"Topics ({data['topics_source']}): {data['topics_summary'] or '[EMPTY]'}")
    print(f"Headings ({len(data['headings'])}): {data['headings'][:8]}")
    print(f"Definitions:     {len(data['key_definitions'])} verbatim | Formulas: {len(data['candidate_formulas'])} detected")
    ocr_info = data["ocr"]
    print(f"OCR Status:      {ocr_info['backend']} (available={ocr_info['available']}, used={ocr_info['pages_used']}/{ocr_info['pages_attempted']})")
    print(f"Verification:    {data['verification_status']} (ai_verified={data['ai_verified']}, anomalies={len(data['anomalies'])})")
    if data["anomalies"]:
        print("-" * 65)
        print("ANOMALIES (verify with AI before writing post):")
        for a in data["anomalies"]:
            print(f"  [{a['severity'].upper():<7}] {a['code']}: {a['message']}")
    if args.output:
        print(f"✓ Saved extraction report to: {args.output}")
    print("=" * 65)


def cmd_preview(args):
    cs = generate_manifest_contact_sheet(
        manifest_path=args.manifest,
        output_path=args.output,
        banner_path=args.banner,
        max_pages=args.max_pages,
    )
    if args.json:
        print(json.dumps(cs, indent=2))
        return
    print(f"✓ Contact sheet saved: {cs['output_path']} ({cs['tiles']} tiles, {cs['width']}x{cs['height']})")
    if cs["blank_warnings"]:
        print(f"⚠ Potential blank page(s): {', '.join(cs['blank_warnings'])}")


def cmd_banner(args):
    from scripts.content_classifier import build_thumbnail_spec, classify_content
    from scripts.thumbnail_qa import audit_thumbnail, audit_thumbnail_spec

    spec = None
    if getattr(args, "auto", False) or getattr(args, "explain", False):
        classified = classify_content(
            title=getattr(args, "title", "") or args.chapter,
            filename=getattr(args, "filename", "") or (os.path.basename(args.pdf) if args.pdf else ""),
            category=getattr(args, "category", "") or "",
            grade=args.grade,
            subject=args.subject,
            post_type=args.type,
        )
        style_opt = getattr(args, "style", "auto")
        style_override = None if style_opt in ("", "auto", None) else style_opt
        spec = build_thumbnail_spec(classified, style_override=style_override)
        spec_qa = audit_thumbnail_spec(spec)
        if getattr(args, "explain", False):
            print(json.dumps({"spec": spec, "qa": spec_qa}, indent=2, ensure_ascii=False))
            return

    out = generate_featured_banner(
        grade=spec["grade"] if spec else (args.grade or "Class 10"),
        subject=spec["subject"] if spec else (args.subject or "Maths"),
        chapter_title=spec["display_title"] if spec else args.chapter,
        post_type=args.type or "Notes",
        style=spec["style"] if spec else ("aurora" if args.style == "auto" else args.style),
        output_path=args.output,
        preview_image_path=args.preview_image,
        pdf_path=args.pdf,
        backdrop_path=args.backdrop,
        spec=spec,
    )
    qa = audit_thumbnail(out, expected_size=(1200, 675), max_kb=120.0)
    print(f"✓ Banner saved to: {out} ({qa['size_kb']} KB, contrast={qa['contrast_span']})")
    if qa["warnings"]:
        for w in qa["warnings"]:
            print(f"  ⚠ {w}")


def cmd_template(args):
    p1, p2 = get_intro_paragraphs(
        category=args.category,
        grade=args.grade,
        subject=args.subject,
        chapter_num=args.chapter_num,
        chapter_name=args.chapter,
        chapter_topics=args.topics,
    )
    excerpt = get_post_excerpt(args.grade, args.subject, args.chapter_num, args.chapter, args.category)
    if args.json:
        print(json.dumps({"paragraph_1": p1, "paragraph_2": p2, "excerpt": excerpt}, indent=2, ensure_ascii=False))
        return
    print("=" * 60)
    print(f"AUTHENTIC HUMAN TEMPLATE: {args.grade} {args.subject} Chapter {args.chapter_num} ({args.category})")
    print("=" * 60)
    print("\n[PARAGRAPH 1 (Hook & Motivation)]:")
    print(p1)
    print("\n[PARAGRAPH 2 (Chapter Syllabus Value)]:")
    print(p2)
    print("\n[CUSTOM EXCERPT]:")
    print(excerpt)
    print("=" * 60)


def cmd_formulas(args):
    if args.verify:
        errs = verify_formula_accuracy(args.verify)
        if args.mathml:
            errs.extend(verify_mathml_xml(args.mathml))
        out = {"valid": len(errs) == 0, "errors": errs}
        if args.json:
            print(json.dumps(out, indent=2))
        else:
            print("✓ Valid formula" if out["valid"] else f"✗ Errors: {'; '.join(errs)}")
        if not out["valid"]:
            sys.exit(1)
        return
    lib = list_formulas(subject=args.subject)
    if args.json:
        print(json.dumps(lib, indent=2, ensure_ascii=False))
        return
    for key, items in lib.items():
        print(f"• {key}: {len(items)} formula(s)")


def cmd_build(args):
    images = []
    if args.manifest:
        if not os.path.exists(args.manifest):
            print(f"Error: Manifest not found: {args.manifest}", file=sys.stderr)
            sys.exit(2)
        images = _load_manifest_images(args.manifest, args.title)

    dupes = find_duplicate_posts(
        slug=args.slug or "",
        title=args.title,
        grade=args.grade,
        subject=args.subject,
        chapter_num=args.chapter_num,
    )
    if dupes:
        print(f"⚠ Duplicate post check found {len(dupes)} matching record(s) in data/posts_index.json:", file=sys.stderr)
        for d in dupes[:3]:
            print(f"  - ID {d['id']} [{d['status']}] ({d['match_reason']}): {d['url']}", file=sys.stderr)

    payload = compile_post_payload(
        title=args.title,
        grade=args.grade,
        subject=args.subject,
        chapter_num=args.chapter_num,
        chapter_name=args.chapter,
        category_name=args.category,
        uploaded_images=images if images else None,
        featured_media_id=args.featured_media,
        tags=args.tags,
        tag_names=args.tag_names,
        status=args.status,
        slug=args.slug,
        prev_chapter_title=args.prev_title,
        prev_chapter_url=args.prev_url,
        next_chapter_title=args.next_title,
        next_chapter_url=args.next_url,
        related_product_id=args.related_product,
        chapter_topics=args.topics,
        allow_publish=args.allow_publish,
        require_uploaded_images=args.require_uploaded,
        auto_link_neighbors=not args.no_auto_links,
    )

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    if args.emit_mcp:
        plan = build_mcp_post_plan(args.output)
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        return

    print(f"✓ Post payload saved to: {args.output}")
    print(f"  Status: {payload['status']} | Images: {len(images)} | Content length: {len(payload['content'])} chars")


def cmd_audit(args):
    if not os.path.exists(args.file):
        print(f"Error: File not found: {args.file}", file=sys.stderr)
        sys.exit(2)
    with open(args.file, "r", encoding="utf-8") as f:
        data = json.load(f)
    ext_report = None
    if args.extraction_report:
        if not os.path.exists(args.extraction_report):
            print(f"Error: Extraction report not found: {args.extraction_report}", file=sys.stderr)
            sys.exit(2)
        with open(args.extraction_report, "r", encoding="utf-8") as f:
            ext_report = json.load(f)
    report = audit_post_content(
        data,
        allow_publish=args.allow_publish,
        extraction_report=ext_report,
        confirm_verified=args.confirm_verified,
    )
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_audit_report(report))
    if not report["passed"]:
        sys.exit(1)


def cmd_audit_site(args):
    if not os.path.exists(args.export):
        print(f"Error: File not found: {args.export}", file=sys.stderr)
        sys.exit(2)
    report = audit_site_export(args.export)
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return
    print("=" * 65)
    print(f"SITE HEALTH AUDIT: {report['posts_audited']} post(s) | {report['total_fixes']} issue(s)")
    print(f"Severity: {report['severity_counts']}")
    print("=" * 65)
    for item in report["fix_queue"][:25]:
        print(f"[{item['severity'].upper():<8}] Post {item['post_id']} ({item['slug']}): {item['message']}")
    if len(report["fix_queue"]) > 25:
        print(f"... and {len(report['fix_queue']) - 25} more (save with --output fix_queue.json)")


def cmd_comments_triage(args):
    if args.live:
        report = run_live_triage(
            since_days=args.since_days,
            max_replies=args.max_replies,
            max_spam=args.max_spam,
            apply=args.apply,
        )
    elif args.from_json:
        if not os.path.exists(args.from_json):
            print(f"Error: File not found: {args.from_json}", file=sys.stderr)
            sys.exit(2)
        with open(args.from_json, "r", encoding="utf-8") as f:
            raw = json.load(f)
        comments = raw if isinstance(raw, list) else raw.get("comments", [])
        report = triage_comments(
            comments=comments,
            gemini_api_key=os.environ.get("GEMINI_API_KEY"),
            since_days=args.since_days,
            max_replies=args.max_replies,
            max_spam=args.max_spam,
        )
    else:
        print("Error: Provide --from-json <comments.json> or --live.", file=sys.stderr)
        sys.exit(2)

    out_obj = build_mcp_triage_plan(report) if args.emit_mcp else report
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(out_obj, f, indent=2, ensure_ascii=False)
    print(json.dumps(out_obj, indent=2, ensure_ascii=False))


def cmd_pipeline(args):
    """One-shot pipeline: PDF -> WebP -> Banner -> Contact Sheet -> (Upload / MCP Plan) -> Build -> Audit."""
    manifest = process_pdf(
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
    out_dir = manifest["source_dir"]
    manifest_path = os.path.join(out_dir, "manifest.json")

    # Apply SHA-256 deduplication automatically
    reused, _ = apply_dedup_to_manifest(manifest_path)

    banner_path = os.path.join(out_dir, "featured_banner.webp")
    generate_featured_banner(
        grade=args.grade,
        subject=args.subject,
        chapter_title=f"Chapter {args.chapter_num}: {args.chapter}" if args.chapter_num else args.chapter,
        post_type="Solutions" if "solution" in args.category.lower() else ("PYQ" if "pyq" in args.category.lower() else "Notes"),
        style=args.banner_style,
        output_path=banner_path,
        pdf_path=args.pdf,
    )

    cs_info = None
    if not args.no_contact_sheet:
        cs_info = generate_manifest_contact_sheet(manifest_path, banner_path=banner_path)

    featured_media_id = args.featured_media
    if args.upload and not args.dry_run:
        manifest = run_bulk_upload(
            manifest_path=manifest_path,
            workers=args.upload_workers,
            filebird_folder_id=args.filebird_folder,
        )

    images = _load_manifest_images(manifest_path, args.title)
    payload = compile_post_payload(
        title=args.title,
        grade=args.grade,
        subject=args.subject,
        chapter_num=args.chapter_num,
        chapter_name=args.chapter,
        category_name=args.category,
        uploaded_images=images,
        featured_media_id=featured_media_id,
        slug=args.slug,
        status="draft",
        prev_chapter_title=args.prev_title,
        prev_chapter_url=args.prev_url,
        next_chapter_title=args.next_title,
        next_chapter_url=args.next_url,
        related_product_id=args.related_product,
        chapter_topics=args.topics,
        require_uploaded_images=bool(args.upload and not args.dry_run),
    )

    payload_path = args.output or os.path.join(out_dir, "post_payload.json")
    with open(payload_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    mcp_plan_path = None
    if args.emit_mcp:
        mcp_plan = {
            "upload_plan": build_mcp_upload_plan(
                manifest_path=manifest_path,
                filebird_folder_id=args.filebird_folder,
                banner_path=banner_path,
                banner_alt=f"{args.title} Featured Image",
            ),
            "post_plan": build_mcp_post_plan(payload_path),
        }
        mcp_plan_path = os.path.join(out_dir, "mcp_plan.json")
        with open(mcp_plan_path, "w", encoding="utf-8") as f:
            json.dump(mcp_plan, f, indent=2, ensure_ascii=False)

    report = audit_post_content(payload)
    summary = {
        "output_dir": out_dir,
        "manifest_path": manifest_path,
        "banner_path": banner_path,
        "contact_sheet_path": cs_info["output_path"] if cs_info else None,
        "blank_warnings": cs_info["blank_warnings"] if cs_info else [],
        "payload_path": payload_path,
        "mcp_plan_path": mcp_plan_path,
        "pages": len(images),
        "dedup_reused": reused,
        "uploaded": bool(args.upload and not args.dry_run),
        "audit": report,
    }
    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print(format_audit_report(report))
        print(f"Artifacts: {out_dir}")
        if mcp_plan_path:
            print(f"MCP Plan:  {mcp_plan_path}")

    if not args.dry_run and not args.emit_mcp and not report["passed"]:
        sys.exit(1)


def cmd_batch(args):
    report = run_batch(
        config_path=args.config,
        source_dir=args.dir,
        output_dir=args.outdir,
        grade=args.grade,
        subject=args.subject,
        category=args.category,
        dpi=args.dpi,
        quality=args.quality,
        workers=args.workers,
        banner_style=args.banner_style,
        contact_sheet=not args.no_contact_sheet,
        emit_mcp=args.emit_mcp,
    )
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return
    print("=" * 65)
    print(f"BATCH COMPLETE: {report['total_chapters']} chapter(s) -> {report['output_dir']}")
    print("=" * 65)
    for c in report["chapters"]:
        st = "PASS" if c["passed"] else f"FAIL({c['issues_count']})"
        print(f"  [{st:<8}] {c['pages']:>2}p | score={c['score']:>3} | {c['title']}")
    print(f"Report: {report['report_path']}")


def cmd_sync(args):
    if args.from_json:
        if args.target == "all":
            print("Error: Specify a single target (folders, products, or posts) with --from-json.", file=sys.stderr)
            sys.exit(2)
        res = sync_from_json(args.target, args.from_json)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print(f"✓ Synced {res['target']} from {args.from_json} -> {res['output']}")
        return

    results = {}
    if args.target in ("all", "folders"):
        tree = get_filebird_tree(refresh=True)
        results["filebird_root_nodes"] = len(tree)
        print(f"✓ Synced FileBird folder tree ({len(tree)} root node(s))")
    if args.target in ("all", "products"):
        prods = sync_products_catalog()
        results["products_synced"] = len(prods)
        print(f"✓ Synced WooCommerce catalog ({len(prods)} product(s)) -> data/products.json")
    if args.target == "posts":
        print("Notice: Use `./boardstudy sync posts --from-json <wp_posts_export.json>` to update data/posts_index.json via MCP.")
    if args.json:
        print(json.dumps(results, indent=2))


def register_content_commands(subparsers):
    # 1. Process PDF
    p_proc = subparsers.add_parser("process", help="Convert PDF pages to WebP and create unified manifest")
    p_proc.add_argument("pdf")
    p_proc.add_argument("--title", required=True)
    p_proc.add_argument("--outdir", default=None)
    p_proc.add_argument("--dpi", type=int, default=180)
    p_proc.add_argument("--quality", type=int, default=85)
    p_proc.add_argument("--pages", default=None)
    p_proc.add_argument("--skip-first", action=argparse.BooleanOptionalAction, default=None)
    p_proc.add_argument("--skip-last", action=argparse.BooleanOptionalAction, default=None)
    p_proc.add_argument("--workers", type=int, default=None)
    p_proc.add_argument("--force", action="store_true")
    p_proc.add_argument("--contact-sheet", action="store_true", help="Also generate preview_grid.webp")
    p_proc.add_argument("--json", action="store_true")
    p_proc.set_defaults(func=cmd_process)

    # 2. Extract Metadata (PDF or Image, zero-token OCR + anomaly report)
    p_ext = subparsers.add_parser("extract", help="Extract headings, topics, definitions, formulas & anomaly report from PDF/image")
    p_ext.add_argument("source", help="Path to PDF or image (.png/.jpg/.webp)")
    p_ext.add_argument("--max-pages", type=int, default=30)
    p_ext.add_argument("--ocr", default="auto", choices=["auto", "tesseract", "rapidocr", "none"], help="Local OCR fallback mode")
    p_ext.add_argument("--lang", default="eng+hin", help="Tesseract language(s), e.g. eng or eng+hin")
    p_ext.add_argument("--max-ocr-pages", type=int, default=6, help="Max sparse PDF pages to OCR")
    p_ext.add_argument("--markdown", action="store_true", help="Include pymupdf4llm markdown preview")
    p_ext.add_argument("--output", default=None, help="Save JSON extraction report to file")
    p_ext.add_argument("--mark-verified", action="store_true", help="Mark report as ai_verified=true after review")
    p_ext.add_argument("--verify-note", default="", help="Optional note recorded when marking verified")
    p_ext.add_argument("--json", action="store_true")
    p_ext.set_defaults(func=cmd_extract)

    # 3. Preview Contact Sheet
    p_prev = subparsers.add_parser("preview", help="Generate visual smoke-check contact sheet WebP")
    p_prev.add_argument("--manifest", required=True)
    p_prev.add_argument("--banner", default=None)
    p_prev.add_argument("--output", default=None)
    p_prev.add_argument("--max-pages", type=int, default=12)
    p_prev.add_argument("--json", action="store_true")
    p_prev.set_defaults(func=cmd_preview)

    # 4. Banner
    p_ban = subparsers.add_parser("banner", help="Generate branded 1200x675 featured banner (2x SS + real PDF preview)")
    p_ban.add_argument("--grade", default="")
    p_ban.add_argument("--subject", default="")
    p_ban.add_argument("--chapter", required=True)
    p_ban.add_argument("--title", default="", help="Full post title for 0-token auto-classification")
    p_ban.add_argument("--category", default="", help="Post category for 0-token auto-classification")
    p_ban.add_argument("--filename", default="", help="Source filename for 0-token auto-classification")
    p_ban.add_argument("--type", default="")
    p_ban.add_argument("--style", default="auto", choices=["auto", "aurora", "studio", "royal", "exam_paper", "mind_map_canvas", "formula_card", "quiz_arena", "solution_book"])
    p_ban.add_argument("--auto", action="store_true", help="Auto-classify type, medium, board, year, text & style (0 AI tokens)")
    p_ban.add_argument("--explain", action="store_true", help="Print classified thumbnail spec JSON and QA without rendering")
    p_ban.add_argument("--pdf", default=None, help="Auto-pick richest real preview page from PDF")
    p_ban.add_argument("--preview-image", default=None, help="Specific preview image to composite")
    p_ban.add_argument("--backdrop", default=None, help="Custom backdrop image path")
    p_ban.add_argument("--output", default="featured_banner.webp")
    p_ban.set_defaults(func=cmd_banner)

    # 5. Template
    p_tmpl = subparsers.add_parser("template", help="Generate authentic human text template")
    p_tmpl.add_argument("--category", default="Notes (CBSE)")
    p_tmpl.add_argument("--grade", default="Class 10")
    p_tmpl.add_argument("--subject", default="Maths")
    p_tmpl.add_argument("--chapter-num", default="1")
    p_tmpl.add_argument("--chapter", required=True)
    p_tmpl.add_argument("--topics", default="")
    p_tmpl.add_argument("--json", action="store_true")
    p_tmpl.set_defaults(func=cmd_template)

    # 6. Formulas
    p_form = subparsers.add_parser("formulas", help="List or verify formulas from data/formulas/*.json")
    p_form.add_argument("--subject", default="", help="physics, chemistry, mathematics, biology")
    p_form.add_argument("--verify", default="", help="LaTeX string to validate")
    p_form.add_argument("--mathml", default="", help="Optional MathML string to validate as XML")
    p_form.add_argument("--json", action="store_true")
    p_form.set_defaults(func=cmd_formulas)

    # 7. Build
    p_bld = subparsers.add_parser("build", help="Assemble complete Gutenberg post payload")
    p_bld.add_argument("--title", required=True)
    p_bld.add_argument("--grade", required=True)
    p_bld.add_argument("--subject", required=True)
    p_bld.add_argument("--chapter-num", required=True)
    p_bld.add_argument("--chapter", required=True)
    p_bld.add_argument("--category", default="Notes (CBSE)")
    p_bld.add_argument("--topics", default="")
    p_bld.add_argument("--manifest", default=None)
    p_bld.add_argument("--featured-media", type=int, default=None)
    p_bld.add_argument("--tags", type=int, nargs="+", default=None)
    p_bld.add_argument("--tag-names", nargs="+", default=None)
    p_bld.add_argument("--slug", default=None)
    p_bld.add_argument("--status", default="draft")
    p_bld.add_argument("--allow-publish", action="store_true")
    p_bld.add_argument("--require-uploaded", action="store_true")
    p_bld.add_argument("--no-auto-links", action="store_true")
    p_bld.add_argument("--related-product", type=int, default=None)
    p_bld.add_argument("--prev-title", default=None)
    p_bld.add_argument("--prev-url", default=None)
    p_bld.add_argument("--next-title", default=None)
    p_bld.add_argument("--next-url", default=None)
    p_bld.add_argument("--emit-mcp", action="store_true", help="Output ready-to-call wp_create_post MCP JSON")
    p_bld.add_argument("--output", default="post_payload.json")
    p_bld.set_defaults(func=cmd_build)

    # 8. Audit single post
    p_aud = subparsers.add_parser("audit", help="Audit post payload (exits 1 on blockers)")
    p_aud.add_argument("file")
    p_aud.add_argument("--extraction-report", default=None, help="Require anomaly verification against extraction JSON")
    p_aud.add_argument("--confirm-verified", action="store_true", help="Confirm AI has reviewed extraction anomalies")
    p_aud.add_argument("--json", action="store_true")
    p_aud.add_argument("--allow-publish", action="store_true")
    p_aud.set_defaults(func=cmd_audit)

    # 9. Audit site export
    p_asite = subparsers.add_parser("audit-site", help="Audit exported posts JSON and emit prioritized fix queue")
    p_asite.add_argument("export")
    p_asite.add_argument("--output", default=None)
    p_asite.add_argument("--json", action="store_true")
    p_asite.set_defaults(func=cmd_audit_site)

    # 9b. Comment Triage
    p_ct = subparsers.add_parser("comments-triage", help="Triage pending student comments (dry-run by default)")
    p_ct.add_argument("--from-json", default=None, help="MCP wp_list_comments output JSON")
    p_ct.add_argument("--live", action="store_true", help="Fetch pending comments from WP REST API")
    p_ct.add_argument("--apply", action="store_true", help="Apply live actions (default dry-run)")
    p_ct.add_argument("--emit-mcp", action="store_true", help="Emit wp_bulk_moderate_comments + wp_reply_to_comment JSON")
    p_ct.add_argument("--since-days", type=int, default=3)
    p_ct.add_argument("--max-replies", type=int, default=20)
    p_ct.add_argument("--max-spam", type=int, default=100)
    p_ct.add_argument("--output", default=None)
    p_ct.set_defaults(func=cmd_comments_triage)

    # 10. One-shot Pipeline
    p_pipe = subparsers.add_parser("pipeline", help="End-to-end PDF -> WebP -> Banner -> Contact Sheet -> Build -> Audit")
    p_pipe.add_argument("pdf")
    p_pipe.add_argument("--title", required=True)
    p_pipe.add_argument("--grade", required=True)
    p_pipe.add_argument("--subject", required=True)
    p_pipe.add_argument("--chapter-num", required=True)
    p_pipe.add_argument("--chapter", required=True)
    p_pipe.add_argument("--category", default="Notes (CBSE)")
    p_pipe.add_argument("--topics", default="")
    p_pipe.add_argument("--outdir", default=None)
    p_pipe.add_argument("--output", default=None)
    p_pipe.add_argument("--slug", default=None)
    p_pipe.add_argument("--dpi", type=int, default=180)
    p_pipe.add_argument("--quality", type=int, default=85)
    p_pipe.add_argument("--pages", default=None)
    p_pipe.add_argument("--skip-first", action=argparse.BooleanOptionalAction, default=None)
    p_pipe.add_argument("--skip-last", action=argparse.BooleanOptionalAction, default=None)
    p_pipe.add_argument("--workers", type=int, default=None)
    p_pipe.add_argument("--force", action="store_true")
    p_pipe.add_argument("--banner-style", default="aurora", choices=["auto", "aurora", "studio", "royal", "exam_paper", "mind_map_canvas", "formula_card", "quiz_arena", "solution_book"])
    p_pipe.add_argument("--no-contact-sheet", action="store_true")
    p_pipe.add_argument("--featured-media", type=int, default=None)
    p_pipe.add_argument("--upload", action="store_true")
    p_pipe.add_argument("--upload-workers", type=int, default=4)
    p_pipe.add_argument("--filebird-folder", type=int, default=None)
    p_pipe.add_argument("--related-product", type=int, default=None)
    p_pipe.add_argument("--prev-title", default=None)
    p_pipe.add_argument("--prev-url", default=None)
    p_pipe.add_argument("--next-title", default=None)
    p_pipe.add_argument("--next-url", default=None)
    p_pipe.add_argument("--emit-mcp", action="store_true", help="Write mcp_plan.json for zero-.env MCP execution")
    p_pipe.add_argument("--dry-run", action="store_true")
    p_pipe.add_argument("--json", action="store_true")
    p_pipe.set_defaults(func=cmd_pipeline)

    # 11. Batch runner
    p_bat = subparsers.add_parser("batch", help="Process an entire folder or CSV/YAML list of chapters")
    p_bat.add_argument("--config", default=None, help="CSV or YAML chapter manifest")
    p_bat.add_argument("--dir", default=None, help="Directory of PDFs (auto-extracts metadata)")
    p_bat.add_argument("--outdir", default="dist/batch")
    p_bat.add_argument("--grade", default="")
    p_bat.add_argument("--subject", default="")
    p_bat.add_argument("--category", default="Notes (CBSE)")
    p_bat.add_argument("--dpi", type=int, default=180)
    p_bat.add_argument("--quality", type=int, default=85)
    p_bat.add_argument("--workers", type=int, default=None)
    p_bat.add_argument("--banner-style", default="aurora", choices=["auto", "aurora", "studio", "royal", "exam_paper", "mind_map_canvas", "formula_card", "quiz_arena", "solution_book"])
    p_bat.add_argument("--no-contact-sheet", action="store_true")
    p_bat.add_argument("--emit-mcp", action="store_true")
    p_bat.add_argument("--json", action="store_true")
    p_bat.set_defaults(func=cmd_batch)

    # 12. Sync caches (REST or MCP --from-json)
    p_sync = subparsers.add_parser("sync", help="Refresh local FileBird, products, or posts caches")
    p_sync.add_argument("target", nargs="?", default="all", choices=["all", "folders", "products", "posts"])
    p_sync.add_argument("--from-json", default=None, help="Import raw MCP response JSON (no .env needed)")
    p_sync.add_argument("--json", action="store_true")
    p_sync.set_defaults(func=cmd_sync)

