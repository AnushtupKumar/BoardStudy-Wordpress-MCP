#!/usr/bin/env python3
"""
BoardStudy Zero-Token Deterministic Content Classifier & Thumbnail Spec Builder.

Classifies any educational asset from `(title, filename, category, text_sample)`
with ZERO AI tokens, extracts `(content_type, board, medium, grade, subject, year,
chapter_num, display_title)`, and merges with `data/thumbnail_profiles.json` so
every thumbnail gets accurate text, matching language, and a distinct visual style.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILES_PATH = os.path.join(ROOT_DIR, "data", "thumbnail_profiles.json")

TYPE_RULES: List[Tuple[str, List[str]]] = [
    ("model_paper", [r"\bmodel\s*papers?\b", r"मॉडल\s*पेपर"]),
    ("sample_paper", [r"\bsample\s*papers?\b", r"सैंपल\s*पेपर"]),
    ("pyq", [r"\bprevious\s*year\b", r"\bpyq\b", r"\bquestion\s*papers?\b", r"\bboard\s*paper\b", r"पिछले\s*वर्ष", r"प्रश्न\s*पत्र"]),
    ("mind_map", [r"\bmind\s*maps?\b", r"\bconcept\s*map\b", r"माइंड\s*मैप"]),
    ("formula_sheet", [r"\bformula\s*(?:sheet|list|book|pdf)?\b", r"\bformulas?\b", r"सूत्र\s*संग्रह"]),
    ("mcq_quiz", [r"\bmcq\b", r"\bquiz\b", r"\bobjective\b", r"वस्तुनिष्ठ", r"बहुविकल्पीय"]),
    ("solutions", [r"\bsolutions?\b", r"\bexercise\b", r"\banswers?\b", r"हल\b", r"प्रश्नोत्तर"]),
    ("bundle", [r"\bbundle\b", r"\bcombo\b", r"\bmega\s*pack\b", r"\ball\s*chapters\b"]),
    ("notes", [r"\bnotes?\b", r"\bhandwritten\b", r"\bshort\s*notes?\b", r"नोट्स"]),
]

BOARD_RULES: List[Tuple[str, List[str]]] = [
    ("Bihar Board", [r"\bbihar\s*board\b", r"\bbseb\b", r"बिहार\s*बोर्ड"]),
    ("UP Board", [r"\bup\s*board\b", r"\bupmsp\b", r"यूपी\s*बोर्ड"]),
    ("ICSE", [r"\bicse\b", r"\bisc\b"]),
    ("NEET", [r"\bneet\b"]),
    ("JEE", [r"\bjee\b", r"\biit\b"]),
    ("CBSE", [r"\bcbse\b", r"\bncert\b", r"एनसीईआरटी"]),
]

SUBJECT_RULES: List[Tuple[str, List[str]]] = [
    ("Mathematics", [r"\bmaths?\b", r"\bmathematics\b", r"गणित"]),
    ("Physics", [r"\bphysics\b", r"\bphy\b", r"भौतिक"]),
    ("Chemistry", [r"\bchemistry\b", r"\bchem\b", r"रसायन"]),
    ("Biology", [r"\bbiology\b", r"\bbio\b", r"जीव\s*विज्ञान"]),
    ("Science", [r"\bscience\b", r"विज्ञान"]),
    ("Social Science", [r"\bsocial\s*science\b", r"\bsst\b", r"\bhistory\b", r"\bgeography\b", r"\bcivics\b", r"\beconomics\b", r"सामाजिक"]),
    ("English", [r"\benglish\b"]),
    ("Hindi", [r"\bhindi\b", r"हिन्दी", r"हिंदी"]),
]

REDUNDANT_TITLE_PATTERNS = [
    r"\b(?:free\s+)?download\b",
    r"\bpdf\b",
    r"\bncert\s+solutions?\b",
    r"\bncert\s+notes?\b",
    r"\bncert\b",
    r"\bcbse\b",
    r"\bbseb\b",
    r"\bbihar\s+board\b",
    r"\bup\s+board\b",
    r"\bclass\s*\d{1,2}\b",
    r"\bgrade\s*\d{1,2}\b",
    r"\bchapter\s*\d+\b",
    r"\bch\.?\s*\d+\b",
    r"\bhandwritten\b",
    r"\bmodel\s*papers?\b",
    r"\bsample\s*papers?\b",
    r"\bprevious\s*year\s*(?:question\s*)?papers?\b",
    r"\bpyqs?\b",
    r"\bmind\s*maps?\b",
    r"\bformula\s*sheets?\b",
    r"\bsolutions?\b",
    r"\bnotes?\b",
    r"\bmcq(?:s)?\b",
    r"\bquiz\b",
    r"\b20\d{2}\b",
    r"\bhindi\s+medium\b",
    r"\benglish\s+medium\b",
]


def _has_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text)


def load_thumbnail_profiles(path: Optional[str] = None) -> Dict[str, Any]:
    target = path or PROFILES_PATH
    with open(target, "r", encoding="utf-8") as f:
        return json.load(f)


def _match_first(text: str, rules: List[Tuple[str, List[str]]], default: str) -> str:
    low = text.lower()
    for label, patterns in rules:
        for pat in patterns:
            if re.search(pat, low, flags=re.IGNORECASE):
                return label
    return default


def clean_display_title(raw_title: str, subject: str = "", fallback: str = "") -> str:
    """
    Strip redundant metadata suffixes/prefixes (Notes, PDF, Class X, NCERT, year)
    so the thumbnail headline stays crisp and never repeats the badge pill.
    """
    text = re.sub(r"[_\-]+", " ", raw_title or "").strip()
    text = re.sub(r"\.pdf$", "", text, flags=re.IGNORECASE).strip()

    for pat in REDUNDANT_TITLE_PATTERNS:
        text = re.sub(pat, " ", text, flags=re.IGNORECASE)

    if subject:
        text = re.sub(rf"\b{re.escape(subject)}\b", " ", text, flags=re.IGNORECASE)
        if subject.lower() == "mathematics":
            text = re.sub(r"\bmaths?\b", " ", text, flags=re.IGNORECASE)

    text = re.sub(r"[|:•()\[\]]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" -,:")
    if len(text) >= 3:
        return text
    if fallback:
        return fallback
    return subject or (raw_title or "").strip()


def classify_content(
    *,
    title: str = "",
    filename: str = "",
    category: str = "",
    grade: str = "",
    subject: str = "",
    post_type: str = "",
    text_sample: str = "",
) -> Dict[str, Any]:
    """
    Deterministically classify educational content into structured metadata
    using 0 AI tokens.
    """
    combined_primary = " | ".join(p for p in (title, post_type, category, filename) if p)
    combined_all = " | ".join(p for p in (combined_primary, text_sample[:1000]) if p)

    content_type = _match_first(combined_primary, TYPE_RULES, default="")
    if not content_type:
        content_type = _match_first(combined_all, TYPE_RULES, default="notes")

    board = _match_first(combined_primary, BOARD_RULES, default="")
    if not board:
        board = _match_first(combined_all, BOARD_RULES, default="CBSE")

    detected_subject = subject.strip() or _match_first(combined_primary, SUBJECT_RULES, default="")
    if not detected_subject:
        detected_subject = _match_first(combined_all, SUBJECT_RULES, default="General")

    detected_grade = grade.strip()
    if not detected_grade:
        gm = re.search(r"\b(?:class|grade)\s*(\d{1,2})\b", combined_all, flags=re.IGNORECASE)
        if gm:
            detected_grade = f"Class {gm.group(1)}"
        elif "inter" in combined_all.lower() or "12th" in combined_all.lower():
            detected_grade = "Class 12"
        elif "matric" in combined_all.lower() or "10th" in combined_all.lower():
            detected_grade = "Class 10"
        else:
            detected_grade = "Class 12" if board in {"JEE", "NEET"} else "Class 10"

    ym = re.search(r"\b(20[2-3]\d)\b", combined_primary)
    year = ym.group(1) if ym else ""

    cm = re.search(r"\b(?:chapter|ch\.?)\s*(\d{1,2})\b", combined_primary, flags=re.IGNORECASE)
    chapter_num = cm.group(1) if cm else ""

    is_hi = _has_devanagari(title) or "hindi medium" in combined_all.lower()
    medium = "hi" if is_hi else "en"

    fallback_title = detected_subject
    if content_type in {"model_paper", "sample_paper", "pyq"}:
        fallback_title = f"{detected_subject} Paper" if not is_hi else f"{detected_subject} पेपर"
    display_title = clean_display_title(title or filename, subject=detected_subject, fallback=fallback_title)

    return {
        "content_type": content_type,
        "board": board,
        "medium": medium,
        "grade": detected_grade,
        "subject": detected_subject,
        "year": year,
        "chapter_num": chapter_num,
        "display_title": display_title,
        "raw_title": title or filename,
    }


def build_thumbnail_spec(
    classified: Dict[str, Any],
    profiles_path: Optional[str] = None,
    style_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a complete, verified thumbnail rendering spec from classified metadata."""
    profiles = load_thumbnail_profiles(profiles_path)
    ctype = classified.get("content_type", "notes")
    profile = profiles.get(ctype) or profiles["notes"]
    medium = classified.get("medium", "en")
    copy = profile.get(medium) or profile["en"]

    year = classified.get("year") or ""
    board = classified.get("board") or "CBSE"

    def _fmt(text: str) -> str:
        rendered = text.replace("{year}", year).replace("{board}", board)
        return re.sub(r"\s+", " ", rendered).strip(" •-:")

    accent_raw = profile.get("accent_override")
    accent_override = tuple(accent_raw) if isinstance(accent_raw, list) and len(accent_raw) == 3 else None

    return {
        **classified,
        "style": (style_override or profile.get("style") or "aurora").lower(),
        "accent_override": accent_override,
        "badge": _fmt(copy["badge"]),
        "subtitle": _fmt(copy["subtitle"]),
        "bullets": [_fmt(b) for b in copy["bullets"]],
        "cta": _fmt(copy["cta"]),
        "trust_top": _fmt(copy["trust_top"]),
        "trust_bot": _fmt(copy["trust_bot"]),
    }
