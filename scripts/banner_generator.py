#!/usr/bin/env python3
"""
BoardStudy Master Featured Banner Generator (Hybrid Template + Real PDF + Reusable AI Backdrops).

Features:
- 2x supersampled rendering (2400x1350 -> 1200x675 LANCZOS) for razor-sharp edges & shadows
- Composites a REAL tilted preview page from the chapter PDF (auto-picked via product_preview)
- Optional reusable text-free AI subject backdrops from `assets/backdrops/<subject>.webp|.png`
- Zero grid lines (strictly compliant with GEMINI.md)
- Zero emoji tofu (vector checkmark & download icons)
- 3 distinct styles: `aurora` (dark studio), `royal` (deep indigo/plum + gold trim), `studio` (clean light editorial)
- Subject-accurate Hindi/English fallback snippet cards when no PDF preview is supplied
"""

from __future__ import annotations

import argparse
import math
import os
import tempfile
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKDROPS_DIR = os.path.join(ROOT_DIR, "assets", "backdrops")

FONT_BLACK = "/usr/share/fonts/noto/NotoSans-Black.ttf"
FONT_BOLD = "/usr/share/fonts/noto/NotoSans-Bold.ttf"
FONT_MEDIUM = "/usr/share/fonts/noto/NotoSans-Medium.ttf"
FONT_REGULAR = "/usr/share/fonts/noto/NotoSans-Regular.ttf"

FONT_HINDI_BOLD = "/usr/share/fonts/noto/NotoSansDevanagari-Bold.ttf"
FONT_HINDI_REGULAR = "/usr/share/fonts/noto/NotoSansDevanagari-Regular.ttf"

SUBJECT_PALETTES = {
    "maths": {"accent": (239, 68, 68), "secondary": (249, 115, 22), "backdrop": "mathematics"},
    "mathematics": {"accent": (239, 68, 68), "secondary": (249, 115, 22), "backdrop": "mathematics"},
    "chemistry": {"accent": (168, 85, 247), "secondary": (99, 102, 241), "backdrop": "chemistry"},
    "physics": {"accent": (14, 165, 233), "secondary": (59, 130, 246), "backdrop": "physics"},
    "biology": {"accent": (16, 185, 129), "secondary": (20, 184, 166), "backdrop": "biology"},
    "science": {"accent": (34, 197, 94), "secondary": (16, 185, 129), "backdrop": "biology"},
    "hindi": {"accent": (234, 179, 8), "secondary": (249, 115, 22), "backdrop": "hindi"},
    "english": {"accent": (56, 189, 248), "secondary": (99, 102, 241), "backdrop": "bundle"},
    "social": {"accent": (245, 158, 11), "secondary": (217, 119, 6), "backdrop": "hindi"},
    "default": {"accent": (99, 102, 241), "secondary": (168, 85, 247), "backdrop": "bundle"},
}

BANNER_STYLES = (
    "auto",
    "aurora",
    "studio",
    "royal",
    "exam_paper",
    "mind_map_canvas",
    "formula_card",
    "quiz_arena",
    "solution_book",
)

# Content types that have dedicated backdrops in assets/backdrops/types/<type>.webp
_TYPE_BACKDROP_ALIASES = {
    "sample_paper": "model_paper",
}


def is_hindi(text: str) -> bool:
    return any("\u0900" <= char <= "\u097f" for char in text)


def get_font(path: str, size: int):
    try:
        return ImageFont_safe(path, size)
    except Exception:
        return ImageFont_default()


def ImageFont_safe(path: str, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(path, size)


def ImageFont_default():
    from PIL import ImageFont
    return ImageFont.load_default()


def detect_palette(subject: str) -> dict:
    s = subject.lower()
    for k, v in SUBJECT_PALETTES.items():
        if k in s:
            return v
    return SUBJECT_PALETTES["default"]


def resolve_backdrop_path(
    subject: str,
    explicit_path: Optional[str] = None,
    content_type: Optional[str] = None,
) -> Optional[str]:
    """Resolves backdrop with priority: explicit -> content_type -> subject -> bundle."""
    if explicit_path and os.path.exists(explicit_path):
        return explicit_path
    if content_type:
        ct = content_type.strip().lower()
        for ct_key in (ct, _TYPE_BACKDROP_ALIASES.get(ct, "")):
            if not ct_key:
                continue
            for ext in (".webp", ".png", ".jpg", ".jpeg"):
                p = os.path.join(BACKDROPS_DIR, "types", f"{ct_key}{ext}")
                if os.path.exists(p):
                    return p
    pal = detect_palette(subject)
    key = pal.get("backdrop", "bundle")
    for candidate in (key, "bundle"):
        for ext in (".webp", ".png", ".jpg", ".jpeg"):
            p = os.path.join(BACKDROPS_DIR, f"{candidate}{ext}")
            if os.path.exists(p):
                return p
    return None


def _composite_backdrop(img: Image.Image, backdrop_path: Optional[str], width: int, height: int, opacity: float = 0.55) -> Image.Image:
    if not backdrop_path or not os.path.exists(backdrop_path):
        return img
    with Image.open(backdrop_path) as raw:
        bg = raw.convert("RGBA")
        # Cover crop
        bw, bh = bg.size
        target_ratio = width / height
        src_ratio = bw / max(bh, 1)
        if src_ratio > target_ratio:
            new_w = int(bh * target_ratio)
            left = (bw - new_w) // 2
            bg = bg.crop((left, 0, left + new_w, bh))
        else:
            new_h = int(bw / target_ratio)
            top = (bh - new_h) // 2
            bg = bg.crop((0, top, bw, top + new_h))
        bg = bg.resize((width, height), Image.Resampling.LANCZOS)
        # Apply left-to-right readability scrim
        alpha_mask = bg.getchannel("A").point(lambda a: int(a * opacity))
        bg.putalpha(alpha_mask)
        out = Image.alpha_composite(img, bg)
        # Darken left side softly for razor-sharp headline contrast
        scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(scrim)
        grad_w = int(width * 0.62)
        for x in range(0, grad_w, 4):
            a = int(165 * (1.0 - x / grad_w) ** 1.4)
            sdraw.rectangle([x, 0, x + 4, height], fill=(8, 12, 20, a))
        return Image.alpha_composite(out, scrim)


def _draw_vector_checkmark(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: Tuple[int, int, int]):
    pts = [
        (cx - int(size * 0.32), cy + int(size * 0.02)),
        (cx - int(size * 0.06), cy + int(size * 0.28)),
        (cx + int(size * 0.34), cy - int(size * 0.26)),
    ]
    draw.line(pts, fill=color, width=max(2, int(size * 0.16)), joint="curve")


def _draw_vector_download_icon(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color: Tuple[int, int, int]):
    w = max(2, int(size * 0.12))
    draw.line([(cx, cy - int(size * 0.42)), (cx, cy + int(size * 0.18))], fill=color, width=w)
    draw.line(
        [(cx - int(size * 0.28), cy - int(size * 0.05)), (cx, cy + int(size * 0.22)), (cx + int(size * 0.28), cy - int(size * 0.05))],
        fill=color,
        width=w,
        joint="curve",
    )
    draw.line([(cx - int(size * 0.34), cy + int(size * 0.38)), (cx + int(size * 0.34), cy + int(size * 0.38))], fill=color, width=w)


def wrap_text(text: str, font, max_width: int) -> List[str]:
    words = text.split()
    lines: List[str] = []
    curr: List[str] = []
    for w in words:
        test = " ".join(curr + [w])
        bbox = font.getbbox(test)
        if (bbox[2] - bbox[0]) > max_width:
            if curr:
                lines.append(" ".join(curr))
            curr = [w]
        else:
            curr.append(w)
    if curr:
        lines.append(" ".join(curr))
    return lines


def get_subject_snippet(subject: str, chapter: str, is_devanagari: bool = False) -> dict:
    """Subject-accurate fallback snippet for when no real PDF preview page is provided."""
    s = subject.lower()
    if is_devanagari:
        if "chem" in s or "रसायन" in s:
            b1, b2, b3 = "ΔH = ΔU + Δn_g RT", "ΔG = ΔH - TΔS", "PV = nRT"
            p1, p2 = "• सभी मुख्य नियम एवं समीकरण", "• एनसीईआरटी प्रश्नोत्तर सहित"
        elif "phy" in s or "भौतिक" in s:
            b1, b2, b3 = "F = ma  |  W = F·d", "V = I·R  |  P = V·I", "1/f = 1/v + 1/u"
            p1, p2 = "• महत्वपूर्ण व्युत्पत्तियाँ एवं आरेख", "• संख्यात्मक प्रश्नों का सरल हल"
        elif "math" in s or "गणित" in s:
            b1, b2, b3 = "sin²θ + cos²θ = 1", "D = b² - 4ac", "a_n = a + (n - 1)d"
            p1, p2 = "• सभी सूत्र एवं प्रमेय", "• चरण-दर-चरण हल सहित"
        elif "bio" in s or "जीव" in s:
            b1, b2, b3 = "DNA → RNA → प्रोटीन", "ATP: ऊर्जा मुद्रा", "p² + 2pq + q² = 1"
            p1, p2 = "• स्पष्ट नामांकित आरेख", "• एनसीईआरटी के मुख्य बिंदु"
        else:
            b1, b2, b3 = "मुख्य परिभाषाएँ एवं तथ्य", "अध्याय का त्वरित सार", "महत्वपूर्ण बोर्ड प्रश्न"
            p1, p2 = "• परीक्षा उपयोगी संक्षिप्त बिंदु", "• बोर्ड पैटर्न के अनुसार तैयार"
        return {
            "title": chapter,
            "sec1": "1. मुख्य सिद्धांत:",
            "box1": b1,
            "sec2": "2. महत्वपूर्ण सूत्र / बिंदु:",
            "box2": b2,
            "sec3": "3. त्वरित रिवीज़न:",
            "box3": b3,
            "p1": p1,
            "p2": p2,
            "stamp": "VERIFIED",
            "stamp_sub": "BOARDSTUDY",
        }

    if "chem" in s:
        return {
            "title": chapter,
            "sec1": "1. Core Relation:",
            "box1": "ΔH = ΔU + Δn_g RT",
            "sec2": "2. Spontaneity Criterion:",
            "box2": "ΔG = ΔH - TΔS  (< 0)",
            "sec3": "3. Ideal Gas Law:",
            "box3": "PV = nRT   (R = 8.314)",
            "p1": "• Laws, definitions & solved numericals",
            "p2": "• Clean reaction flows & exam shortcuts",
            "stamp": "VERIFIED",
            "stamp_sub": "TOPPER NOTES",
        }
    if "phy" in s:
        return {
            "title": chapter,
            "sec1": "1. Key Equation:",
            "box1": "F = ma  |  W = F·s cosθ",
            "sec2": "2. Conservation Law:",
            "box2": "K_i + U_i = K_f + U_f",
            "sec3": "3. Fundamental Relation:",
            "box3": "v = u + at  |  V = IR",
            "p1": "• Step-by-step derivations & diagrams",
            "p2": "• High-yield board & JEE numericals",
            "stamp": "VERIFIED",
            "stamp_sub": "TOPPER NOTES",
        }
    if "math" in s:
        return {
            "title": chapter,
            "sec1": "1. Core Formula:",
            "box1": "sin²θ + cos²θ = 1",
            "sec2": "2. Key Identity:",
            "box2": "(x - y)(x + y) = x² - y²",
            "sec3": "3. Quadratic Discriminant:",
            "box3": "D = b² - 4ac",
            "p1": "• All theorems, proofs & identities",
            "p2": "• Solved NCERT & exam shortcuts",
            "stamp": "VERIFIED",
            "stamp_sub": "TOPPER NOTES",
        }
    if "bio" in s:
        return {
            "title": chapter,
            "sec1": "1. Core Concept:",
            "box1": "DNA → mRNA → Protein",
            "sec2": "2. Key Equation:",
            "box2": "p² + 2pq + q² = 1",
            "sec3": "3. Exam Focus:",
            "box3": "NCERT Diagrams & Terms",
            "p1": "• Crisp flowcharts & labeled diagrams",
            "p2": "• High-yield NEET & Board points",
            "stamp": "VERIFIED",
            "stamp_sub": "TOPPER NOTES",
        }
    return {
        "title": chapter,
        "sec1": "1. Key Highlights:",
        "box1": "Complete NCERT Coverage",
        "sec2": "2. Quick Revision:",
        "box2": "Verified Definitions & Points",
        "sec3": "3. Practice Focus:",
        "box3": "Important Exam Questions",
        "p1": "• Structured handwritten chapter summary",
        "p2": "• Fast revision before board exams",
        "stamp": "VERIFIED",
        "stamp_sub": "TOPPER NOTES",
    }


def _build_notes_sheet_layer(
    sheet_w: int,
    sheet_h: int,
    scale: float,
    accent: Tuple[int, int, int],
    subject: str,
    chapter: str,
    hindi_mode: bool,
    preview_image_path: Optional[str] = None,
) -> Image.Image:
    """Builds either a REAL PDF preview sheet or a crisp programmatic snippet sheet."""
    sheet = Image.new("RGBA", (sheet_w, sheet_h), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(sheet)

    # Crisp paper base
    sdraw.rounded_rectangle(
        [0, 0, sheet_w, sheet_h],
        radius=int(14 * scale),
        fill=(252, 252, 253, 255),
        outline=(226, 232, 240, 255),
        width=max(2, int(2 * scale)),
    )

    if preview_image_path and os.path.exists(preview_image_path):
        with Image.open(preview_image_path) as real_img:
            p_rgb = real_img.convert("RGB")
            pad = int(10 * scale)
            inner_w = sheet_w - pad * 2
            inner_h = sheet_h - pad * 2
            # Resize preserving aspect ratio (cover-fit slightly trimmed nicely)
            pw, ph = p_rgb.size
            s_ratio = pw / max(ph, 1)
            t_ratio = inner_w / max(inner_h, 1)
            if s_ratio > t_ratio:
                nw = int(ph * t_ratio)
                left = (pw - nw) // 2
                p_rgb = p_rgb.crop((left, 0, left + nw, ph))
            else:
                nh = int(pw / t_ratio)
                top = (ph - nh) // 2
                p_rgb = p_rgb.crop((0, top, pw, top + nh))
            p_rgb = p_rgb.resize((inner_w, inner_h), Image.Resampling.LANCZOS)

            mask = Image.new("L", (inner_w, inner_h), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, inner_w, inner_h], radius=int(10 * scale), fill=255)
            sheet.paste(p_rgb, (pad, pad), mask)

        # Subtle "REAL PREVIEW" badge at bottom-left
        badge_h = int(28 * scale)
        badge_w = int(146 * scale)
        bx0 = int(18 * scale)
        by0 = sheet_h - badge_h - int(18 * scale)
        sdraw.rounded_rectangle([bx0, by0, bx0 + badge_w, by0 + badge_h], radius=badge_h // 2, fill=(15, 23, 42, 225), outline=(*accent, 220), width=max(1, int(1.5 * scale)))
        sdraw.text((bx0 + int(14 * scale), by0 + int(6 * scale)), "REAL PAGE PREVIEW", fill=(255, 255, 255), font=get_font(FONT_BOLD, int(11 * scale)))
    else:
        # Programmatic clean fallback snippet sheet
        f_sh_latin = get_font(FONT_BOLD, int(13 * scale))
        f_sh_bold = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(13 * scale))
        f_sh_black = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BLACK, int(17 * scale))
        f_sh_reg = get_font(FONT_HINDI_REGULAR if hindi_mode else FONT_REGULAR, int(12 * scale))
        head_y = int(42 * scale)
        sdraw.line([(0, head_y), (sheet_w, head_y)], fill=(239, 68, 68, 170), width=max(2, int(2 * scale)))
        sdraw.text((int(22 * scale), int(14 * scale)), "BOARDSTUDY TOPPER NOTES  •  NCERT EDITION", fill=(100, 116, 139), font=f_sh_latin)
        margin_x = int(52 * scale)
        sdraw.line([(margin_x, head_y), (margin_x, sheet_h)], fill=(239, 68, 68, 110), width=max(1, int(1.2 * scale)))

        snip = get_subject_snippet(subject, chapter, is_devanagari=hindi_mode)
        cx = margin_x + int(16 * scale)
        sdraw.text((cx, int(56 * scale)), snip["title"][:28], fill=(15, 23, 42), font=f_sh_black)
        for offset, (sec_k, box_k) in enumerate((("sec1", "box1"), ("sec2", "box2"), ("sec3", "box3"))):
            sy = int((96 + offset * 82) * scale)
            sdraw.text((cx, sy), snip[sec_k], fill=(30, 41, 59), font=f_sh_bold)
            sdraw.rounded_rectangle([cx, sy + int(22 * scale), sheet_w - int(20 * scale), sy + int(62 * scale)], radius=int(6 * scale), fill=(241, 245, 249), outline=(*accent, 150), width=max(1, int(1.2 * scale)))
            sdraw.text((cx + int(12 * scale), sy + int(32 * scale)), snip[box_k], fill=(15, 23, 42), font=f_sh_bold)
        sdraw.text((cx, int(350 * scale)), snip["p1"].lstrip("• ")[:48], fill=(71, 85, 105), font=f_sh_reg)
        sdraw.text((cx, int(374 * scale)), snip["p2"].lstrip("• ")[:48], fill=(71, 85, 105), font=f_sh_reg)

    # Golden paperclip on top-right
    clip_x = sheet_w - int(56 * scale)
    sdraw.rounded_rectangle([clip_x, int(4 * scale), clip_x + int(18 * scale), int(50 * scale)], radius=int(9 * scale), fill=(251, 191, 36), outline=(180, 83, 9), width=max(2, int(2 * scale)))
    sdraw.rounded_rectangle([clip_x + int(5 * scale), int(12 * scale), clip_x + int(13 * scale), int(42 * scale)], radius=int(4 * scale), fill=(248, 250, 252, 235))

    # Red topper verification stamp (bottom-right)
    stamp_w, stamp_h = int(98 * scale), int(42 * scale)
    sx = sheet_w - stamp_w - int(18 * scale)
    sy = sheet_h - stamp_h - int(20 * scale)
    sdraw.rounded_rectangle([sx, sy, sx + stamp_w, sy + stamp_h], radius=int(6 * scale), fill=(255, 255, 255, 225), outline=(220, 38, 38, 235), width=max(2, int(2 * scale)))
    sdraw.text((sx + int(11 * scale), sy + int(7 * scale)), "VERIFIED", fill=(220, 38, 38), font=get_font(FONT_BLACK, int(13 * scale)))
    sdraw.text((sx + int(13 * scale), sy + int(24 * scale)), "TOPPER NOTES", fill=(220, 38, 38), font=get_font(FONT_BOLD, int(9 * scale)))
    return sheet


def _render_dark_editorial(
    grade: str,
    subject: str,
    chapter: str,
    post_type: str,
    width: int,
    height: int,
    preview_image_path: Optional[str] = None,
    backdrop_path: Optional[str] = None,
    royal: bool = False,
    spec: Optional[dict] = None,
) -> Image.Image:
    pal = detect_palette(subject)
    accent_override = spec.get("accent_override") if spec else None
    if accent_override:
        accent = tuple(accent_override)
    else:
        accent = (245, 158, 11) if royal else pal["accent"]  # Royal gold accent
    secondary = (139, 92, 246) if royal else pal["secondary"]
    scale = width / 1200.0
    hindi_mode = (spec.get("medium") == "hi") if spec else (is_hindi(grade) or is_hindi(subject) or is_hindi(chapter))

    # 1. Clean base canvas (zero grid lines!)
    if royal:
        img = Image.new("RGBA", (width, height), (14, 10, 34, 255))
        grad = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        gd = ImageDraw.Draw(grad)
        for y in range(0, height, 4):
            t = y / max(height, 1)
            r = int(14 + 26 * t)
            g = int(10 + 10 * t)
            b = int(34 + 36 * t)
            gd.rectangle([0, y, width, y + 4], fill=(r, g, b, 255))
        img = grad
    else:
        img = Image.new("RGBA", (width, height), (10, 14, 23, 255))

    # 2. Optional reusable text-free AI backdrop (content-type first, then subject)
    eff_ctype = spec.get("content_type") if spec else None
    bg_path = resolve_backdrop_path(subject, backdrop_path, content_type=eff_ctype)
    if bg_path:
        img = _composite_backdrop(img, bg_path, width, height, opacity=0.45 if royal else 0.58)

    # 3. Dual soft ambient radial glow (zero grid lines!)
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse([int((width - 520) * scale), int(-60 * scale), int((width + 160) * scale), int(640 * scale)], fill=(*accent, 52 if bg_path else 72))
    gdraw.ellipse([int(-100 * scale), int((height - 360) * scale), int(450 * scale), int((height + 150) * scale)], fill=(*secondary, 36 if bg_path else 46))
    glow = glow.filter(ImageFilter.GaussianBlur(int(105 * scale)))
    img = Image.alpha_composite(img, glow)

    # Subtle decorative bokeh rings on far right (non-grid organic accents)
    deco = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ddraw = ImageDraw.Draw(deco)
    if royal:
        # Thin gold outer frame accent
        m = int(22 * scale)
        ddraw.rounded_rectangle([m, m, width - m, height - m], radius=int(20 * scale), outline=(245, 158, 11, 80), width=max(2, int(2 * scale)))
    else:
        ddraw.ellipse([int(820 * scale), int(-90 * scale), int(1290 * scale), int(380 * scale)], outline=(*accent, 28), width=max(1, int(1.5 * scale)))
        ddraw.ellipse([int(910 * scale), int(260 * scale), int(1340 * scale), int(690 * scale)], outline=(*secondary, 22), width=max(1, int(1.5 * scale)))
    img = Image.alpha_composite(img, deco)

    # 4. RIGHT SIDE: Tilted 3D Notes Preview Sheet (REAL PDF page when available!)
    sheet_w = int(410 * scale)
    sheet_h = int(525 * scale)
    sheet = _build_notes_sheet_layer(sheet_w, sheet_h, scale, accent, subject, chapter, hindi_mode, preview_image_path)
    rotated_sheet = sheet.rotate(-4, expand=True, resample=Image.Resampling.BICUBIC)
    rw, rh = rotated_sheet.size
    sheet_pos_x = int(width - rw - 52 * scale)
    sheet_pos_y = int((height - rh) // 2 + 8 * scale)

    sheet_shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sh_draw = ImageDraw.Draw(sheet_shadow)
    sh_draw.rounded_rectangle(
        [sheet_pos_x + int(16 * scale), sheet_pos_y + int(22 * scale), sheet_pos_x + rw - int(10 * scale), sheet_pos_y + rh + int(12 * scale)],
        radius=int(24 * scale),
        fill=(0, 0, 0, 185),
    )
    sheet_shadow = sheet_shadow.filter(ImageFilter.GaussianBlur(int(28 * scale)))
    img = Image.alpha_composite(img, sheet_shadow)
    img.alpha_composite(rotated_sheet, (sheet_pos_x, sheet_pos_y))

    # 5. LEFT SIDE: Editorial Value Stack
    left_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ldraw = ImageDraw.Draw(left_layer)
    pad_x = int(75 * scale)

    dot_size = int(12 * scale)
    ldraw.ellipse([pad_x, int(66 * scale), pad_x + dot_size, int(66 * scale) + dot_size], fill=accent)
    ldraw.text((pad_x + int(22 * scale), int(60 * scale)), "BOARDSTUDY.IN", fill=(255, 255, 255), font=get_font(FONT_BLACK, int(20 * scale)))

    tag_x = pad_x
    tag_y = int(108 * scale)
    tag_text = f"{grade.upper()}  •  {subject.upper()}"
    f_tag = get_font(FONT_HINDI_BOLD if is_hindi(tag_text) else FONT_BLACK, int(15 * scale))
    tb = f_tag.getbbox(tag_text)
    tw = tb[2] - tb[0] + int(32 * scale)
    th = tb[3] - tb[1] + int(16 * scale)
    ldraw.rounded_rectangle([tag_x, tag_y, tag_x + tw, tag_y + th], radius=th // 2, fill=(*accent, 45), outline=accent, width=max(1, int(1.5 * scale)))
    ldraw.text((tag_x + int(16 * scale), tag_y + int(7 * scale)), tag_text, fill=(255, 255, 255), font=f_tag)

    c_tag = spec["badge"] if (spec and spec.get("badge")) else ("अध्याय नोट्स" if hindi_mode else ("PREMIUM EDITION" if royal else "NCERT NOTES"))
    f_ctag = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(13 * scale))
    ctb = f_ctag.getbbox(c_tag)
    ctw = ctb[2] - ctb[0] + int(24 * scale)
    ldraw.rounded_rectangle([tag_x + tw + int(14 * scale), tag_y, tag_x + tw + int(14 * scale) + ctw, tag_y + th], radius=th // 2, fill=(15, 23, 42, 220), outline=(71, 85, 105), width=max(1, int(1.2 * scale)))
    ldraw.text((tag_x + tw + int(26 * scale), tag_y + int(8 * scale)), c_tag, fill=(203, 213, 225), font=f_ctag)

    max_title_w = int(width - rw - 130 * scale)
    title_size = int(64 * scale) if len(chapter) <= 18 else (int(52 * scale) if len(chapter) <= 26 else int(42 * scale))
    f_title = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BLACK, title_size)
    lines = wrap_text(chapter, f_title, max_title_w)

    y = int(172 * scale)
    line_h = int(title_size * 1.15)
    for line in lines[:2]:
        ldraw.text((pad_x, y), line, fill=(255, 255, 255), font=f_title)
        y += line_h

    sub_text = (
        spec["subtitle"]
        if (spec and spec.get("subtitle"))
        else ("सम्पूर्ण हस्तलिखित नोट्स एवं सूत्र संग्रह" if hindi_mode else f"Complete Handwritten {post_type} & Formula Sheet")
    )
    ldraw.text((pad_x, y + int(6 * scale)), sub_text, fill=accent, font=get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(22 * scale)))

    features = (
        list(spec["bullets"])
        if (spec and spec.get("bullets"))
        else [
            "सम्पूर्ण थ्योरी सरल एवं स्पष्ट भाषा में" if hindi_mode else "Full Theory Explained in Simple Language",
            "सभी आवश्यक सूत्र, निगमन एवं आरेख" if hindi_mode else "All Derivations, Equations & Graphs",
            "एनसीईआरटी प्रश्नोत्तर एवं हल" if hindi_mode else "NCERT Questions with Verified Solutions",
        ]
    )
    fy = y + int(58 * scale)
    f_feat = get_font(FONT_HINDI_REGULAR if hindi_mode else FONT_MEDIUM, int(19 * scale))
    for feat in features[:3]:
        r = int(10 * scale)
        cx, cy = pad_x + r, fy + int(11 * scale)
        ldraw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(22, 101, 52))
        _draw_vector_checkmark(ldraw, cx, cy, int(16 * scale), (187, 247, 208))
        ldraw.text((pad_x + int(32 * scale), fy), feat, fill=(226, 232, 240), font=f_feat)
        fy += int(39 * scale)

    bar_y = int(height - 120 * scale)
    btn_w = int(258 * scale)
    btn_h = int(54 * scale)
    btn_text_color = (15, 23, 42) if royal else (255, 255, 255)
    ldraw.rounded_rectangle([pad_x, bar_y, pad_x + btn_w, bar_y + btn_h], radius=btn_h // 2, fill=(*accent, 240))
    _draw_vector_download_icon(ldraw, pad_x + int(34 * scale), bar_y + btn_h // 2, int(20 * scale), btn_text_color)
    btn_text = spec["cta"] if (spec and spec.get("cta")) else ("डाउनलोड PDF" if hindi_mode else "DOWNLOAD PDF")
    if hindi_mode:
        btn_text = btn_text.replace(" PDF", "").replace("PDF ", "").strip()
    ldraw.text((pad_x + int(56 * scale), bar_y + int(15 * scale)), btn_text, fill=btn_text_color, font=get_font(FONT_HINDI_BOLD if is_hindi(btn_text) else FONT_BLACK, int(17 * scale)))

    t_top = spec["trust_top"] if (spec and spec.get("trust_top")) else ("100% निःशुल्क • उच्च गुणवत्ता" if hindi_mode else "100% Free • High-Resolution WebP & PDF")
    if hindi_mode:
        t_top = t_top.replace(" PDF", "").replace("PDF", "").replace(" • ", "  ").strip()
    t_bot = spec["trust_bot"] if (spec and spec.get("trust_bot")) else ("बोर्ड एवं जेईई टॉपर्स द्वारा तैयार" if hindi_mode else "Prepared by Board & Exam Top Rankers")
    ldraw.text((pad_x + btn_w + int(24 * scale), bar_y + int(8 * scale)), t_top, fill=(255, 255, 255), font=get_font(FONT_HINDI_BOLD if is_hindi(t_top) else FONT_BOLD, int(15 * scale)))
    ldraw.text((pad_x + btn_w + int(24 * scale), bar_y + int(30 * scale)), t_bot, fill=(148, 163, 184), font=get_font(FONT_HINDI_REGULAR if is_hindi(t_bot) else FONT_REGULAR, int(13 * scale)))

    img = Image.alpha_composite(img, left_layer)
    return img.convert("RGB")


def render_aurora(
    grade: str,
    subject: str,
    chapter: str,
    post_type: str,
    width: int,
    height: int,
    preview_image_path: Optional[str] = None,
    backdrop_path: Optional[str] = None,
    spec: Optional[dict] = None,
) -> Image.Image:
    return _render_dark_editorial(grade, subject, chapter, post_type, width, height, preview_image_path, backdrop_path, royal=False, spec=spec)


def render_royal(
    grade: str,
    subject: str,
    chapter: str,
    post_type: str,
    width: int,
    height: int,
    preview_image_path: Optional[str] = None,
    backdrop_path: Optional[str] = None,
    spec: Optional[dict] = None,
) -> Image.Image:
    return _render_dark_editorial(grade, subject, chapter, post_type, width, height, preview_image_path, backdrop_path, royal=True, spec=spec)


def render_studio(
    grade: str,
    subject: str,
    chapter: str,
    post_type: str,
    width: int,
    height: int,
    spec: Optional[dict] = None,
) -> Image.Image:
    pal = detect_palette(subject)
    accent_override = spec.get("accent_override") if spec else None
    accent = tuple(accent_override) if accent_override else pal["accent"]
    scale = width / 1200.0
    hindi_mode = (spec.get("medium") == "hi") if spec else (is_hindi(grade) or is_hindi(subject) or is_hindi(chapter))

    img = Image.new("RGB", (width, height), (248, 250, 252))
    draw = ImageDraw.Draw(img)

    margin = int(36 * scale)
    draw.rounded_rectangle([margin, margin, width - margin, height - margin], radius=int(18 * scale), fill=(255, 255, 255), outline=(226, 232, 240), width=max(2, int(2 * scale)))
    draw.rounded_rectangle([margin + 4, margin + 4, margin + int(14 * scale), height - margin - 4], radius=int(6 * scale), fill=accent)

    pad_x = margin + int(46 * scale)
    badge_label = spec["badge"] if (spec and spec.get("badge")) else "NCERT TOPPER NOTES"
    draw.text((pad_x, margin + int(36 * scale)), "BOARDSTUDY", fill=(15, 23, 42), font=get_font(FONT_BLACK, int(24 * scale)))
    draw.text((pad_x + int(200 * scale), margin + int(39 * scale)), f"• {badge_label}", fill=(100, 116, 139), font=get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(18 * scale)))

    f_title = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BLACK, int(54 * scale))
    lines = wrap_text(chapter, f_title, width - pad_x - int(80 * scale))
    y = int(170 * scale)
    for line in lines[:2]:
        draw.text((pad_x, y), line, fill=(15, 23, 42), font=f_title)
        y += int(64 * scale)
    sub_label = spec["subtitle"] if (spec and spec.get("subtitle")) else f"{grade} • {subject} • Complete {post_type}"
    draw.text((pad_x, y + int(8 * scale)), f"{grade} • {subject} • {sub_label}" if spec else sub_label, fill=accent, font=get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(21 * scale)))

    feats = list(spec["bullets"])[:3] if (spec and spec.get("bullets")) else ["100% Syllabus Coverage", "Verified Formulas & Derivations", "High-Resolution Printable PDF"]
    fy = y + int(70 * scale)
    for feat in feats:
        draw.ellipse([pad_x, fy + int(4 * scale), pad_x + int(16 * scale), fy + int(20 * scale)], fill=accent)
        draw.text((pad_x + int(28 * scale), fy), feat, fill=(51, 65, 85), font=get_font(FONT_HINDI_REGULAR if hindi_mode else FONT_MEDIUM, int(19 * scale)))
        fy += int(40 * scale)

    trust_footer = (
        f"{spec['trust_top']} • {spec['trust_bot']}"
        if (spec and spec.get("trust_top") and spec.get("trust_bot"))
        else "4.9 Rated • Trusted by 1,300+ Students • Free Download"
    )
    draw.line([(pad_x, height - int(90 * scale)), (width - pad_x, height - int(90 * scale))], fill=(226, 232, 240), width=max(1, int(1 * scale)))
    draw.text((pad_x, height - int(65 * scale)), trust_footer, fill=(100, 116, 139), font=get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(16 * scale)))
    return img


def _draw_left_value_stack(
    img: Image.Image,
    *,
    width: int,
    height: int,
    scale: float,
    right_reserve_w: int,
    accent: Tuple[int, int, int],
    grade: str,
    subject: str,
    chapter: str,
    post_type: str,
    hindi_mode: bool,
    spec: Optional[dict],
    default_badge: str,
    btn_text_color: Tuple[int, int, int] = (255, 255, 255),
    dark_bg: bool = True,
) -> Image.Image:
    """Shared left-side editorial typography stack for custom content-type layouts."""
    left_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ldraw = ImageDraw.Draw(left_layer)
    pad_x = int(72 * scale)

    primary_ink = (255, 255, 255) if dark_bg else (15, 23, 42)
    body_ink = (226, 232, 240) if dark_bg else (51, 65, 85)
    muted_ink = (148, 163, 184) if dark_bg else (100, 116, 139)

    dot_size = int(12 * scale)
    ldraw.ellipse([pad_x, int(64 * scale), pad_x + dot_size, int(64 * scale) + dot_size], fill=accent)
    ldraw.text((pad_x + int(22 * scale), int(58 * scale)), "BOARDSTUDY.IN", fill=primary_ink, font=get_font(FONT_BLACK, int(20 * scale)))

    tag_x, tag_y = pad_x, int(106 * scale)
    tag_text = f"{grade.upper()}  •  {subject.upper()}"
    f_tag = get_font(FONT_HINDI_BOLD if is_hindi(tag_text) else FONT_BLACK, int(15 * scale))
    tb = f_tag.getbbox(tag_text)
    tw = tb[2] - tb[0] + int(32 * scale)
    th = tb[3] - tb[1] + int(16 * scale)
    pill_fill = (*accent, 42) if dark_bg else (*accent, 26)
    pill_text = (255, 255, 255) if dark_bg else accent
    ldraw.rounded_rectangle([tag_x, tag_y, tag_x + tw, tag_y + th], radius=th // 2, fill=pill_fill, outline=accent, width=max(1, int(1.5 * scale)))
    ldraw.text((tag_x + int(16 * scale), tag_y + int(7 * scale)), tag_text, fill=pill_text, font=f_tag)

    c_tag = spec["badge"] if (spec and spec.get("badge")) else default_badge
    f_ctag = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(13 * scale))
    ctb = f_ctag.getbbox(c_tag)
    ctw = ctb[2] - ctb[0] + int(24 * scale)
    ctag_bg = (15, 23, 42, 225) if dark_bg else (241, 245, 249, 255)
    ctag_outline = (71, 85, 105) if dark_bg else (203, 213, 225)
    ctag_fg = (226, 232, 240) if dark_bg else (51, 65, 85)
    ldraw.rounded_rectangle([tag_x + tw + int(12 * scale), tag_y, tag_x + tw + int(12 * scale) + ctw, tag_y + th], radius=th // 2, fill=ctag_bg, outline=ctag_outline, width=max(1, int(1.2 * scale)))
    ldraw.text((tag_x + tw + int(24 * scale), tag_y + int(8 * scale)), c_tag, fill=ctag_fg, font=f_ctag)

    max_title_w = max(int(360 * scale), width - right_reserve_w - int(118 * scale))
    title_size = int(60 * scale) if len(chapter) <= 18 else (int(50 * scale) if len(chapter) <= 26 else int(40 * scale))
    f_title = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BLACK, title_size)
    lines = wrap_text(chapter, f_title, max_title_w)

    y = int(168 * scale)
    line_h = int(title_size * 1.16)
    for line in lines[:2]:
        ldraw.text((pad_x, y), line, fill=primary_ink, font=f_title)
        y += line_h

    sub_text = (
        spec["subtitle"]
        if (spec and spec.get("subtitle"))
        else ("सम्पूर्ण हस्तलिखित नोट्स एवं सूत्र संग्रह" if hindi_mode else f"Complete {post_type} & Key Concepts")
    )
    ldraw.text((pad_x, y + int(6 * scale)), sub_text, fill=accent, font=get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(21 * scale)))

    features = (
        list(spec["bullets"])
        if (spec and spec.get("bullets"))
        else [
            "Complete Syllabus Coverage",
            "Verified Concepts & Equations",
            "High-Resolution Printable PDF",
        ]
    )
    fy = y + int(56 * scale)
    f_feat = get_font(FONT_HINDI_REGULAR if hindi_mode else FONT_MEDIUM, int(19 * scale))
    check_bg = (22, 101, 52) if dark_bg else (*accent, 34)
    check_fg = (187, 247, 208) if dark_bg else accent
    for feat in features[:3]:
        r = int(10 * scale)
        cx, cy = pad_x + r, fy + int(11 * scale)
        ldraw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=check_bg)
        _draw_vector_checkmark(ldraw, cx, cy, int(16 * scale), check_fg)
        ldraw.text((pad_x + int(32 * scale), fy), feat, fill=body_ink, font=f_feat)
        fy += int(39 * scale)

    bar_y = int(height - 118 * scale)
    btn_w = int(264 * scale)
    btn_h = int(54 * scale)
    ldraw.rounded_rectangle([pad_x, bar_y, pad_x + btn_w, bar_y + btn_h], radius=btn_h // 2, fill=(*accent, 245))
    _draw_vector_download_icon(ldraw, pad_x + int(34 * scale), bar_y + btn_h // 2, int(20 * scale), btn_text_color)
    btn_text = spec["cta"] if (spec and spec.get("cta")) else ("डाउनलोड PDF" if hindi_mode else "DOWNLOAD PDF")
    if hindi_mode:
        btn_text = btn_text.replace(" PDF", "").replace("PDF ", "").strip()
    ldraw.text((pad_x + int(56 * scale), bar_y + int(15 * scale)), btn_text, fill=btn_text_color, font=get_font(FONT_HINDI_BOLD if is_hindi(btn_text) else FONT_BLACK, int(17 * scale)))

    t_top = spec["trust_top"] if (spec and spec.get("trust_top")) else "100% Free • High-Resolution PDF"
    if hindi_mode:
        t_top = t_top.replace(" PDF", "").replace("PDF", "").replace(" • ", "  ").strip()
    t_bot = spec["trust_bot"] if (spec and spec.get("trust_bot")) else "Verified by BoardStudy Educators"
    ldraw.text((pad_x + btn_w + int(22 * scale), bar_y + int(8 * scale)), t_top, fill=primary_ink, font=get_font(FONT_HINDI_BOLD if is_hindi(t_top) else FONT_BOLD, int(15 * scale)))
    ldraw.text((pad_x + btn_w + int(22 * scale), bar_y + int(30 * scale)), t_bot, fill=muted_ink, font=get_font(FONT_HINDI_REGULAR if is_hindi(t_bot) else FONT_REGULAR, int(13 * scale)))

    return Image.alpha_composite(img, left_layer)


def _paste_shadowed_card(img: Image.Image, card: Image.Image, pos_x: int, pos_y: int, scale: float, shadow_alpha: int = 185) -> Image.Image:
    cw, ch = card.size
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh_draw = ImageDraw.Draw(shadow)
    sh_draw.rounded_rectangle(
        [pos_x + int(14 * scale), pos_y + int(20 * scale), pos_x + cw - int(10 * scale), pos_y + ch + int(10 * scale)],
        radius=int(22 * scale),
        fill=(0, 0, 0, shadow_alpha),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(int(26 * scale)))
    img = Image.alpha_composite(img, shadow)
    img.alpha_composite(card, (pos_x, pos_y))
    return img


def render_exam_paper(
    grade: str,
    subject: str,
    chapter: str,
    post_type: str,
    width: int,
    height: int,
    preview_image_path: Optional[str] = None,
    backdrop_path: Optional[str] = None,
    spec: Optional[dict] = None,
) -> Image.Image:
    """High-urgency stacked exam paper layout for PYQ, Model Paper & Sample Paper."""
    pal = detect_palette(subject)
    accent = tuple(spec["accent_override"]) if (spec and spec.get("accent_override")) else (245, 158, 11)
    secondary = (239, 68, 68) if (spec and spec.get("content_type") == "model_paper") else pal["secondary"]
    scale = width / 1200.0
    hindi_mode = (spec.get("medium") == "hi") if spec else (is_hindi(grade) or is_hindi(subject) or is_hindi(chapter))
    ctype = (spec.get("content_type") if spec else "pyq") or "pyq"
    year = (spec.get("year") if spec else "") or "2026"
    board = (spec.get("board") if spec else "") or "BOARD"

    img = Image.new("RGBA", (width, height), (11, 12, 22, 255))
    bg_path = resolve_backdrop_path(subject, backdrop_path, content_type=ctype)
    if bg_path:
        img = _composite_backdrop(img, bg_path, width, height, opacity=0.52)

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([int((width - 520) * scale), int(-70 * scale), int((width + 150) * scale), int(620 * scale)], fill=(*accent, 58))
    gd.ellipse([int(-90 * scale), int((height - 340) * scale), int(460 * scale), int((height + 160) * scale)], fill=(*secondary, 36))
    glow = glow.filter(ImageFilter.GaussianBlur(int(105 * scale)))
    img = Image.alpha_composite(img, glow)

    # Crisp double outer exam border
    frame = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    fd = ImageDraw.Draw(frame)
    m = int(20 * scale)
    fd.rounded_rectangle([m, m, width - m, height - m], radius=int(18 * scale), outline=(*accent, 95), width=max(2, int(2 * scale)))
    m2 = int(29 * scale)
    fd.rounded_rectangle([m2, m2, width - m2, height - m2], radius=int(13 * scale), outline=(255, 255, 255, 24), width=max(1, int(1 * scale)))
    img = Image.alpha_composite(img, frame)

    # Stacked back sheet (gives unmistakable "exam paper set" depth)
    sheet_w, sheet_h = int(385 * scale), int(498 * scale)
    back_sheet = Image.new("RGBA", (sheet_w, sheet_h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(back_sheet)
    bd.rounded_rectangle([0, 0, sheet_w, sheet_h], radius=int(14 * scale), fill=(30, 41, 59, 235), outline=(*accent, 110), width=max(2, int(2 * scale)))
    rot_back = back_sheet.rotate(6, expand=True, resample=Image.Resampling.BICUBIC)

    front_sheet = _build_notes_sheet_layer(sheet_w, sheet_h, scale, accent, subject, chapter, hindi_mode, preview_image_path)
    rot_front = front_sheet.rotate(-3.5, expand=True, resample=Image.Resampling.BICUBIC)
    rw, rh = rot_front.size
    fx = int(width - rw - 64 * scale)
    fy = int((height - rh) // 2 + 12 * scale)
    img = _paste_shadowed_card(img, rot_back, fx - int(22 * scale), fy - int(10 * scale), scale, shadow_alpha=120)
    img = _paste_shadowed_card(img, rot_front, fx, fy, scale, shadow_alpha=195)

    # Floating Year / Board seal badge on top-right corner of the paper stack (auto-sized, never truncated)
    board_label = board.upper().strip()
    f_board = get_font(FONT_BLACK, int(13 * scale))
    f_year = get_font(FONT_BLACK, int(26 * scale))
    bb_b = f_board.getbbox(board_label)
    bb_y = f_year.getbbox(str(year))
    seal_w = max(int(134 * scale), max(bb_b[2] - bb_b[0], bb_y[2] - bb_y[0]) + int(36 * scale))
    seal_h = int(66 * scale)
    sx, sy = width - seal_w - int(40 * scale), int(38 * scale)
    seal = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(seal)
    sd.rounded_rectangle([sx, sy, sx + seal_w, sy + seal_h], radius=int(14 * scale), fill=(15, 23, 42, 238), outline=accent, width=max(2, int(2.2 * scale)))
    sd.text((sx + int(18 * scale), sy + int(9 * scale)), board_label, fill=accent, font=f_board)
    sd.text((sx + int(18 * scale), sy + int(28 * scale)), str(year), fill=(255, 255, 255), font=f_year)
    img = Image.alpha_composite(img, seal)

    img = _draw_left_value_stack(
        img,
        width=width,
        height=height,
        scale=scale,
        right_reserve_w=rw + int(28 * scale),
        accent=accent,
        grade=grade,
        subject=subject,
        chapter=chapter,
        post_type=post_type,
        hindi_mode=hindi_mode,
        spec=spec,
        default_badge=f"PYQ {year}",
        btn_text_color=(15, 23, 42),
        dark_bg=True,
    )
    return img.convert("RGB")


def render_mind_map_canvas(
    grade: str,
    subject: str,
    chapter: str,
    post_type: str,
    width: int,
    height: int,
    preview_image_path: Optional[str] = None,
    backdrop_path: Optional[str] = None,
    spec: Optional[dict] = None,
) -> Image.Image:
    """Organic connected-node teal layout tailored for 1-page Mind Maps."""
    accent = tuple(spec["accent_override"]) if (spec and spec.get("accent_override")) else (20, 184, 166)
    secondary = (6, 182, 212)
    scale = width / 1200.0
    hindi_mode = (spec.get("medium") == "hi") if spec else (is_hindi(grade) or is_hindi(subject) or is_hindi(chapter))

    img = Image.new("RGBA", (width, height), (8, 17, 25, 255))
    bg_path = resolve_backdrop_path(subject, backdrop_path, content_type="mind_map")
    if bg_path:
        img = _composite_backdrop(img, bg_path, width, height, opacity=0.58)

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([int(720 * scale), int(-50 * scale), int(1300 * scale), int(620 * scale)], fill=(*accent, 52))
    gd.ellipse([int(640 * scale), int(300 * scale), int(1120 * scale), int(760 * scale)], fill=(*secondary, 36))
    glow = glow.filter(ImageFilter.GaussianBlur(int(100 * scale)))
    img = Image.alpha_composite(img, glow)

    # Organic node-connector branches radiating behind the preview card
    net = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    nd = ImageDraw.Draw(net)
    hub = (int(935 * scale), int(340 * scale))
    nodes = [
        (int(720 * scale), int(118 * scale), 10),
        (int(1148 * scale), int(146 * scale), 12),
        (int(712 * scale), int(548 * scale), 9),
        (int(1134 * scale), int(565 * scale), 11),
        (int(1168 * scale), int(350 * scale), 8),
    ]
    for nx, ny, nr in nodes:
        nd.line([hub, (nx, ny)], fill=(*accent, 115), width=max(2, int(2.2 * scale)))
        rr = int(nr * scale)
        nd.ellipse([nx - rr - 4, ny - rr - 4, nx + rr + 4, ny + rr + 4], fill=(*accent, 42))
        nd.ellipse([nx - rr, ny - rr, nx + rr, ny + rr], fill=accent, outline=(255, 255, 255, 190), width=max(1, int(1.5 * scale)))
    img = Image.alpha_composite(img, net)

    sheet_w, sheet_h = int(404 * scale), int(516 * scale)
    sheet = _build_notes_sheet_layer(sheet_w, sheet_h, scale, accent, subject, chapter, hindi_mode, preview_image_path)
    rot = sheet.rotate(-2.5, expand=True, resample=Image.Resampling.BICUBIC)
    rw, rh = rot.size
    img = _paste_shadowed_card(img, rot, int(width - rw - 58 * scale), int((height - rh) // 2 + 8 * scale), scale)

    img = _draw_left_value_stack(
        img,
        width=width,
        height=height,
        scale=scale,
        right_reserve_w=rw + int(24 * scale),
        accent=accent,
        grade=grade,
        subject=subject,
        chapter=chapter,
        post_type=post_type,
        hindi_mode=hindi_mode,
        spec=spec,
        default_badge="MIND MAP",
        btn_text_color=(8, 17, 25),
        dark_bg=True,
    )
    return img.convert("RGB")


def render_formula_card(
    grade: str,
    subject: str,
    chapter: str,
    post_type: str,
    width: int,
    height: int,
    preview_image_path: Optional[str] = None,
    backdrop_path: Optional[str] = None,
    spec: Optional[dict] = None,
) -> Image.Image:
    """High-contrast dark amber/violet equation-card layout for Formula Sheets."""
    accent = tuple(spec["accent_override"]) if (spec and spec.get("accent_override")) else (249, 115, 22)
    secondary = (168, 85, 247)
    scale = width / 1200.0
    hindi_mode = (spec.get("medium") == "hi") if spec else (is_hindi(grade) or is_hindi(subject) or is_hindi(chapter))

    img = Image.new("RGBA", (width, height), (11, 13, 21, 255))
    bg_path = resolve_backdrop_path(subject, backdrop_path, content_type="formula_sheet")
    if bg_path:
        img = _composite_backdrop(img, bg_path, width, height, opacity=0.56)

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([int(720 * scale), int(-60 * scale), int(1320 * scale), int(620 * scale)], fill=(*accent, 54))
    gd.ellipse([int(-80 * scale), int(260 * scale), int(500 * scale), int(780 * scale)], fill=(*secondary, 40))
    glow = glow.filter(ImageFilter.GaussianBlur(int(105 * scale)))
    img = Image.alpha_composite(img, glow)

    sheet_w, sheet_h = int(400 * scale), int(508 * scale)
    sheet = _build_notes_sheet_layer(sheet_w, sheet_h, scale, accent, subject, chapter, hindi_mode, preview_image_path)
    rot = sheet.rotate(-4, expand=True, resample=Image.Resampling.BICUBIC)
    rw, rh = rot.size
    sx = int(width - rw - 54 * scale)
    sy = int((height - rh) // 2 + 6 * scale)
    img = _paste_shadowed_card(img, rot, sx, sy, scale)

    # Floating translucent formula pill accent overlapping bottom-left of the sheet (auto-sized, never truncated)
    snip = get_subject_snippet(subject, chapter, is_devanagari=hindi_mode)
    pill_text = snip["box1"]
    f_eq = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BLACK, int(18 * scale))
    pb = f_eq.getbbox(pill_text)
    pw = max(int(180 * scale), pb[2] - pb[0] + int(36 * scale))
    ph = int(48 * scale)
    px, py = sx - int(44 * scale), sy + rh - int(96 * scale)
    pill = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pill)
    pd.rounded_rectangle([px, py, px + pw, py + ph], radius=int(12 * scale), fill=(15, 23, 42, 242), outline=accent, width=max(2, int(2 * scale)))
    pd.text((px + int(18 * scale), py + int(12 * scale)), pill_text, fill=(255, 255, 255), font=f_eq)
    img = Image.alpha_composite(img, pill)

    img = _draw_left_value_stack(
        img,
        width=width,
        height=height,
        scale=scale,
        right_reserve_w=rw + int(34 * scale),
        accent=accent,
        grade=grade,
        subject=subject,
        chapter=chapter,
        post_type=post_type,
        hindi_mode=hindi_mode,
        spec=spec,
        default_badge="FORMULA SHEET",
        btn_text_color=(15, 23, 42),
        dark_bg=True,
    )
    return img.convert("RGB")


def _build_mcq_card_layer(card_w: int, card_h: int, scale: float, accent: Tuple[int, int, int], chapter: str, hindi_mode: bool) -> Image.Image:
    card = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle([0, 0, card_w, card_h], radius=int(20 * scale), fill=(15, 23, 42, 242), outline=(*accent, 190), width=max(2, int(2.5 * scale)))

    # Header strip
    cd.rounded_rectangle([0, 0, card_w, int(58 * scale)], radius=int(20 * scale), fill=(*accent, 42))
    cd.rectangle([0, int(38 * scale), card_w, int(58 * scale)], fill=(*accent, 42))
    hdr = "MCQ PRACTICE SET" if not hindi_mode else "वस्तुनिष्ठ प्रश्न सेट"
    cd.text((int(26 * scale), int(18 * scale)), hdr, fill=accent, font=get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BLACK, int(16 * scale)))

    # Question prompt lines
    cd.text((int(26 * scale), int(84 * scale)), ("Q. " + chapter[:26]), fill=(255, 255, 255), font=get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(18 * scale)))
    cd.rounded_rectangle([int(26 * scale), int(118 * scale), card_w - int(58 * scale), int(130 * scale)], radius=int(6 * scale), fill=(71, 85, 105, 150))
    cd.rounded_rectangle([int(26 * scale), int(142 * scale), card_w - int(112 * scale), int(154 * scale)], radius=int(6 * scale), fill=(71, 85, 105, 110))

    # A / B / C / D option rows with C highlighted as verified answer
    labels = ("A", "B", "C", "D")
    widths = (0.62, 0.50, 0.72, 0.56)
    oy = int(174 * scale)
    oh = int(50 * scale)
    gap = int(12 * scale)
    for idx, (lbl, wf) in enumerate(zip(labels, widths)):
        correct = idx == 2
        row_fill = (*accent, 48) if correct else (30, 41, 59, 220)
        row_outline = accent if correct else (51, 65, 85, 210)
        cd.rounded_rectangle([int(24 * scale), oy, card_w - int(24 * scale), oy + oh], radius=int(12 * scale), fill=row_fill, outline=row_outline, width=max(1, int(2 * scale if correct else 1.2 * scale)))

        r = int(16 * scale)
        cx, cy = int(54 * scale), oy + oh // 2
        cd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent if correct else (51, 65, 85))
        cd.text((cx - int(6 * scale), cy - int(10 * scale)), lbl, fill=(15, 23, 42) if correct else (226, 232, 240), font=get_font(FONT_BLACK, int(15 * scale)))

        bar_w = int((card_w - int(150 * scale)) * wf)
        cd.rounded_rectangle([int(84 * scale), cy - int(6 * scale), int(84 * scale) + bar_w, cy + int(6 * scale)], radius=int(6 * scale), fill=(255, 255, 255, 215) if correct else (148, 163, 184, 125))
        if correct:
            _draw_vector_checkmark(cd, card_w - int(52 * scale), cy, int(22 * scale), accent)
        oy += oh + gap

    # Footer pill (centered cleanly inside card bounds)
    f_ftr = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(13 * scale))
    ftr = "VERIFIED ANSWER KEY INCLUDED" if not hindi_mode else "सत्यापित उत्तरकुंजी सहित"
    fb = f_ftr.getbbox(ftr)
    fw = fb[2] - fb[0]
    fy0 = card_h - int(68 * scale)
    fy1 = card_h - int(24 * scale)
    cd.rounded_rectangle([int(24 * scale), fy0, card_w - int(24 * scale), fy1], radius=int(22 * scale), fill=(16, 185, 129, 34), outline=(*accent, 165), width=max(1, int(1.5 * scale)))
    cd.text(((card_w - fw) // 2, fy0 + int(13 * scale)), ftr, fill=accent, font=f_ftr)
    return card


def render_quiz_arena(
    grade: str,
    subject: str,
    chapter: str,
    post_type: str,
    width: int,
    height: int,
    preview_image_path: Optional[str] = None,
    backdrop_path: Optional[str] = None,
    spec: Optional[dict] = None,
) -> Image.Image:
    """Modern dark emerald quiz layout for MCQs and objective question sets."""
    accent = tuple(spec["accent_override"]) if (spec and spec.get("accent_override")) else (16, 185, 129)
    scale = width / 1200.0
    hindi_mode = (spec.get("medium") == "hi") if spec else (is_hindi(grade) or is_hindi(subject) or is_hindi(chapter))

    img = Image.new("RGBA", (width, height), (8, 19, 22, 255))
    bg_path = resolve_backdrop_path(subject, backdrop_path, content_type="mcq_quiz")
    if bg_path:
        img = _composite_backdrop(img, bg_path, width, height, opacity=0.58)

    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([int(720 * scale), int(-40 * scale), int(1320 * scale), int(620 * scale)], fill=(*accent, 52))
    glow = glow.filter(ImageFilter.GaussianBlur(int(100 * scale)))
    img = Image.alpha_composite(img, glow)

    card_w, card_h = int(410 * scale), int(510 * scale)
    if preview_image_path and os.path.exists(preview_image_path):
        card = _build_notes_sheet_layer(card_w, card_h, scale, accent, subject, chapter, hindi_mode, preview_image_path)
    else:
        card = _build_mcq_card_layer(card_w, card_h, scale, accent, chapter, hindi_mode)

    rot = card.rotate(-2.5, expand=True, resample=Image.Resampling.BICUBIC)
    rw, rh = rot.size
    img = _paste_shadowed_card(img, rot, int(width - rw - 54 * scale), int((height - rh) // 2 + 8 * scale), scale)

    img = _draw_left_value_stack(
        img,
        width=width,
        height=height,
        scale=scale,
        right_reserve_w=rw + int(24 * scale),
        accent=accent,
        grade=grade,
        subject=subject,
        chapter=chapter,
        post_type=post_type,
        hindi_mode=hindi_mode,
        spec=spec,
        default_badge="MCQ PRACTICE",
        btn_text_color=(8, 19, 22),
        dark_bg=True,
    )
    return img.convert("RGB")


def render_solution_book(
    grade: str,
    subject: str,
    chapter: str,
    post_type: str,
    width: int,
    height: int,
    preview_image_path: Optional[str] = None,
    spec: Optional[dict] = None,
) -> Image.Image:
    """Clean light editorial layout WITH tilted PDF preview for NCERT Solutions."""
    pal = detect_palette(subject)
    accent = tuple(spec["accent_override"]) if (spec and spec.get("accent_override")) else pal["accent"]
    scale = width / 1200.0
    hindi_mode = (spec.get("medium") == "hi") if spec else (is_hindi(grade) or is_hindi(subject) or is_hindi(chapter))

    img = Image.new("RGBA", (width, height), (244, 248, 251, 255))
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([int(720 * scale), int(-80 * scale), int(1340 * scale), int(620 * scale)], fill=(*accent, 34))
    gd.ellipse([int(-80 * scale), int(380 * scale), int(520 * scale), int(820 * scale)], fill=(*accent, 18))
    glow = glow.filter(ImageFilter.GaussianBlur(int(95 * scale)))
    img = Image.alpha_composite(img, glow)

    card_bg = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card_bg)
    m = int(28 * scale)
    cd.rounded_rectangle([m, m, width - m, height - m], radius=int(22 * scale), fill=(255, 255, 255, 242), outline=(226, 232, 240, 255), width=max(2, int(2 * scale)))
    cd.rounded_rectangle([m + 4, m + 4, m + int(14 * scale), height - m - 4], radius=int(6 * scale), fill=(*accent, 255))
    img = Image.alpha_composite(img, card_bg)

    sheet_w, sheet_h = int(382 * scale), int(494 * scale)
    sheet = _build_notes_sheet_layer(sheet_w, sheet_h, scale, accent, subject, chapter, hindi_mode, preview_image_path)
    rot = sheet.rotate(-3.2, expand=True, resample=Image.Resampling.BICUBIC)
    rw, rh = rot.size
    img = _paste_shadowed_card(img, rot, int(width - rw - 62 * scale), int((height - rh) // 2 + 8 * scale), scale, shadow_alpha=95)

    img = _draw_left_value_stack(
        img,
        width=width,
        height=height,
        scale=scale,
        right_reserve_w=rw + int(34 * scale),
        accent=accent,
        grade=grade,
        subject=subject,
        chapter=chapter,
        post_type=post_type,
        hindi_mode=hindi_mode,
        spec=spec,
        default_badge="NCERT SOLUTIONS",
        btn_text_color=(255, 255, 255),
        dark_bg=False,
    )
    return img.convert("RGB")


def generate_featured_banner(
    grade: str,
    subject: str,
    chapter_title: str,
    post_type: str = "Notes",
    style: str = "auto",
    output_path: str = "featured_banner.webp",
    width: int = 1200,
    height: int = 675,
    preview_image_path: Optional[str] = None,
    pdf_path: Optional[str] = None,
    backdrop_path: Optional[str] = None,
    supersample: int = 2,
    auto_classify: bool = False,
    title: str = "",
    category: str = "",
    filename: str = "",
    spec: Optional[dict] = None,
) -> str:
    """Generates a 2x-supersampled, high-conversion BoardStudy featured banner.

    When `auto_classify=True` (or `spec` is passed), content type, medium, board,
    year, badge, subtitle, bullets, CTA, and visual style are selected with 0 AI tokens.
    """
    eff_spec = spec
    if eff_spec is None and auto_classify:
        from scripts.content_classifier import build_thumbnail_spec, classify_content

        classified = classify_content(
            title=title or chapter_title,
            filename=filename or (os.path.basename(pdf_path) if pdf_path else ""),
            category=category,
            grade=grade,
            subject=subject,
            post_type=post_type,
        )
        style_override = None if style in ("", "auto", None) else style
        eff_spec = build_thumbnail_spec(classified, style_override=style_override)
        grade = eff_spec["grade"]
        subject = eff_spec["subject"]
        chapter_title = eff_spec["display_title"]
        style = eff_spec["style"]

    tmp_dir = None
    eff_preview = preview_image_path
    try:
        if not eff_preview and pdf_path and os.path.exists(pdf_path):
            from scripts.product_preview import extract_product_previews
            tmp_dir = tempfile.mkdtemp(prefix="bs_banner_prev_")
            picks = extract_product_previews(pdf_path, tmp_dir, count=1, target_width=820, target_height=1050, quality=88)
            if picks:
                eff_preview = picks[0]["file_path"]

        rw, rh = width * max(1, supersample), height * max(1, supersample)
        s = (style or "aurora").lower().strip()
        if s == "auto":
            s = "aurora"
        if s == "studio":
            img = render_studio(grade, subject, chapter_title, post_type, rw, rh, spec=eff_spec)
        elif s == "solution_book":
            img = render_solution_book(grade, subject, chapter_title, post_type, rw, rh, eff_preview, spec=eff_spec)
        elif s == "exam_paper":
            img = render_exam_paper(grade, subject, chapter_title, post_type, rw, rh, eff_preview, backdrop_path, spec=eff_spec)
        elif s == "mind_map_canvas":
            img = render_mind_map_canvas(grade, subject, chapter_title, post_type, rw, rh, eff_preview, backdrop_path, spec=eff_spec)
        elif s == "formula_card":
            img = render_formula_card(grade, subject, chapter_title, post_type, rw, rh, eff_preview, backdrop_path, spec=eff_spec)
        elif s == "quiz_arena":
            img = render_quiz_arena(grade, subject, chapter_title, post_type, rw, rh, eff_preview, backdrop_path, spec=eff_spec)
        elif s == "royal":
            img = render_royal(grade, subject, chapter_title, post_type, rw, rh, eff_preview, backdrop_path, spec=eff_spec)
        else:
            img = render_aurora(grade, subject, chapter_title, post_type, rw, rh, eff_preview, backdrop_path, spec=eff_spec)

        if supersample > 1:
            img = img.resize((width, height), Image.Resampling.LANCZOS)

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        if output_path.lower().endswith(".webp"):
            img.save(output_path, "WEBP", quality=88, method=6)
        else:
            img.save(output_path, "PNG", optimize=True)
        print(f"✓ Generated BoardStudy featured banner [{s}, {supersample}x SS]: {output_path} ({width}x{height})")
        return output_path
    finally:
        if tmp_dir and os.path.isdir(tmp_dir):
            import shutil
            shutil.rmtree(tmp_dir, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description="BoardStudy Featured Banner Generator")
    parser.add_argument("--grade", default="Class 10")
    parser.add_argument("--subject", default="Maths")
    parser.add_argument("--chapter", required=True)
    parser.add_argument("--type", default="Notes")
    parser.add_argument("--style", default="auto", choices=list(BANNER_STYLES))
    parser.add_argument("--pdf", default=None, help="Auto-pick richest real preview page from PDF")
    parser.add_argument("--preview-image", default=None, help="Specific preview image to composite")
    parser.add_argument("--backdrop", default=None, help="Custom backdrop image path")
    parser.add_argument("--output", default="featured_banner.webp")
    args = parser.parse_args()

    generate_featured_banner(
        grade=args.grade,
        subject=args.subject,
        chapter_title=args.chapter,
        post_type=args.type,
        style=args.style,
        output_path=args.output,
        preview_image_path=args.preview_image,
        pdf_path=args.pdf,
        backdrop_path=args.backdrop,
    )


if __name__ == "__main__":
    main()
