#!/usr/bin/env python3
"""
BoardStudy Content-Hash Media Deduplication Store (`data/media_hashes.json`).

Maps SHA-256 -> {attachment_id, source_url, alt_text, filebird_folder_id, filename}
so re-running a chapter or regenerating identical assets never re-uploads duplicates.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, Optional, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_HASH_STORE = os.path.join(ROOT_DIR, "data", "media_hashes.json")


def load_hash_store(path: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    store_path = path or DEFAULT_HASH_STORE
    if not os.path.exists(store_path):
        return {}
    try:
        with open(store_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_hash_store(store: Dict[str, Dict[str, Any]], path: Optional[str] = None) -> str:
    store_path = path or DEFAULT_HASH_STORE
    os.makedirs(os.path.dirname(os.path.abspath(store_path)), exist_ok=True)
    with open(store_path, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2, ensure_ascii=False)
    return store_path


def apply_dedup_to_manifest(
    manifest_path: str,
    store_path: Optional[str] = None,
) -> Tuple[int, int]:
    """
    Populates attachment_id/source_url on manifest entries whose SHA-256 already exists
    in data/media_hashes.json. Returns (reused_count, total_count).
    """
    store = load_hash_store(store_path)
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    entries = manifest.get("pages") if isinstance(manifest.get("pages"), list) else manifest.get("items", [])
    reused = 0
    for item in entries:
        if item.get("status") == "uploaded" and item.get("attachment_id"):
            reused += 1
            continue
        sha = item.get("sha256")
        if sha and sha in store and store[sha].get("attachment_id"):
            hit = store[sha]
            item["attachment_id"] = hit["attachment_id"]
            item["source_url"] = hit.get("source_url", "")
            item["status"] = "uploaded"
            item["dedup_reused"] = True
            reused += 1

    if reused > 0:
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
    return reused, len(entries)


def record_uploaded_manifest(
    manifest_path: str,
    store_path: Optional[str] = None,
    filebird_folder_id: Optional[int] = None,
) -> int:
    """Records all uploaded entries from a manifest into the persistent SHA-256 hash store."""
    store = load_hash_store(store_path)
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    folder_id = filebird_folder_id or manifest.get("filebird_folder_id")
    entries = manifest.get("pages") if isinstance(manifest.get("pages"), list) else manifest.get("items", [])
    added = 0
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    for item in entries:
        sha = item.get("sha256")
        att_id = item.get("attachment_id")
        if not sha or not att_id:
            continue
        store[sha] = {
            "attachment_id": int(att_id),
            "source_url": item.get("source_url") or "",
            "alt_text": item.get("alt_text") or "",
            "filename": item.get("filename") or "",
            "filebird_folder_id": int(folder_id) if folder_id else None,
            "recorded_at": now_iso,
        }
        added += 1

    if added > 0:
        save_hash_store(store, store_path)
    return added
