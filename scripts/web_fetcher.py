#!/usr/bin/env python3
"""
BoardStudy Token-Saving Web PDF Link Extractor & Downloader.

Fetches public web pages locally in Python (zero raw HTML enters AI context),
detects anti-bot/Cloudflare gates (stops cleanly — never bypasses), extracts
direct `.pdf` links, optionally registers them into SQLite
(`data/boardstudy_context.db`), and downloads verified `%PDF` files.

Zero external dependencies (stdlib only).
"""

from __future__ import annotations

import os
import re
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

from scripts.context_db import get_pending_files, upsert_source, upsert_source_files

DEFAULT_UA = "Mozilla/5.0 (compatible; BoardStudyBot/1.0)"
_CHALLENGE_MARKERS = (
    "<title>just a moment...</title>",
    "challenges.cloudflare.com",
    "cf-browser-verification",
    "verify you are human",
    "g-recaptcha",
    "hcaptcha",
)


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_a = False
        self._href = ""
        self._text_parts: List[str] = []
        self.links: List[Tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag.lower() == "a":
            attr_dict = dict(attrs)
            href = (attr_dict.get("href") or "").strip()
            if href:
                self._in_a = True
                self._href = href
                self._text_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_a:
            self._text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._in_a:
            label = " ".join("".join(self._text_parts).split())
            self.links.append((self._href, label))
            self._in_a = False
            self._href = ""
            self._text_parts = []


def is_bot_challenge(html: str) -> bool:
    """Return True if HTML appears to be a CAPTCHA or Cloudflare challenge page."""
    low = html[:12000].lower()
    return any(marker in low for marker in _CHALLENGE_MARKERS)


def _normalize_url(raw_url: str) -> str:
    parts = urllib.parse.urlsplit(raw_url.strip())
    path = urllib.parse.quote(urllib.parse.unquote(parts.path), safe="/:@!$&'()*+,;=-._~")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


def _guess_filename(url: str, fallback: str = "document.pdf") -> str:
    parts = urllib.parse.urlsplit(url)
    name = os.path.basename(urllib.parse.unquote(parts.path)).strip()
    if not name or not name.lower().endswith(".pdf"):
        slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", fallback).strip("_") or "document"
        return slug if slug.lower().endswith(".pdf") else f"{slug}.pdf"
    return name


def extract_pdf_links(html: str, base_url: str, keyword: Optional[str] = None) -> List[Dict[str, str]]:
    """Parse HTML and return deduplicated direct `.pdf` links with clean labels."""
    parser = _LinkParser()
    parser.feed(html)

    pattern = re.compile(keyword, re.I) if keyword else None
    seen = set()
    results: List[Dict[str, str]] = []

    for href, label in parser.links:
        abs_url = urllib.parse.urljoin(base_url, href)
        parts = urllib.parse.urlsplit(abs_url)
        if parts.scheme not in ("http", "https"):
            continue
        if not parts.path.lower().endswith(".pdf"):
            continue
        norm = _normalize_url(abs_url)
        if norm in seen:
            continue
        fname = _guess_filename(abs_url, label or "document.pdf")
        if pattern and not (pattern.search(label) or pattern.search(fname) or pattern.search(abs_url)):
            continue
        seen.add(norm)
        results.append({
            "subject": label[:120] if label else os.path.splitext(fname)[0],
            "filename": fname,
            "file_url": norm,
        })
    return results


def fetch_page_pdfs(
    url: str,
    *,
    keyword: Optional[str] = None,
    save_source_id: Optional[str] = None,
    board: str = "",
    grade: str = "",
    stream: str = "All",
    resource_type: str = "Model Paper",
    year: str = "",
    notes: str = "",
    timeout: int = 20,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Fetch a public page, check for anti-bot gates, extract PDF links, and optionally save to SQLite."""
    req = urllib.request.Request(url, headers={"User-Agent": DEFAULT_UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            final_url = resp.geturl()
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": f"http_{e.code}", "url": url, "error": str(e), "links": []}
    except Exception as e:
        return {"ok": False, "status": "fetch_error", "url": url, "error": str(e), "links": []}

    html = raw.decode("utf-8", errors="ignore")
    if is_bot_challenge(html):
        if save_source_id:
            upsert_source(
                save_source_id,
                board or "Unknown",
                grade or "Unknown",
                resource_type,
                url,
                stream=stream,
                year=year,
                access_status="blocked_cloudflare",
                notes=notes or "Blocked by anti-bot/Cloudflare challenge. Do NOT retry or bypass.",
                db_path=db_path,
            )
        return {
            "ok": False,
            "status": "blocked_cloudflare",
            "url": final_url,
            "error": "Site returned a CAPTCHA or Cloudflare challenge page (skipped).",
            "links": [],
        }

    links = extract_pdf_links(html, final_url, keyword=keyword)
    saved_count = 0
    if save_source_id:
        base_url = ""
        if links:
            common = os.path.dirname(urllib.parse.urlsplit(links[0]["file_url"]).path)
            p = urllib.parse.urlsplit(links[0]["file_url"])
            base_url = urllib.parse.urlunsplit((p.scheme, p.netloc, common + "/", "", ""))
        upsert_source(
            save_source_id,
            board or "Unknown",
            grade or "Unknown",
            resource_type,
            final_url,
            stream=stream,
            year=year,
            base_url=base_url,
            access_status="direct_pdf" if links else "no_direct_pdfs",
            notes=notes,
            db_path=db_path,
        )
        if links:
            rows = [(it["subject"], it["filename"], it["file_url"], "pending", "", "") for it in links]
            saved_count = upsert_source_files(save_source_id, rows, db_path=db_path)

    return {
        "ok": True,
        "status": "direct_pdf" if links else "no_direct_pdfs",
        "url": final_url,
        "count": len(links),
        "saved_to_db": saved_count,
        "links": links,
    }


def download_verified_pdf(
    url: str,
    dest_path: str,
    *,
    timeout: int = 30,
    overwrite: bool = False,
) -> Dict[str, Any]:
    """Download a single PDF and verify its `%PDF` magic header."""
    os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
    if os.path.exists(dest_path) and not overwrite:
        with open(dest_path, "rb") as f:
            if f.read(4) == b"%PDF":
                return {"status": "skipped", "path": dest_path, "bytes": os.path.getsize(dest_path), "url": url}

    norm_url = _normalize_url(url)
    req = urllib.request.Request(norm_url, headers={"User-Agent": DEFAULT_UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
    except Exception as e:
        return {"status": "error", "path": dest_path, "url": norm_url, "error": str(e)}

    if data[:4] != b"%PDF":
        return {
            "status": "not_pdf",
            "path": dest_path,
            "url": norm_url,
            "bytes": len(data),
            "error": "Downloaded content did not start with %PDF header.",
        }

    tmp_path = dest_path + ".part"
    with open(tmp_path, "wb") as f:
        f.write(data)
    os.replace(tmp_path, dest_path)
    return {"status": "downloaded", "path": dest_path, "bytes": len(data), "url": norm_url}


def download_source_pending(
    source_id: str,
    outdir: str,
    *,
    limit: Optional[int] = None,
    timeout: int = 30,
    overwrite: bool = False,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Download pending PDFs for a registered SQLite source without entering HTML into AI context."""
    items = get_pending_files(source_id=source_id, db_path=db_path)
    if limit is not None and limit > 0:
        items = items[:limit]
    os.makedirs(outdir, exist_ok=True)

    downloaded: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    failed: List[Dict[str, Any]] = []

    for it in items:
        dest = os.path.join(outdir, it["filename"])
        res = download_verified_pdf(it["file_url"], dest, timeout=timeout, overwrite=overwrite)
        res["filename"] = it["filename"]
        res["subject"] = it["subject"]
        if res["status"] == "downloaded":
            downloaded.append(res)
        elif res["status"] == "skipped":
            skipped.append(res)
        else:
            failed.append(res)

    return {
        "source_id": source_id,
        "outdir": outdir,
        "total": len(items),
        "downloaded_count": len(downloaded),
        "skipped_count": len(skipped),
        "failed_count": len(failed),
        "downloaded": downloaded,
        "skipped": skipped,
        "failed": failed,
    }
