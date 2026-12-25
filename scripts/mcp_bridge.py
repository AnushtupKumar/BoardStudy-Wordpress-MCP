#!/usr/bin/env python3
"""
BoardStudy MCP Bridge Helpers.

Enables zero-.env, MCP-first workflows by:
- Exporting ready-to-execute MCP tool call specs (`wp_upload_media`, `wp_create_post`, `wp_rest_write`)
- Importing raw MCP JSON responses directly into local caches (`data/filebird_folders.json`,
  `data/products.json`, `data/posts_index.json`)
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, "data")


def build_mcp_upload_plan(
    manifest_path: str,
    filebird_folder_id: Optional[int] = None,
    banner_path: Optional[str] = None,
    banner_alt: Optional[str] = None,
) -> Dict[str, Any]:
    """Builds an ordered MCP execution plan for uploading pending manifest images & assigning FileBird folder."""
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    entries = manifest.get("pages") if isinstance(manifest.get("pages"), list) else manifest.get("items", [])
    uploads: List[Dict[str, Any]] = []
    already_uploaded: List[Dict[str, Any]] = []

    for item in entries:
        if item.get("status") == "uploaded" and item.get("attachment_id"):
            already_uploaded.append({
                "page_num": item.get("page_index") or item.get("page_num"),
                "attachment_id": item["attachment_id"],
                "source_url": item.get("source_url"),
            })
            continue
        uploads.append({
            "tool": "wp_upload_media",
            "page_num": item.get("page_index") or item.get("page_num"),
            "arguments": {
                "filename": item.get("filename"),
                "file_path": item.get("file_path"),
                "size": item.get("size") or item.get("size_bytes"),
                "sha256": item.get("sha256"),
                "title": item.get("title"),
                "alt_text": item.get("alt_text"),
            },
        })

    banner_step = None
    if banner_path and os.path.exists(banner_path):
        banner_step = {
            "tool": "wp_upload_media",
            "arguments": {
                "filename": os.path.basename(banner_path),
                "file_path": os.path.abspath(banner_path),
                "size": os.path.getsize(banner_path),
                "alt_text": banner_alt or f"{manifest.get('title', 'BoardStudy Post')} Featured Image",
            },
        }

    filebird_step = None
    if filebird_folder_id:
        known_ids = [int(x["attachment_id"]) for x in already_uploaded]
        filebird_step = {
            "tool": "wp_rest_write",
            "arguments": {
                "route": "/filebird/v1/set-attachment-folder",
                "method": "POST",
                "body": {
                    "folder": int(filebird_folder_id),
                    "ids": known_ids,
                    "_note": "Append attachment IDs returned from wp_upload_media calls above before executing.",
                },
            },
        }

    return {
        "schema": "boardstudy-mcp-upload-plan/v1",
        "manifest_path": os.path.abspath(manifest_path),
        "pending_uploads_count": len(uploads),
        "reused_uploads_count": len(already_uploaded),
        "reused_uploads": already_uploaded,
        "banner_upload": banner_step,
        "uploads": uploads,
        "filebird_assign": filebird_step,
    }


def build_mcp_post_plan(payload_path: str) -> Dict[str, Any]:
    """Builds a ready-to-call `wp_create_post` MCP spec from a compiled post payload JSON."""
    with open(payload_path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    args: Dict[str, Any] = {
        "title": payload.get("title", ""),
        "slug": payload.get("slug", ""),
        "status": "draft" if payload.get("status", "draft") == "draft" else payload["status"],
        "content": payload.get("content", ""),
        "excerpt": payload.get("excerpt") or payload.get("post_excerpt") or "",
        "categories": payload.get("categories", []),
        "meta": payload.get("meta", {}),
    }
    if payload.get("featured_media"):
        args["featured_media"] = payload["featured_media"]
    if payload.get("tags"):
        args["tags"] = payload["tags"]

    return {
        "schema": "boardstudy-mcp-post-plan/v1",
        "tool": "wp_create_post",
        "payload_path": os.path.abspath(payload_path),
        "arguments": args,
    }


def build_mcp_product_plan(products: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Builds `wp_rest_write` specs for publishing/updating WooCommerce products via MCP."""
    calls = []
    for p in products:
        body = {
            "sku": p["sku"],
            "slug": p["slug"],
            "name": p["name"],
            "type": "simple",
            "regular_price": str(p["regular_price"]),
            "sale_price": str(p["sale_price"]),
            "short_description": p["short_desc"],
            "description": p["long_desc"],
            "virtual": True,
            "downloadable": True,
            "sold_individually": True,
            "featured": bool(p.get("featured", 0)),
            "download_limit": p.get("download_limit", 35),
            "download_expiry": p.get("download_expiry", 180),
            "meta_data": p.get("meta_data", []),
            "downloads": (
                [{"name": p.get("download_name", p["name"]), "file": p["download_url"]}]
                if p.get("download_url")
                else []
            ),
        }
        calls.append({
            "tool": "wp_rest_write",
            "arguments": {
                "route": "/wc/v3/products",
                "method": "POST",
                "body": body,
            },
        })
    return {
        "schema": "boardstudy-mcp-product-plan/v1",
        "count": len(calls),
        "calls": calls,
    }


def _extract_products_from_raw(raw: Any, existing_by_id: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
    items = raw if isinstance(raw, list) else (raw.get("products") or raw.get("items") or raw.get("data") or [])
    synced: List[Dict[str, Any]] = []
    for p in items:
        pid = int(p.get("id", 0))
        if not pid:
            continue
        prev = existing_by_id.get(pid, {})
        name = p.get("name") or p.get("title") or prev.get("title", "")
        if isinstance(name, dict):
            name = name.get("rendered", "")
        lower_name = name.lower()
        subjects = prev.get("subjects") or [
            s for s in ("social science", "physics", "chemistry", "mathematics", "maths", "biology", "science")
            if s in lower_name
        ]
        grades = prev.get("grades") or [
            g for g in ("class 9", "class 10", "class 11", "class 12", "jee", "neet")
            if g in lower_name
        ]
        entry: Dict[str, Any] = {
            "id": pid,
            "title": name,
            "url": p.get("permalink") or p.get("url") or prev.get("url", ""),
            "price": str(p.get("sale_price") or p.get("price") or prev.get("price", "")),
            "mrp": str(p.get("regular_price") or p.get("mrp") or prev.get("mrp", "")),
            "subjects": subjects,
            "grades": grades,
        }
        if prev.get("exact_grade"):
            entry["exact_grade"] = True
        if prev.get("exam_only"):
            entry["exam_only"] = prev["exam_only"]
        synced.append(entry)
    return synced


def sync_from_json(target: str, json_path: str, data_dir: Optional[str] = None) -> Dict[str, Any]:
    """Ingests raw MCP/REST JSON response files into local caches without needing .env."""
    target_dir = data_dir or DATA_DIR
    os.makedirs(target_dir, exist_ok=True)
    with open(json_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    t = target.lower().strip()
    if t == "folders":
        tree = raw.get("tree", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        out_path = os.path.join(target_dir, "filebird_folders.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(tree, f, indent=2, ensure_ascii=False)
        return {"target": "folders", "output": out_path, "root_nodes": len(tree)}

    if t == "products":
        out_path = os.path.join(target_dir, "products.json")
        existing: Dict[int, Dict[str, Any]] = {}
        if os.path.exists(out_path):
            try:
                with open(out_path, "r", encoding="utf-8") as f:
                    for item in json.load(f):
                        existing[int(item["id"])] = item
            except Exception:
                pass
        synced = _extract_products_from_raw(raw, existing)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(synced, f, indent=2, ensure_ascii=False)
        return {"target": "products", "output": out_path, "count": len(synced)}

    if t == "posts":
        from scripts.posts_index import normalize_post_record, save_posts_index
        items = raw if isinstance(raw, list) else (raw.get("posts") or raw.get("items") or raw.get("data") or [])
        records = [normalize_post_record(p) for p in items if isinstance(p, dict)]
        out_path = save_posts_index(records, os.path.join(target_dir, "posts_index.json"))
        return {"target": "posts", "output": out_path, "count": len(records)}

    raise ValueError(f"Unsupported sync target '{target}'. Use one of: folders, products, posts.")
