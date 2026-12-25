#!/usr/bin/env python3
"""
BoardStudy Visual Smoke-Check Contact Sheet Generator.

Produces a single labeled WebP grid (`preview_grid.webp`) containing the featured banner
(if present) plus evenly sampled rendered PDF pages, flagging blank/near-white pages
so a human or agent can visually inspect an entire chapter in a single image read.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _is_blank_page(img: Image.Image) -> bool:
    arr = np.asarray(img.convert("L"), dtype=np.float32)
    return float(arr.std()) < 4.5 or float(arr.mean()) > 252.0


def _sample_indices(total: int, max_samples: int = 12) -> List[int]:
    if total <= max_samples:
        return list(range(total))
    head = [0, 1, 2]
    tail = [total - 3, total - 2, total - 1]
    remaining = max_samples - len(head) - len(tail)
    if remaining <= 0:
        return sorted(set(head + tail))
    step = (total - 6) / (remaining + 1)
    middle = [int(round(3 + step * (i + 1))) for i in range(remaining)]
    return sorted(set(head + middle + tail))


def build_contact_sheet(
    image_entries: List[Tuple[str, str]],
    output_path: str,
    columns: int = 4,
    cell_width: int = 340,
    cell_height: int = 460,
    quality: int = 80,
) -> Dict[str, Any]:
    """
    Renders labeled thumbnails into a single WebP contact sheet.
    `image_entries` is a list of (label, file_path).
    """
    valid = [(lbl, p) for lbl, p in image_entries if p and os.path.exists(p)]
    if not valid:
        raise ValueError("No existing images supplied for contact sheet.")

    pad = 16
    label_h = 34
    rows = (len(valid) + columns - 1) // columns
    canvas_w = pad + columns * (cell_width + pad)
    canvas_h = pad + rows * (cell_height + label_h + pad)

    canvas = Image.new("RGB", (canvas_w, canvas_h), (15, 23, 42))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("/usr/share/fonts/noto/NotoSans-Bold.ttf", 15)
    except Exception:
        font = ImageFont.load_default()

    blank_labels: List[str] = []

    for idx, (label, path) in enumerate(valid):
        col = idx % columns
        row = idx // columns
        x0 = pad + col * (cell_width + pad)
        y0 = pad + row * (cell_height + label_h + pad)

        draw.rounded_rectangle(
            [x0, y0, x0 + cell_width, y0 + cell_height + label_h],
            radius=8,
            fill=(30, 41, 59),
            outline=(51, 65, 85),
            width=1,
        )

        with Image.open(path) as img:
            rgb = img.convert("RGB")
            is_blank = _is_blank_page(rgb)
            if is_blank:
                blank_labels.append(label)
            rgb.thumbnail((cell_width - 12, cell_height - 12), Image.Resampling.LANCZOS)
            tx = x0 + (cell_width - rgb.width) // 2
            ty = y0 + (cell_height - rgb.height) // 2
            canvas.paste(rgb, (tx, ty))

        badge_text = f"{label} [BLANK?]" if is_blank else label
        text_color = (248, 113, 113) if is_blank else (226, 232, 240)
        draw.text((x0 + 10, y0 + cell_height + 8), badge_text[:38], fill=text_color, font=font)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    canvas.save(output_path, "WEBP", quality=quality)

    return {
        "output_path": os.path.abspath(output_path),
        "tiles": len(valid),
        "blank_warnings": blank_labels,
        "width": canvas_w,
        "height": canvas_h,
    }


def generate_manifest_contact_sheet(
    manifest_path: str,
    output_path: Optional[str] = None,
    banner_path: Optional[str] = None,
    max_pages: int = 12,
) -> Dict[str, Any]:
    """Generates `preview_grid.webp` for a processed manifest (plus optional featured banner)."""
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    entries = manifest.get("pages") if isinstance(manifest.get("pages"), list) else manifest.get("items", [])
    idxs = _sample_indices(len(entries), max_samples=max_pages)

    tiles: List[Tuple[str, str]] = []
    if banner_path and os.path.exists(banner_path):
        tiles.append(("BANNER", banner_path))
    for i in idxs:
        e = entries[i]
        pnum = e.get("page_index") or e.get("page_num") or (i + 1)
        tiles.append((f"Page {pnum}", e.get("file_path", "")))

    out = output_path or os.path.join(os.path.dirname(os.path.abspath(manifest_path)), "preview_grid.webp")
    return build_contact_sheet(tiles, out)
