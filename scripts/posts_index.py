#!/usr/bin/env python3
"""
BoardStudy Posts Index (`data/posts_index.json`).

Supports:
- Auto-linking previous/next chapters inside `post_assembler.py`
- Duplicate draft/post detection before creating a new post
- Cross-checking internal chapter links during site audits
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_INDEX_PATH = os.path.join(ROOT_DIR, "data", "posts_index.json")


def _extract_meta_from_title(title: str) -> Tuple[Optional[str], Optional[str], Optional[int]]:
    lower = title.lower()
    grade = None
    g_match = re.search(r"(?:class|कक्षा)\s*(\d+)", lower)
    if g_match:
        grade = f"class {g_match.group(1)}"

    subject = None
    for key, canon in [
        ("social science", "social science"),
        ("सामाजिक विज्ञान", "social science"),
        ("physics", "physics"),
        ("भौतिकी", "physics"),
        ("chemistry", "chemistry"),
        ("रसायन", "chemistry"),
        ("mathematics", "maths"),
        ("maths", "maths"),
        ("math", "maths"),
        ("गणित", "maths"),
        ("biology", "biology"),
        ("जीव विज्ञान", "biology"),
        ("science", "science"),
        ("विज्ञान", "science"),
    ]:
        if key in lower:
            subject = canon
            break

    chapter_num = None
    c_match = re.search(r"(?:chapter|ch|अध्याय)\s*[-.:]?\s*(\d+)", lower)
    if c_match:
        chapter_num = int(c_match.group(1))

    return grade, subject, chapter_num


def normalize_post_record(raw: Dict[str, Any]) -> Dict[str, Any]:
    title = raw.get("title", "")
    if isinstance(title, dict):
        title = title.get("rendered", "")
    grade, subject, chapter_num = _extract_meta_from_title(title)

    url = raw.get("url") or raw.get("link") or ""
    slug = raw.get("slug", "")
    if not url and slug:
        url = f"https://boardstudy.in/{slug.strip('/')}/"

    return {
        "id": int(raw.get("id", 0)),
        "title": title.strip(),
        "slug": slug.strip(),
        "url": url,
        "status": str(raw.get("status", "publish")),
        "grade": (raw.get("grade") or grade or "").lower(),
        "subject": (raw.get("subject") or subject or "").lower(),
        "chapter_num": int(raw["chapter_num"]) if raw.get("chapter_num") is not None else chapter_num,
        "categories": raw.get("categories", []),
    }


def load_posts_index(path: Optional[str] = None) -> List[Dict[str, Any]]:
    idx_path = path or DEFAULT_INDEX_PATH
    if not os.path.exists(idx_path):
        return []
    try:
        with open(idx_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_posts_index(records: List[Dict[str, Any]], path: Optional[str] = None) -> str:
    idx_path = path or DEFAULT_INDEX_PATH
    os.makedirs(os.path.dirname(os.path.abspath(idx_path)), exist_ok=True)
    with open(idx_path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)
    return idx_path


def _norm_subject(subject: str) -> str:
    s = subject.lower().strip()
    if "social" in s or "sst" in s or "सामाजिक" in s:
        return "social science"
    if "math" in s or "गणित" in s:
        return "maths"
    if "phy" in s or "भौतिकी" in s:
        return "physics"
    if "chem" in s or "रसायन" in s:
        return "chemistry"
    if "bio" in s or "जीव" in s:
        return "biology"
    if "sci" in s or "विज्ञान" in s:
        return "science"
    return s


def _norm_grade(grade: str) -> str:
    m = re.search(r"(\d+)", str(grade))
    return f"class {m.group(1)}" if m else str(grade).lower().strip()


def find_adjacent_chapters(
    grade: str,
    subject: str,
    chapter_num: Any,
    path: Optional[str] = None,
) -> Dict[str, Optional[Dict[str, Any]]]:
    """Finds previous (n-1) and next (n+1) chapter posts from the local posts index."""
    try:
        ch_int = int(re.sub(r"\D+", "", str(chapter_num)))
    except ValueError:
        return {"prev": None, "next": None}

    g = _norm_grade(grade)
    s = _norm_subject(subject)
    prev_post = None
    next_post = None

    for p in load_posts_index(path):
        if not p.get("url") or p.get("chapter_num") is None:
            continue
        if _norm_grade(p.get("grade", "")) != g:
            continue
        if _norm_subject(p.get("subject", "")) != s:
            continue
        if int(p["chapter_num"]) == ch_int - 1 and prev_post is None:
            prev_post = p
        elif int(p["chapter_num"]) == ch_int + 1 and next_post is None:
            next_post = p

    return {"prev": prev_post, "next": next_post}


def find_duplicate_posts(
    slug: str = "",
    title: str = "",
    grade: str = "",
    subject: str = "",
    chapter_num: Any = None,
    path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Checks data/posts_index.json for likely duplicate posts by slug, title, or (grade, subject, chapter_num)."""
    slug_l = slug.strip().lower()
    title_l = title.strip().lower()
    g = _norm_grade(grade) if grade else ""
    s = _norm_subject(subject) if subject else ""
    ch_int = None
    if chapter_num is not None:
        digits = re.sub(r"\D+", "", str(chapter_num))
        ch_int = int(digits) if digits else None

    matches: List[Dict[str, Any]] = []
    for p in load_posts_index(path):
        p_slug = str(p.get("slug", "")).strip().lower()
        p_title = str(p.get("title", "")).strip().lower()
        if slug_l and p_slug == slug_l:
            matches.append({**p, "match_reason": "exact_slug"})
        elif title_l and p_title == title_l:
            matches.append({**p, "match_reason": "exact_title"})
        elif (
            g and s and ch_int is not None
            and p.get("chapter_num") == ch_int
            and _norm_grade(p.get("grade", "")) == g
            and _norm_subject(p.get("subject", "")) == s
        ):
            matches.append({**p, "match_reason": "same_grade_subject_chapter"})
    return matches
