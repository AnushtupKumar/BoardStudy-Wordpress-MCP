#!/usr/bin/env python3
"""
BoardStudy General-Purpose Digital Product & Bundle Engine
Handles creation, packaging, and publishing of WooCommerce digital products for any exam, subject, or grade:
  - Scans ANY directory of notes/PDFs (multi-subject folders, single-subject folders, flat PDFs)
  - Generates branded 1050x1050 HD square product covers (zero grid lines, vector stars, dynamic colors)
  - Compiles authentic BoardStudy sales copy & searchable chapter index tables
  - Generates ready-to-import WooCommerce CSV (with virtual/downloadable/sold-individually flags)
  - Packages subject PDF archives into downloadable ZIPs
  - Publishes directly via WooCommerce REST API (/wc/v3/products) when credentials are provided
"""

import os
import sys
import json
import csv
import re
import math
import zipfile
import argparse
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from PIL import Image, ImageDraw, ImageFont, ImageFilter

FONT_BLACK = "/usr/share/fonts/noto/NotoSans-Black.ttf"
FONT_BOLD = "/usr/share/fonts/noto/NotoSans-Bold.ttf"
FONT_MEDIUM = "/usr/share/fonts/noto/NotoSans-Medium.ttf"
FONT_REGULAR = "/usr/share/fonts/noto/NotoSans-Regular.ttf"

# Subject color palettes (Modern high-contrast dark theme)
SUBJECT_PALETTES = {
    "physics": {"accent": (14, 165, 233), "secondary": (59, 130, 246)},       # Sky Cyan & Blue
    "chemistry": {"accent": (168, 85, 247), "secondary": (99, 102, 241)},     # Royal Violet & Indigo
    "mathematics": {"accent": (239, 68, 68), "secondary": (249, 115, 22)},    # Coral Red & Orange
    "maths": {"accent": (239, 68, 68), "secondary": (249, 115, 22)},
    "math": {"accent": (239, 68, 68), "secondary": (249, 115, 22)},
    "biology": {"accent": (16, 185, 129), "secondary": (13, 148, 136)},      # Emerald & Teal
    "science": {"accent": (6, 182, 212), "secondary": (59, 130, 246)},        # Cyan & Blue
    "social science": {"accent": (245, 158, 11), "secondary": (217, 119, 6)},  # Amber & Orange
    "history": {"accent": (217, 119, 6), "secondary": (180, 83, 9)},          # Ochre & Brown
    "geography": {"accent": (20, 184, 166), "secondary": (13, 148, 136)},     # Teal
    "political science": {"accent": (99, 102, 241), "secondary": (79, 70, 229)}, # Indigo
    "economics": {"accent": (16, 185, 129), "secondary": (5, 150, 105)},      # Green
    "english": {"accent": (236, 72, 153), "secondary": (168, 85, 247)},      # Pink & Violet
    "hindi": {"accent": (234, 179, 8), "secondary": (249, 115, 22)},         # Gold & Amber
    "computer science": {"accent": (56, 189, 248), "secondary": (129, 140, 248)}, # Electric Blue
    "mega combo": {"accent": (245, 158, 11), "secondary": (139, 92, 246)},    # Gold Amber & Violet
    "bundle": {"accent": (245, 158, 11), "secondary": (139, 92, 246)},
    "default": {"accent": (99, 102, 241), "secondary": (59, 130, 246)}       # Royal Indigo & Blue
}

def get_font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()

def draw_star(draw: ImageDraw.Draw, cx: float, cy: float, r_outer: float, r_inner: float, fill: tuple):
    """Draws a crisp vector 5-pointed star."""
    points = []
    for i in range(10):
        r = r_outer if i % 2 == 0 else r_inner
        angle = i * math.pi / 5 - math.pi / 2
        x = cx + r * math.cos(angle)
        y = cy + r * math.sin(angle)
        points.append((x, y))
    draw.polygon(points, fill=fill)

def natural_sort_key(s: str):
    """Sort strings with embedded numbers naturally (e.g., Chapter 1, Chapter 2, Chapter 10)."""
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r"(\d+)", s)]

def clean_chapter_title(filename: str) -> str:
    """Strips file extensions and prefixes like '01.', 'Ch-1_', '1 - ' to produce clean readable chapter titles."""
    base = os.path.splitext(filename)[0]
    base = re.sub(r"^(?:ch(?:apter)?[\s\-_]*)?\d+[\.\-_ ]*", "", base, flags=re.IGNORECASE).strip()
    base = base.replace("_", " ").replace("-", " ")
    base = re.sub(r"\s+", " ", base)
    return base.strip()

def resolve_theme(subject: str, is_bundle: bool = False) -> Dict[str, Tuple[int, int, int]]:
    """Resolves accent and secondary colors for any subject name."""
    if is_bundle:
        return SUBJECT_PALETTES["mega combo"]
    clean_sub = subject.lower().strip()
    for key, palette in SUBJECT_PALETTES.items():
        if key in clean_sub:
            return palette
    return SUBJECT_PALETTES["default"]

# -------------------------------------------------------------
# 1. GENERAL CATALOG SCANNER
# -------------------------------------------------------------
def scan_notes_catalog(source_dir: str, default_subject: str = "General") -> Dict[str, List[Dict[str, Any]]]:
    """
    Scans ANY directory of educational PDFs and auto-structures them:
    - If source_dir has subdirectories (e.g. Physics/, Chemistry/), each becomes a subject.
    - If source_dir contains direct PDF files, groups them under folder name or default_subject.
    - If source_dir is a single PDF file, groups it as 1 chapter.
    """
    if not os.path.exists(source_dir):
        raise FileNotFoundError(f"Source directory or file not found: {source_dir}")

    catalog: Dict[str, List[Dict[str, Any]]] = {}

    # Case 1: Single PDF file
    if os.path.isfile(source_dir) and source_dir.endswith(".pdf"):
        fname = os.path.basename(source_dir)
        size_mb = os.path.getsize(source_dir) / (1024 * 1024)
        subj = default_subject
        catalog[subj] = [{
            "index": 1,
            "filename": fname,
            "file_path": os.path.abspath(source_dir),
            "title": clean_chapter_title(fname),
            "size_mb": round(size_mb, 2),
            "size_str": f"{size_mb:.2f} MB"
        }]
        return catalog

    # Inspect subdirectories
    subdirs = [
        d for d in os.listdir(source_dir)
        if os.path.isdir(os.path.join(source_dir, d)) and not d.startswith(".") and d not in {"dist", "__pycache__"}
    ]
    subdirs.sort(key=natural_sort_key)

    # Check for direct PDF files in source_dir
    direct_pdfs = [f for f in os.listdir(source_dir) if f.endswith(".pdf") and not f.startswith(".")]
    direct_pdfs.sort(key=natural_sort_key)

    if subdirs:
        for sname in subdirs:
            sdir = os.path.join(source_dir, sname)
            files = [f for f in os.listdir(sdir) if f.endswith(".pdf") and not f.startswith(".")]
            if not files:
                continue
            files.sort(key=natural_sort_key)
            chapters = []
            for idx, f in enumerate(files, 1):
                fpath = os.path.join(sdir, f)
                size_mb = os.path.getsize(fpath) / (1024 * 1024)
                chapters.append({
                    "index": idx,
                    "filename": f,
                    "file_path": os.path.abspath(fpath),
                    "title": clean_chapter_title(f),
                    "size_mb": round(size_mb, 2),
                    "size_str": f"{size_mb:.2f} MB"
                })
            catalog[sname] = chapters

    # If no subdirs had PDFs but source_dir has PDFs, group them directly
    if not catalog and direct_pdfs:
        folder_subject = os.path.basename(os.path.abspath(source_dir)).replace("_", " ").replace("-", " ")
        subj_name = folder_subject if folder_subject and folder_subject.lower() != "dist" else default_subject
        chapters = []
        for idx, f in enumerate(direct_pdfs, 1):
            fpath = os.path.join(source_dir, f)
            size_mb = os.path.getsize(fpath) / (1024 * 1024)
            chapters.append({
                "index": idx,
                "filename": f,
                "file_path": os.path.abspath(fpath),
                "title": clean_chapter_title(f),
                "size_mb": round(size_mb, 2),
                "size_str": f"{size_mb:.2f} MB"
            })
        catalog[subj_name] = chapters

    return catalog

# Backward compatibility alias
def load_jee_chapters(notes_dir: str) -> Dict[str, List[Dict[str, Any]]]:
    return scan_notes_catalog(notes_dir, default_subject="Physics")

# -------------------------------------------------------------
# 2. GENERAL SQUARE PRODUCT COVER ARTWORK GENERATOR (1050x1050)
# -------------------------------------------------------------
def generate_product_cover(
    product_type: str = "custom",
    output_path: str = "cover.webp",
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    badge: Optional[str] = None,
    subject: Optional[str] = None,
    exam: Optional[str] = None,
    chapters_count: Optional[int] = None,
    features: Optional[List[str]] = None,
    price: Optional[str] = None,
    mrp: Optional[str] = None,
    accent_rgb: Optional[Tuple[int, int, int]] = None,
    secondary_rgb: Optional[Tuple[int, int, int]] = None,
    width: int = 1050,
    height: int = 1050,
    preview_image_path: Optional[str] = None,
    pdf_path: Optional[str] = None,
    backdrop_path: Optional[str] = None,
    supersample: int = 2,
) -> str:
    """
    Renders a 2x-supersampled realistic 3D Hardcover Book / Binder Digital Product Mockup:
    - Optional reusable text-free AI subject backdrop from `assets/backdrops/`
    - Optional REAL PDF preview page embedded on the cover
    - Vector stars & vector padlock (zero emoji tofu!)
    - Dynamic 3D paper block thickness & conversion badges
    """
    tmp_prev_dir = None
    eff_preview = preview_image_path
    if not eff_preview and pdf_path and os.path.exists(pdf_path):
        import tempfile
        from scripts.product_preview import extract_product_previews
        tmp_prev_dir = tempfile.mkdtemp(prefix="bs_cover_prev_")
        picks = extract_product_previews(pdf_path, tmp_prev_dir, count=1, target_width=640, target_height=820, quality=88)
        if picks:
            eff_preview = picks[0]["file_path"]

    orig_w, orig_h = width, height
    ss = max(1, supersample)
    s = float(ss)
    width, height = width * ss, height * ss
    # Pre-canned JEE themes for backwards compatibility
    legacy_themes = {
        "physics": {"title": "JEE PHYSICS", "subtitle": "Complete 36 Chapters Comprehensive Notes", "badge": "JEE MAIN & ADVANCED", "subject": "Physics", "chapters": 36, "price": "₹99", "mrp": "₹349"},
        "chemistry": {"title": "JEE CHEMISTRY", "subtitle": "Complete 27 Chapters Organic, Inorganic & Physical", "badge": "JEE MAIN & ADVANCED", "subject": "Chemistry", "chapters": 27, "price": "₹99", "mrp": "₹349"},
        "mathematics": {"title": "JEE MATHEMATICS", "subtitle": "Complete 24 Chapters Calculus, Algebra & Geometry", "badge": "JEE MAIN & ADVANCED", "subject": "Mathematics", "chapters": 24, "price": "₹99", "mrp": "₹349"},
        "pcm_bundle": {"title": "JEE PCM COMBO", "subtitle": "Complete 87 Chapters Physics + Chemistry + Maths", "badge": "MEGA COMBO BUNDLE", "subject": "mega combo", "chapters": 87, "price": "₹199", "mrp": "₹599"}
    }

    legacy = legacy_themes.get(product_type.lower(), {})

    eff_title = title or legacy.get("title") or (f"{exam.upper() if exam else ''} {subject.upper() if subject else 'STUDY NOTES'}").strip()
    eff_subject = subject or legacy.get("subject") or "general"
    is_bundle = "combo" in eff_title.lower() or "bundle" in eff_title.lower() or "mega" in eff_title.lower() or "combo" in eff_subject.lower()
    
    theme_colors = resolve_theme(eff_subject, is_bundle=is_bundle)
    accent = accent_rgb or theme_colors["accent"]
    secondary = secondary_rgb or theme_colors["secondary"]

    eff_chapters = chapters_count or legacy.get("chapters") or 1
    eff_badge = badge or legacy.get("badge") or ("MEGA COMBO BUNDLE" if is_bundle else (f"{exam.upper()} SYLLABUS" if exam else "BOARDSTUDY PREMIUM"))
    eff_subtitle = subtitle or legacy.get("subtitle") or f"Complete {eff_chapters} Chapters Comprehensive Notes"
    eff_price = price or legacy.get("price") or ("₹199" if is_bundle else "₹99")
    eff_mrp = mrp or legacy.get("mrp") or ("₹599" if is_bundle else "₹349")

    # 1. Base dark studio canvas + optional reusable AI backdrop
    img = Image.new("RGBA", (width, height), (10, 14, 22, 255))
    try:
        from scripts.banner_generator import _composite_backdrop, resolve_backdrop_path
        bg_path = resolve_backdrop_path("bundle" if is_bundle else eff_subject, backdrop_path)
        if bg_path:
            img = _composite_backdrop(img, bg_path, width, height, opacity=0.45)
    except Exception:
        pass

    # 2. Ambient studio spotlight glow
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse([width // 2 - int(350 * s), int(80 * s), width // 2 + int(450 * s), int(780 * s)], fill=(*accent, 52))
    gdraw.ellipse([int(80 * s), height - int(400 * s), int(600 * s), height + int(100 * s)], fill=(*secondary, 36))
    glow = glow.filter(ImageFilter.GaussianBlur(int(130 * s)))
    img = Image.alpha_composite(img, glow)

    # 3. Grounding Studio Floor Drop Shadow
    shadow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow_layer)
    sdraw.ellipse([int(180 * s), int(810 * s), int(880 * s), int(920 * s)], fill=(0, 0, 0, 165))
    sdraw.ellipse([int(240 * s), int(825 * s), int(820 * s), int(875 * s)], fill=(0, 0, 0, 215))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(int(24 * s)))
    img = Image.alpha_composite(img, shadow_layer)

    # 4. Render 3D Book / Binder
    bx, by = int(250 * s), int(150 * s)
    bw, bh = int(540 * s), int(680 * s)
    depth = int(min(54, max(28, int(eff_chapters * 0.55))) * s)

    # 4A. Paper Block (Side Edge & Top Edge - Stacked page texture)
    paper_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(paper_layer)

    right_poly = [
        (bx + bw, by + int(12 * s)),
        (bx + bw + depth, by + int(12 * s) - int(16 * s)),
        (bx + bw + depth, by + bh - int(16 * s)),
        (bx + bw, by + bh)
    ]
    pdraw.polygon(right_poly, fill=(235, 238, 242, 255))

    step = max(2, int(6 * s))
    for ly in range(int(by + 14 * s), int(by + bh - 4 * s), step):
        x1 = bx + bw + 1
        y1 = ly
        x2 = bx + bw + depth - 1
        y2 = ly - int(16 * s)
        col = (203, 213, 225, 255) if ((ly // step) % 2 == 0) else (226, 232, 240, 255)
        pdraw.line([(x1, y1), (x2, y2)], fill=col, width=max(1, int(s)))

    top_poly = [
        (bx + int(18 * s), by),
        (bx + int(18 * s) + depth, by - int(16 * s)),
        (bx + bw + depth, by + int(12 * s) - int(16 * s)),
        (bx + bw, by + int(12 * s))
    ]
    pdraw.polygon(top_poly, fill=(241, 245, 249, 255))
    pdraw.line([(bx + int(18 * s), by), (bx + bw, by + int(12 * s))], fill=(180, 190, 205, 255), width=max(2, int(2 * s)))

    img = Image.alpha_composite(img, paper_layer)

    # 4B. Front Hardcover
    cover_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(cover_layer)

    cdraw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=int(16 * s), fill=(18, 24, 38, 255), outline=(*accent, 130), width=max(2, int(2 * s)))

    cover_glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    cgdraw = ImageDraw.Draw(cover_glow)
    cgdraw.ellipse([bx + bw - int(200 * s), by - int(50 * s), bx + bw + int(200 * s), by + int(350 * s)], fill=(*accent, 45))
    cover_glow = cover_glow.filter(ImageFilter.GaussianBlur(int(50 * s)))
    cover_layer = Image.alpha_composite(cover_layer, cover_glow)
    cdraw = ImageDraw.Draw(cover_layer)

    # Left Spine Highlight & crease
    spine_w = int(18 * s)
    for sx in range(spine_w):
        alpha = int(90 * (1 - sx / max(spine_w, 1)))
        cdraw.line([(bx + sx, by + int(2 * s)), (bx + sx, by + bh - int(2 * s))], fill=(255, 255, 255, alpha), width=1)

    cdraw.line([(bx + int(32 * s), by + int(4 * s)), (bx + int(32 * s), by + bh - int(4 * s))], fill=(10, 14, 22, 180), width=max(2, int(3 * s)))
    cdraw.line([(bx + int(34 * s), by + int(4 * s)), (bx + int(34 * s), by + bh - int(4 * s))], fill=(255, 255, 255, 30), width=1)

    # 4C. Cover Artwork & Typography
    cx_pad = bx + int(56 * s)

    cdraw.text((cx_pad, by + int(42 * s)), "BOARDSTUDY  PUBLICATIONS", fill=(148, 163, 184), font=get_font(FONT_BOLD, int(15 * s)))

    badge_text = eff_badge.upper()
    f_badge = get_font(FONT_BOLD, int(14 * s))
    bb = f_badge.getbbox(badge_text)
    bw_pill = bb[2] - bb[0] + int(24 * s)
    bh_pill = bb[3] - bb[1] + int(12 * s)
    cdraw.rounded_rectangle([cx_pad, by + int(76 * s), cx_pad + bw_pill, by + int(76 * s) + bh_pill], radius=bh_pill // 2, fill=(*accent, 50), outline=accent, width=max(1, int(s)))
    cdraw.text((cx_pad + int(12 * s), by + int(81 * s)), badge_text, fill=(255, 255, 255), font=f_badge)

    title_size = int((46 if len(eff_title) <= 16 else (38 if len(eff_title) <= 22 else 32)) * s)
    cdraw.text((cx_pad, by + int(125 * s)), eff_title, fill=(255, 255, 255), font=get_font(FONT_BLACK, title_size))
    cdraw.text((cx_pad, by + int(185 * s)), "TOPPER'S HANDWRITTEN NOTES", fill=accent, font=get_font(FONT_BOLD, int(20 * s)))
    cdraw.text((cx_pad, by + int(214 * s)), eff_subtitle, fill=(203, 213, 225), font=get_font(FONT_MEDIUM, int(17 * s)))
    cdraw.rectangle([cx_pad, by + int(250 * s), cx_pad + int(60 * s), by + int(254 * s)], fill=accent)

    # 4D. Embedded Snippet Card (or REAL PDF preview page if supplied!)
    card_x = cx_pad
    card_y = by + int(275 * s)
    card_w = bw - int(90 * s)
    card_h = int(240 * s)

    cdraw.rounded_rectangle([card_x + int(3 * s), card_y + int(3 * s), card_x + card_w + int(3 * s), card_y + card_h + int(3 * s)], radius=int(10 * s), fill=(0, 0, 0, 80))
    cdraw.rounded_rectangle([card_x, card_y, card_x + card_w, card_y + card_h], radius=int(10 * s), fill=(248, 250, 252), outline=(226, 232, 240), width=max(1, int(s)))

    if eff_preview and os.path.exists(eff_preview):
        with Image.open(eff_preview) as pim:
            p_rgb = pim.convert("RGB")
            pad_p = int(8 * s)
            iw, ih = card_w - pad_p * 2, card_h - pad_p * 2
            pw_i, ph_i = p_rgb.size
            sr, tr = pw_i / max(ph_i, 1), iw / max(ih, 1)
            if sr > tr:
                nw = int(ph_i * tr)
                p_rgb = p_rgb.crop(((pw_i - nw) // 2, 0, (pw_i + nw) // 2, ph_i))
            else:
                nh = int(pw_i / tr)
                p_rgb = p_rgb.crop((0, int((ph_i - nh) * 0.15), pw_i, int((ph_i - nh) * 0.15) + nh))
            p_rgb = p_rgb.resize((iw, ih), Image.Resampling.LANCZOS)
            mask_c = Image.new("L", (iw, ih), 0)
            ImageDraw.Draw(mask_c).rounded_rectangle([0, 0, iw, ih], radius=int(8 * s), fill=255)
            cover_layer.paste(p_rgb, (card_x + pad_p, card_y + pad_p), mask_c)
            cdraw = ImageDraw.Draw(cover_layer)
        # Compact bottom-left real preview pill
        cdraw.rounded_rectangle([card_x + int(14 * s), card_y + card_h - int(34 * s), card_x + int(162 * s), card_y + card_h - int(10 * s)], radius=int(12 * s), fill=(15, 23, 42, 230))
        cdraw.text((card_x + int(24 * s), card_y + card_h - int(29 * s)), "REAL PAGE PREVIEW", fill=(255, 255, 255), font=get_font(FONT_BOLD, int(11 * s)))
    else:
        cdraw.rectangle([card_x, card_y, card_x + card_w, card_y + int(34 * s)], fill=(*accent, 35))
        draw_star(cdraw, card_x + int(20 * s), card_y + int(17 * s), int(6 * s), int(2.6 * s), accent)
        cdraw.text((card_x + int(32 * s), card_y + int(8 * s)), "CHAPTER SNAPSHOT & DERIVATIONS", fill=(15, 23, 42), font=get_font(FONT_BOLD, int(13 * s)))

        f_snip = get_font(FONT_REGULAR, int(14 * s))
        f_snip_bold = get_font(FONT_BOLD, int(14 * s))

        s_clean = eff_subject.lower()
        if "chem" in s_clean:
            l1 = "• 100% Complete Physical, Organic & Inorganic Syllabus"
            l2 = "• Key Formula: ΔH = ΔU + Δng RT  |  ΔG = ΔH - TΔS"
            l3 = "• Reaction Mechanisms, Electrophilic Shifts & Acidity Order"
            l4 = "• Solved NCERT Numericals & Previous Year Questions"
        elif "math" in s_clean:
            l1 = "• Calculus, Algebra, Coordinate Geometry & Vectors"
            l2 = "• Essential Identity: sin²θ + cos²θ = 1 | ∫ xⁿ dx = xⁿ⁺¹/(n+1)"
            l3 = "• Shortcuts & Memory Tricks for Speed & Accuracy"
            l4 = "• Comprehensive Step-by-Step Graphical Solutions"
        elif "combo" in s_clean or is_bundle:
            l1 = f"• Complete Master Bundle ({eff_chapters} Chapters PDF)"
            l2 = "• All Core Formulas, Theorems & Derivations Verified"
            l3 = "• High-Scoring Toppers' Mindmaps & Shortcuts"
            l4 = "• Instant Download to Email • 6 Months Validity"
        else:
            l1 = "• Core Principles & Derivations rigorously verified"
            l2 = "• Key Formula: E = hν  |  λ = h / p (de Broglie)"
            l3 = "• Shortcut Tricks & Memory Maps for Fast Revision"
            l4 = "• Clean Diagrams, Graphs & Solved PYQs included"

        cdraw.text((card_x + int(16 * s), card_y + int(48 * s)), l1, fill=(51, 65, 85), font=f_snip)
        cdraw.text((card_x + int(16 * s), card_y + int(76 * s)), l2, fill=(15, 23, 42), font=f_snip_bold)
        cdraw.text((card_x + int(16 * s), card_y + int(104 * s)), l3, fill=(51, 65, 85), font=f_snip)
        cdraw.text((card_x + int(16 * s), card_y + int(132 * s)), l4, fill=(51, 65, 85), font=f_snip)

    stamp_x = card_x + card_w - int(95 * s)
    stamp_y = card_y + int(165 * s)
    cdraw.rounded_rectangle([stamp_x, stamp_y, stamp_x + int(82 * s), stamp_y + int(60 * s)], radius=int(6 * s), fill=(255, 255, 255, 225), outline=(220, 38, 38, 220), width=max(2, int(2 * s)))
    cdraw.text((stamp_x + int(14 * s), stamp_y + int(10 * s)), "100%", fill=(220, 38, 38), font=get_font(FONT_BLACK, int(18 * s)))
    cdraw.text((stamp_x + int(9 * s), stamp_y + int(34 * s)), "VERIFIED", fill=(220, 38, 38), font=get_font(FONT_BOLD, int(12 * s)))

    cdraw.text((cx_pad, by + bh - int(95 * s)), "Printable Ultra-HD PDF", fill=(226, 232, 240), font=get_font(FONT_BOLD, int(16 * s)))
    cdraw.text((cx_pad, by + bh - int(65 * s)), f"All {eff_chapters} Chapters Covered", fill=(226, 232, 240), font=get_font(FONT_BOLD, int(16 * s)))
    cdraw.text((cx_pad + int(230 * s), by + bh - int(95 * s)), "Color Highlighted", fill=(226, 232, 240), font=get_font(FONT_BOLD, int(16 * s)))
    cdraw.text((cx_pad + int(230 * s), by + bh - int(65 * s)), "Instant Delivery", fill=(226, 232, 240), font=get_font(FONT_BOLD, int(16 * s)))

    # Diagonal glossy sheen
    sheen = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shdraw = ImageDraw.Draw(sheen)
    sheen_poly = [
        (bx + int(40 * s), by + bh),
        (bx + int(180 * s), by + bh),
        (bx + bw, by + int(120 * s)),
        (bx + bw, by + int(30 * s))
    ]
    shdraw.polygon(sheen_poly, fill=(255, 255, 255, 14))
    cover_layer = Image.alpha_composite(cover_layer, sheen)

    img = Image.alpha_composite(img, cover_layer)

    # 5. Floating Conversion Badges Around Book
    badge_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(badge_layer)

    seal_x, seal_y = int(65 * s), int(75 * s)
    bdraw.rounded_rectangle([seal_x, seal_y, seal_x + int(220 * s), seal_y + int(44 * s)], radius=int(22 * s), fill=(15, 23, 42, 225), outline=(255, 255, 255, 45), width=max(1, int(s)))
    bdraw.text((seal_x + int(18 * s), seal_y + int(11 * s)), "BOARDSTUDY STORE", fill=(255, 255, 255), font=get_font(FONT_BOLD, int(15 * s)))

    tr_x = width - int(320 * s)
    tr_y = int(75 * s)
    bdraw.rounded_rectangle([tr_x, tr_y, tr_x + int(250 * s), tr_y + int(50 * s)], radius=int(25 * s), fill=(15, 23, 42, 235), outline=(251, 191, 36, 130), width=max(1, int(s)))
    for i in range(5):
        draw_star(bdraw, tr_x + int((24 + i * 18) * s), tr_y + int(25 * s), 7 * s, 3 * s, (251, 191, 36))
    bdraw.text((tr_x + int(122 * s), tr_y + int(15 * s)), "4.9  (1.3k+)", fill=(255, 255, 255), font=get_font(FONT_BOLD, int(16 * s)))

    pdf_x = int(70 * s)
    pdf_y = int(480 * s)
    bdraw.rounded_rectangle([pdf_x, pdf_y, pdf_x + int(160 * s), pdf_y + int(140 * s)], radius=int(16 * s), fill=(18, 24, 38, 242), outline=(*accent, 170), width=max(2, int(2 * s)))
    bdraw.rounded_rectangle([pdf_x + int(20 * s), pdf_y + int(18 * s), pdf_x + int(65 * s), pdf_y + int(68 * s)], radius=int(8 * s), fill=(220, 38, 38))
    bdraw.text((pdf_x + int(26 * s), pdf_y + int(30 * s)), "PDF", fill=(255, 255, 255), font=get_font(FONT_BLACK, int(17 * s)))
    bdraw.text((pdf_x + int(20 * s), pdf_y + int(80 * s)), "Instant Download", fill=(255, 255, 255), font=get_font(FONT_BOLD, int(14 * s)))
    bdraw.text((pdf_x + int(20 * s), pdf_y + int(102 * s)), f"{eff_chapters} Chapters File", fill=(148, 163, 184), font=get_font(FONT_REGULAR, int(12 * s)))

    # Bottom Full-Width High-Conversion Price Bar
    bar_h = int(110 * s)
    bar_y = height - bar_h - int(40 * s)
    bar_x = int(65 * s)
    bar_w = width - int(130 * s)

    bdraw.rounded_rectangle([bar_x, bar_y, bar_x + bar_w, bar_y + bar_h], radius=int(20 * s), fill=(15, 23, 42, 245), outline=(51, 65, 85), width=max(2, int(2 * s)))

    bdraw.text((bar_x + int(36 * s), bar_y + int(18 * s)), "SPECIAL OFFER", fill=(148, 163, 184), font=get_font(FONT_BOLD, int(14 * s)))
    f_price = get_font(FONT_BLACK, int(44 * s))
    bdraw.text((bar_x + int(36 * s), bar_y + int(44 * s)), eff_price, fill=(255, 255, 255), font=f_price)

    pw = f_price.getbbox(eff_price)[2] - f_price.getbbox(eff_price)[0]
    mrp_x = bar_x + int(36 * s) + pw + int(18 * s)
    mrp_y = bar_y + int(56 * s)
    f_mrp = get_font(FONT_BOLD, int(24 * s))
    bdraw.text((mrp_x, mrp_y), eff_mrp, fill=(100, 116, 139), font=f_mrp)
    mw = f_mrp.getbbox(eff_mrp)[2] - f_mrp.getbbox(eff_mrp)[0]
    bdraw.line([(mrp_x - int(2 * s), mrp_y + int(14 * s)), (mrp_x + mw + int(2 * s), mrp_y + int(14 * s))], fill=(239, 68, 68), width=max(2, int(2 * s)))

    try:
        p_val = int(re.sub(r"[^\d]", "", eff_price))
        m_val = int(re.sub(r"[^\d]", "", eff_mrp))
        pct = int(round((1 - p_val / m_val) * 100)) if m_val > 0 else 70
    except Exception:
        pct = 70

    save_x = mrp_x + mw + int(16 * s)
    bdraw.rounded_rectangle([save_x, bar_y + int(54 * s), save_x + int(92 * s), bar_y + int(82 * s)], radius=int(6 * s), fill=(22, 101, 52))
    bdraw.text((save_x + int(10 * s), bar_y + int(60 * s)), f"SAVE {pct}%", fill=(187, 247, 208), font=get_font(FONT_BOLD, int(13 * s)))

    # Vector padlock icon (zero emoji tofu!)
    lx = bar_x + bar_w - int(378 * s)
    ly = bar_y + int(31 * s)
    bdraw.arc([lx + int(3 * s), ly - int(2 * s), lx + int(15 * s), ly + int(12 * s)], start=180, end=0, fill=(52, 211, 153), width=max(2, int(2 * s)))
    bdraw.rounded_rectangle([lx, ly + int(6 * s), lx + int(18 * s), ly + int(19 * s)], radius=int(3 * s), fill=(52, 211, 153))

    bdraw.text((lx + int(26 * s), bar_y + int(30 * s)), "Secure Checkout • Lifetime Access", fill=(226, 232, 240), font=get_font(FONT_BOLD, int(17 * s)))
    bdraw.text((lx, bar_y + int(58 * s)), "Direct Download link sent to Email instantly", fill=(148, 163, 184), font=get_font(FONT_REGULAR, int(15 * s)))

    img = Image.alpha_composite(img, badge_layer)
    final = img.convert("RGB")
    if ss > 1:
        final = final.resize((orig_w, orig_h), Image.Resampling.LANCZOS)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    if output_path.lower().endswith(".webp"):
        final.save(output_path, "WEBP", quality=88, method=6)
    else:
        final.save(output_path, "PNG", optimize=True)

    if tmp_prev_dir and os.path.isdir(tmp_prev_dir):
        import shutil
        shutil.rmtree(tmp_prev_dir, ignore_errors=True)

    print(f"✓ Generated 3D product cover ({ss}x SS): {output_path} ({orig_w}x{orig_h})")
    return output_path

# -------------------------------------------------------------
# 3. GENERAL COPYWRITING & HTML TABLE BUILDER
# -------------------------------------------------------------
def build_short_description(subject_name: str, exam_name: str, total_chapters: int) -> str:
    """Generates authentic BoardStudy short description bullets for any subject/exam."""
    return (
        "<ul>\n"
        "<li><strong>Instant PDF delivery.</strong></li>\n"
        "<li><strong>Revise full subject within a few hours.</strong></li>\n"
        f"<li><strong>Designed for Top Rank in {exam_name}.</strong></li>\n"
        f"<li>Comprehensive handwritten notes covering all <strong>{total_chapters} chapters</strong> with toppers' shortcut tricks.</li>\n"
        "<li>All necessary <strong>formulas, derivations, and diagrams included</strong>.</li>\n"
        "<li>Trusted by <strong>1300+ students</strong>.</li>\n"
        "</ul>"
    )

def _bundle_acronym(subjects: List[str], exam_name: str) -> str:
    lower_s = {s.lower() for s in subjects}
    has_p = any("phy" in s for s in lower_s)
    has_c = any("chem" in s for s in lower_s)
    has_m = any("math" in s for s in lower_s)
    has_b = any("bio" in s for s in lower_s)
    if has_p and has_c and has_m and has_b:
        return "PCMB"
    if has_p and has_c and has_m:
        return "PCM"
    if has_p and has_c and has_b:
        return "PCB"
    if "jee" in exam_name.lower():
        return "PCM"
    if "neet" in exam_name.lower():
        return "PCB"
    return "Combo"


def build_long_description(
    product_name: str,
    exam_name: str,
    grade: str,
    chapters_dict: Dict[str, List[Dict[str, Any]]],
    focus_keyword: Optional[str] = None
) -> str:
    """Generates rich, 650+ word SEO-optimized HTML description tailored to exam type (JEE / NEET / CBSE / Board)."""
    total_chapters = sum(len(c) for c in chapters_dict.values())
    total_mb = sum(sum(item["size_mb"] for item in c) for c in chapters_dict.values())

    exam_lower = exam_name.lower()
    is_jee = "jee" in exam_lower
    is_neet = "neet" in exam_lower

    if is_jee:
        prep_label = "engineering entrance preparation"
        author_label = "top AIR rankers and experienced IITian mentors"
        curriculum_label = f"NTA {exam_name} curriculum"
        faq1_q = f"Are these notes suitable for both {exam_name} Main and Advanced?"
        faq1_a = (
            f"Yes. The foundational theory covers {exam_name} Main requirements thoroughly, while advanced derivations, "
            f"shortcut techniques, and multi-concept examples cater specifically to the depth needed for Advanced."
        )
    elif is_neet:
        prep_label = "medical entrance preparation"
        author_label = "top NEET rankers and experienced subject matter experts"
        curriculum_label = f"latest NTA {exam_name} NCERT-based syllabus"
        faq1_q = f"Are these notes strictly aligned with the latest {exam_name} NCERT syllabus?"
        faq1_a = (
            f"Yes. Every chapter maps directly to NCERT lines, diagrams, and high-yield PYQ concepts frequently asked "
            f"in {exam_name} examinations."
        )
    else:
        prep_label = f"{grade} {exam_name} board exam preparation"
        author_label = "BoardStudy subject matter experts and experienced teachers"
        curriculum_label = f"latest {exam_name} NCERT curriculum"
        faq1_q = f"Are these notes updated for the latest {exam_name} {grade} syllabus?"
        faq1_a = (
            f"Yes. All chapters follow the latest {exam_name} NCERT syllabus with clear definitions, diagrams, "
            f"derivations, and exam-focused revision sheets."
        )

    # Standardize focus keyword for Rank Math
    if focus_keyword:
        kw = focus_keyword
    elif len(chapters_dict) > 1:
        kw = f"{exam_lower} {_bundle_acronym(list(chapters_dict.keys()), exam_name).lower()} notes"
    else:
        kw = f"{exam_lower} {list(chapters_dict.keys())[0].lower()} notes"
    clean_kw = kw.title()

    html = []
    html.append(f"<h2>{clean_kw} – Complete {grade} Handwritten Study Material</h2>")
    html.append(
        f"<p>Ace your {prep_label} with comprehensive <strong>{clean_kw}</strong> "
        f"prepared by {author_label}. Condensing the entire {grade} syllabus across all "
        f"{total_chapters} chapters ({total_mb:.1f} MB) into concise, high-yield, and formula-packed study sheets, "
        f"these notes are structured to improve your recall speed and exam accuracy in {exam_name}.</p>"
    )

    html.append(f"<h3>Why Choose BoardStudy {clean_kw}?</h3>")
    html.append(
        f"<p>{clean_kw} eliminate the clutter of bulky textbooks by providing focused revision "
        f"material designed specifically for high-scoring students:</p>"
    )
    html.append("<ul>")
    html.append(f"<li><strong>Complete {total_chapters}-Chapter Syllabus Coverage:</strong> Aligned with the {curriculum_label}, leaving zero conceptual gaps.</li>")
    html.append("<li><strong>Shortcuts & Mnemonics:</strong> Master quick revision methods, memory tricks, and structured problem-solving steps.</li>")
    html.append("<li><strong>Formulas, Derivations & Key Concepts:</strong> Every important law, theorem, diagram, and reaction roadmap clearly laid out.</li>")
    html.append("<li><strong>Instant High-Speed Download:</strong> Immediate access in high-resolution, print-ready PDF format for phone, tablet, and PC.</li>")
    html.append("</ul>")

    html.append("<h3>Topper Study Strategy: How to Revise with These Notes</h3>")
    html.append(f"<p>To extract maximum value from your <strong>{clean_kw}</strong> during revision cycles:</p>")
    html.append("<ol>")
    html.append("<li><strong>Active Recall:</strong> Spend 15 minutes before solving practice tests reviewing boxed formulas, key definitions, and diagrams.</li>")
    html.append("<li><strong>Step-by-Step Practice:</strong> Work through solved examples carefully to understand the underlying reasoning before memorizing results.</li>")
    html.append("<li><strong>Error Log Integration:</strong> Keep these notes beside you while analyzing practice papers to quickly revise weak topics.</li>")
    html.append("</ol>")

    html.append("<h3>Frequently Asked Questions (FAQs)</h3>")
    html.append(f"<p><strong>Q1: {faq1_q}</strong><br>")
    html.append(f"{faq1_a}</p>")
    html.append("<p><strong>Q2: How do I access my files after purchasing?</strong><br>")
    html.append("Upon completing secure checkout, your digital download link is activated immediately on your order confirmation page and also delivered straight to your registered email address.</p>")
    html.append("<p><strong>Q3: Can I print these notes for paper revision?</strong><br>")
    html.append("Absolutely. All PDF files are rendered in high-resolution, standard A4 format with clean margins, making them fully optimized for printing or spiral binding.</p>")
    html.append("<p><strong>Q4: How long is my download link valid?</strong><br>")
    html.append("Your download link remains valid for <strong>6 months (180 days)</strong> with up to 35 downloads, ensuring you can redownload your material across multiple devices anytime.</p>")

    # Chapter Tables by Subject
    for subj, chs in chapters_dict.items():
        html.append(f"<h3>{subj} Syllabus & Chapter Index ({len(chs)} Chapters)</h3>")
        html.append("<table class='shop_attributes' style='width: 100%; border-collapse: collapse; margin-bottom: 25px;'>")
        html.append("<thead><tr style='background: #f1f5f9; text-align: left;'><th style='padding: 10px; border: 1px solid #cbd5e1;'>#</th><th style='padding: 10px; border: 1px solid #cbd5e1;'>Chapter Name</th><th style='padding: 10px; border: 1px solid #cbd5e1;'>File Size</th></tr></thead>")
        html.append("<tbody>")
        for c in chs:
            html.append(f"<tr><td style='padding: 8px 10px; border: 1px solid #e2e8f0;'>{c['index']}</td><td style='padding: 8px 10px; border: 1px solid #e2e8f0;'><strong>{c['title']}</strong></td><td style='padding: 8px 10px; border: 1px solid #e2e8f0;'>{c['size_str']}</td></tr>")
        html.append("</tbody></table>")

    html.append("<hr>")
    html.append("<p><em>Note: This is a digital downloadable product. Upon successful checkout, your download link will be activated instantly on your order page and delivered to your registered email address.</em></p>")
    return "\n".join(html)

# ACF Field Key Hashes for boardstudy.in
ACF_DEMO_KEYS = {
    "product_demo_link_1": "field_677e8adb03a0c",
    "product_demo_link_2": "field_677ea45ec46cf",
    "product_demo_link_3": "field_677ea467c4f3f"
}

ACF_VARIATION_KEYS = {
    "related_product_1": "field_674b384b934bf",
    "related_product_2": "field_674b3885934c0",
    "related_product_3": "field_674b38a0934c1",
    "related_product_4": "field_674b3b8c52caa",
    "related_product_5": "field_674b3b9152cab"
}

# -------------------------------------------------------------
# 4. PRODUCT CATALOG SPEC BUILDER
# -------------------------------------------------------------
def build_product_catalog_spec(
    catalog: Dict[str, List[Dict[str, Any]]],
    exam: str = "JEE",
    grade: str = "Class 11 & 12",
    base_site_url: str = "https://boardstudy.in",
    single_price: int = 99,
    single_mrp: int = 349,
    bundle_price: int = 199,
    bundle_mrp: int = 599,
    category_id: int = 1278
) -> List[Dict[str, Any]]:
    """
    Builds the complete product specifications list for ANY catalog:
    - If multiple subjects: creates a Mega Bundle + individual subject products
    - Generates downloadable configurations (download_limit, download_expiry, downloads)
    - Auto-generates Product Demo custom fields (ACF) with field hashes
    - Auto-interlinks sibling products with custom Product Variation switchers (ACF buttons)
    - Auto-generates Rank Math SEO metadata
    """
    products = []
    clean_exam = exam.strip()
    exam_slug = re.sub(r"[^a-zA-Z0-9]+", "-", clean_exam).upper().strip("-")

    total_all_chapters = sum(len(c) for c in catalog.values())

    # Slug mapping for interlinking variation buttons
    acronym = _bundle_acronym(list(catalog.keys()), clean_exam)
    slug_map = {}
    if len(catalog) > 1:
        bundle_slug = f"{exam_slug.lower()}-bundle-all-{total_all_chapters}-chapters"
        bundle_lbl = f"Complete {acronym}" if acronym != "Combo" else "Mega Bundle"
        slug_map["bundle"] = (bundle_slug, f"{base_site_url}/download/{bundle_slug}/", bundle_lbl)

    for subj, chs in catalog.items():
        subj_slug = re.sub(r"[^a-zA-Z0-9]+", "-", subj).upper().strip("-")
        prod_slug = f"{exam_slug.lower()}-{subj_slug.lower()}-notes-{len(chs)}-chapters"
        slug_map[subj] = (prod_slug, f"{base_site_url}/download/{prod_slug}/", subj[:4].capitalize())

    # 1. Master Combo Bundle (if more than 1 subject)
    if len(catalog) > 1:
        subjects_str = " + ".join(catalog.keys())
        bundle_sku = f"{exam_slug}-BUNDLE-{total_all_chapters}"
        bundle_slug, bundle_url, bundle_label = slug_map["bundle"]
        
        # Build variation buttons for bundle: [Complete PCM] [Physics] [Chemistry] [Mathematics]
        var_buttons = []
        var_buttons.append({"title": bundle_label, "url": bundle_url, "target": ""})
        for sname, (s_slug, s_url, s_lbl) in slug_map.items():
            if sname != "bundle":
                var_buttons.append({"title": sname, "url": s_url, "target": ""})

        # Demo links for bundle (FREE sample demos belong in PUBLIC uploads / FileBird, NOT woocommerce_uploads!)
        demo_links = []
        for sname in list(catalog.keys())[:3]:
            sname_slug = re.sub(r"[^a-zA-Z0-9]+", "_", sname.lower()).strip("_")
            demo_links.append({
                "title": f"{sname} Demo",
                "url": f"{base_site_url}/wp-content/uploads/demos/sample_{sname_slug}.pdf",
                "target": ""
            })

        # Rank Math SEO Meta
        seo_keyword = f"{clean_exam.lower()} {acronym.lower()} notes"
        seo_title = f"{clean_exam} {acronym} Notes Mega Bundle PDF - Complete {total_all_chapters} Chapters"
        seo_desc = f"Download {clean_exam} {acronym} Notes Mega Bundle PDF covering all {total_all_chapters} chapters of {subjects_str} with formulas, derivations and shortcuts."

        meta_list = []
        for i, demo in enumerate(demo_links, 1):
            meta_list.append({"key": f"product_demo_link_{i}", "value": demo})
            meta_list.append({"key": f"_product_demo_link_{i}", "value": ACF_DEMO_KEYS[f"product_demo_link_{i}"]})

        for i, btn in enumerate(var_buttons[:5], 1):
            meta_list.append({"key": f"related_product_{i}", "value": btn})
            meta_list.append({"key": f"_related_product_{i}", "value": ACF_VARIATION_KEYS[f"related_product_{i}"]})

        meta_list.extend([
            {"key": "rank_math_title", "value": f"{seo_title} - BoardStudy"},
            {"key": "rank_math_description", "value": seo_desc},
            {"key": "rank_math_focus_keyword", "value": seo_keyword},
            {"key": "rank_math_robots", "value": ["index"]},
            {"key": "rank_math_primary_product_cat", "value": str(category_id)},
            {"key": "rank_math_primary_product_brand", "value": "0"},
            {"key": "site-sidebar-layout", "value": "default"},
            {"key": "ast-site-content-layout", "value": "default"},
            {"key": "site-content-style", "value": "default"},
            {"key": "site-sidebar-style", "value": "default"}
        ])

        products.append({
            "sku": bundle_sku,
            "slug": bundle_slug,
            "name": f"{clean_exam} Topper Handwritten Notes – Complete {subjects_str} Mega Bundle ({total_all_chapters} Chapters PDF)",
            "short_desc": build_short_description(subjects_str, clean_exam, total_all_chapters),
            "long_desc": build_long_description(f"{clean_exam} Topper Handwritten Notes (Mega Bundle)", clean_exam, grade, catalog, focus_keyword=seo_keyword),
            "regular_price": bundle_mrp,
            "sale_price": bundle_price,
            "categories": f"{clean_exam} Notes, Notes Bundles",
            "tags": f"{exam_slug.lower()}, topper-notes, mega-bundle, handwritten-notes-pdf",
            "featured": 1,
            "subject": "mega combo",
            "exam": clean_exam,
            "chapters_count": total_all_chapters,
            "image_filename": f"{bundle_slug}-cover.webp",
            "image_url": f"{base_site_url}/wp-content/uploads/products/{bundle_slug}-cover.webp",
            "download_name": f"{clean_exam} Complete Mega Bundle ({total_all_chapters} Chapters PDF)",
            "download_filename": f"{clean_exam}_Topper_Notes_Complete_Bundle_{total_all_chapters}_Chapters.zip",
            "download_url": f"{base_site_url}/wp-content/uploads/woocommerce_uploads/{clean_exam}_Topper_Notes_Complete_Bundle_{total_all_chapters}_Chapters.zip",
            "download_limit": 35,
            "download_expiry": 180,
            "meta_data": meta_list,
            "chapters_dict": catalog
        })

    # 2. Individual Subject Products
    for subj, chs in catalog.items():
        subj_slug = re.sub(r"[^a-zA-Z0-9]+", "-", subj).upper().strip("-")
        prod_slug, prod_url, prod_lbl = slug_map[subj]
        sku = f"{exam_slug}-{subj_slug}-{len(chs)}"

        # Variation Switcher Buttons: [Self] [Self + Sibling] [Complete PCM]
        var_buttons = []
        var_buttons.append({"title": prod_lbl, "url": prod_url, "target": ""})
        
        siblings = [s for s in catalog.keys() if s != subj]
        for sib in siblings[:2]:
            bundle_url = slug_map.get("bundle", ("", prod_url, ""))[1]
            var_buttons.append({"title": f"{prod_lbl} + {sib[:4].capitalize()}", "url": bundle_url, "target": ""})

        if "bundle" in slug_map:
            var_buttons.append({"title": slug_map["bundle"][2], "url": slug_map["bundle"][1], "target": ""})

        # Demo link for single subject (FREE sample demo goes in PUBLIC uploads / FileBird)
        subj_file_slug = re.sub(r"[^a-zA-Z0-9]+", "_", subj.lower()).strip("_")
        demo_links = [
            {
                "title": f"{subj} Demo Chapter",
                "url": f"{base_site_url}/wp-content/uploads/demos/sample_{subj_file_slug}.pdf",
                "target": ""
            }
        ]

        seo_keyword = f"{clean_exam.lower()} {subj.lower()} notes"
        seo_title = f"{clean_exam} {subj} Notes PDF - {grade} Topper Notes"
        seo_desc = f"Download {clean_exam} {subj} Notes PDF for {grade}. Complete {len(chs)} chapters covering full syllabus with verified formulas, derivations and shortcuts."

        meta_list = []
        for i, demo in enumerate(demo_links, 1):
            meta_list.append({"key": f"product_demo_link_{i}", "value": demo})
            meta_list.append({"key": f"_product_demo_link_{i}", "value": ACF_DEMO_KEYS[f"product_demo_link_{i}"]})

        for i, btn in enumerate(var_buttons[:5], 1):
            meta_list.append({"key": f"related_product_{i}", "value": btn})
            meta_list.append({"key": f"_related_product_{i}", "value": ACF_VARIATION_KEYS[f"related_product_{i}"]})

        meta_list.extend([
            {"key": "rank_math_title", "value": f"{seo_title} - BoardStudy"},
            {"key": "rank_math_description", "value": seo_desc},
            {"key": "rank_math_focus_keyword", "value": seo_keyword},
            {"key": "rank_math_robots", "value": ["index"]},
            {"key": "rank_math_primary_product_cat", "value": str(category_id)},
            {"key": "rank_math_primary_product_brand", "value": "0"},
            {"key": "site-sidebar-layout", "value": "default"},
            {"key": "ast-site-content-layout", "value": "default"},
            {"key": "site-content-style", "value": "default"},
            {"key": "site-sidebar-style", "value": "default"}
        ])

        products.append({
            "sku": sku,
            "slug": prod_slug,
            "name": f"{clean_exam} {subj} Topper Handwritten Notes ({len(chs)} Chapters PDF)",
            "short_desc": build_short_description(subj, clean_exam, len(chs)),
            "long_desc": build_long_description(f"{clean_exam} {subj} Topper Handwritten Notes", clean_exam, grade, {subj: chs}, focus_keyword=seo_keyword),
            "regular_price": single_mrp,
            "sale_price": single_price,
            "categories": f"{clean_exam} Notes, {subj} Notes",
            "tags": f"{exam_slug.lower()}-{subj_slug.lower()}, {subj_slug.lower()}-notes, topper-notes, handwritten-notes-pdf",
            "featured": 1 if len(catalog) == 1 else 0,
            "subject": subj,
            "exam": clean_exam,
            "chapters_count": len(chs),
            "image_filename": f"{prod_slug}-cover.webp",
            "image_url": f"{base_site_url}/wp-content/uploads/products/{prod_slug}-cover.webp",
            "download_name": f"{clean_exam} {subj} Topper Notes ({len(chs)} Chapters PDF)",
            "download_filename": f"{clean_exam}_{subj}_Topper_Notes_{len(chs)}_Chapters.zip",
            "download_url": f"{base_site_url}/wp-content/uploads/woocommerce_uploads/{clean_exam}_{subj}_Topper_Notes_{len(chs)}_Chapters.zip",
            "download_limit": 35,
            "download_expiry": 180,
            "meta_data": meta_list,
            "chapters_dict": {subj: chs}
        })

    return products

# -------------------------------------------------------------
# 5. GENERAL WOOCOMMERCE IMPORT CSV GENERATOR
# -------------------------------------------------------------
def generate_woocommerce_csv(
    products: List[Dict[str, Any]],
    output_csv_path: str = "woocommerce_products.csv"
) -> str:
    """Generates standard WooCommerce Product Import CSV for any list of product specs."""
    fieldnames = [
        "Type", "SKU", "Name", "Published", "Is featured?", "Visibility in catalog",
        "Short description", "Description", "Tax status", "In stock?", "Sold individually?",
        "Virtual", "Downloadable", "Regular price", "Sale price", "Categories", "Tags",
        "Images", "Download limit", "Download expiry days", "Download 1 name", "Download 1 URL"
    ]

    os.makedirs(os.path.dirname(os.path.abspath(output_csv_path)), exist_ok=True)
    with open(output_csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for p in products:
            writer.writerow({
                "Type": "simple",
                "SKU": p["sku"],
                "Name": p["name"],
                "Published": 1,
                "Is featured?": p["featured"],
                "Visibility in catalog": "visible",
                "Short description": p["short_desc"],
                "Description": p["long_desc"],
                "Tax status": "taxable",
                "In stock?": 1,
                "Sold individually?": 1,
                "Virtual": 1,
                "Downloadable": 1,
                "Regular price": p["regular_price"],
                "Sale price": p["sale_price"],
                "Categories": p["categories"],
                "Tags": p["tags"],
                "Images": p["image_url"],
                "Download limit": p.get("download_limit", 35),
                "Download expiry days": p.get("download_expiry", 180),
                "Download 1 name": p["download_name"],
                "Download 1 URL": p["download_url"]
            })

    print(f"✓ Saved WooCommerce Product Import CSV ({len(products)} products): {output_csv_path}")
    return output_csv_path

# -------------------------------------------------------------
# 6. GENERAL DOWNLOADABLE ZIP ARCHIVE PACKAGER
# -------------------------------------------------------------
def package_product_zips(
    catalog: Dict[str, List[Dict[str, Any]]],
    exam: str = "Exam",
    output_dir: str = "dist/downloads"
) -> List[str]:
    """Packages all subject PDFs and master bundle into clean zip files."""
    os.makedirs(output_dir, exist_ok=True)
    all_files = []
    generated_zips = []

    clean_exam = re.sub(r"[^a-zA-Z0-9]+", "_", exam).strip("_")

    for subj, chs in catalog.items():
        clean_subj = re.sub(r"[^a-zA-Z0-9]+", "_", subj).strip("_")
        zip_name = f"{clean_exam}_{clean_subj}_Topper_Notes_{len(chs)}_Chapters.zip"
        zip_path = os.path.join(output_dir, zip_name)
        print(f"[*] Packaging {zip_name} ({len(chs)} files) ... ", end="", flush=True)

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for c in chs:
                zf.write(c["file_path"], arcname=os.path.join(subj, c["filename"]))
                all_files.append((subj, c["filename"], c["file_path"]))
        
        size_mb = os.path.getsize(zip_path) / (1024 * 1024)
        print(f"✓ Done ({size_mb:.1f} MB)")
        generated_zips.append(zip_path)

    # If multiple subjects, create Complete Combo Zip
    if len(catalog) > 1:
        bundle_name = f"{clean_exam}_Topper_Notes_Complete_Bundle_{len(all_files)}_Chapters.zip"
        bundle_path = os.path.join(output_dir, bundle_name)
        print(f"[*] Packaging Complete Mega Combo {bundle_name} ({len(all_files)} files) ... ", end="", flush=True)

        with zipfile.ZipFile(bundle_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for subj, fname, fpath in all_files:
                zf.write(fpath, arcname=os.path.join(subj, fname))

        size_mb = os.path.getsize(bundle_path) / (1024 * 1024)
        print(f"✓ Done ({size_mb:.1f} MB)")
        generated_zips.append(bundle_path)

    return generated_zips

# Backward compatibility alias
def package_subject_zips(catalog: Dict[str, List[Dict[str, Any]]], output_dir: str = "dist/downloads"):
    return package_product_zips(catalog, exam="JEE", output_dir=output_dir)

# -------------------------------------------------------------
# 7. GENERAL DIRECT WOOCOMMERCE REST API PUBLISHER
# -------------------------------------------------------------
def publish_products_via_api(
    products: List[Dict[str, Any]],
    site_url: str = "https://boardstudy.in",
    consumer_key: Optional[str] = None,
    consumer_secret: Optional[str] = None,
    username: Optional[str] = None,
    app_password: Optional[str] = None,
    skip_downloads: bool = False
) -> bool:
    """
    Publishes products directly to WooCommerce REST API (/wc/v3/products).
    Uses shared wp_client (scoped IPv6, retries, canonical env vars).
    """
    from scripts.wp_client import (
        build_basic_auth_header,
        get_site_url,
        get_wc_credentials,
        get_wp_credentials,
        http_json,
    )

    base_url = get_site_url(site_url)
    endpoint = f"{base_url}/wp-json/wc/v3/products"

    ck, cs = get_wc_credentials(consumer_key, consumer_secret)
    user, pwd = get_wp_credentials(username, app_password)

    if ck and cs:
        headers = {"Authorization": build_basic_auth_header(ck, cs)}
    elif user and pwd:
        headers = {"Authorization": build_basic_auth_header(user, pwd)}
    else:
        print("✗ Error: Direct API publishing requires either (--ck and --cs) or (--user and --password).")
        return False

    success_count = 0
    for p in products:
        payload = {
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
        }
        if p.get("download_url") and not skip_downloads:
            payload["downloads"] = [
                {
                    "name": p.get("download_name", p["name"]),
                    "file": p["download_url"]
                }
            ]
        else:
            payload["downloads"] = []
        if p.get("image_url"):
            payload["images"] = [
                {
                    "src": p["image_url"],
                    "name": p["name"],
                    "alt": f"{p['name']} Cover"
                }
            ]
        if p.get("meta_data"):
            payload["meta_data"] = p["meta_data"]

        print(f"[*] Publishing product: {p['name']} ... ", end="", flush=True)
        try:
            data, _ = http_json(endpoint, method="POST", payload=payload, headers=headers, timeout=30)
            print(f"✓ Success (ID: {data.get('id')}) -> {data.get('permalink')}")
            success_count += 1
        except Exception as e:
            print(f"✗ Failed: {e}")

    print(f"\n✓ Published {success_count}/{len(products)} products to {base_url}.")
    return success_count > 0


def sync_products_catalog(
    output_path: Optional[str] = None,
    site_url: Optional[str] = None,
    consumer_key: Optional[str] = None,
    consumer_secret: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fetches live WooCommerce products and updates data/products.json cache."""
    from scripts.wp_client import (
        build_basic_auth_header,
        get_site_url,
        get_wc_credentials,
        get_wp_credentials,
        http_json,
    )

    ck, cs = get_wc_credentials(consumer_key, consumer_secret)
    user, pwd = get_wp_credentials()
    if ck and cs:
        headers = {"Authorization": build_basic_auth_header(ck, cs)}
    elif user and pwd:
        headers = {"Authorization": build_basic_auth_header(user, pwd)}
    else:
        raise RuntimeError("Syncing products requires WC_CK/WC_CS or WP_USER/WP_APP_PASSWORD.")

    base_url = get_site_url(site_url)
    raw_products, _ = http_json(
        f"{base_url}/wp-json/wc/v3/products",
        params={"per_page": 100, "status": "publish"},
        headers=headers,
        timeout=30,
    )

    if output_path is None:
        output_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data",
            "products.json",
        )

    existing: Dict[int, Dict[str, Any]] = {}
    if os.path.exists(output_path):
        try:
            with open(output_path, "r", encoding="utf-8") as f:
                for item in json.load(f):
                    existing[int(item["id"])] = item
        except Exception:
            pass

    synced: List[Dict[str, Any]] = []
    for p in raw_products if isinstance(raw_products, list) else []:
        pid = int(p.get("id", 0))
        if not pid:
            continue
        prev = existing.get(pid, {})
        name = p.get("name", prev.get("title", ""))
        lower_name = name.lower()
        subjects = prev.get("subjects") or [
            s for s in ("social science", "physics", "chemistry", "mathematics", "maths", "biology", "science")
            if s in lower_name
        ]
        grades = prev.get("grades") or [
            g for g in ("class 9", "class 10", "class 11", "class 12", "jee", "neet")
            if g in lower_name
        ]
        entry = {
            "id": pid,
            "title": name,
            "url": p.get("permalink", prev.get("url", "")),
            "price": str(p.get("sale_price") or p.get("price") or prev.get("price", "")),
            "mrp": str(p.get("regular_price") or prev.get("mrp", "")),
            "subjects": subjects,
            "grades": grades,
        }
        if prev.get("exact_grade"):
            entry["exact_grade"] = True
        if prev.get("exam_only"):
            entry["exam_only"] = prev["exam_only"]
        synced.append(entry)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(synced, f, indent=2, ensure_ascii=False)
    return synced

# -------------------------------------------------------------
# 8. MASTER PIPELINE BUILDER
# -------------------------------------------------------------
def build_all_products(
    source_dir: str,
    exam: str = "JEE",
    grade: str = "Class 11 & 12",
    output_dir: str = "dist/products",
    base_site_url: str = "https://boardstudy.in",
    single_price: int = 99,
    single_mrp: int = 349,
    bundle_price: int = 199,
    bundle_mrp: int = 599,
    skip_zips: bool = False
) -> Dict[str, Any]:
    """Runs the complete end-to-end product generation pipeline for any directory."""
    print(f"=== BoardStudy Product Build Pipeline ===")
    print(f"Source Directory: {source_dir}")
    print(f"Exam: {exam} | Grade: {grade}")
    print(f"Output Directory: {output_dir}\n")

    # Step 1: Scan Catalog
    catalog = scan_notes_catalog(source_dir)
    total_chapters = sum(len(c) for c in catalog.values())
    print(f"✓ Detected {len(catalog)} subject(s) with {total_chapters} total chapter PDF(s).")
    for s, chs in catalog.items():
        size_sum = sum(item['size_mb'] for item in chs)
        print(f"  • {s}: {len(chs)} chapters ({size_sum:.1f} MB)")

    # Step 2: Build Product Specs
    products = build_product_catalog_spec(
        catalog=catalog,
        exam=exam,
        grade=grade,
        base_site_url=base_site_url,
        single_price=single_price,
        single_mrp=single_mrp,
        bundle_price=bundle_price,
        bundle_mrp=bundle_mrp
    )
    print(f"\n✓ Generated {len(products)} product specification(s).")

    # Step 3: Generate 1050x1050 Square Covers
    covers_dir = os.path.join(output_dir, "covers")
    os.makedirs(covers_dir, exist_ok=True)
    print("\n--- [1/3] Generating 1050x1050 Square Product Covers ---")
    for p in products:
        cpath = os.path.join(covers_dir, p["image_filename"])
        generate_product_cover(
            output_path=cpath,
            title=f"{p['exam'].upper()} {p['subject'].upper()}" if p['subject'] != "mega combo" else f"{p['exam'].upper()} ALL PCM COMBO",
            subtitle=f"Complete {p['chapters_count']} Chapters Comprehensive Notes",
            badge="MEGA COMBO BUNDLE" if p['subject'] == "mega combo" else f"{p['exam'].upper()} SYLLABUS",
            subject=p["subject"],
            exam=p["exam"],
            chapters_count=p["chapters_count"],
            price=f"₹{p['sale_price']}",
            mrp=f"₹{p['regular_price']}"
        )

    # Step 4: Generate WooCommerce CSV
    print("\n--- [2/3] Generating WooCommerce Product CSV ---")
    csv_path = os.path.join(output_dir, "woocommerce_products.csv")
    generate_woocommerce_csv(products, csv_path)

    # Step 5: Packaging ZIPs
    zips = []
    if not skip_zips:
        print("\n--- [3/3] Packaging Downloadable ZIP Archives ---")
        zips = package_product_zips(catalog, exam=exam, output_dir=os.path.join(output_dir, "downloads"))
    else:
        print("\n--- [3/3] Skipped ZIP packaging (--skip-zips) ---")

    print(f"\n✓ All product assets built successfully in: {output_dir}")
    return {"catalog": catalog, "products": products, "csv_path": csv_path, "zips": zips}

def main():
    parser = argparse.ArgumentParser(description="BoardStudy General-Purpose Digital Product Engine")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. Scan Catalog
    p_scn = subparsers.add_parser("scan", help="Scan any directory and inspect subjects/chapters")
    p_scn.add_argument("source", nargs="?", default="JEE_Topper_Notes", help="Directory or file to scan")
    def run_scan(args):
        cat = scan_notes_catalog(args.source)
        total = sum(len(c) for c in cat.values())
        print(f"=== Catalog Scan: '{args.source}' ===")
        print(f"Total Subjects: {len(cat)} | Total Chapters: {total}\n")
        for subj, chs in cat.items():
            subj_mb = sum(c['size_mb'] for c in chs)
            print(f"[{subj}] - {len(chs)} chapters ({subj_mb:.1f} MB)")
            for c in chs[:5]:
                print(f"   {c['index']:02d}. {c['title']} ({c['size_str']})")
            if len(chs) > 5:
                print(f"   ... and {len(chs) - 5} more chapters")
            print()
    p_scn.set_defaults(func=run_scan)

    # 2. Standalone Cover Generator
    p_art = subparsers.add_parser("cover", help="Generate customizable 1050x1050 square product cover")
    p_art.add_argument("--output", default="product_cover.webp", help="Output file path (.webp/.png)")
    p_art.add_argument("--title", default=None, help="Main title (e.g. 'JEE PHYSICS')")
    p_art.add_argument("--subtitle", default=None, help="Subtitle (e.g. 'Complete 36 Chapters')")
    p_art.add_argument("--badge", default=None, help="Pill badge (e.g. 'JEE MAIN & ADVANCED')")
    p_art.add_argument("--subject", default="Physics", help="Subject name for color theme")
    p_art.add_argument("--exam", default="JEE", help="Exam name (e.g. JEE, NEET, CBSE)")
    p_art.add_argument("--chapters", type=int, default=1, help="Total chapter count")
    p_art.add_argument("--price", default="₹99", help="Sale price display")
    p_art.add_argument("--mrp", default="₹349", help="MRP price display")
    def run_art(args):
        generate_product_cover(
            output_path=args.output,
            title=args.title,
            subtitle=args.subtitle,
            badge=args.badge,
            subject=args.subject,
            exam=args.exam,
            chapters_count=args.chapters,
            price=args.price,
            mrp=args.mrp
        )
    p_art.set_defaults(func=run_art)

    # 3. CSV Generator
    p_csv = subparsers.add_parser("csv", help="Generate WooCommerce product import CSV for any directory")
    p_csv.add_argument("source", nargs="?", default="JEE_Topper_Notes", help="Source directory")
    p_csv.add_argument("--exam", default="JEE", help="Target exam (JEE, NEET, CBSE)")
    p_csv.add_argument("--grade", default="Class 11 & 12", help="Grade/Class")
    p_csv.add_argument("--output", default="woocommerce_products.csv", help="Output CSV path")
    p_csv.add_argument("--site-url", default="https://boardstudy.in", help="Site base URL")
    def run_csv(args):
        cat = scan_notes_catalog(args.source)
        prods = build_product_catalog_spec(cat, exam=args.exam, grade=args.grade, base_site_url=args.site_url)
        generate_woocommerce_csv(prods, args.output)
    p_csv.set_defaults(func=run_csv)

    # 4. Zip Packager
    p_zip = subparsers.add_parser("zip", help="Package chapter PDFs into subject ZIPs")
    p_zip.add_argument("source", nargs="?", default="JEE_Topper_Notes", help="Source directory")
    p_zip.add_argument("--exam", default="JEE", help="Exam name prefix")
    p_zip.add_argument("--outdir", default="dist/downloads", help="Output directory for ZIPs")
    def run_zip(args):
        cat = scan_notes_catalog(args.source)
        package_product_zips(cat, exam=args.exam, output_dir=args.outdir)
    p_zip.set_defaults(func=run_zip)

    # 5. Build Full Pipeline
    p_bld = subparsers.add_parser("build", help="Run full pipeline: covers, CSV, and packaging for any directory")
    p_bld.add_argument("source", nargs="?", default="JEE_Topper_Notes", help="Source directory of PDFs")
    p_bld.add_argument("--exam", default="JEE", help="Exam name (e.g. JEE, NEET, CBSE)")
    p_bld.add_argument("--grade", default="Class 11 & 12", help="Grade/Class (e.g. Class 10)")
    p_bld.add_argument("--outdir", default="dist/products", help="Output directory")
    p_bld.add_argument("--skip-zips", action="store_true", help="Skip packaging large ZIPs")
    def run_build(args):
        build_all_products(
            source_dir=args.source,
            exam=args.exam,
            grade=args.grade,
            output_dir=args.outdir,
            skip_zips=args.skip_zips
        )
    p_bld.set_defaults(func=run_build)

    # 6. Direct REST Publish
    p_pub = subparsers.add_parser("publish", help="Publish products directly via WooCommerce REST API")
    p_pub.add_argument("source", nargs="?", default="JEE_Topper_Notes", help="Source directory")
    p_pub.add_argument("--exam", default="JEE", help="Target exam")
    p_pub.add_argument("--grade", default="Class 11 & 12", help="Target grade")
    p_pub.add_argument("--site-url", default="https://boardstudy.in", help="Site base URL")
    p_pub.add_argument("--ck", default=os.getenv("WC_CK"), help="WooCommerce Consumer Key")
    p_pub.add_argument("--cs", default=os.getenv("WC_CS"), help="WooCommerce Consumer Secret")
    p_pub.add_argument("--user", default=os.getenv("WP_USER"), help="WordPress Admin Username")
    p_pub.add_argument("--password", default=os.getenv("WP_APP_PASSWORD"), help="WordPress Application Password")
    p_pub.add_argument("--skip-downloads", action="store_true", help="Omit downloadable file links from product page")
    def run_pub(args):
        cat = scan_notes_catalog(args.source)
        prods = build_product_catalog_spec(cat, exam=args.exam, grade=args.grade, base_site_url=args.site_url)
        publish_products_via_api(
            products=prods,
            site_url=args.site_url,
            consumer_key=args.ck,
            consumer_secret=args.cs,
            username=args.user,
            app_password=args.password,
            skip_downloads=args.skip_downloads
        )
    p_pub.set_defaults(func=run_pub)

    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()
