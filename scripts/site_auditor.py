#!/usr/bin/env python3
"""
BoardStudy Post-Publish Site Health Auditor & Prioritized Fix Queue Generator.

Consumes a JSON export of posts (from WordPress MCP `wp_list_posts` / REST `/wp/v2/posts`)
and outputs a prioritized fix queue covering:
- Missing featured banner (`featured_media`)
- Missing `related_product` custom field
- Missing excerpt / Rank Math SEO meta
- Missing image alt tags in Spectra galleries
- Broken or unknown `/download/...` links (cross-checked against `data/products.json`)
- Missing adjacent chapter navigation links (cross-checked against `data/posts_index.json`)
- Anti-AI phrasing & math/LaTeX errors
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Set

from scripts.audit_post import audit_post_content
from scripts.posts_index import find_adjacent_chapters, normalize_post_record

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_known_product_slugs(products_path: Optional[str] = None) -> Set[str]:
    path = products_path or os.path.join(ROOT_DIR, "data", "products.json")
    if not os.path.exists(path):
        return set()
    try:
        with open(path, "r", encoding="utf-8") as f:
            items = json.load(f)
        slugs = set()
        for p in items:
            url = str(p.get("url", ""))
            m = re.search(r"/download/([^/]+)/?", url)
            if m:
                slugs.add(m.group(1).lower())
        return slugs
    except Exception:
        return set()


def _normalize_wp_post(raw: Dict[str, Any]) -> Dict[str, Any]:
    title = raw.get("title", "")
    if isinstance(title, dict):
        title = title.get("rendered", "")
    content = raw.get("content", "")
    if isinstance(content, dict):
        content = content.get("rendered", "")
    excerpt = raw.get("excerpt", "")
    if isinstance(excerpt, dict):
        excerpt = excerpt.get("rendered", "")
    return {
        "id": raw.get("id", 0),
        "title": str(title),
        "slug": str(raw.get("slug", "")),
        "status": str(raw.get("status", "publish")),
        "content": str(content),
        "excerpt": re.sub(r"<[^>]+>", "", str(excerpt)).strip(),
        "featured_media": raw.get("featured_media", 0),
        "meta": raw.get("meta") if isinstance(raw.get("meta"), dict) else {},
        "related_product": raw.get("related_product"),
    }


def audit_site_export(
    export_path: str,
    products_path: Optional[str] = None,
    posts_index_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Audits a JSON export of WordPress posts and builds a prioritized fix queue."""
    with open(export_path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    posts_raw = raw if isinstance(raw, list) else (raw.get("posts") or raw.get("items") or raw.get("data") or [])
    known_download_slugs = _load_known_product_slugs(products_path)

    fix_queue: List[Dict[str, Any]] = []
    severity_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}

    def add_fix(post_id: Any, slug: str, severity: str, category: str, message: str):
        severity_counts[severity] += 1
        fix_queue.append({
            "post_id": post_id,
            "slug": slug,
            "severity": severity,
            "category": category,
            "message": message,
        })

    for pr in posts_raw:
        if not isinstance(pr, dict):
            continue
        post = _normalize_wp_post(pr)
        pid = post["id"]
        slug = post["slug"]
        content = post["content"]

        # Reuse single-post auditor (allow publish since live site exports contain published posts)
        rep = audit_post_content(post, allow_publish=True)
        for iss in rep["issues"]:
            sev = "critical" if ("math" in iss.lower() or "identity" in iss.lower() or "placeholder" in iss.lower()) else "high"
            add_fix(pid, slug, sev, "audit_blocker", iss)
        for w in rep["warnings"]:
            add_fix(pid, slug, "medium", "seo_meta", w)

        # Check /download/ links against known products.json
        if known_download_slugs:
            for m in re.findall(r"https?://(?:www\.)?boardstudy\.in/download/([^/\"'#?\s]+)", content):
                if m.lower() not in known_download_slugs:
                    add_fix(pid, slug, "high", "download_link", f"Unverified /download/{m}/ link not found in data/products.json.")

        # Check adjacent chapter linking
        norm = normalize_post_record(pr)
        if norm.get("grade") and norm.get("subject") and norm.get("chapter_num") is not None:
            adj = find_adjacent_chapters(norm["grade"], norm["subject"], norm["chapter_num"], path=posts_index_path)
            if adj["prev"] and adj["prev"]["url"] not in content:
                add_fix(pid, slug, "low", "internal_link", f"Missing previous chapter link: {adj['prev']['title']} ({adj['prev']['url']}).")
            if adj["next"] and adj["next"]["url"] not in content:
                add_fix(pid, slug, "low", "internal_link", f"Missing next chapter link: {adj['next']['title']} ({adj['next']['url']}).")

    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    fix_queue.sort(key=lambda x: (severity_rank[x["severity"]], str(x["post_id"])))

    return {
        "posts_audited": len(posts_raw),
        "total_fixes": len(fix_queue),
        "severity_counts": severity_counts,
        "fix_queue": fix_queue,
    }
