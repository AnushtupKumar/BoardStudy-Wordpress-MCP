#!/usr/bin/env python3
"""
BoardStudy Zero-Token PDF & Image Metadata Extractor.

3-tier deterministic, extractive pipeline (zero AI tokens, zero invented prose):
  1. Digital PDF text (PyMuPDF) with repeated header/footer & watermark filtering.
  2. Local OCR fallback (RapidOCR if installed, else Tesseract CLI) for scanned PDFs & images.
  3. Optional curated local syllabus lookup (`data/syllabus/*.json`) for exact human topics.

Produces a structured extraction report with an automatic `anomalies` list and a
compact `review_checklist` so AI verification before writing to a post only needs
to inspect flagged anomalies (instead of reading whole PDFs or rewriting prose).
"""

from __future__ import annotations

import glob
import importlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

try:
    import pymupdf as fitz
except ImportError:
    import fitz

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SYLLABUS_DIR = os.path.join(_ROOT_DIR, "data", "syllabus")

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}

MATH_SYMBOLS = ("=", "Δ", "∑", "∫", "√", "±", "×", "÷", "→", "∝", "≤", "≥", "θ", "π", "λ", "μ", "Ω", "^")
SUBJECT_KEYWORDS = [
    ("social science", "Social Science"),
    ("chemistry", "Chemistry"),
    ("physics", "Physics"),
    ("mathematics", "Maths"),
    ("maths", "Maths"),
    ("biology", "Biology"),
    ("science", "Science"),
    ("english", "English"),
    ("hindi", "Hindi"),
]

DEFINITION_PATTERNS = re.compile(
    r"(?:\b(?:definition|law|theorem|principle|formula|postulate|axiom|corollary|key\s*point|important)\s*[:\-])"
    r"|(?:\bis\s+defined\s+as\b)"
    r"|(?:\bstates\s+that\b)",
    re.IGNORECASE,
)

NUMBERED_HEADING_RE = re.compile(r"^(?:\d{1,2}(?:\.\d{1,2}){0,2})[\s.)\-:]+[A-Za-z\u0900-\u097F]")
WATERMARK_RE = re.compile(
    r"(?:boardstudy|https?://|www\.|page\s*(?:no\.?)?\s*\d*(?:\s+of\s+\d+)?|^\s*date\s*[:.]?\s*$|^\d+\s*/\s*\d+$)",
    re.IGNORECASE,
)
NOTEBOOK_NOISE_EXACT = {"page no", "page no.", "page", "date", "date.", "index", "teacher's sign", "sign"}
_RAPIDOCR_CACHE: Dict[str, Any] = {}


def _slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")


def _normalize_line(text: str) -> str:
    return " ".join(text.split()).strip(" :-•|")


def _alpha_ratio(text: str) -> float:
    if not text:
        return 0.0
    good = sum(1 for ch in text if ch.isalnum() or ch.isspace() or ("\u0900" <= ch <= "\u097f"))
    return good / max(1, len(text))


def _is_noisy_line(text: str) -> bool:
    t = text.strip()
    if len(t) < 3:
        return True
    if t.isdigit():
        return True
    if WATERMARK_RE.search(t) or t.lower().rstrip(" :.-") in NOTEBOOK_NOISE_EXACT:
        return True
    if _alpha_ratio(t) < 0.45:
        return True
    # Excessively repeated single punctuation or OCR junk like "|||_||"
    if re.search(r"([^\w\s])\1{3,}", t):
        return True
    return False


def _is_garbled_ocr_line(text: str) -> bool:
    t = text.strip()
    if len(t) < 6:
        return False
    # Clean equations like "F = k * q1 * q2 / r^2" or "E = F / q" are valid math, not OCR garbage.
    if "=" in t and any(ch.isalnum() for ch in t) and "\ufffd" not in t:
        return False
    bad = sum(1 for ch in t if ch in "~`|\\^{}[]<>_*" or ord(ch) == 0xFFFD)
    if bad / len(t) > 0.18:
        return True
    tokens = t.split()
    if len(tokens) >= 4:
        single_chars = sum(1 for tok in tokens if len(tok) == 1 and tok.lower() not in ("a", "i"))
        if single_chars / len(tokens) > 0.45:
            return True
    return False


def _check_formula_balance(formula: str) -> Optional[str]:
    pairs = (("(", ")"), ("[", "]"), ("{", "}"))
    for left, right in pairs:
        if formula.count(left) != formula.count(right):
            return f"Unbalanced '{left}{right}' in formula: {formula[:80]}"
    return None


def _guess_from_filename_and_text(source_path: str, sample_text: str) -> Dict[str, Any]:
    fname = os.path.splitext(os.path.basename(source_path))[0]
    cleaned_name = re.sub(r"-[a-z0-9]{5,8}$", "", fname)
    combined = f"{cleaned_name} {sample_text[:1800]}".lower()

    grade = None
    g_match = re.search(r"class\s*[\-_]?\s*(\d{1,2})", combined)
    if g_match:
        grade = f"Class {g_match.group(1)}"

    subject = None
    for kw, label in SUBJECT_KEYWORDS:
        if kw in combined:
            subject = label
            break

    chapter_num = None
    chapter_name = None
    # Prefer explicit "Ch/Chapter <num> <name>" so "Class 10" is never mistaken for a chapter number.
    ch_explicit = re.search(
        r"\bch(?:apter)?[\s.\-_]*(\d{1,2})[\s.\-_]+([A-Za-z][A-Za-z0-9\s,&'\-]{2,60})",
        cleaned_name,
        re.IGNORECASE,
    )
    if ch_explicit:
        chapter_num = ch_explicit.group(1)
        chapter_name = re.sub(r"[_\-]+", " ", ch_explicit.group(2)).strip(" .-")
        chapter_name = re.sub(r"\bnotes\b$", "", chapter_name, flags=re.IGNORECASE).strip(" .-")
    else:
        ch_leading = re.match(
            r"^\s*(\d{1,2})[\s.\-_]+([A-Za-z][A-Za-z0-9\s,&'\-]{2,60})",
            cleaned_name,
        )
        if ch_leading:
            chapter_num = ch_leading.group(1)
            chapter_name = re.sub(r"[_\-]+", " ", ch_leading.group(2)).strip(" .-")
        else:
            ch_t = re.search(
                r"chapter\s*(\d{1,2})[:\s.\-]+([A-Za-z][A-Za-z0-9\s,&'\-]{2,60})",
                sample_text[:1200],
                re.IGNORECASE,
            )
            if ch_t:
                chapter_num = ch_t.group(1)
                chapter_name = ch_t.group(2).splitlines()[0].strip(" .-")

    return {
        "grade": grade,
        "subject": subject,
        "chapter_num": chapter_num,
        "chapter": chapter_name,
    }


def _detect_tesseract_langs() -> List[str]:
    if not shutil.which("tesseract"):
        return []
    try:
        proc = subprocess.run(
            ["tesseract", "--list-langs"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        langs = []
        for line in out.splitlines():
            s = line.strip()
            if s and not s.lower().startswith("list of available"):
                langs.append(s)
        return langs
    except Exception:
        return []


def _select_ocr_backend(requested: str, requested_lang: str) -> Dict[str, Any]:
    req = (requested or "auto").strip().lower()
    if req == "none":
        return {"backend": "none", "available": False, "langs": [], "missing_langs": [], "reason": "OCR disabled"}

    if req in ("auto", "rapidocr"):
        for mod_name in ("rapidocr", "rapidocr_onnxruntime"):
            try:
                importlib.import_module(mod_name)
                return {
                    "backend": "rapidocr",
                    "module": mod_name,
                    "available": True,
                    "langs": ["en"],
                    "missing_langs": [],
                    "reason": None,
                }
            except ImportError:
                continue
        if req == "rapidocr":
            return {
                "backend": "rapidocr",
                "available": False,
                "langs": [],
                "missing_langs": [],
                "reason": "rapidocr is not installed in .venv",
            }

    if req in ("auto", "tesseract"):
        if not shutil.which("tesseract"):
            return {
                "backend": "tesseract",
                "available": False,
                "langs": [],
                "missing_langs": [],
                "reason": "tesseract binary not found on PATH",
            }
        installed = _detect_tesseract_langs()
        wanted = [l.strip() for l in requested_lang.split("+") if l.strip()]
        matched = [l for l in wanted if l in installed]
        missing = [l for l in wanted if l not in installed]
        if matched:
            return {
                "backend": "tesseract",
                "available": True,
                "langs": matched,
                "missing_langs": missing,
                "reason": None,
            }
        return {
            "backend": "tesseract",
            "available": False,
            "langs": installed,
            "missing_langs": missing or wanted,
            "reason": f"tesseract missing requested language pack(s): {', '.join(missing or wanted)} (installed: {', '.join(installed) or 'none'})",
        }

    return {"backend": req, "available": False, "langs": [], "missing_langs": [], "reason": f"Unknown OCR backend: {req}"}


def _run_ocr_on_image(image_path: str, backend_info: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    backend = backend_info["backend"]
    if not backend_info.get("available"):
        return "", backend_info.get("reason")

    if backend == "rapidocr":
        mod_name = backend_info.get("module") or "rapidocr"
        try:
            if mod_name not in _RAPIDOCR_CACHE:
                rapidocr_mod = importlib.import_module(mod_name)
                RapidOCR = getattr(rapidocr_mod, "RapidOCR")
                _RAPIDOCR_CACHE[mod_name] = RapidOCR()
            engine = _RAPIDOCR_CACHE[mod_name]
            out = engine(image_path)
            if out is None:
                return "", None
            # rapidocr >= 3.x returns an object with `.txts`
            if hasattr(out, "txts"):
                txts = out.txts or []
                lines = [str(t).strip() for t in txts if str(t).strip()]
                return "\n".join(lines), None
            # Legacy rapidocr_onnxruntime returns (results, elapse)
            res = out[0] if isinstance(out, tuple) else out
            if not res:
                return "", None
            lines = [item[1].strip() for item in res if len(item) >= 2 and str(item[1]).strip()]
            return "\n".join(lines), None
        except Exception as e:
            return "", str(e)

    if backend == "tesseract":
        lang_str = "+".join(backend_info["langs"])
        try:
            proc = subprocess.run(
                ["tesseract", image_path, "stdout", "-l", lang_str, "--psm", "6"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.returncode != 0:
                return "", (proc.stderr or "tesseract failed").strip()[:200]
            return proc.stdout or "", None
        except Exception as e:
            return "", str(e)

    return "", f"Unsupported OCR backend: {backend}"


def _load_syllabus_entries(syllabus_dir: str = _SYLLABUS_DIR) -> List[Dict[str, Any]]:
    if not os.path.isdir(syllabus_dir):
        return []
    entries: List[Dict[str, Any]] = []
    for path in sorted(glob.glob(os.path.join(syllabus_dir, "*.json"))):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                entries.extend(item for item in data if isinstance(item, dict))
            elif isinstance(data, dict):
                if isinstance(data.get("chapters"), list):
                    entries.extend(item for item in data["chapters"] if isinstance(item, dict))
                else:
                    entries.append(data)
        except Exception:
            continue
    return entries


def _match_syllabus(
    guessed: Dict[str, Any],
    syllabus_dir: str = _SYLLABUS_DIR,
) -> Optional[Dict[str, Any]]:
    grade = (guessed.get("grade") or "").strip().lower()
    subject = (guessed.get("subject") or "").strip().lower()
    ch_num = str(guessed.get("chapter_num") or "").strip()
    ch_name = (guessed.get("chapter") or "").strip().lower()
    if not (grade and subject and (ch_num or ch_name)):
        return None

    for entry in _load_syllabus_entries(syllabus_dir):
        e_grade = str(entry.get("grade", "")).strip().lower()
        e_subj = str(entry.get("subject", "")).strip().lower()
        e_num = str(entry.get("chapter_num", "")).strip()
        e_name = str(entry.get("chapter", "")).strip().lower()
        if e_grade != grade or e_subj != subject:
            continue
        if (ch_num and e_num == ch_num) or (ch_name and e_name and (ch_name in e_name or e_name in ch_name)):
            return entry
    return None


def _extract_lines_and_headings(
    page_texts: List[str],
    spans_cache: List[Tuple[float, str]],
    font_sizes: List[float],
    total_pages: int,
) -> Dict[str, Any]:
    # Detect repeated headers/footers across >= 3 pages
    page_line_counts: Counter = Counter()
    if total_pages >= 3:
        for txt in page_texts:
            unique_lines = {_normalize_line(ln).lower() for ln in txt.splitlines() if ln.strip()}
            for key in unique_lines:
                if len(key) >= 4:
                    page_line_counts[key] += 1
    repeated_noise = {k for k, cnt in page_line_counts.items() if cnt >= max(3, int(total_pages * 0.5))}

    headings: List[str] = []
    seen_headings = set()
    definitions: List[str] = []
    seen_defs = set()
    formulas: List[str] = []
    seen_formulas = set()
    formula_warnings: List[str] = []
    garbled_count = 0
    total_lines = 0

    def _add_heading(raw: str) -> None:
        norm = _normalize_line(raw)
        key = norm.lower()
        if (
            len(norm) < 4
            or len(norm) > 85
            or key in seen_headings
            or key in repeated_noise
            or _is_noisy_line(norm)
        ):
            return
        seen_headings.add(key)
        headings.append(norm)

    # 1. Font-size based headings (best for digital PDFs)
    if font_sizes:
        sorted_sz = sorted(font_sizes)
        median_sz = sorted_sz[len(sorted_sz) // 2]
        threshold = max(median_sz * 1.18, median_sz + 1.5)
        for sz, txt in spans_cache:
            if sz >= threshold:
                _add_heading(txt)
                if len(headings) >= 25:
                    break

    # 2. Scan cleaned text lines for numbered headings, definitions, formulas, and garbled OCR
    for txt in page_texts:
        for line in txt.splitlines():
            lc = " ".join(line.split()).strip()
            if not lc:
                continue
            total_lines += 1
            if _is_garbled_ocr_line(lc):
                garbled_count += 1
            low = _normalize_line(lc).lower()
            if low in repeated_noise or WATERMARK_RE.search(lc):
                continue

            # Formula lines
            if 4 <= len(lc) <= 100 and any(sym in lc for sym in MATH_SYMBOLS):
                if lc not in seen_formulas and len(formulas) < 40:
                    seen_formulas.add(lc)
                    formulas.append(lc)
                    bal_err = _check_formula_balance(lc)
                    if bal_err:
                        formula_warnings.append(bal_err)

            # Verbatim definitions/laws/key points (never rewritten)
            if 20 <= len(lc) <= 220 and DEFINITION_PATTERNS.search(lc):
                if low not in seen_defs and len(definitions) < 15 and not _is_garbled_ocr_line(lc):
                    seen_defs.add(low)
                    definitions.append(lc)

            # Fallback numbered/title headings (great for OCR output where font size is unavailable)
            # Exclude equation/value lines (containing '=', '≈', ';', '→', etc.)
            if len(headings) < 25 and not any(ch in lc for ch in ("=", "≈", ";", "→", "×", "÷")) and (
                NUMBERED_HEADING_RE.match(lc)
                or (len(lc) <= 60 and lc.endswith(":") and not _is_noisy_line(lc))
            ):
                _add_heading(lc)

    return {
        "headings": headings,
        "key_definitions": definitions,
        "candidate_formulas": formulas,
        "formula_warnings": formula_warnings,
        "repeated_noise_removed": len(repeated_noise),
        "garbled_lines": garbled_count,
        "total_lines": total_lines,
    }


def _build_anomalies(
    *,
    source_type: str,
    total_chars: int,
    guessed: Dict[str, Any],
    headings: List[str],
    ocr_info: Dict[str, Any],
    ocr_pages_attempted: int,
    ocr_errors: List[str],
    garbled_lines: int,
    total_lines: int,
    formula_warnings: List[str],
    syllabus_match: Optional[Dict[str, Any]],
) -> List[Dict[str, str]]:
    anomalies: List[Dict[str, str]] = []

    if ocr_pages_attempted > 0 and ocr_info.get("missing_langs"):
        anomalies.append({
            "code": "ocr_missing_lang",
            "severity": "warning",
            "message": f"OCR missing language pack(s): {', '.join(ocr_info['missing_langs'])}.",
        })

    if ocr_pages_attempted > 0 and not ocr_info.get("available"):
        anomalies.append({
            "code": "ocr_unavailable",
            "severity": "blocker",
            "message": ocr_info.get("reason") or "OCR backend unavailable for scanned/image content.",
        })

    if ocr_errors:
        anomalies.append({
            "code": "ocr_error",
            "severity": "warning",
            "message": f"OCR error on {len(ocr_errors)} page(s): {ocr_errors[0]}",
        })

    if total_chars == 0:
        anomalies.append({
            "code": "empty_extraction",
            "severity": "blocker",
            "message": f"No text extracted from {source_type}. Add OCR language packs or a curated data/syllabus entry.",
        })
    elif total_chars < 120:
        anomalies.append({
            "code": "low_text_density",
            "severity": "warning",
            "message": f"Only {total_chars} characters extracted; summary may be incomplete.",
        })

    if total_lines >= 5 and (garbled_lines / total_lines) > 0.2:
        anomalies.append({
            "code": "ocr_garbled_lines",
            "severity": "warning",
            "message": f"{garbled_lines}/{total_lines} extracted lines look garbled/noisy.",
        })

    missing_fields = [k for k in ("grade", "subject", "chapter_num", "chapter") if not guessed.get(k)]
    if missing_fields:
        anomalies.append({
            "code": "missing_metadata",
            "severity": "warning",
            "message": f"Could not auto-detect field(s): {', '.join(missing_fields)}.",
        })

    if not headings and not (syllabus_match and syllabus_match.get("topics")):
        anomalies.append({
            "code": "no_topics_found",
            "severity": "blocker",
            "message": "No section headings or syllabus topics found for topics_summary.",
        })

    for fw in formula_warnings[:3]:
        anomalies.append({
            "code": "formula_syntax_warning",
            "severity": "warning",
            "message": fw,
        })

    if syllabus_match and syllabus_match.get("topics") and headings:
        joined_extracted = " ".join(headings).lower()
        syllabus_topics = [str(t).strip() for t in syllabus_match["topics"] if str(t).strip()]
        hits = sum(1 for t in syllabus_topics if any(w in joined_extracted for w in t.lower().split() if len(w) >= 4))
        if syllabus_topics and hits == 0:
            anomalies.append({
                "code": "topic_syllabus_mismatch",
                "severity": "warning",
                "message": "Extracted headings did not overlap with matched data/syllabus chapter topics.",
            })

    return anomalies


def extract_metadata(
    source_path: str,
    max_pages: int = 30,
    use_markdown: bool = False,
    ocr: str = "auto",
    lang: str = "eng+hin",
    max_ocr_pages: int = 6,
    syllabus_dir: str = _SYLLABUS_DIR,
) -> Dict[str, Any]:
    """Extracts headings, verbatim definitions, formulas, topics & anomaly report from a PDF or image."""
    if not os.path.exists(source_path):
        raise FileNotFoundError(f"Source file not found: {source_path}")

    ext = os.path.splitext(source_path)[1].lower()
    is_image = ext in IMAGE_EXTENSIONS
    source_type = "image" if is_image else "pdf"

    ocr_info = _select_ocr_backend(ocr, lang)
    page_texts: List[str] = []
    font_sizes: List[float] = []
    spans_cache: List[Tuple[float, str]] = []
    ocr_pages_attempted = 0
    ocr_pages_used = 0
    ocr_errors: List[str] = []
    total_pages = 1
    scan_pages = 1

    if is_image:
        ocr_pages_attempted = 1
        txt, err = _run_ocr_on_image(source_path, ocr_info)
        if err and ocr_info.get("available"):
            ocr_errors.append(err)
        if txt.strip():
            ocr_pages_used = 1
        page_texts.append(txt)
    else:
        doc = fitz.open(source_path)
        total_pages = len(doc)
        scan_pages = min(total_pages, max_pages)
        tmp_dir: Optional[str] = None
        try:
            for i in range(scan_pages):
                page = doc[i]
                txt = (page.get_text("text") or "").strip()

                # Trigger local OCR fallback only for sparse/scanned pages
                if len(txt) < 40 and ocr_pages_attempted < max_ocr_pages and ocr != "none":
                    ocr_pages_attempted += 1
                    if ocr_info.get("available"):
                        if tmp_dir is None:
                            tmp_dir = tempfile.mkdtemp(prefix="bs_ocr_")
                        img_path = os.path.join(tmp_dir, f"page_{i + 1}.png")
                        pix = page.get_pixmap(matrix=fitz.Matrix(200 / 72, 200 / 72), alpha=False)
                        pix.save(img_path)
                        ocr_txt, err = _run_ocr_on_image(img_path, ocr_info)
                        if err:
                            ocr_errors.append(err)
                        elif len(ocr_txt.strip()) > len(txt):
                            txt = ocr_txt.strip()
                            ocr_pages_used += 1

                page_texts.append(txt)

                try:
                    pdict = page.get_text("dict")
                    for b in pdict.get("blocks", []):
                        for ln in b.get("lines", []):
                            line_text = "".join(sp.get("text", "") for sp in ln.get("spans", [])).strip()
                            max_sz = max((sp.get("size", 0.0) for sp in ln.get("spans", [])), default=0.0)
                            if max_sz > 0 and line_text:
                                font_sizes.append(max_sz)
                                if 3 <= len(line_text) <= 85:
                                    spans_cache.append((max_sz, line_text))
                except Exception:
                    continue
        finally:
            doc.close()
            if tmp_dir and os.path.isdir(tmp_dir):
                shutil.rmtree(tmp_dir, ignore_errors=True)

    extracted = _extract_lines_and_headings(page_texts, spans_cache, font_sizes, total_pages)
    sample_text = "\n".join(t[:2000] for t in page_texts[:4] if t.strip())
    total_chars = sum(len(t.strip()) for t in page_texts)

    guessed = _guess_from_filename_and_text(source_path, sample_text)
    syllabus_match = _match_syllabus(guessed, syllabus_dir=syllabus_dir)
    verified_topics = [str(t).strip() for t in (syllabus_match or {}).get("topics", []) if str(t).strip()]

    # Prefer curated human syllabus topics if available and OCR/extraction is sparse or noisy
    if verified_topics and (not extracted["headings"] or ocr_pages_used > 0):
        topics_summary = ", ".join(verified_topics[:10])
        topics_source = "syllabus"
    elif extracted["headings"]:
        topics_summary = ", ".join(extracted["headings"][:10])
        topics_source = "ocr" if ocr_pages_used > 0 else "pdf_text"
    else:
        topics_summary = ""
        topics_source = "none"

    anomalies = _build_anomalies(
        source_type=source_type,
        total_chars=total_chars,
        guessed=guessed,
        headings=extracted["headings"],
        ocr_info=ocr_info,
        ocr_pages_attempted=ocr_pages_attempted,
        ocr_errors=ocr_errors,
        garbled_lines=extracted["garbled_lines"],
        total_lines=extracted["total_lines"],
        formula_warnings=extracted["formula_warnings"],
        syllabus_match=syllabus_match,
    )

    blockers = [a for a in anomalies if a["severity"] == "blocker"]
    verification_status = "needs_ai_review" if anomalies else "clean"

    title_parts = ["NCERT"]
    if guessed["grade"]:
        title_parts.append(guessed["grade"])
    if guessed["subject"]:
        title_parts.append(guessed["subject"])
    if guessed["chapter_num"]:
        title_parts.append(f"Chapter {guessed['chapter_num']}")
    if guessed["chapter"]:
        title_parts.append(guessed["chapter"])
    title_parts.append("Notes")
    suggested_title = " ".join(title_parts)

    # Compact checklist for AI anomaly verification (keeps token usage tiny)
    review_checklist = [
        f"Verify detected title/fields: {suggested_title} ({guessed})",
        f"Verify topics_summary ({topics_source}): {topics_summary or '[EMPTY]'}",
    ]
    for a in anomalies:
        review_checklist.append(f"[{a['severity'].upper()}] {a['code']}: {a['message']}")

    result: Dict[str, Any] = {
        "source_path": os.path.abspath(source_path),
        "pdf_path": os.path.abspath(source_path),  # backward compatibility
        "source_type": source_type,
        "total_pages": total_pages,
        "scanned_pages": scan_pages,
        "total_chars": total_chars,
        "ocr": {
            "backend": ocr_info["backend"],
            "available": ocr_info.get("available", False),
            "langs": ocr_info.get("langs", []),
            "missing_langs": ocr_info.get("missing_langs", []),
            "pages_attempted": ocr_pages_attempted,
            "pages_used": ocr_pages_used,
            "errors": ocr_errors,
        },
        "guessed": guessed,
        "suggested_title": suggested_title,
        "suggested_slug": _slugify(suggested_title),
        "topics_summary": topics_summary,
        "topics_source": topics_source,
        "verified_topics": verified_topics,
        "headings": extracted["headings"],
        "key_definitions": extracted["key_definitions"],
        "candidate_formulas": extracted["candidate_formulas"],
        "repeated_noise_removed": extracted["repeated_noise_removed"],
        "anomalies": anomalies,
        "blocker_count": len(blockers),
        "verification_status": verification_status,
        "ai_verified": False,
        "review_checklist": review_checklist,
    }

    if use_markdown and not is_image:
        try:
            import pymupdf4llm

            result["markdown_preview"] = pymupdf4llm.to_markdown(
                source_path, pages=list(range(min(3, total_pages)))
            )[:6000]
        except Exception as e:
            result["markdown_error"] = str(e)

    return result


def extract_pdf_metadata(
    pdf_path: str,
    max_pages: int = 30,
    use_markdown: bool = False,
    ocr: str = "auto",
    lang: str = "eng+hin",
    max_ocr_pages: int = 6,
) -> Dict[str, Any]:
    """Backward-compatible wrapper around `extract_metadata`."""
    return extract_metadata(
        source_path=pdf_path,
        max_pages=max_pages,
        use_markdown=use_markdown,
        ocr=ocr,
        lang=lang,
        max_ocr_pages=max_ocr_pages,
    )


def mark_extraction_verified(report: Dict[str, Any], note: str = "") -> Dict[str, Any]:
    """Marks an extraction report as AI-verified after anomaly review."""
    updated = dict(report)
    updated["ai_verified"] = True
    updated["verification_status"] = "ai_verified"
    if note:
        updated["verification_note"] = note
    return updated
