#!/usr/bin/env python3
"""BoardStudy media, upload, and WooCommerce digital product CLI commands."""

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


def register_media_commands(subparsers):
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

