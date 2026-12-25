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
    "hindi": {"accent": (234, 179, 8), "secondary": (249, 115, 22), "backdrop": "bundle"},
    "social": {"accent": (245, 158, 11), "secondary": (217, 119, 6), "backdrop": "bundle"},
    "default": {"accent": (99, 102, 241), "secondary": (168, 85, 247), "backdrop": "bundle"},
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


def resolve_backdrop_path(subject: str, explicit_path: Optional[str] = None) -> Optional[str]:
    if explicit_path and os.path.exists(explicit_path):
        return explicit_path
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
            b1, b2, b3 = "sin²θ + cos²θ = 1", "x = (-b ± √D) / 2a", "a_n = a + (n - 1)d"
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
            "box1": "x = (-b ± √(b² - 4ac)) / 2a",
            "sec2": "2. Key Identity:",
            "box2": "(x - y)(x + y) = x² - y²",
            "sec3": "3. Quick Reference:",
            "box3": "sin²θ + cos²θ = 1",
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
        f_sh_bold = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(13 * scale))
        f_sh_black = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BLACK, int(17 * scale))
        f_sh_reg = get_font(FONT_HINDI_REGULAR if hindi_mode else FONT_REGULAR, int(12 * scale))
        head_y = int(42 * scale)
        sdraw.line([(0, head_y), (sheet_w, head_y)], fill=(239, 68, 68, 170), width=max(2, int(2 * scale)))
        sdraw.text((int(22 * scale), int(14 * scale)), "BOARDSTUDY TOPPER NOTES  •  NCERT EDITION", fill=(100, 116, 139), font=f_sh_bold)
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
        sdraw.text((cx, int(350 * scale)), snip["p1"][:48], fill=(71, 85, 105), font=f_sh_reg)
        sdraw.text((cx, int(374 * scale)), snip["p2"][:48], fill=(71, 85, 105), font=f_sh_reg)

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
) -> Image.Image:
    pal = detect_palette(subject)
    accent = (245, 158, 11) if royal else pal["accent"]  # Royal gold accent
    secondary = (139, 92, 246) if royal else pal["secondary"]
    scale = width / 1200.0
    hindi_mode = is_hindi(grade) or is_hindi(subject) or is_hindi(chapter)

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

    # 2. Optional reusable text-free AI subject backdrop
    bg_path = resolve_backdrop_path(subject, backdrop_path)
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
    f_tag = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BLACK, int(15 * scale))
    tb = f_tag.getbbox(tag_text)
    tw = tb[2] - tb[0] + int(32 * scale)
    th = tb[3] - tb[1] + int(16 * scale)
    ldraw.rounded_rectangle([tag_x, tag_y, tag_x + tw, tag_y + th], radius=th // 2, fill=(*accent, 45), outline=accent, width=max(1, int(1.5 * scale)))
    ldraw.text((tag_x + int(16 * scale), tag_y + int(7 * scale)), tag_text, fill=(255, 255, 255), font=f_tag)

    c_tag = "अध्याय नोट्स" if hindi_mode else ("PREMIUM EDITION" if royal else "NCERT NOTES")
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

    sub_text = "सम्पूर्ण हस्तलिखित नोट्स एवं सूत्र संग्रह" if hindi_mode else f"Complete Handwritten {post_type} & Formula Sheet"
    ldraw.text((pad_x, y + int(6 * scale)), sub_text, fill=accent, font=get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(22 * scale)))

    features = [
        "सम्पूर्ण थ्योरी सरल एवं स्पष्ट भाषा में" if hindi_mode else "Full Theory Explained in Simple Language",
        "सभी आवश्यक सूत्र, निगमन एवं आरेख" if hindi_mode else "All Derivations, Equations & Graphs",
        "एनसीईआरटी प्रश्नोत्तर एवं हल" if hindi_mode else "NCERT Questions with Verified Solutions",
    ]
    fy = y + int(58 * scale)
    f_feat = get_font(FONT_HINDI_REGULAR if hindi_mode else FONT_MEDIUM, int(19 * scale))
    for feat in features:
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
    btn_text = "डाउनलोड PDF" if hindi_mode else "DOWNLOAD PDF"
    ldraw.text((pad_x + int(56 * scale), bar_y + int(15 * scale)), btn_text, fill=btn_text_color, font=get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BLACK, int(17 * scale)))

    t_top = "100% निःशुल्क • उच्च गुणवत्ता PDF" if hindi_mode else "100% Free • High-Resolution WebP & PDF"
    t_bot = "बोर्ड एवं जेईई टॉपर्स द्वारा तैयार" if hindi_mode else "Prepared by Board & Exam Top Rankers"
    ldraw.text((pad_x + btn_w + int(24 * scale), bar_y + int(8 * scale)), t_top, fill=(255, 255, 255), font=get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BOLD, int(15 * scale)))
    ldraw.text((pad_x + btn_w + int(24 * scale), bar_y + int(30 * scale)), t_bot, fill=(148, 163, 184), font=get_font(FONT_HINDI_REGULAR if hindi_mode else FONT_REGULAR, int(13 * scale)))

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
) -> Image.Image:
    return _render_dark_editorial(grade, subject, chapter, post_type, width, height, preview_image_path, backdrop_path, royal=False)


def render_royal(
    grade: str,
    subject: str,
    chapter: str,
    post_type: str,
    width: int,
    height: int,
    preview_image_path: Optional[str] = None,
    backdrop_path: Optional[str] = None,
) -> Image.Image:
    return _render_dark_editorial(grade, subject, chapter, post_type, width, height, preview_image_path, backdrop_path, royal=True)


def render_studio(grade: str, subject: str, chapter: str, post_type: str, width: int, height: int) -> Image.Image:
    pal = detect_palette(subject)
    accent = pal["accent"]
    scale = width / 1200.0
    hindi_mode = is_hindi(grade) or is_hindi(subject) or is_hindi(chapter)

    img = Image.new("RGB", (width, height), (248, 250, 252))
    draw = ImageDraw.Draw(img)

    margin = int(36 * scale)
    draw.rounded_rectangle([margin, margin, width - margin, height - margin], radius=int(18 * scale), fill=(255, 255, 255), outline=(226, 232, 240), width=max(2, int(2 * scale)))
    draw.rounded_rectangle([margin + 4, margin + 4, margin + int(14 * scale), height - margin - 4], radius=int(6 * scale), fill=accent)

    pad_x = margin + int(46 * scale)
    draw.text((pad_x, margin + int(36 * scale)), "BOARDSTUDY", fill=(15, 23, 42), font=get_font(FONT_BLACK, int(24 * scale)))
    draw.text((pad_x + int(200 * scale), margin + int(39 * scale)), "• NCERT TOPPER NOTES", fill=(100, 116, 139), font=get_font(FONT_BOLD, int(18 * scale)))

    f_title = get_font(FONT_HINDI_BOLD if hindi_mode else FONT_BLACK, int(54 * scale))
    lines = wrap_text(chapter, f_title, width - pad_x - int(80 * scale))
    y = int(170 * scale)
    for line in lines[:2]:
        draw.text((pad_x, y), line, fill=(15, 23, 42), font=f_title)
        y += int(64 * scale)
    draw.text((pad_x, y + int(8 * scale)), f"{grade} • {subject} • Complete {post_type}", fill=accent, font=get_font(FONT_BOLD, int(22 * scale)))

    fy = y + int(70 * scale)
    for feat in ["100% Syllabus Coverage", "Verified Formulas & Derivations", "High-Resolution Printable PDF"]:
        draw.ellipse([pad_x, fy + int(4 * scale), pad_x + int(16 * scale), fy + int(20 * scale)], fill=accent)
        draw.text((pad_x + int(28 * scale), fy), feat, fill=(51, 65, 85), font=get_font(FONT_MEDIUM, int(19 * scale)))
        fy += int(40 * scale)

    draw.line([(pad_x, height - int(90 * scale)), (width - pad_x, height - int(90 * scale))], fill=(226, 232, 240), width=max(1, int(1 * scale)))
    draw.text((pad_x, height - int(65 * scale)), "4.9 Rated • Trusted by 1,300+ Students • Free Download", fill=(100, 116, 139), font=get_font(FONT_BOLD, int(16 * scale)))
    return img


def generate_featured_banner(
    grade: str,
    subject: str,
    chapter_title: str,
    post_type: str = "Notes",
    style: str = "aurora",
    output_path: str = "featured_banner.webp",
    width: int = 1200,
    height: int = 675,
    preview_image_path: Optional[str] = None,
    pdf_path: Optional[str] = None,
    backdrop_path: Optional[str] = None,
    supersample: int = 2,
) -> str:
    """Generates a 2x-supersampled, high-conversion BoardStudy featured banner."""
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
        s = style.lower().strip()
        if s == "studio":
            img = render_studio(grade, subject, chapter_title, post_type, rw, rh)
        elif s == "royal":
            img = render_royal(grade, subject, chapter_title, post_type, rw, rh, eff_preview, backdrop_path)
        else:
            img = render_aurora(grade, subject, chapter_title, post_type, rw, rh, eff_preview, backdrop_path)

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
    parser.add_argument("--style", default="aurora", choices=["aurora", "studio", "royal"])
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
