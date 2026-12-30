#!/usr/bin/env python3
"""BoardStudy SQLite db, vault, fetch, queue, verify-links & aistudio CLI commands."""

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


def register_db_commands(subparsers):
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

    # Google AI Studio Playground bridge (zero API limits: prompt -> browser -> import)
    p_ais = subparsers.add_parser(
        "aistudio",
        help="Prepare strict-JSON prompts and import outputs from Google AI Studio Playground",
    )
    ais_sub = p_ais.add_subparsers(dest="aistudio_action", required=True)

    ais_pr = ais_sub.add_parser("prompt", help="Generate ready-to-paste Playground prompt")
    ais_pr.add_argument("--task", choices=["youtube", "verify"], default="youtube")
    ais_pr.add_argument("--format", choices=["json", "markdown"], default="markdown", help="Output format for --task youtube")
    ais_pr.add_argument("--url", default="", help="YouTube video URL (for --task youtube)")
    ais_pr.add_argument("--report", default="", help="Extraction report JSON (for --task verify)")
    ais_pr.add_argument("--grade", default="")
    ais_pr.add_argument("--subject", default="")
    ais_pr.add_argument("--chapter-num", default="")
    ais_pr.add_argument("--chapter", default="")
    ais_pr.add_argument("--lang", default="en", choices=["en", "hi", "bilingual"])
    ais_pr.add_argument("--max-mcqs", type=int, default=8)
    ais_pr.add_argument("--output", default=None, help="Optional file to save prompt text")

    def run_ais_prompt(args):
        if args.task == "youtube":
            if not args.url:
                print("Error: --url is required for --task youtube", file=sys.stderr)
                sys.exit(2)
            if args.format == "markdown":
                prompt = build_youtube_markdown_prompt(
                    args.url,
                    grade=args.grade,
                    subject=args.subject,
                    chapter_num=args.chapter_num,
                    chapter=args.chapter,
                    lang=args.lang,
                )
            else:
                prompt = build_youtube_prompt(
                    args.url,
                    grade=args.grade,
                    subject=args.subject,
                    chapter_num=args.chapter_num,
                    chapter=args.chapter,
                    lang=args.lang,
                    max_mcqs=args.max_mcqs,
                )
        else:
            if not args.report or not os.path.exists(args.report):
                print("Error: valid --report JSON is required for --task verify", file=sys.stderr)
                sys.exit(2)
            with open(args.report, "r", encoding="utf-8") as f:
                rep = json.load(f)
            prompt = build_verify_prompt(rep)

        if args.output:
            os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(prompt)
            print(f"✓ Prompt saved to: {args.output}")
        else:
            print(prompt)

    ais_pr.set_defaults(func=run_ais_prompt)

    ais_im = ais_sub.add_parser("import", help="Validate and import AI Studio Playground JSON response")
    ais_im.add_argument("--task", choices=["youtube", "verify"], default="youtube")
    ais_im.add_argument("--input", required=True, help="File containing Playground response (raw text or JSON)")
    ais_im.add_argument("--url", default="", help="Override source YouTube URL")
    ais_im.add_argument("--report", default="", help="Extraction report JSON (for --task verify)")
    ais_im.add_argument("--grade", default="")
    ais_im.add_argument("--subject", default="")
    ais_im.add_argument("--chapter-num", default="")
    ais_im.add_argument("--chapter", default="")
    ais_im.add_argument("--no-syllabus", action="store_true")
    ais_im.add_argument("--no-quiz", action="store_true")
    ais_im.add_argument("--dry-run", action="store_true")
    ais_im.add_argument("--output", default=None)
    ais_im.add_argument("--json", action="store_true")

    def run_ais_import(args):
        if not os.path.exists(args.input):
            print(f"Error: Input file not found: {args.input}", file=sys.stderr)
            sys.exit(2)
        with open(args.input, "r", encoding="utf-8") as f:
            raw = f.read()
        if args.task == "youtube":
            res = import_youtube_response(
                raw,
                source_url=args.url,
                grade=args.grade,
                subject=args.subject,
                chapter_num=args.chapter_num,
                chapter=args.chapter,
                save_syllabus=not args.no_syllabus,
                save_quiz=not args.no_quiz,
                output_path=args.output,
                dry_run=args.dry_run,
            )
        else:
            if not args.report or not os.path.exists(args.report):
                print("Error: valid --report JSON is required for --task verify", file=sys.stderr)
                sys.exit(2)
            res = import_verify_response(raw, args.report, output_path=args.output)

        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return
        print("=" * 65)
        print(f"AI STUDIO IMPORT ({args.task.upper()}) — {'DRY RUN' if args.dry_run else 'SAVED'}")
        print("=" * 65)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        print("=" * 65)

    ais_im.set_defaults(func=run_ais_import)

    ais_aud = ais_sub.add_parser("audit-md", help="Validate extracted YouTube Markdown files (exits 1 if any fail)")
    ais_aud.add_argument("--dir", default="scratch/aistudio/markdown", help="Directory containing extracted .md files")
    ais_aud.add_argument("--no-latex", action="store_true", help="Do not require '$' LaTeX delimiters (e.g. History)")
    ais_aud.add_argument("--json", action="store_true")

    def run_ais_audit_md(args):
        import glob as _glob
        from scripts.aistudio_agent_runner import is_valid_markdown

        if not os.path.isdir(args.dir):
            print(f"Error: Directory not found: {args.dir}", file=sys.stderr)
            sys.exit(2)
        results = []
        failed = 0
        for path in sorted(_glob.glob(os.path.join(args.dir, "*.md"))):
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            # Auto-relax LaTeX requirement for History/Social Science markdown files
            is_non_math = any(k in os.path.basename(path).lower() for k in ("history", "nationalism", "civics", "geography"))
            req_latex = (not args.no_latex) and (not is_non_math)
            ok, reason = is_valid_markdown(content, require_latex=req_latex)
            if not ok:
                failed += 1
            results.append({
                "file": os.path.basename(path),
                "path": path,
                "lines": len(content.splitlines()),
                "ok": ok,
                "reason": reason,
            })
        if args.json:
            print(json.dumps({"total": len(results), "failed": failed, "files": results}, indent=2, ensure_ascii=False))
        else:
            print("=" * 70)
            print(f"AI STUDIO MARKDOWN AUDIT: {len(results) - failed}/{len(results)} PASS ({failed} failed)")
            print("=" * 70)
            for r in results:
                icon = "✓" if r["ok"] else "✗"
                print(f"  {icon} {r['file']:<48} {r['lines']:>5} lines  {r['reason']}")
            print("=" * 70)
        if failed > 0:
            sys.exit(1)

    ais_aud.set_defaults(func=run_ais_audit_md)

    ais_run = ais_sub.add_parser("run", help="Run automated agent-browser AI Studio extraction for a playlist JSON")
    ais_run.add_argument("--playlist", default="scratch/aistudio/playlist_udaan_maths_10.json")
    ais_run.add_argument("--outdir", default="scratch/aistudio/markdown")
    ais_run.add_argument("--session", default="aistudio")
    ais_run.add_argument("--indices", default="", help="Comma-separated video indices to run")
    ais_run.add_argument("--collect-current", type=int, default=0)
    ais_run.add_argument("--max-wait", type=int, default=420)
    ais_run.add_argument("--launch-chrome", action="store_true", help="Launch dedicated automation Chrome profile if not running")
    ais_run.add_argument("--profile-dir", default="", help="Dedicated Chrome --user-data-dir (default: ~/.config/boardstudy-chrome)")
    ais_run.add_argument("--debug-port", type=int, default=0, help="CDP remote debugging port (default: 9222)")
    ais_run.add_argument("--check-chrome", action="store_true", help="Only run Chrome/agent-browser pre-flight check")

    def run_ais_runner(args):
        import subprocess as _sp
        cmd = [
            sys.executable, "-u",
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "aistudio_agent_runner.py"),
            "--session", args.session,
            "--playlist", args.playlist,
            "--outdir", args.outdir,
            "--max-wait", str(args.max_wait),
        ]
        if args.indices:
            cmd.extend(["--indices", args.indices])
        if args.collect_current:
            cmd.extend(["--collect-current", str(args.collect_current)])
        if args.launch_chrome:
            cmd.append("--launch-chrome")
        if args.profile_dir:
            cmd.extend(["--profile-dir", args.profile_dir])
        if args.debug_port:
            cmd.extend(["--debug-port", str(args.debug_port)])
        if args.check_chrome:
            cmd.append("--check-chrome")
        sys.exit(_sp.call(cmd))

    ais_run.set_defaults(func=run_ais_runner)
