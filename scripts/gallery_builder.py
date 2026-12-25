#!/usr/bin/env python3
"""
BoardStudy Spectra Gallery Block Builder
Constructs optimized Spectra Masonry Gutenberg gallery blocks (wp:uagb/image-gallery).
"""

import json
import mimetypes
import os
import uuid
from typing import List, Dict, Any, Tuple
from urllib.parse import urlparse


def _detect_mime_and_subtype(img: Dict[str, Any]) -> Tuple[str, str]:
    mime = (img.get("mime") or img.get("mime_type") or "").strip().lower()
    if mime and "/" in mime:
        return mime, mime.split("/", 1)[1]

    url = img.get("url", "")
    path = urlparse(url).path or img.get("filename", "")
    ext = os.path.splitext(path)[1].lower()
    ext_map = {
        ".webp": ("image/webp", "webp"),
        ".png": ("image/png", "png"),
        ".jpg": ("image/jpeg", "jpeg"),
        ".jpeg": ("image/jpeg", "jpeg"),
        ".gif": ("image/gif", "gif"),
    }
    if ext in ext_map:
        return ext_map[ext]

    guessed, _ = mimetypes.guess_type(path)
    if guessed and "/" in guessed:
        return guessed, guessed.split("/", 1)[1]
    return "image/webp", "webp"


def build_spectra_gallery_block(
    images: List[Dict[str, Any]],
    block_id: str = None,
    columns_desk: int = 1,
    feed_layout: str = "masonry",
    require_uploaded: bool = False,
) -> str:
    """
    Constructs an optimized Gutenberg Spectra Image Gallery block.

    Each item in images must have:
      - id: int (Attachment ID in WordPress)
      - url: str (Full image URL)
      - alt: str (Descriptive alt tag, e.g. "{Title} - Page {N}")
      - width: int (optional, default 1189)
      - height: int (optional, default 1754)
      - mime: str (optional, auto-detected from URL/filename)
    """
    if not block_id:
        block_id = uuid.uuid4().hex[:8]

    media_gallery = []
    media_ids = []

    for idx, img in enumerate(images, 1):
        att_id = int(img.get("id") or 0)
        url = (img.get("url") or "").strip()
        if require_uploaded and (att_id <= 0 or not url):
            raise ValueError(
                f"Gallery image #{idx} is not uploaded (id={att_id}, url='{url}'). "
                "Upload images first or run without require_uploaded=True."
            )
        alt_text = img.get("alt", "")
        w = int(img.get("width", 1189))
        h = int(img.get("height", 1754))
        mime, subtype = _detect_mime_and_subtype(img)

        media_ids.append(att_id)
        media_gallery.append({
            "sizes": {
                "full": {
                    "url": url,
                    "height": h,
                    "width": w,
                    "orientation": "portrait" if h >= w else "landscape"
                }
            },
            "mime": mime,
            "type": "image",
            "subtype": subtype,
            "id": att_id,
            "url": url,
            "alt": alt_text,
            "link": url,
            "caption": ""
        })

    attrs = {
        "block_id": block_id,
        "classMigrate": True,
        "readyToRender": True,
        "mediaGallery": media_gallery,
        "mediaIDs": media_ids,
        "feedLayout": feed_layout,
        "imageDisplayCaption": False,
        "galleryImageSize": "full",
        "galleryImageSizeTablet": "full",
        "galleryImageSizeMobile": "full",
        "columnsDesk": columns_desk,
        "columnsTab": 1,
        "columnsMob": 1,
        "imageEnableZoom": False,
        "imageBorderTopWidth": 2,
        "imageBorderLeftWidth": 2,
        "imageBorderRightWidth": 2,
        "imageBorderBottomWidth": 2,
        "imageBorderStyle": "solid"
    }

    json_attrs = json.dumps(attrs, separators=(",", ":"))
    return f"<!-- wp:uagb/image-gallery {json_attrs} /-->"
