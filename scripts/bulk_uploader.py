#!/usr/bin/env python3
"""
BoardStudy Bulk Media Uploader Engine
Handles high-volume media ingestion, SHA-256 hashing, concurrent uploads with retry/backoff,
unified manifest schema (`pages`), FileBird folder assignment, and automated alt-tag compliance.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

from scripts.wp_client import (
    assign_filebird_folder,
    build_basic_auth_header,
    get_site_url,
    get_wp_credentials,
    http_json,
    http_upload_binary,
)

MIME_MAP = {
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".pdf": "application/pdf",
}


def compute_sha256_and_size(file_path: str) -> Tuple[str, int]:
    """Calculates SHA-256 hash and exact file size in bytes."""
    h = hashlib.sha256()
    size = 0
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def natural_sort_key(s: str):
    """Sort strings with embedded numbers naturally (e.g., page-1, page-2, page-10)."""
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r"(\d+)", s)]


def get_manifest_entries(manifest: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    """Returns (key, entries) supporting both canonical `pages` and legacy `items` manifests."""
    if isinstance(manifest.get("pages"), list):
        return "pages", manifest["pages"]
    if isinstance(manifest.get("items"), list):
        return "items", manifest["items"]
    return "pages", []


def prepare_upload_manifest(
    target_dir: str,
    post_title: str,
    output_manifest: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Scans a directory of images, sorts them by page number, computes sha256/sizes/dimensions,
    and writes a canonical unified manifest (`pages`).
    """
    valid_exts = {".webp", ".png", ".jpg", ".jpeg"}
    files = [
        os.path.join(target_dir, f)
        for f in os.listdir(target_dir)
        if os.path.splitext(f)[1].lower() in valid_exts and not f.startswith(".")
    ]
    files.sort(key=natural_sort_key)

    if not files:
        raise ValueError(f"No valid image files found in directory: {target_dir}")

    pages: List[Dict[str, Any]] = []
    for idx, fpath in enumerate(files, start=1):
        sha256, size = compute_sha256_and_size(fpath)
        fname = os.path.basename(fpath)

        page_match = re.search(r"page[-_]?(\d+)", fname, re.IGNORECASE)
        page_num = int(page_match.group(1)) if page_match else idx

        width, height = 1189, 1754
        try:
            with Image.open(fpath) as img:
                width, height = img.size
        except Exception:
            pass

        pages.append({
            "page_index": idx,
            "page_num": page_num,
            "file_path": os.path.abspath(fpath),
            "filename": fname,
            "width": width,
            "height": height,
            "size": size,
            "size_bytes": size,
            "sha256": sha256,
            "title": f"{post_title}_page-{page_num:04d}",
            "alt_text": f"{post_title} - Page {page_num}",
            "status": "pending",
            "attachment_id": None,
            "source_url": None,
        })

    manifest = {
        "schema_version": 2,
        "title": post_title,
        "post_title": post_title,
        "total_files": len(pages),
        "content_pages_count": len(pages),
        "source_dir": os.path.abspath(target_dir),
        "pages": pages,
    }

    if output_manifest:
        os.makedirs(os.path.dirname(os.path.abspath(output_manifest)), exist_ok=True)
        with open(output_manifest, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        print(f"✓ Saved bulk upload manifest ({len(pages)} items): {output_manifest}")

    return manifest


def direct_wp_rest_upload(
    file_path: str,
    title: str,
    alt_text: str,
    wp_url: str,
    username: str,
    app_password: str,
) -> Dict[str, Any]:
    """Uploads a file directly to WordPress REST API with retry/backoff via wp_client."""
    endpoint = f"{get_site_url(wp_url)}/wp-json/wp/v2/media"
    fname = os.path.basename(file_path)
    ext = os.path.splitext(fname)[1].lower()
    content_type = MIME_MAP.get(ext, "application/octet-stream")
    auth_header = build_basic_auth_header(username, app_password)

    with open(file_path, "rb") as f:
        file_bytes = f.read()

    data = http_upload_binary(
        url=endpoint,
        file_bytes=file_bytes,
        filename=fname,
        content_type=content_type,
        auth_header=auth_header,
    )
    att_id = data.get("id")

    if alt_text or title:
        data, _ = http_json(
            url=f"{endpoint}/{att_id}",
            method="POST",
            payload={"alt_text": alt_text, "title": title},
            headers={"Authorization": auth_header},
            timeout=20,
        )

    return {
        "id": data.get("id"),
        "source_url": data.get("source_url"),
        "alt_text": data.get("alt_text", ""),
    }


def run_bulk_upload(
    manifest_path: str,
    wp_url: Optional[str] = None,
    username: Optional[str] = None,
    app_password: Optional[str] = None,
    workers: int = 4,
    filebird_folder_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Executes concurrent bulk upload for all pending items in a manifest."""
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    site_url = get_site_url(wp_url)
    user, pwd = get_wp_credentials(username, app_password)

    # Content-hash deduplication: reuse already-uploaded identical images
    from scripts.media_dedup import apply_dedup_to_manifest, record_uploaded_manifest
    reused, total_items = apply_dedup_to_manifest(manifest_path)
    if reused > 0:
        print(f"♻ Deduplication reused {reused}/{total_items} already-uploaded image(s) from data/media_hashes.json")
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)

    _, entries = get_manifest_entries(manifest)

    print(f"=== Starting Bulk Upload ({len(entries)} files) ===")

    if not (user and pwd):
        print("Notice: No WP_USER / WP_APP_PASSWORD found in environment.")
        print("Prepared upload queue and hashes for MCP bulk execution (use --emit-mcp for JSON tool specs).")
        return manifest

    pending = [
        (i, item)
        for i, item in enumerate(entries)
        if not (item.get("status") == "uploaded" and item.get("attachment_id"))
    ]
    print(f"Using WordPress REST API ({user}) | {len(pending)} pending / {len(entries) - len(pending)} already uploaded | workers={workers}")

    save_lock = threading.Lock()
    errors: List[str] = []

    def _upload_one(idx: int, item: Dict[str, Any]) -> Tuple[int, Optional[Dict[str, Any]], Optional[str]]:
        try:
            res = direct_wp_rest_upload(
                file_path=item["file_path"],
                title=item["title"],
                alt_text=item["alt_text"],
                wp_url=site_url,
                username=user,
                app_password=pwd,
            )
            return idx, res, None
        except Exception as e:
            return idx, None, f"{item.get('filename', idx)}: {e}"

    max_workers = max(1, min(workers, len(pending) or 1))
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(_upload_one, idx, item) for idx, item in pending]
        done_count = 0
        for fut in as_completed(futures):
            idx, res, err = fut.result()
            done_count += 1
            if err:
                errors.append(err)
                print(f"[{done_count}/{len(pending)}] ✗ Failed: {err}")
                continue
            with save_lock:
                entries[idx]["attachment_id"] = res["id"]
                entries[idx]["source_url"] = res["source_url"]
                entries[idx]["status"] = "uploaded"
                with open(manifest_path, "w", encoding="utf-8") as f:
                    json.dump(manifest, f, indent=2)
            print(f"[{done_count}/{len(pending)}] ✓ Uploaded {entries[idx]['filename']} (ID: {res['id']})")

    if filebird_folder_id:
        uploaded_ids = [int(e["attachment_id"]) for e in entries if e.get("attachment_id")]
        if uploaded_ids:
            fb_res = assign_filebird_folder(
                folder_id=filebird_folder_id,
                attachment_ids=uploaded_ids,
                site_url=site_url,
                username=user,
                app_password=pwd,
            )
            manifest["filebird_folder_id"] = int(filebird_folder_id)
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(manifest, f, indent=2)
            print(f"✓ Assigned {len(uploaded_ids)} attachment(s) to FileBird folder {filebird_folder_id}: {fb_res}")

    if errors:
        record_uploaded_manifest(manifest_path, filebird_folder_id=filebird_folder_id)
        raise RuntimeError(f"Bulk upload completed with {len(errors)} error(s): {'; '.join(errors[:5])}")

    recorded = record_uploaded_manifest(manifest_path, filebird_folder_id=filebird_folder_id)
    if recorded:
        print(f"♻ Recorded {recorded} hash(es) in data/media_hashes.json")
    print(f"\n✓ Successfully uploaded all {len(entries)} files!")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="BoardStudy Bulk Media Uploader")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_prep = subparsers.add_parser("prepare", help="Scan directory and prepare unified upload manifest")
    p_prep.add_argument("--dir", required=True, help="Path to directory containing images")
    p_prep.add_argument("--title", required=True, help="Post title for alt tags and naming")
    p_prep.add_argument("--output", default="upload_manifest.json", help="Output JSON path")
    p_prep.set_defaults(func=lambda args: prepare_upload_manifest(args.dir, args.title, args.output))

    p_up = subparsers.add_parser("upload", help="Execute concurrent bulk upload from manifest")
    p_up.add_argument("manifest", help="Path to manifest JSON file")
    p_up.add_argument("--url", default=None, help="WordPress site URL")
    p_up.add_argument("--user", default=None, help="WordPress username")
    p_up.add_argument("--password", default=None, help="WordPress application password")
    p_up.add_argument("--workers", type=int, default=4, help="Concurrent upload workers")
    p_up.add_argument("--filebird-folder", type=int, default=None, help="Assign uploaded IDs to FileBird folder")

    def run_up(args):
        run_bulk_upload(
            args.manifest,
            wp_url=args.url,
            username=args.user,
            app_password=args.password,
            workers=args.workers,
            filebird_folder_id=args.filebird_folder,
        )

    p_up.set_defaults(func=run_up)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
