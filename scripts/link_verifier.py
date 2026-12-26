#!/usr/bin/env python3
"""
BoardStudy Link Verifier (zero external deps, stdlib urllib).

Extracts and checks HTTP status codes, Content-Type, redirects, PDF magic bytes,
and anti-bot/Cloudflare challenge markers for URLs inside a file (Markdown, text,
CSV, JSON) or passed directly on the CLI.

Never bypasses Cloudflare, CAPTCHAs, or bot challenges — simply flags them honestly
so automation runs never present broken or gated links as working resources.
"""

from __future__ import annotations

import concurrent.futures
import json
import re
import urllib.error
import urllib.request
from typing import Any, Dict, Iterable, List, Optional, Tuple

URL_RE = re.compile(r"https?://[^\s<>()\"'\]]+")
TRAILING_PUNCT = ".,;:!?`*"

BOT_BLOCK_MARKERS = (
    "cf-browser-verification",
    "attention required! | cloudflare",
    "turnstile",
    "g-recaptcha",
    "hcaptcha",
    "just a moment...",
    "verify you are human",
)

USER_AGENT = "BoardStudy-LinkVerifier/1.0 (+https://boardstudy.in)"


def extract_urls_from_text(text: str) -> List[str]:
    """Extract unique HTTP(S) URLs from arbitrary text while stripping trailing punctuation."""
    seen = set()
    urls: List[str] = []
    for raw in URL_RE.findall(text):
        cleaned = raw.rstrip(TRAILING_PUNCT)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            urls.append(cleaned)
    return urls


def extract_urls_from_file(path: str) -> List[str]:
    """Read a text/Markdown/JSON/CSV file and return unique HTTP(S) URLs."""
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    try:
        parsed = json.loads(content)
        if isinstance(parsed, list):
            collected: List[str] = []
            for item in parsed:
                if isinstance(item, str) and item.startswith(("http://", "https://")):
                    collected.append(item.strip())
                elif isinstance(item, dict):
                    for key in ("url", "file_url", "href", "link"):
                        val = item.get(key)
                        if isinstance(val, str) and val.startswith(("http://", "https://")):
                            collected.append(val.strip())
            if collected:
                return list(dict.fromkeys(collected))
    except (json.JSONDecodeError, ValueError):
        pass
    return extract_urls_from_text(content)


def _classify_response(
    status: int,
    content_type: str,
    snippet: bytes,
    final_url: str,
    original_url: str,
) -> Tuple[str, bool]:
    ctype = (content_type or "").lower()
    text_sample = snippet.decode("utf-8", errors="ignore").lower()
    if status in (403, 429, 503) and any(m in text_sample for m in BOT_BLOCK_MARKERS):
        return "blocked_bot_challenge", False
    if any(m in text_sample for m in BOT_BLOCK_MARKERS):
        return "blocked_bot_challenge", False
    if "application/pdf" in ctype or snippet.startswith(b"%PDF"):
        return "ok_pdf" if 200 <= status < 300 else f"http_{status}", (200 <= status < 300)
    if 200 <= status < 300:
        return "ok", True
    if 300 <= status < 400:
        return "redirect", False
    if status == 404:
        return "not_found", False
    if status == 403:
        return "forbidden", False
    return f"http_{status}", False


def check_single_url(
    url: str,
    *,
    timeout: float = 10.0,
    check_pdf: bool = False,
) -> Dict[str, Any]:
    """Perform a lightweight GET (first 1KB only) to classify URL health accurately."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
            "Range": "bytes=0-1023",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            final_url = resp.geturl() or url
            content_type = resp.headers.get("Content-Type", "")
            snippet = resp.read(1024)
            kind, ok = _classify_response(status, content_type, snippet, final_url, url)
            is_pdf = "application/pdf" in content_type.lower() or snippet.startswith(b"%PDF")
            if check_pdf and ok and not is_pdf:
                kind = "not_pdf"
                ok = False
            return {
                "url": url,
                "final_url": final_url,
                "status_code": status,
                "content_type": content_type,
                "is_pdf": is_pdf,
                "classification": kind,
                "ok": ok,
                "error": "",
            }
    except urllib.error.HTTPError as e:
        snippet = b""
        content_type = ""
        try:
            content_type = e.headers.get("Content-Type", "") if e.headers else ""
            snippet = e.read(1024)
        except Exception:
            pass
        kind, _ = _classify_response(e.code, content_type, snippet, url, url)
        return {
            "url": url,
            "final_url": url,
            "status_code": e.code,
            "content_type": content_type,
            "is_pdf": False,
            "classification": kind,
            "ok": False,
            "error": str(e.reason),
        }
    except Exception as e:
        return {
            "url": url,
            "final_url": url,
            "status_code": 0,
            "content_type": "",
            "is_pdf": False,
            "classification": "error",
            "ok": False,
            "error": str(e),
        }


def verify_urls(
    urls: Iterable[str],
    *,
    timeout: float = 10.0,
    workers: int = 6,
    check_pdf: bool = False,
) -> Dict[str, Any]:
    """Verify multiple URLs concurrently and return structured summary + per-URL results."""
    unique_urls = list(dict.fromkeys(u.strip() for u in urls if u and u.strip()))
    if not unique_urls:
        return {
            "summary": {"total": 0, "ok": 0, "pdf": 0, "blocked": 0, "broken": 0},
            "results": [],
        }

    results_by_url: Dict[str, Dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        fut_map = {
            ex.submit(check_single_url, u, timeout=timeout, check_pdf=check_pdf): u
            for u in unique_urls
        }
        for fut in concurrent.futures.as_completed(fut_map):
            res = fut.result()
            results_by_url[res["url"]] = res

    ordered = [results_by_url[u] for u in unique_urls]
    ok_count = sum(1 for r in ordered if r["ok"])
    pdf_count = sum(1 for r in ordered if r["is_pdf"] and r["ok"])
    blocked_count = sum(1 for r in ordered if r["classification"] == "blocked_bot_challenge")
    broken_count = sum(1 for r in ordered if not r["ok"] and r["classification"] != "blocked_bot_challenge")

    return {
        "summary": {
            "total": len(ordered),
            "ok": ok_count,
            "pdf": pdf_count,
            "blocked": blocked_count,
            "broken": broken_count,
        },
        "results": ordered,
    }
