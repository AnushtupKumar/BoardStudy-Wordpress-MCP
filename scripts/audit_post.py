#!/usr/bin/env python3
"""
BoardStudy Post Quality & Anti-AI Audit Engine
Audits posts against all GEMINI.md quality, accessibility, SEO, formula, and authentic human voice rules.
"""

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

from scripts.math_builder import find_raw_latex_collisions, verify_formula_accuracy
from scripts.playbook_ops import check_deliverable_text, check_related_product

AI_RED_FLAGS = [
    "delve into",
    "delves into",
    "embark on",
    "embark on a journey",
    "in this fast-paced",
    "tapestry",
    "testament to",
    "it is worth noting",
    "in summary,",
    "in conclusion,",
    "let us explore",
    "unlock the secrets",
    "game-changer",
    "beacon of",
    "ever-evolving",
]

GALLERY_REGEX = re.compile(
    r"<!-- wp:uagb/image-gallery\s+({.*?})\s*(?:/-->|-->)",
    re.DOTALL,
)


def _count_intro_paragraphs(content: str) -> int:
    toc_idx = content.find("wp:rank-math/toc-block")
    prefix = content[:toc_idx] if toc_idx != -1 else content
    return len(re.findall(r"<!-- wp:paragraph\b.*?<!-- /wp:paragraph -->", prefix, re.DOTALL))


def audit_post_content(
    post_data: Dict[str, Any],
    allow_publish: bool = False,
    extraction_report: Optional[Dict[str, Any]] = None,
    confirm_verified: bool = False,
) -> Dict[str, Any]:
    """
    Audits a post payload or WordPress post object against GEMINI.md guidelines.
    Returns structured report with score (0-100), blockers (`issues`), and `warnings`.
    """
    title = post_data.get("title", "") or ""
    slug = post_data.get("slug", "") or ""
    status = str(post_data.get("status", "draft") or "draft").lower()
    content = post_data.get("content", "") or ""
    excerpt = (post_data.get("excerpt") or post_data.get("post_excerpt") or "").strip()
    meta = post_data.get("meta") or {}
    featured_media = post_data.get("featured_media")

    issues: List[str] = []
    warnings: List[str] = []
    checks: Dict[str, Any] = {}
    score = 100

    # 1. Draft status enforcement
    if status != "draft" and not allow_publish:
        checks["status"] = "FAIL"
        issues.append(f"Post status is '{status}' (must be 'draft' for editorial review).")
        score -= 20
    else:
        checks["status"] = "PASS"

    # 2. Slug formatting & grade mismatch check
    slug_issues: List[str] = []
    if not slug:
        slug_issues.append("Permalink slug is empty.")
    if "circel" in slug:
        slug_issues.append("Typo in slug: 'circel' instead of 'circle'.")
    grade_match = re.search(r"class\s*(\d+)", title, re.IGNORECASE)
    if grade_match:
        expected_grade = f"class-{grade_match.group(1)}"
        if "class-" in slug and expected_grade not in slug:
            slug_issues.append(
                f"Potential grade mismatch in slug: expected '{expected_grade}' in slug '{slug}'."
            )
    checks["slug"] = "PASS" if not slug_issues else "FAIL"
    if slug_issues:
        issues.extend(slug_issues)
        score -= 15

    # 3. Rank Math Table of Contents block
    has_toc = "wp:rank-math/toc-block" in content
    checks["table_of_contents"] = "PASS" if has_toc else "FAIL"
    if not has_toc:
        issues.append("Missing Rank Math Table of Contents block ('wp:rank-math/toc-block').")
        score -= 10

    # 4. Introductory paragraph count (must be exactly 2 before TOC)
    intro_count = _count_intro_paragraphs(content)
    checks["intro_paragraphs"] = intro_count
    if has_toc and intro_count != 2:
        issues.append(f"Expected exactly 2 intro paragraphs before TOC, found {intro_count}.")
        score -= 15

    # 5. Anti-AI Authentic Voice (BLOCKER)
    lower_content = content.lower()
    ai_flags_found = [flag for flag in AI_RED_FLAGS if flag in lower_content]
    checks["anti_ai_voice"] = "PASS" if not ai_flags_found else "FAIL"
    if ai_flags_found:
        issues.append(
            f"Generic AI phrasing detected: {', '.join(ai_flags_found)}. Use authentic BoardStudy templates."
        )
        score -= 20

    # 6. Spectra Gallery, Alt Tags & Placeholder Detection
    gallery_matches = GALLERY_REGEX.findall(content)
    checks["gallery_present"] = "PASS" if gallery_matches else "WARN"
    missing_alt_count = 0
    placeholder_count = 0
    total_images_in_gallery = 0
    seen_ids = set()
    duplicate_ids = 0

    for gm in gallery_matches:
        try:
            attrs = json.loads(gm)
            media = attrs.get("mediaGallery", [])
            total_images_in_gallery += len(media)
            for item in media:
                alt = str(item.get("alt", "")).strip()
                if not alt:
                    missing_alt_count += 1
                item_id = int(item.get("id") or 0)
                item_url = str(item.get("url", "")).strip()
                if item_id <= 0 or not item_url:
                    placeholder_count += 1
                elif item_id in seen_ids:
                    duplicate_ids += 1
                else:
                    seen_ids.add(item_id)
        except Exception:
            warnings.append("Failed to parse Spectra gallery JSON delimiter.")
            score -= 5

    checks["images_count"] = total_images_in_gallery
    checks["missing_alt_tags"] = missing_alt_count
    checks["placeholder_images"] = placeholder_count
    checks["duplicate_image_ids"] = duplicate_ids
    if not gallery_matches:
        warnings.append("No Spectra image gallery block ('wp:uagb/image-gallery') found.")
        score -= 5
    if missing_alt_count > 0:
        issues.append(f"{missing_alt_count} gallery image(s) have missing or empty alt tags.")
        score -= 15
    if placeholder_count > 0:
        issues.append(
            f"{placeholder_count} gallery image(s) use placeholder ID 0 or empty URL (upload images before publishing)."
        )
        score -= 20
    if duplicate_ids > 0:
        warnings.append(f"{duplicate_ids} duplicate attachment ID(s) detected in gallery.")
        score -= 5

    # 7. Math & Formula Accuracy + Raw LaTeX Collisions
    math_issues: List[str] = []
    math_issues.extend(verify_formula_accuracy(content))
    raw_latex = find_raw_latex_collisions(content)
    if raw_latex:
        math_issues.append(
            f"Raw unrendered LaTeX command(s) inside <p> paragraph: {', '.join(raw_latex)}."
        )
    checks["math_accuracy"] = "PASS" if not math_issues else "FAIL"
    if math_issues:
        issues.extend(math_issues)
        score -= 15

    # 8. SEO Metadata & Interlinking
    seo_warnings: List[str] = []
    if not excerpt or len(excerpt) < 15:
        seo_warnings.append("Custom excerpt is empty or very short.")
        score -= 5
    if not meta.get("rank_math_focus_keyword"):
        seo_warnings.append("Missing meta.rank_math_focus_keyword.")
        score -= 5
    if not meta.get("rank_math_description"):
        seo_warnings.append("Missing meta.rank_math_description.")
        score -= 5
    if not featured_media:
        seo_warnings.append("No featured_media banner attachment ID set.")
        score -= 5
    rel_meta = meta.get("related_product")
    rel_top = post_data.get("related_product")
    rel_val = rel_meta if (rel_meta is not None and str(rel_meta).strip() != "") else rel_top
    placeholder_err = check_related_product(rel_val) if (rel_val is not None and str(rel_val).strip() != "") else None
    if placeholder_err:
        issues.append(placeholder_err)
        checks["related_product"] = "FAIL"
        score -= 10
    elif not rel_val:
        seo_warnings.append("No related_product WooCommerce ID linked.")
        checks["related_product"] = "WARN"
        score -= 5
    else:
        checks["related_product"] = "PASS"
    checks["seo_metadata"] = "PASS" if not seo_warnings else "WARN"
    warnings.extend(seo_warnings)

    # 8b. Executable Playbook Rules (Rule #3 / Rule #6) on visible text only
    visible_text = re.sub(r"<!--.*?-->", " ", content, flags=re.DOTALL)
    visible_text = re.sub(r"<[^>]+>", " ", visible_text)
    pb_check = check_deliverable_text(f"{excerpt}\n{visible_text}", context="post content/excerpt")
    checks["playbook_rules"] = "PASS" if pb_check["ok"] else "WARN"
    if not pb_check["ok"]:
        warnings.extend(pb_check["issues"])
        score -= 5

    # 9. Extraction Anomaly Verification Gate (optional report before writing post)
    if extraction_report is not None:
        ext_anomalies = extraction_report.get("anomalies") or []
        ext_blockers = [a for a in ext_anomalies if a.get("severity") == "blocker"]
        ext_verified = bool(extraction_report.get("ai_verified")) or confirm_verified
        if ext_verified:
            checks["extraction_verified"] = "PASS"
        elif ext_blockers:
            checks["extraction_verified"] = "FAIL"
            for a in ext_blockers:
                issues.append(f"Unverified extraction blocker [{a.get('code')}]: {a.get('message')}")
            score -= 15
        elif ext_anomalies:
            checks["extraction_verified"] = "FAIL"
            issues.append(
                f"Extraction report has {len(ext_anomalies)} unverified anomaly warning(s). "
                "Review anomalies and re-run with ai_verified=true or --confirm-verified."
            )
            score -= 10
        else:
            checks["extraction_verified"] = "PASS"

    score = max(0, min(100, score))
    passed = len(issues) == 0

    return {
        "title": title,
        "slug": slug,
        "status": status,
        "score": score,
        "passed": passed,
        "issues": issues,
        "warnings": warnings,
        "checks": checks,
    }


def format_audit_report(report: Dict[str, Any]) -> str:
    """Formats audit report into clean structured report."""
    status_label = "✓ PASS" if report["passed"] else "✗ FAIL"
    lines = [
        "=" * 65,
        "BOARDSTUDY POST QUALITY AUDIT REPORT",
        "=" * 65,
        f"Title:          {report['title']}",
        f"Slug:           {report['slug']}",
        f"Overall Status: {status_label} (Score: {report['score']}/100)",
        "-" * 65,
        f"  [{report['checks'].get('status', 'N/A'):<4}] Draft Status:      {report.get('status', 'draft')}",
        f"  [{report['checks'].get('slug', 'N/A'):<4}] Permalink Slug:    {report['slug']}",
        f"  [{report['checks'].get('anti_ai_voice', 'N/A'):<4}] Anti-AI Voice:     Authentic copywriting check",
        f"  [{report['checks'].get('table_of_contents', 'N/A'):<4}] Rank Math TOC:     Navigation block check",
        f"  [{'PASS' if report['checks'].get('intro_paragraphs') == 2 else 'FAIL':<4}] Intro Paragraphs:  {report['checks'].get('intro_paragraphs', 0)} (expected 2)",
        f"  [{'PASS' if report['checks'].get('missing_alt_tags', 0) == 0 and report['checks'].get('placeholder_images', 0) == 0 else 'FAIL':<4}] Spectra Gallery:   {report['checks'].get('images_count', 0)} images ({report['checks'].get('missing_alt_tags', 0)} missing alt, {report['checks'].get('placeholder_images', 0)} placeholder)",
        f"  [{report['checks'].get('math_accuracy', 'N/A'):<4}] Math Formulas:     Accuracy & raw-LaTeX check",
        f"  [{report['checks'].get('seo_metadata', 'N/A'):<4}] SEO Metadata:      Excerpt, Rank Math & related_product",
    ]
    if "extraction_verified" in report["checks"]:
        lines.append(
            f"  [{report['checks']['extraction_verified']:<4}] AI Anomaly Check:  Extraction report verification gate"
        )

    if report["issues"]:
        lines.append("-" * 65)
        lines.append("BLOCKERS (Must Fix):")
        for iss in report["issues"]:
            lines.append(f"  ✗ {iss}")

    if report["warnings"]:
        lines.append("-" * 65)
        lines.append("WARNINGS:")
        for w in report["warnings"]:
            lines.append(f"  ⚠ {w}")

    lines.append("=" * 65)
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit BoardStudy WordPress Post")
    parser.add_argument("file", help="Path to post payload JSON file")
    parser.add_argument("--json", action="store_true", help="Output structured JSON report")
    parser.add_argument("--allow-publish", action="store_true", help="Allow non-draft status")
    parser.add_argument("--extraction-report", default=None, help="Path to extraction report JSON for anomaly gate")
    parser.add_argument("--confirm-verified", action="store_true", help="Confirm AI has reviewed extraction anomalies")
    args = parser.parse_args()

    if not os.path.exists(args.file):
        print(f"Error: File not found {args.file}", file=sys.stderr)
        sys.exit(2)

    with open(args.file, "r", encoding="utf-8") as f:
        data = json.load(f)

    ext_report = None
    if args.extraction_report:
        if not os.path.exists(args.extraction_report):
            print(f"Error: Extraction report not found {args.extraction_report}", file=sys.stderr)
            sys.exit(2)
        with open(args.extraction_report, "r", encoding="utf-8") as f:
            ext_report = json.load(f)

    rep = audit_post_content(
        data,
        allow_publish=args.allow_publish,
        extraction_report=ext_report,
        confirm_verified=args.confirm_verified,
    )
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        print(format_audit_report(rep))

    if not rep["passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
