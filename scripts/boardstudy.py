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
from scripts.metadata_extractor import extract_pdf_metadata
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
    data = extract_pdf_metadata(args.pdf, max_pages=args.max_pages, use_markdown=args.markdown)
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    print("=" * 65)
    print(f"PDF METADATA EXTRACTION: {os.path.basename(args.pdf)} ({data['total_pages']} pages)")
    print("=" * 65)
    print(f"Suggested Title: {data['suggested_title']}")
    print(f"Suggested Slug:  {data['suggested_slug']}")
    print(f"Guessed Fields:  {data['guessed']}")
    print(f"Topics Summary:  {data['topics_summary']}")
    print(f"Headings ({len(data['headings'])}): {data['headings'][:8]}")
    print(f"Formula Lines:   {len(data['candidate_formulas'])} detected")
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
    out = generate_featured_banner(
        grade=args.grade,
        subject=args.subject,
        chapter_title=args.chapter,
        post_type=args.type,
        style=getattr(args, "style", "aurora"),
        output_path=args.output,
        preview_image_path=args.preview_image,
        pdf_path=args.pdf,
        backdrop_path=args.backdrop,
    )
    from scripts.thumbnail_qa import audit_thumbnail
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
    report = audit_post_content(data, allow_publish=args.allow_publish)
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


def main():
    load_dotenv()

    parser = argparse.ArgumentParser(
        prog="boardstudy",
        description="BoardStudy Master Automation Suite (MCP-first, boardstudy.in)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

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

    # 2. Extract Metadata
    p_ext = subparsers.add_parser("extract", help="Extract draft headings, topics, title, slug & formulas from PDF")
    p_ext.add_argument("pdf")
    p_ext.add_argument("--max-pages", type=int, default=30)
    p_ext.add_argument("--markdown", action="store_true", help="Include pymupdf4llm markdown preview")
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
    p_ban.add_argument("--grade", default="Class 10")
    p_ban.add_argument("--subject", default="Maths")
    p_ban.add_argument("--chapter", required=True)
    p_ban.add_argument("--type", default="Notes")
    p_ban.add_argument("--style", default="aurora", choices=["aurora", "studio", "royal"])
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
    p_pipe.add_argument("--banner-style", default="aurora", choices=["aurora", "studio", "royal"])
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
    p_bat.add_argument("--banner-style", default="aurora", choices=["aurora", "studio", "royal"])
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

    # 13. Media Management
    p_med = subparsers.add_parser("media", help="Manage and audit WordPress media assets")
    med_subs = p_med.add_subparsers(dest="subcommand", required=True)

    m_stats = med_subs.add_parser("stats")
    m_stats.add_argument("--sample", type=int, default=100)
    m_stats.set_defaults(func=lambda args: print_stats_report(get_media_stats(sample_size=args.sample)))

    m_alt = med_subs.add_parser("audit-alt")
    m_alt.add_argument("--limit", type=int, default=30)
    m_alt.add_argument("--page", type=int, default=1)
    m_alt.add_argument("--missing-only", action="store_true")

    def run_audit_alt(args):
        results = audit_media_alt_tags(limit=args.limit, page=args.page)
        if args.missing_only:
            results = [r for r in results if not r["has_alt"]]
        print(f"--- Media Alt Audit (Inspected {len(results)} items) ---")
        for r in results:
            status = "✓ PASS" if r["has_alt"] else "✗ MISSING"
            print(f"[{status}] ID {r['id']} | Alt: '{r['alt_text']}'")

    m_alt.set_defaults(func=run_audit_alt)

    m_post = med_subs.add_parser("post")
    m_post.add_argument("post_id", type=int)
    m_post.set_defaults(func=lambda args: print(json.dumps(inspect_post_media(args.post_id), indent=2, ensure_ascii=False)))

    m_folders = med_subs.add_parser("folders")
    m_folders.add_argument("--search", default="")
    m_folders.add_argument("--refresh", action="store_true")
    m_folders.add_argument("--top", type=int, default=0)
    m_folders.add_argument("--json", action="store_true")

    def run_med_folders(args):
        results = search_filebird_folders(query=args.search, refresh=args.refresh, limit=args.top)
        if args.json:
            print(json.dumps(results, indent=2, ensure_ascii=False))
            return
        print(f"--- FileBird Virtual Folders (Query: '{args.search}' - Found {len(results)}) ---")
        for r in results:
            print(f"[{r['id']}] {r['path']} ({r['count']} files)")

    m_folders.set_defaults(func=run_med_folders)

    m_mkdir = med_subs.add_parser("mkdir")
    m_mkdir.add_argument("--title", required=True)
    m_mkdir.add_argument("--parent", type=int, default=0)
    m_mkdir.set_defaults(func=lambda args: print("✓ Created FileBird Folder:", create_filebird_folder(args.title, args.parent)))

    m_assign = med_subs.add_parser("assign")
    m_assign.add_argument("--folder", type=int, required=True)
    m_assign.add_argument("--ids", type=int, nargs="+", required=True)
    m_assign.set_defaults(func=lambda args: print("✓ Assigned:", assign_filebird_folder(args.folder, args.ids)))

    m_da = med_subs.add_parser("dedup-apply", help="Reuse known SHA-256 attachment IDs in manifest")
    m_da.add_argument("--manifest", required=True)
    m_da.set_defaults(func=lambda args: print(f"✓ Reused {apply_dedup_to_manifest(args.manifest)} from data/media_hashes.json"))

    m_dr = med_subs.add_parser("dedup-record", help="Record uploaded manifest SHA-256 hashes")
    m_dr.add_argument("--manifest", required=True)
    m_dr.add_argument("--folder", type=int, default=None)
    m_dr.set_defaults(func=lambda args: print(f"✓ Recorded {record_uploaded_manifest(args.manifest, filebird_folder_id=args.folder)} hash(es)"))

    # 14. Upload Tool
    p_up = subparsers.add_parser("upload", help="Bulk upload or emit MCP upload plan")
    p_up.add_argument("--dir", default=None)
    p_up.add_argument("--manifest", default=None)
    p_up.add_argument("--title", default=None)
    p_up.add_argument("--prepare-only", action="store_true")
    p_up.add_argument("--emit-mcp", action="store_true", help="Emit JSON plan for wp_upload_media + FileBird")
    p_up.add_argument("--user", default=None)
    p_up.add_argument("--password", default=None)
    p_up.add_argument("--workers", type=int, default=4)
    p_up.add_argument("--filebird-folder", type=int, default=None)

    def cmd_upload(args):
        manifest_file = args.manifest
        if args.dir:
            if not args.title:
                print("Error: --title is required when specifying --dir", file=sys.stderr)
                sys.exit(1)
            manifest_file = args.manifest or os.path.join(args.dir, "upload_manifest.json")
            prepare_upload_manifest(args.dir, args.title, manifest_file)
            if args.prepare_only and not args.emit_mcp:
                return
        if not manifest_file or not os.path.exists(manifest_file):
            print("Error: A valid --dir or --manifest file must be provided.", file=sys.stderr)
            sys.exit(1)
        if args.emit_mcp:
            apply_dedup_to_manifest(manifest_file)
            plan = build_mcp_upload_plan(manifest_file, filebird_folder_id=args.filebird_folder)
            print(json.dumps(plan, indent=2, ensure_ascii=False))
            return
        run_bulk_upload(
            manifest_file,
            username=args.user,
            app_password=args.password,
            workers=args.workers,
            filebird_folder_id=args.filebird_folder,
        )

    p_up.set_defaults(func=cmd_upload)

    # 15. WooCommerce Product Engine
    p_prod = subparsers.add_parser("product", help="General-purpose digital product engine")
    prod_subs = p_prod.add_subparsers(dest="subcommand", required=True)

    pr_scn = prod_subs.add_parser("scan")
    pr_scn.add_argument("source", nargs="?", default="JEE_Topper_Notes")

    def run_prod_scan(args):
        cat = scan_notes_catalog(args.source)
        total = sum(len(c) for c in cat.values())
        print(f"CATALOG SCAN: '{args.source}' | Subjects: {len(cat)} | Total Chapters: {total}")
        for subj, chs in cat.items():
            subj_mb = sum(c["size_mb"] for c in chs)
            print(f"  [{subj}] — {len(chs)} chapters ({subj_mb:.1f} MB)")

    pr_scn.set_defaults(func=run_prod_scan)

    pr_cov = prod_subs.add_parser("cover")
    pr_cov.add_argument("--output", default="product_cover.webp")
    pr_cov.add_argument("--title", default=None)
    pr_cov.add_argument("--subtitle", default=None)
    pr_cov.add_argument("--badge", default=None)
    pr_cov.add_argument("--subject", default="Physics")
    pr_cov.add_argument("--exam", default="JEE")
    pr_cov.add_argument("--chapters", type=int, default=1)
    pr_cov.add_argument("--price", default="₹99")
    pr_cov.add_argument("--mrp", default="₹349")
    pr_cov.add_argument("--pdf", default=None, help="Auto-pick real PDF preview page onto cover")
    pr_cov.add_argument("--preview-image", default=None)
    pr_cov.add_argument("--backdrop", default=None)
    pr_cov.set_defaults(
        func=lambda args: generate_product_cover(
            output_path=args.output,
            title=args.title,
            subtitle=args.subtitle,
            badge=args.badge,
            subject=args.subject,
            exam=args.exam,
            chapters_count=args.chapters,
            price=args.price,
            mrp=args.mrp,
            preview_image_path=args.preview_image,
            pdf_path=args.pdf,
            backdrop_path=args.backdrop,
        )
    )

    pr_prev = prod_subs.add_parser("previews", help="Extract top visually rich 900x1282 WebP gallery pages + demo PDF")
    pr_prev.add_argument("source", nargs="?", default="JEE_Topper_Notes")
    pr_prev.add_argument("--outdir", default="dist/products")
    pr_prev.add_argument("--count", type=int, default=3)
    pr_prev.add_argument("--no-demo", action="store_true")
    pr_prev.add_argument("--json", action="store_true")

    def run_prod_previews(args):
        cat = scan_notes_catalog(args.source)
        res = generate_catalog_previews(cat, args.outdir, count_per_subject=args.count, include_demo_pdf=not args.no_demo)
        if args.json:
            print(json.dumps(res, indent=2))
            return
        for subj, info in res.items():
            print(f"✓ [{subj}] {len(info['previews'])} preview(s) | demo={info['demo_pdf']}")

    pr_prev.set_defaults(func=run_prod_previews)

    pr_csv = prod_subs.add_parser("csv")
    pr_csv.add_argument("source", nargs="?", default="JEE_Topper_Notes")
    pr_csv.add_argument("--exam", default="JEE")
    pr_csv.add_argument("--grade", default="Class 11 & 12")
    pr_csv.add_argument("--output", default="woocommerce_products.csv")
    pr_csv.add_argument("--site-url", default="https://boardstudy.in")
    pr_csv.set_defaults(
        func=lambda args: generate_woocommerce_csv(
            build_product_catalog_spec(scan_notes_catalog(args.source), exam=args.exam, grade=args.grade, base_site_url=args.site_url),
            args.output,
        )
    )

    pr_zip = prod_subs.add_parser("zip")
    pr_zip.add_argument("source", nargs="?", default="JEE_Topper_Notes")
    pr_zip.add_argument("--exam", default="JEE")
    pr_zip.add_argument("--outdir", default="dist/downloads")
    pr_zip.set_defaults(func=lambda args: package_product_zips(scan_notes_catalog(args.source), exam=args.exam, output_dir=args.outdir))

    pr_bld = prod_subs.add_parser("build")
    pr_bld.add_argument("source", nargs="?", default="JEE_Topper_Notes")
    pr_bld.add_argument("--exam", default="JEE")
    pr_bld.add_argument("--grade", default="Class 11 & 12")
    pr_bld.add_argument("--outdir", default="dist/products")
    pr_bld.add_argument("--skip-zips", action="store_true")
    pr_bld.add_argument("--with-previews", action="store_true", help="Also extract 900x1282 gallery previews & demo PDFs")
    pr_bld.add_argument("--emit-mcp", action="store_true", help="Write mcp_products_plan.json")

    def run_prod_build(args):
        build_all_products(
            source_dir=args.source,
            exam=args.exam,
            grade=args.grade,
            output_dir=args.outdir,
            skip_zips=args.skip_zips,
        )
        cat = scan_notes_catalog(args.source)
        if args.with_previews:
            generate_catalog_previews(cat, args.outdir, count_per_subject=3, include_demo_pdf=True)
            print(f"✓ Extracted product gallery previews & demo PDFs in {args.outdir}")
        if args.emit_mcp:
            prods = build_product_catalog_spec(cat, exam=args.exam, grade=args.grade)
            plan_path = os.path.join(args.outdir, "mcp_products_plan.json")
            os.makedirs(args.outdir, exist_ok=True)
            with open(plan_path, "w", encoding="utf-8") as f:
                json.dump(build_mcp_product_plan(prods), f, indent=2, ensure_ascii=False)
            print(f"✓ Wrote MCP product plan: {plan_path}")

    pr_bld.set_defaults(func=run_prod_build)

    pr_pub = prod_subs.add_parser("publish")
    pr_pub.add_argument("source", nargs="?", default="JEE_Topper_Notes")
    pr_pub.add_argument("--exam", default="JEE")
    pr_pub.add_argument("--grade", default="Class 11 & 12")
    pr_pub.add_argument("--site-url", default="https://boardstudy.in")
    pr_pub.add_argument("--ck", default=None)
    pr_pub.add_argument("--cs", default=None)
    pr_pub.add_argument("--user", default=None)
    pr_pub.add_argument("--password", default=None)
    pr_pub.add_argument("--skip-downloads", action="store_true")
    pr_pub.add_argument("--emit-mcp", action="store_true")

    def run_prod_publish(args):
        prods = build_product_catalog_spec(scan_notes_catalog(args.source), exam=args.exam, grade=args.grade, base_site_url=args.site_url)
        if args.emit_mcp:
            print(json.dumps(build_mcp_product_plan(prods), indent=2, ensure_ascii=False))
            return
        ck, cs = get_wc_credentials(args.ck, args.cs)
        user, pwd = get_wp_credentials(args.user, args.password)
        publish_products_via_api(
            products=prods,
            site_url=args.site_url,
            consumer_key=ck,
            consumer_secret=cs,
            username=user,
            app_password=pwd,
            skip_downloads=args.skip_downloads,
        )

    pr_pub.set_defaults(func=run_prod_publish)

    # Local SQLite context database (verified sources, remaining PDFs, task context, audit dedup)
    p_db = subparsers.add_parser("db", help="Manage local SQLite context DB (data/boardstudy_context.db)")
    p_db.add_argument("--db-path", default=DEFAULT_DB_PATH, help="Optional override DB path")
    db_subs = p_db.add_subparsers(dest="db_action", required=True)

    db_init = db_subs.add_parser("init", help="Initialize SQLite schema")
    db_init.set_defaults(func=lambda args: print(f"✓ Initialized SQLite context DB: {init_db(args.db_path)}"))

    db_seed = db_subs.add_parser("seed", help="Seed verified official sources & Bihar Board 2027 status")
    db_seed.set_defaults(func=lambda args: print(json.dumps(seed_verified_sources(args.db_path), indent=2)))

    db_src = db_subs.add_parser("sources", help="List verified/blocked board PDF sources")
    db_src.add_argument("--board", default=None)
    db_src.add_argument("--grade", default=None)
    db_src.add_argument("--status", default=None, help="Filter access_status (e.g. direct_pdf, blocked_cloudflare)")
    db_src.add_argument("--json", action="store_true")

    def run_db_sources(args):
        rows = list_sources(board=args.board, grade=args.grade, access_status=args.status, db_path=args.db_path)
        if args.json:
            print(json.dumps(rows, indent=2))
            return
        for r in rows:
            print(
                f"[{r['access_status']}] {r['id']} | {r['board']} {r['grade']} {r['year']} {r['resource_type']} "
                f"| files: {r['uploaded_files'] or 0}/{r['total_files'] or 0} uploaded ({r['pending_files'] or 0} pending)"
            )

    db_src.set_defaults(func=run_db_sources)

    db_add_src = db_subs.add_parser("add-source", help="Register or update a board PDF source")
    db_add_src.add_argument("--id", required=True, dest="source_id")
    db_add_src.add_argument("--board", required=True)
    db_add_src.add_argument("--grade", required=True)
    db_add_src.add_argument("--type", required=True, dest="resource_type")
    db_add_src.add_argument("--index-url", required=True)
    db_add_src.add_argument("--base-url", default="")
    db_add_src.add_argument("--stream", default="All")
    db_add_src.add_argument("--year", default="")
    db_add_src.add_argument("--access-status", default="direct_pdf")
    db_add_src.add_argument("--notes", default="")
    db_add_src.set_defaults(
        func=lambda args: print(
            json.dumps(
                upsert_source(
                    args.source_id,
                    args.board,
                    args.grade,
                    args.resource_type,
                    args.index_url,
                    stream=args.stream,
                    year=args.year,
                    base_url=args.base_url,
                    access_status=args.access_status,
                    notes=args.notes,
                    db_path=args.db_path,
                ),
                indent=2,
            )
        )
    )

    db_pend = db_subs.add_parser("pending", help="List pending PDFs for a source (or all sources)")
    db_pend.add_argument("--source", default=None)
    db_pend.add_argument("--json", action="store_true")

    def run_db_pending(args):
        rows = get_pending_files(source_id=args.source, db_path=args.db_path)
        if args.json:
            print(json.dumps(rows, indent=2))
            return
        print(f"Pending files: {len(rows)}")
        for r in rows:
            print(f"  [{r['source_id']}] {r['subject']}: {r['filename']} -> {r['file_url']}")

    db_pend.set_defaults(func=run_db_pending)

    db_mark = db_subs.add_parser("mark-uploaded", help="Mark a source file as uploaded to Drive")
    db_mark.add_argument("--source", required=True)
    db_mark.add_argument("--filename", required=True)
    db_mark.add_argument("--drive-file-id", required=True)
    db_mark.add_argument("--drive-folder-id", default="")
    db_mark.set_defaults(
        func=lambda args: print(
            "✓ Marked uploaded."
            if mark_file_uploaded(
                args.source, args.filename, args.drive_file_id, args.drive_folder_id, db_path=args.db_path
            )
            else "⚠ File not found in source_files."
        )
    )

    db_tasks = db_subs.add_parser("tasks", help="List task context rows stored locally")
    db_tasks.add_argument("--json", action="store_true")
    db_tasks.set_defaults(
        func=lambda args: print(json.dumps(list_task_context(db_path=args.db_path), indent=2))
    )

    db_log = db_subs.add_parser("log-task", help="Save/update task context for a sheet row")
    db_log.add_argument("--row", type=int, required=True)
    db_log.add_argument("--summary", required=True)
    db_log.add_argument("--source-url", default="")
    db_log.add_argument("--drive-folder-id", default="")
    db_log.add_argument("--completed", default="")
    db_log.add_argument("--remaining", default="")
    db_log.add_argument("--status", default="")
    db_log.add_argument("--notes", default="")
    db_log.set_defaults(
        func=lambda args: print(
            json.dumps(
                upsert_task_context(
                    args.row,
                    args.summary,
                    source_url=args.source_url,
                    drive_folder_id=args.drive_folder_id,
                    completed_task=args.completed,
                    remaining_task=args.remaining,
                    status=args.status,
                    notes=args.notes,
                    db_path=args.db_path,
                ),
                indent=2,
            )
        )
    )

    db_aq = db_subs.add_parser("audit-queue", help="Deduplicate audit-site report against SQLite and return new findings")
    db_aq.add_argument("report_json", help="Path to JSON output from ./boardstudy audit-site")
    db_aq.add_argument("--mark-queued", action="store_true", help="Mark returned findings as queued in sheet")
    db_aq.add_argument("--max-items", type=int, default=10)
    db_aq.add_argument("--json", action="store_true")

    def run_db_audit_queue(args):
        with open(args.report_json, "r", encoding="utf-8") as f:
            rep = json.load(f)
        queue = rep.get("fix_queue", rep if isinstance(rep, list) else [])
        fresh = record_audit_findings(queue, mark_queued=args.mark_queued, db_path=args.db_path)
        top = fresh[: args.max_items]
        if args.json:
            print(json.dumps({"total_new": len(fresh), "returned": len(top), "items": top}, indent=2))
            return
        print(f"New unqueued findings: {len(fresh)} (showing top {len(top)})")
        for it in top:
            print(f"  [{it['severity']}] post {it['post_id']} ({it['slug']}): {it['message']}")

    db_aq.set_defaults(func=run_db_audit_queue)

    db_search = db_subs.add_parser("search", help="Full-text search across all content types (FTS5)")
    db_search.add_argument("query", help="Search keywords (e.g. 'thermodynamics mind map')")
    db_search.add_argument("--type", default=None, choices=VAULT_TYPES, dest="content_type")
    db_search.add_argument("--board", default=None)
    db_search.add_argument("--grade", default=None)
    db_search.add_argument("--limit", type=int, default=20)
    db_search.add_argument("--json", action="store_true")

    def run_db_search(args):
        rows = search_content(
            args.query,
            content_type=args.content_type,
            board=args.board,
            grade=args.grade,
            limit=args.limit,
            db_path=args.db_path,
        )
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
            return
        print(f"Matches: {len(rows)}")
        for r in rows:
            print(f"  [{r['content_type']}] #{r['id']} {r['title']} ({r['board']} {r['grade']} {r['subject']})")

    db_search.set_defaults(func=run_db_search)

    # Unified Content Vault (PDFs, 1-page mind maps, images, web Markdown, MCQs/quizzes)
    p_vault = subparsers.add_parser("vault", help="Verify, deduplicate & index any content type in SQLite FTS5")
    p_vault.add_argument("--db-path", default=DEFAULT_DB_PATH)
    vault_subs = p_vault.add_subparsers(dest="vault_action", required=True)

    v_ing = vault_subs.add_parser("ingest", help="Verify & index a local PDF, mind map, image, Markdown, or quiz JSON")
    v_ing.add_argument("path")
    v_ing.add_argument("--type", default="auto", choices=("auto",) + VAULT_TYPES, dest="content_type")
    v_ing.add_argument("--title", default="")
    v_ing.add_argument("--board", default="")
    v_ing.add_argument("--grade", default="")
    v_ing.add_argument("--subject", default="")
    v_ing.add_argument("--year", default="")
    v_ing.add_argument("--source-url", default="")
    v_ing.add_argument("--json", action="store_true")

    def run_vault_ingest(args):
        res = ingest_local_file(
            args.path,
            content_type=args.content_type,
            title=args.title,
            board=args.board,
            grade=args.grade,
            subject=args.subject,
            year=args.year,
            source_url=args.source_url,
            db_path=args.db_path,
        )
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return
        if not res["ok"]:
            print(f"⚠ {res['error']}")
            sys.exit(1)
        it = res["item"]
        flag = " (duplicate skipped)" if res.get("duplicate") else ""
        print(f"✓ [{it['content_type']}] #{it['id']} {it['title']}{flag}")

    v_ing.set_defaults(func=run_vault_ingest)

    v_web = vault_subs.add_parser("save-web", help="Save clean Markdown web content into vault + FTS5")
    v_web.add_argument("--title", required=True)
    v_web.add_argument("--input", required=True, help="Path to Markdown/text file")
    v_web.add_argument("--url", default="")
    v_web.add_argument("--board", default="")
    v_web.add_argument("--grade", default="")
    v_web.add_argument("--subject", default="")
    v_web.add_argument("--year", default="")
    v_web.add_argument("--outdir", default="scratch/vault/web")
    v_web.add_argument("--json", action="store_true")

    def run_vault_web(args):
        with open(args.input, "r", encoding="utf-8") as f:
            txt = f.read()
        res = save_web_content(
            txt,
            title=args.title,
            source_url=args.url,
            board=args.board,
            grade=args.grade,
            subject=args.subject,
            year=args.year,
            outdir=args.outdir,
            db_path=args.db_path,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        if not res["ok"]:
            sys.exit(1)

    v_web.set_defaults(func=run_vault_web)

    v_quiz = vault_subs.add_parser("save-quiz", help="Validate & save MCQ/quiz JSON into vault + FTS5")
    v_quiz.add_argument("--title", required=True)
    v_quiz.add_argument("--input", required=True, help="Path to JSON file of MCQs")
    v_quiz.add_argument("--url", default="")
    v_quiz.add_argument("--board", default="")
    v_quiz.add_argument("--grade", default="")
    v_quiz.add_argument("--subject", default="")
    v_quiz.add_argument("--year", default="")
    v_quiz.add_argument("--outdir", default="scratch/vault/quizzes")
    v_quiz.add_argument("--json", action="store_true")

    def run_vault_quiz(args):
        with open(args.input, "r", encoding="utf-8") as f:
            data = json.load(f)
        res = save_quiz_content(
            data,
            title=args.title,
            source_url=args.url,
            board=args.board,
            grade=args.grade,
            subject=args.subject,
            year=args.year,
            outdir=args.outdir,
            db_path=args.db_path,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        if not res["ok"]:
            sys.exit(1)

    v_quiz.set_defaults(func=run_vault_quiz)

    v_list = vault_subs.add_parser("list", help="List indexed content items")
    v_list.add_argument("--type", default=None, choices=VAULT_TYPES, dest="content_type")
    v_list.add_argument("--limit", type=int, default=20)
    v_list.add_argument("--json", action="store_true")

    def run_vault_list(args):
        rows = list_content_items(content_type=args.content_type, limit=args.limit, db_path=args.db_path)
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
            return
        for r in rows:
            print(f"  [{r['content_type']}] #{r['id']} {r['title']} ({r['local_path'] or r['source_url']})")

    v_list.set_defaults(func=run_vault_list)

    # Token-saving web PDF link extractor & downloader (zero HTML in AI context)
    p_fetch = subparsers.add_parser("fetch", help="Extract & download verified PDFs from public pages locally")
    fetch_subs = p_fetch.add_subparsers(dest="fetch_action", required=True)

    f_links = fetch_subs.add_parser("links", help="Extract direct .pdf links from a public URL (optionally save to SQLite)")
    f_links.add_argument("url", help="Public webpage URL to inspect")
    f_links.add_argument("--filter", default=None, dest="keyword", help="Optional regex filter on label/filename/URL")
    f_links.add_argument("--save-source", default=None, dest="save_source_id", help="Register source ID in SQLite DB")
    f_links.add_argument("--board", default="")
    f_links.add_argument("--grade", default="")
    f_links.add_argument("--stream", default="All")
    f_links.add_argument("--type", default="Model Paper", dest="resource_type")
    f_links.add_argument("--year", default="")
    f_links.add_argument("--notes", default="")
    f_links.add_argument("--db-path", default=DEFAULT_DB_PATH)
    f_links.add_argument("--json", action="store_true")

    def run_fetch_links(args):
        res = fetch_page_pdfs(
            args.url,
            keyword=args.keyword,
            save_source_id=args.save_source_id,
            board=args.board,
            grade=args.grade,
            stream=args.stream,
            resource_type=args.resource_type,
            year=args.year,
            notes=args.notes,
            db_path=args.db_path,
        )
        if args.json:
            print(json.dumps(res, indent=2))
            return
        if not res["ok"]:
            print(f"⚠ [{res['status']}] {res.get('error', '')}")
            return
        print(f"✓ Found {res['count']} PDF link(s) on {res['url']} (saved to DB: {res['saved_to_db']})")
        for it in res["links"][:30]:
            print(f"  - {it['subject']}: {it['file_url']}")

    f_links.set_defaults(func=run_fetch_links)

    f_dl = fetch_subs.add_parser("download", help="Download & verify %%PDF files from a SQLite source or single URL")
    f_dl_src = f_dl.add_mutually_exclusive_group(required=True)
    f_dl_src.add_argument("--source", default=None, help="Download pending PDFs for this SQLite source ID")
    f_dl_src.add_argument("--url", default=None, help="Download a single direct PDF URL")
    f_dl.add_argument("--outdir", required=True)
    f_dl.add_argument("--filename", default=None, help="Optional target filename (with --url)")
    f_dl.add_argument("--limit", type=int, default=None, help="Optional max files to download (with --source)")
    f_dl.add_argument("--overwrite", action="store_true")
    f_dl.add_argument("--db-path", default=DEFAULT_DB_PATH)
    f_dl.add_argument("--json", action="store_true")

    def run_fetch_dl(args):
        if args.source:
            res = download_source_pending(
                args.source, args.outdir, limit=args.limit, overwrite=args.overwrite, db_path=args.db_path
            )
            if args.json:
                print(json.dumps(res, indent=2))
                return
            print(
                f"✓ [{res['source_id']}] downloaded={res['downloaded_count']} "
                f"skipped={res['skipped_count']} failed={res['failed_count']} -> {res['outdir']}"
            )
            return
        fname = args.filename or os.path.basename(args.url.split("?")[0]) or "document.pdf"
        res = download_verified_pdf(args.url, os.path.join(args.outdir, fname), overwrite=args.overwrite)
        print(json.dumps(res, indent=2))

    f_dl.set_defaults(func=run_fetch_dl)

    # Deterministic Resume Queue (pending source_files + unfinished tasks + unqueued audits)
    p_queue = subparsers.add_parser(
        "queue",
        help="Show resumable pending PDFs, unfinished tasks, and unqueued audit findings",
    )
    p_queue.add_argument("--db-path", default=DEFAULT_DB_PATH)
    p_queue.add_argument("--max-files", type=int, default=5, help="Max pending files shown per source")
    p_queue.add_argument("--max-audit", type=int, default=10, help="Max unqueued audit findings shown")
    p_queue.add_argument("--json", action="store_true")

    def run_queue(args):
        q = get_resume_queue(
            max_files_per_source=args.max_files,
            max_audit_items=args.max_audit,
            db_path=args.db_path,
        )
        if args.json:
            print(json.dumps(q, indent=2, ensure_ascii=False))
            return
        s = q["summary"]
        print("=" * 65)
        print("BOARDSTUDY RESUME QUEUE")
        print("=" * 65)
        print(
            f"Pending sources: {s['pending_source_count']} "
            f"({s['pending_files_total']} files) | "
            f"Unfinished tasks: {s['unfinished_tasks_count']} | "
            f"Unqueued audits: {s['unqueued_audit_count']}"
        )
        if q["pending_sources"]:
            print("\n[PENDING SOURCE FILES]")
            for src in q["pending_sources"]:
                print(f"  • {src['source_id']} ({src['pending_count']} left):")
                for f in src["next_batch"]:
                    print(f"      - {f['subject']}: {f['filename']}")
        if q["unfinished_tasks"]:
            print("\n[UNFINISHED TASKS]")
            for t in q["unfinished_tasks"]:
                print(f"  • Row {t['sheet_row']}: {t['task_summary']}")
                print(f"      Remaining: {t['remaining_task']}")
        if q["unqueued_audit_findings"]:
            print("\n[UNQUEUED AUDIT FINDINGS]")
            for a in q["unqueued_audit_findings"]:
                print(f"  • [{a['severity']}] post {a['post_id']} ({a['slug']}): {a['message']}")
        print("=" * 65)

    p_queue.set_defaults(func=run_queue)

    # Automated HTTP-200 / PDF / anti-bot link verifier (quality gate for research & docs)
    p_vlinks = subparsers.add_parser(
        "verify-links",
        help="Verify HTTP status, PDF magic bytes, and bot-blocks for URLs in a file or CLI list",
    )
    p_vlinks.add_argument("urls", nargs="*", help="One or more URLs to check directly")
    p_vlinks.add_argument("--file", default=None, help="Path to Markdown/text/JSON/CSV file to extract URLs from")
    p_vlinks.add_argument("--timeout", type=float, default=10.0)
    p_vlinks.add_argument("--workers", type=int, default=6)
    p_vlinks.add_argument("--check-pdf", action="store_true", help="Fail non-PDF responses even if HTTP 200")
    p_vlinks.add_argument("--strict", action="store_true", help="Exit non-zero if any URL is broken or blocked")
    p_vlinks.add_argument("--json", action="store_true")

    def run_verify_links(args):
        targets = list(args.urls or [])
        if args.file:
            targets.extend(extract_urls_from_file(args.file))
        report = verify_urls(
            targets,
            timeout=args.timeout,
            workers=args.workers,
            check_pdf=args.check_pdf,
        )
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            s = report["summary"]
            print("=" * 65)
            print("BOARDSTUDY LINK VERIFICATION REPORT")
            print("=" * 65)
            print(
                f"Total: {s['total']} | OK: {s['ok']} (PDF: {s['pdf']}) | "
                f"Blocked: {s['blocked']} | Broken: {s['broken']}"
            )
            for r in report["results"]:
                icon = "✓" if r["ok"] else ("⚠" if r["classification"] == "blocked_bot_challenge" else "✗")
                code = r["status_code"] or "ERR"
                print(f"  {icon} [{code} {r['classification']}] {r['url']}")
            print("=" * 65)
        if args.strict and (report["summary"]["broken"] > 0 or report["summary"]["blocked"] > 0):
            sys.exit(1)

    p_vlinks.set_defaults(func=run_verify_links)

    parsed = parser.parse_args()
    parsed.func(parsed)


if __name__ == "__main__":
    main()
