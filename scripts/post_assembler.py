#!/usr/bin/env python3
"""
BoardStudy Gutenberg Master Post Assembler
Compiles complete Gutenberg post payload conforming strictly to GEMINI.md.
"""

import os
import json
import re
from typing import Dict, Any, List, Optional

from scripts.templates import get_intro_paragraphs, get_post_excerpt, get_chapter_navigation_block
from scripts.gallery_builder import build_spectra_gallery_block
from scripts.math_builder import build_topic_formula_section

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CATEGORIES_PATH = os.path.join(_ROOT_DIR, "data", "categories.json")
_PRODUCTS_PATH = os.path.join(_ROOT_DIR, "data", "products.json")


def _load_json(path: str, fallback: Any) -> Any:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return fallback
    return fallback


CATEGORY_MAP: Dict[str, int] = _load_json(
    _CATEGORIES_PATH,
    {
        "notes (cbse)": 69,
        "cbse": 69,
        "notes": 69,
        "notes (hindi)": 5,
        "hindi notes": 5,
        "solution (hindi)": 691,
        "solutions (english)": 1011,
        "neet": 346,
        "pyq": 977,
        "bihar board": 97,
    },
)

KNOWN_PRODUCTS: List[Dict[str, Any]] = _load_json(_PRODUCTS_PATH, [])


def reload_catalogs() -> None:
    """Reloads CATEGORY_MAP and KNOWN_PRODUCTS from disk after syncing."""
    global CATEGORY_MAP, KNOWN_PRODUCTS
    CATEGORY_MAP = _load_json(_CATEGORIES_PATH, CATEGORY_MAP)
    KNOWN_PRODUCTS = _load_json(_PRODUCTS_PATH, KNOWN_PRODUCTS)


def _tokenize_phrase(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _subject_match_score(target: str, candidate: str) -> int:
    """Returns specificity score (0 = no match, higher = more exact match)."""
    t = _tokenize_phrase(target)
    c = _tokenize_phrase(candidate)
    if not t or not c:
        return 0
    if t == c:
        return 100 + len(c)
    # Word-boundary match prevents "science" matching "social science"
    if re.search(rf"(?<!\w){re.escape(c)}(?!\w)", t):
        # Penalize if target is "social science" and candidate is bare "science"
        if c in ("science", "विज्ञान") and ("social" in t or "सामाजिक" in t or "sst" in t):
            return 0
        return 50 + len(c)
    return 0


def find_related_product(
    grade: str,
    subject: str,
    category: str = "",
) -> Optional[Dict[str, Any]]:
    """
    Finds the best matching digital product using specificity scoring:
    - Exact subject beats partial match ("social science" never falls into "science").
    - Exact single-grade products (e.g. Class 12 Physics #8235) beat multi-grade JEE bundles
      unless the request explicitly targets JEE/NEET.
    """
    g_clean = _tokenize_phrase(grade)
    s_clean = _tokenize_phrase(subject)
    c_clean = _tokenize_phrase(category)
    combined_ctx = f"{g_clean} {c_clean}"

    is_jee = "jee" in combined_ctx
    is_neet = "neet" in combined_ctx

    best_prod: Optional[Dict[str, Any]] = None
    best_score = 0

    for prod in KNOWN_PRODUCTS:
        subj_score = max(
            (_subject_match_score(s_clean, s) for s in prod.get("subjects", [])),
            default=0,
        )
        if subj_score == 0:
            continue

        grades = [_tokenize_phrase(g) for g in prod.get("grades", [])]
        grade_matched = any(
            re.search(rf"(?<!\w){re.escape(g)}(?!\w)", combined_ctx)
            for g in grades
        )

        score = subj_score
        exam_only = [e.lower() for e in prod.get("exam_only", [])]

        if grade_matched:
            score += 100
        else:
            # Skip cross-grade mismatches when product is tied to a specific class
            if prod.get("exact_grade"):
                continue

        if is_jee and "jee" in exam_only:
            score += 80
        elif is_neet and "neet" in exam_only:
            score += 80
        elif not is_jee and not is_neet:
            if prod.get("exact_grade") and grade_matched:
                score += 60
            elif exam_only:
                # Prefer board-specific products over JEE/NEET bundles when not targeting exams
                score -= 20

        # Slightly prefer single-subject over combo unless combo requested
        if len(prod.get("grades", [])) == 1:
            score += 10

        if score > best_score:
            best_score = score
            best_prod = prod

    return best_prod


def build_related_product_card(product: Dict[str, Any]) -> str:
    """Builds a high-converting native Gutenberg product callout block."""
    title = product.get("title", "Complete Topper Notes Package")
    url = product.get("url", "https://boardstudy.in/shop/")
    price = product.get("price", "99")
    mrp = product.get("mrp", "349")

    return (
        '<!-- wp:group {"style":{"spacing":{"padding":{"top":"24px","bottom":"24px","left":"24px","right":"24px"},"margin":{"top":"32px","bottom":"32px"}},"border":{"radius":"12px","width":"1px"}},"borderColor":"cyan-bluish-gray","backgroundColor":"pale-cyan-blue","layout":{"type":"constrained"}} -->\n'
        '<div class="wp-block-group has-border-color has-cyan-bluish-gray-border-color has-pale-cyan-blue-background-color has-background" style="border-width:1px;border-radius:12px;margin-top:32px;margin-bottom:32px;padding-top:24px;padding-right:24px;padding-bottom:24px;padding-left:24px">\n'
        '<!-- wp:heading {"level":3} -->\n'
        f'<h3 class="wp-block-heading">📚 Recommended Study Material: {title}</h3>\n'
        '<!-- /wp:heading -->\n'
        '<!-- wp:paragraph -->\n'
        '<p>Boost your exam preparation with topper-verified handwritten notes covering all chapters, key formula sheets, derivations, and quick revision short-tricks. Available for instant PDF download with 6 months validity across all your devices.</p>\n'
        '<!-- /wp:paragraph -->\n'
        '<!-- wp:buttons {"layout":{"type":"flex","justifyContent":"left"}} -->\n'
        '<div class="wp-block-buttons">\n'
        '<!-- wp:button {"backgroundColor":"luminous-vivid-amber","textColor":"black","style":{"border":{"radius":"8px"}}} -->\n'
        f'<div class="wp-block-button"><a class="wp-block-button__link has-black-color has-luminous-vivid-amber-background-color has-text-color has-background wp-element-button" href="{url}" style="border-radius:8px"><strong>👉 Download Complete Notes (₹{price} <del style="opacity:0.7">₹{mrp}</del>)</strong></a></div>\n'
        '<!-- /wp:button -->\n'
        '</div>\n'
        '<!-- /wp:buttons -->\n'
        '</div>\n'
        '<!-- /wp:group -->'
    )


def assemble_post_content(
    title: str,
    category: str,
    grade: str,
    subject: str,
    chapter_num: str,
    chapter_name: str,
    gallery_block_html: str,
    chapter_topics: str = "",
    prev_chapter_title: Optional[str] = None,
    prev_chapter_url: Optional[str] = None,
    next_chapter_title: Optional[str] = None,
    next_chapter_url: Optional[str] = None,
    custom_formula_html: Optional[str] = None,
    related_product: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Assembles the complete Gutenberg block structure for BoardStudy posts.
    """
    blocks = []

    # 1. Authentic Human Intro (Exactly 2 paragraphs)
    p1, p2 = get_intro_paragraphs(
        category=category,
        grade=grade,
        subject=subject,
        chapter_num=chapter_num,
        chapter_name=chapter_name,
        chapter_topics=chapter_topics,
    )
    blocks.append(f"<!-- wp:paragraph -->\n<p>{p1}</p>\n<!-- /wp:paragraph -->")
    blocks.append(f"<!-- wp:paragraph -->\n<p>{p2}</p>\n<!-- /wp:paragraph -->")

    # 2. Rank Math Table of Contents Block
    blocks.append('<!-- wp:rank-math/toc-block {"title":"Table of Contents"} /-->')

    # 3. Primary Heading (H2)
    heading_suffix = (
        "समाधान" if "solution" in category.lower() and "hindi" in category.lower()
        else ("Solutions" if "solution" in category.lower() else "Notes")
    )
    blocks.append(f'<!-- wp:heading -->\n<h2 class="wp-block-heading">{chapter_name} {heading_suffix}</h2>\n<!-- /wp:heading -->')

    # 4. Spectra Image Gallery Block
    if gallery_block_html:
        blocks.append(gallery_block_html.strip())

    # 5. Related Product High-Converting Callout Card (if available)
    if related_product:
        blocks.append(build_related_product_card(related_product))

    # 6. Secondary Heading (H2) & Math/Formulas Section
    sec_heading = "महत्वपूर्ण तथ्य" if "hindi" in category.lower() else "Important Topics & Formulas"
    blocks.append(f'<!-- wp:heading -->\n<h2 class="wp-block-heading">{sec_heading}</h2>\n<!-- /wp:heading -->')

    if custom_formula_html:
        blocks.append(custom_formula_html.strip())
    else:
        formula_section = build_topic_formula_section(chapter_name)
        if formula_section:
            blocks.append(formula_section)

    # 7. Chapter Navigation Links (only emitted if at least one link exists)
    nav_block = get_chapter_navigation_block(
        prev_chapter_title=prev_chapter_title,
        prev_chapter_url=prev_chapter_url,
        next_chapter_title=next_chapter_title,
        next_chapter_url=next_chapter_url,
    )
    if nav_block:
        blocks.append(nav_block)

    return "\n\n".join(blocks)


def compile_post_payload(
    title: str,
    grade: str,
    subject: str,
    chapter_num: str,
    chapter_name: str,
    category_name: str = "Notes (CBSE)",
    uploaded_images: Optional[List[Dict[str, Any]]] = None,
    featured_media_id: Optional[int] = None,
    tags: Optional[List[int]] = None,
    tag_names: Optional[List[str]] = None,
    status: str = "draft",
    slug: Optional[str] = None,
    prev_chapter_title: Optional[str] = None,
    prev_chapter_url: Optional[str] = None,
    next_chapter_title: Optional[str] = None,
    next_chapter_url: Optional[str] = None,
    custom_formula_html: Optional[str] = None,
    related_product_id: Optional[int] = None,
    related_product_url: Optional[str] = None,
    related_product_title: Optional[str] = None,
    chapter_topics: str = "",
    allow_publish: bool = False,
    require_uploaded_images: bool = False,
    auto_link_neighbors: bool = True,
    posts_index_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Compiles the full post payload ready for `wp_create_post`.
    Strictly enforces draft status unless `allow_publish=True` is explicitly set.
    """
    normalized_status = status.strip().lower()
    if normalized_status != "draft" and not allow_publish:
        raise ValueError(
            f"Refusing to build post with status='{status}'. "
            "BoardStudy enforces draft status by default (pass allow_publish=True to override)."
        )
    safe_status = "draft" if not allow_publish else normalized_status

    if not slug:
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", title.strip().lower()).strip("-")

    # Auto-link previous / next chapters from data/posts_index.json if not explicitly supplied
    if auto_link_neighbors and not (prev_chapter_url and next_chapter_url):
        from scripts.posts_index import find_adjacent_chapters
        adj = find_adjacent_chapters(grade=grade, subject=subject, chapter_num=chapter_num, path=posts_index_path)
        if not prev_chapter_url and adj.get("prev"):
            prev_chapter_title = prev_chapter_title or adj["prev"]["title"]
            prev_chapter_url = adj["prev"]["url"]
        if not next_chapter_url and adj.get("next"):
            next_chapter_title = next_chapter_title or adj["next"]["title"]
            next_chapter_url = adj["next"]["url"]

    cat_id = CATEGORY_MAP.get(category_name.lower().strip(), 69)

    rel_prod = None
    if related_product_id:
        for p in KNOWN_PRODUCTS:
            if p["id"] == related_product_id:
                rel_prod = dict(p)
                break
        if not rel_prod:
            rel_prod = {
                "id": related_product_id,
                "title": related_product_title or f"{subject} Topper Notes Package",
                "url": related_product_url or f"https://boardstudy.in/?p={related_product_id}",
                "price": "99",
                "mrp": "349",
            }
    else:
        rel_prod = find_related_product(grade=grade, subject=subject, category=category_name)

    gallery_html = ""
    if uploaded_images:
        gallery_html = build_spectra_gallery_block(
            uploaded_images,
            require_uploaded=require_uploaded_images,
        )

    content = assemble_post_content(
        title=title,
        category=category_name,
        grade=grade,
        subject=subject,
        chapter_num=chapter_num,
        chapter_name=chapter_name,
        gallery_block_html=gallery_html,
        chapter_topics=chapter_topics,
        prev_chapter_title=prev_chapter_title,
        prev_chapter_url=prev_chapter_url,
        next_chapter_title=next_chapter_title,
        next_chapter_url=next_chapter_url,
        custom_formula_html=custom_formula_html,
        related_product=rel_prod,
    )

    excerpt = get_post_excerpt(grade, subject, chapter_num, chapter_name, category_name)

    payload: Dict[str, Any] = {
        "title": title,
        "slug": slug,
        "status": safe_status,
        "categories": [cat_id],
        "excerpt": excerpt,
        "content": content,
        "meta": {
            "rank_math_focus_keyword": title,
            "rank_math_description": excerpt,
            "site-sidebar-layout": "default",
            "ast-site-content-layout": "default",
        },
    }

    if rel_prod:
        payload["meta"]["related_product"] = rel_prod["id"]
        payload["related_product"] = rel_prod["id"]

    if featured_media_id:
        payload["featured_media"] = featured_media_id
    if tags:
        payload["tags"] = tags
    if tag_names:
        payload["tag_names"] = tag_names

    return payload
