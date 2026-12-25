#!/usr/bin/env python3
"""
BoardStudy Media Management Engine
Analyzes media folder structure, audits accessibility (alt tags),
tracks unattached media, manages FileBird virtual folders, and inspects post media.
"""

import os
import re
import json
import time
import argparse
import urllib.parse  # explicit import for safety
from typing import Dict, Any, List, Optional

from scripts.wp_client import (
    assign_filebird_folder,
    build_basic_auth_header,
    get_site_url,
    get_wp_credentials,
    http_json,
)

API_BASE = f"{get_site_url()}/wp-json/wp/v2"
FILEBIRD_BASE = f"{get_site_url()}/wp-json/filebird/v1"


def api_get(endpoint: str, params: Optional[Dict[str, Any]] = None) -> tuple[Any, Dict[str, str]]:
    """Makes a GET request to the WordPress REST API via shared scoped-IPv6 client."""
    url = f"{get_site_url()}/wp-json/wp/v2/{endpoint.lstrip('/')}"
    return http_json(url, method="GET", params=params, timeout=15)


def get_media_stats(sample_size: int = 100) -> Dict[str, Any]:
    """Retrieves live media statistics from WordPress."""
    _, headers = api_get("media", {"per_page": 1})
    total = int(headers.get("X-WP-Total", 0))

    recent, _ = api_get("media", {"per_page": min(max(sample_size, 1), 100)})

    year_month_counts: Dict[str, int] = {}
    mime_counts: Dict[str, int] = {}
    missing_alt_count = 0
    unattached_count = 0

    for item in recent:
        mime = item.get("mime_type", "unknown")
        mime_counts[mime] = mime_counts.get(mime, 0) + 1

        date_str = item.get("date", "")
        if len(date_str) >= 7:
            ym = date_str[:7]
            year_month_counts[ym] = year_month_counts.get(ym, 0) + 1

        if mime.startswith("image/") and not item.get("alt_text", "").strip():
            missing_alt_count += 1

        if item.get("post") == 0 or item.get("post") is None:
            unattached_count += 1

    return {
        "total_media_items": total,
        "total_pages_at_100_per_page": (total + 99) // 100,
        "sample_size": len(recent),
        "recent_mime_breakdown": mime_counts,
        "recent_year_month_breakdown": year_month_counts,
        "recent_missing_alt": missing_alt_count,
        "recent_unattached": unattached_count,
        "storage_layout": {
            "root_path": "/wp-content/uploads/",
            "organization": "Year/Month physical + FileBird virtual folders",
            "primary_format": "WebP (preferred for banners, covers, and gallery pages)",
        },
    }


def audit_media_alt_tags(limit: int = 50, page: int = 1) -> List[Dict[str, Any]]:
    """Audits recent media items for missing or suboptimal alt tags."""
    items, _ = api_get("media", {"per_page": limit, "page": page})
    results = []

    for item in items:
        media_id = item.get("id")
        title = item.get("title", {}).get("rendered", "")
        alt = item.get("alt_text", "").strip()
        source_url = item.get("source_url", "")
        post_parent = item.get("post")
        mime = item.get("mime_type", "")

        if not mime.startswith("image/"):
            continue

        has_alt = bool(alt)
        suggested_alt = ""

        if not has_alt:
            clean_title = " ".join(title.replace("_", " ").replace("-", " ").split())
            if "featured" in clean_title.lower() or "page" in clean_title.lower():
                suggested_alt = clean_title.title()
            else:
                suggested_alt = f"BoardStudy {clean_title.title()}"

        results.append({
            "id": media_id,
            "title": title,
            "alt_text": alt,
            "has_alt": has_alt,
            "suggested_alt": suggested_alt,
            "post_parent": post_parent,
            "source_url": source_url,
            "mime_type": mime,
        })

    return results


def inspect_post_media(post_id: int) -> Dict[str, Any]:
    """Inspects all media associated with a post (featured banner + gallery blocks)."""
    try:
        post, _ = api_get(f"posts/{post_id}")
    except RuntimeError as e:
        if "401" in str(e) or "rest_forbidden" in str(e):
            return {
                "post_id": post_id,
                "post_title": f"Post #{post_id} (Unpublished / Draft)",
                "featured_media": None,
                "gallery_images_count": 0,
                "gallery_images": [],
                "all_images_have_alt": True,
                "note": "Post is currently an unpublished draft (REST API returns 401 without admin auth). Inspect via MCP or local payload.",
            }
        raise

    title = post.get("title", {}).get("rendered", "")
    content = post.get("content", {}).get("rendered", "")
    featured_media_id = post.get("featured_media", 0)

    featured_info = None
    if featured_media_id:
        try:
            fm, _ = api_get(f"media/{featured_media_id}")
            featured_info = {
                "id": fm.get("id"),
                "title": fm.get("title", {}).get("rendered", ""),
                "alt_text": fm.get("alt_text", ""),
                "mime_type": fm.get("mime_type", ""),
                "source_url": fm.get("source_url", ""),
                "has_alt": bool(fm.get("alt_text", "").strip()),
            }
        except Exception as e:
            featured_info = {"id": featured_media_id, "error": str(e)}

    gallery_matches = re.findall(r"<!-- wp:uagb/image-gallery\s+({.*?})\s*/-->", content, re.DOTALL)
    gallery_images = []
    if gallery_matches:
        try:
            g_attrs = json.loads(gallery_matches[0])
            for m in g_attrs.get("mediaGallery", []):
                gallery_images.append({
                    "id": m.get("id"),
                    "url": m.get("url"),
                    "alt": m.get("alt", "").strip(),
                    "has_alt": bool(m.get("alt", "").strip()),
                    "mime": m.get("mime", ""),
                })
        except Exception:
            pass

    return {
        "post_id": post_id,
        "post_title": title,
        "featured_media": featured_info,
        "gallery_images_count": len(gallery_images),
        "gallery_images": gallery_images,
        "all_images_have_alt": (
            (featured_info.get("has_alt", True) if featured_info else True)
            and all(img["has_alt"] for img in gallery_images)
        ),
    }


def _filebird_cache_path() -> str:
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "data",
        "filebird_folders.json",
    )


def get_filebird_tree(
    user: Optional[str] = None,
    password: Optional[str] = None,
    refresh: bool = False,
    max_age_hours: int = 24,
) -> List[Dict[str, Any]]:
    """Retrieves the FileBird virtual folder tree with optional TTL-aware caching."""
    cache_path = _filebird_cache_path()
    if not refresh and os.path.exists(cache_path):
        age_hours = (time.time() - os.path.getmtime(cache_path)) / 3600.0
        if max_age_hours <= 0 or age_hours <= max_age_hours:
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                    if cached:
                        return cached
            except Exception:
                pass

    username, pwd = get_wp_credentials(user, password)
    headers: Dict[str, str] = {}
    if username and pwd:
        headers["Authorization"] = build_basic_auth_header(username, pwd)

    url = f"{get_site_url()}/wp-json/filebird/v1/get-folders"
    try:
        data, _ = http_json(url, method="GET", headers=headers, timeout=15)
        tree = data.get("tree", []) if isinstance(data, dict) else []
        if tree:
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(tree, f, indent=2, ensure_ascii=False)
            return tree
    except Exception:
        pass

    # Fallback to stale cache if live API is unreachable (e.g. offline/no auth)
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f) or []
        except Exception:
            pass
    return []


def search_filebird_folders(
    query: str = "",
    user: Optional[str] = None,
    password: Optional[str] = None,
    refresh: bool = False,
    limit: int = 0,
) -> List[Dict[str, Any]]:
    """Recursively searches the FileBird folder tree."""
    tree = get_filebird_tree(user=user, password=password, refresh=refresh, max_age_hours=0 if not refresh else 0)
    matches: List[Dict[str, Any]] = []
    q = query.lower().strip()

    def walk(nodes: List[Dict[str, Any]], current_path: str = "") -> None:
        for n in nodes:
            fid = n.get("id")
            title = n.get("title") or n.get("text") or ""
            path = f"{current_path} / {title}" if current_path else title
            count = n.get("data-count", 0)
            if not q or q in title.lower() or q in path.lower():
                matches.append({"id": fid, "title": title, "path": path, "count": count})
            walk(n.get("children", []), path)

    walk(tree)
    if limit and limit > 0:
        return matches[:limit]
    return matches


def create_filebird_folder(
    title: str,
    parent: int = 0,
    user: Optional[str] = None,
    password: Optional[str] = None,
) -> Dict[str, Any]:
    """Creates a new virtual folder in FileBird."""
    username, pwd = get_wp_credentials(user, password)
    headers: Dict[str, str] = {}
    if username and pwd:
        headers["Authorization"] = build_basic_auth_header(username, pwd)

    url = f"{get_site_url()}/wp-json/filebird/v1/new-folder"
    data, _ = http_json(url, method="POST", payload={"title": title, "parent": parent}, headers=headers, timeout=15)
    return data if isinstance(data, dict) else {"result": data}


def print_stats_report(stats: Dict[str, Any]) -> None:
    print("=" * 65)
    print("BOARDSTUDY MEDIA REPOSITORY OVERVIEW (boardstudy.in)")
    print("=" * 65)
    print(f"Total Media Library Assets: {stats['total_media_items']:,} files")
    print(f"Server Storage Root:        {stats['storage_layout']['root_path']}")
    print(f"Folder Organization:        {stats['storage_layout']['organization']}")
    print(f"Primary Recommended Format: {stats['storage_layout']['primary_format']}")
    print("-" * 65)
    sample = stats["sample_size"]
    print(f"MIME TYPE DISTRIBUTION (Recent {sample} items):")
    if stats["recent_mime_breakdown"] and sample > 0:
        for mime, count in sorted(stats["recent_mime_breakdown"].items(), key=lambda kv: -kv[1]):
            pct = (count / sample) * 100.0
            print(f"  • {mime:<22} {count:>4} files ({pct:5.1f}%)")
    else:
        print("  • No sample data available.")
    print("-" * 65)
    print(f"Recent Upload Sample (Last {sample} items):")
    print(f"  • Missing Alt Tags (img): {stats['recent_missing_alt']} / {sample}")
    print(f"  • Unattached Items:       {stats['recent_unattached']} / {sample}")
    print("=" * 65)


def main() -> None:
    parser = argparse.ArgumentParser(description="BoardStudy Media Management Engine")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_stats = subparsers.add_parser("stats", help="Show live site-wide media stats")
    p_stats.add_argument("--sample", type=int, default=100, help="Recent items to sample (max 100)")
    p_stats.set_defaults(func=lambda args: print_stats_report(get_media_stats(sample_size=args.sample)))

    p_alt = subparsers.add_parser("audit-alt", help="Audit media library for missing alt tags")
    p_alt.add_argument("--limit", type=int, default=30, help="Number of items to inspect")
    p_alt.add_argument("--page", type=int, default=1, help="Page number")
    p_alt.add_argument("--missing-only", action="store_true", help="Only show items missing alt text")

    def run_audit_alt(args):
        results = audit_media_alt_tags(limit=args.limit, page=args.page)
        if args.missing_only:
            results = [r for r in results if not r["has_alt"]]
        print(f"--- Media Alt Audit (Inspected {len(results)} items) ---")
        if not results:
            print("✓ All checked media items have complete alt tags!")
            return
        for r in results:
            status = "✓ PASS" if r["has_alt"] else "✗ MISSING"
            print(f"[{status}] ID {r['id']} | Alt: '{r['alt_text']}'")
            if not r["has_alt"]:
                print(f"       Suggested Alt: '{r['suggested_alt']}'")
                print(f"       File URL:      {r['source_url']}")

    p_alt.set_defaults(func=run_audit_alt)

    p_post = subparsers.add_parser("post", help="Inspect all media associated with a post")
    p_post.add_argument("post_id", type=int, help="WordPress Post ID")

    def run_post_inspect(args):
        info = inspect_post_media(args.post_id)
        print(json.dumps(info, indent=2, ensure_ascii=False))

    p_post.set_defaults(func=run_post_inspect)

    p_fld = subparsers.add_parser("folders", help="List and search FileBird media folders")
    p_fld.add_argument("--search", default="", help="Keyword search across folder names and paths")
    p_fld.add_argument("--refresh", action="store_true", help="Force refresh cache from live API")
    p_fld.add_argument("--top", type=int, default=0, help="Limit results returned")
    p_fld.add_argument("--json", action="store_true", help="Output JSON")

    def run_folders(args):
        results = search_filebird_folders(query=args.search, refresh=args.refresh, limit=args.top)
        if args.json:
            print(json.dumps(results, indent=2, ensure_ascii=False))
            return
        print(f"--- FileBird Folders (Query: '{args.search}' - Found {len(results)}) ---")
        for r in results:
            print(f"[{r['id']}] {r['path']} ({r['count']} files)")

    p_fld.set_defaults(func=run_folders)

    p_mk = subparsers.add_parser("mkdir", help="Create new virtual folder in FileBird")
    p_mk.add_argument("--title", required=True, help="Folder display title")
    p_mk.add_argument("--parent", type=int, default=0, help="Parent folder ID (0 = root)")
    p_mk.set_defaults(func=lambda args: print("✓ Created FileBird Folder:", create_filebird_folder(args.title, args.parent)))

    p_asg = subparsers.add_parser("assign", help="Assign media attachment IDs to a FileBird folder")
    p_asg.add_argument("--folder", type=int, required=True, help="FileBird folder ID")
    p_asg.add_argument("--ids", type=int, nargs="+", required=True, help="Attachment IDs")
    p_asg.set_defaults(func=lambda args: print("✓ Assigned:", assign_filebird_folder(args.folder, args.ids)))

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
