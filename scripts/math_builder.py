#!/usr/bin/env python3
r"""
BoardStudy Gutenberg Math Block Builder & Verifier.

Loads verified formulas from `data/formulas/*.json` and validates:
- Known mathematical error patterns
- Balanced `{}` braces, `\left` / `\right`, and `\begin{...}` / `\end{...}`
- Well-formed MathML XML
- Raw unrendered LaTeX collisions inside standard `<p>` paragraphs
"""

import glob
import html
import json
import os
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_FORMULAS_DIR = os.path.join(_ROOT_DIR, "data", "formulas")


def load_verified_formulas(formulas_dir: str = _FORMULAS_DIR) -> Dict[str, List[Dict[str, Any]]]:
    """Loads all modular formula packs from `data/formulas/*.json`."""
    library: Dict[str, List[Dict[str, Any]]] = {}
    if not os.path.isdir(formulas_dir):
        return library
    for path in sorted(glob.glob(os.path.join(formulas_dir, "*.json"))):
        try:
            with open(path, "r", encoding="utf-8") as f:
                chunk = json.load(f)
                if isinstance(chunk, dict):
                    for key, items in chunk.items():
                        library[key.lower()] = items
        except Exception:
            continue
    return library


VERIFIED_FORMULAS: Dict[str, List[Dict[str, Any]]] = load_verified_formulas()

RAW_LATEX_PATTERN = re.compile(
    r"\\(?:frac|sqrt|Delta|sum|int|log|lim|begin|end|theta|alpha|beta|gamma|pi|cdot|times|left|right|text|overline)\b"
)


def _check_balanced_braces(latex: str) -> bool:
    depth = 0
    escaped = False
    for ch in latex:
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _check_balanced_environments(latex: str) -> List[str]:
    errors: List[str] = []
    begins = re.findall(r"\\begin\{([^}]+)\}", latex)
    ends = re.findall(r"\\end\{([^}]+)\}", latex)
    if sorted(begins) != sorted(ends):
        errors.append(f"Unbalanced LaTeX environment(s): begin={begins}, end={ends}.")
    left_count = len(re.findall(r"\\left(?![a-zA-Z])", latex))
    right_count = len(re.findall(r"\\right(?![a-zA-Z])", latex))
    if left_count != right_count:
        errors.append(f"Unbalanced \\left ({left_count}) / \\right ({right_count}) delimiters.")
    return errors


def verify_mathml_xml(mathml_inner: str) -> List[str]:
    """Checks that MathML markup parses cleanly as XML."""
    if not mathml_inner.strip():
        return []
    try:
        ET.fromstring(f"<math>{mathml_inner}</math>")
        return []
    except ET.ParseError as e:
        return [f"Malformed MathML XML: {e}"]


def find_raw_latex_collisions(content: str) -> List[str]:
    """Detects raw unrendered LaTeX commands inside standard <p> paragraphs (outside wp:math)."""
    stripped = re.sub(r"<!-- wp:math\b.*?<!-- /wp:math -->", "", content, flags=re.DOTALL)
    hits: List[str] = []
    for p_html in re.findall(r"<p\b[^>]*>(.*?)</p>", stripped, flags=re.DOTALL | re.IGNORECASE):
        for match in RAW_LATEX_PATTERN.findall(p_html):
            if match not in hits:
                hits.append(match)
    return hits


def verify_formula_accuracy(latex: str) -> List[str]:
    """Runs strict checks against common mathematical mistakes and syntax bugs."""
    errors: List[str] = []
    if re.search(r"\(\s*x\s*-\s*y\s*\)\s*\(\s*x\s*-\s*y\s*\)\s*=\s*x\^?2\s*-\s*y\^?2", latex):
        errors.append("Invalid identity: (x - y)(x - y) = x^2 - y^2 (must be (x - y)(x + y)).")
    if "&amp;amp;" in latex:
        errors.append("Double-escaped ampersand detected in LaTeX string (&amp;amp;).")
    if re.search(r"Average\s*=\s*y\b", latex):
        errors.append("Invalid midpoint expression: Average cannot be equated directly to y.")
    if not _check_balanced_braces(latex):
        errors.append("Unbalanced curly braces '{}' in LaTeX expression.")
    errors.extend(_check_balanced_environments(latex))
    return errors


def make_math_block(latex: str, mathml_inner: str = "") -> str:
    """Constructs a Gutenberg `wp:math` block with verified LaTeX and well-formed escaped MathML."""
    errors = verify_formula_accuracy(latex)
    if mathml_inner:
        errors.extend(verify_mathml_xml(mathml_inner))
    if errors:
        raise ValueError(f"Formula validation failed: {'; '.join(errors)}")

    attrs = json.dumps({"latex": latex}, ensure_ascii=False)
    escaped_latex = html.escape(latex, quote=False)
    if not mathml_inner:
        mathml_inner = f"<mrow><mtext>{escaped_latex}</mtext></mrow>"

    return (
        f'<!-- wp:math {attrs} -->\n'
        f'<div class="wp-block-math"><math display="block"><semantics>{mathml_inner}'
        f'<annotation encoding="application/x-tex">{escaped_latex}</annotation></semantics></math></div>\n'
        '<!-- /wp:math -->'
    )


def list_formulas(subject: str = "") -> Dict[str, List[Dict[str, Any]]]:
    """Lists verified formulas, optionally filtered by subject JSON filename."""
    if not subject:
        return dict(VERIFIED_FORMULAS)
    target = os.path.join(_FORMULAS_DIR, f"{subject.lower().strip()}.json")
    if not os.path.exists(target):
        return {}
    with open(target, "r", encoding="utf-8") as f:
        return json.load(f)


def build_topic_formula_section(chapter_key: str) -> str:
    """Generates Gutenberg HTML blocks with verified definitions and formulas for a chapter key."""
    key = chapter_key.lower().replace(" ", "_").replace("-", "_")
    matched_formulas = None
    for k, items in VERIFIED_FORMULAS.items():
        if k in key or key in k:
            matched_formulas = items
            break

    if not matched_formulas:
        return ""

    blocks = []
    for i, item in enumerate(matched_formulas, 1):
        p = f'<!-- wp:paragraph -->\n<p><strong>{i}. {item["topic"]}:</strong> {item["desc"]}</p>\n<!-- /wp:paragraph -->'
        m = make_math_block(item["latex"], item.get("mathml", ""))
        blocks.extend([p, m])

    return "\n\n".join(blocks)
