#!/usr/bin/env python3
"""
BoardStudy Live-Site ROI Prioritizer (`scripts/roi_prioritizer.py`).

Closes the performance feedback loop by ingesting exported Rank Math SEO scores,
404 logs, traffic/keyword metrics, and WooCommerce product stats into SQLite
`site_metrics`, then ranking the highest-ROI updates for BoardStudy.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from scripts.context_db import list_site_metrics, upsert_site_metric


def _safe_int(val: Any, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def ingest_site_metrics(payload: Any, db_path: Optional[str] = None) -> Dict[str, int]:
    """
    Ingest a JSON export dict or list into SQLite `site_metrics`.

    Accepts:
    - List of post/metric dicts
    - Dict containing any of: `posts`, `seo_scores`, `errors_404`, `products`
    """
    counts = {"posts": 0, "seo_scores": 0, "errors_404": 0, "products": 0}

    def _upsert_post_row(row: Dict[str, Any], default_type: str = "post") -> None:
        post_id = row.get("post_id") or row.get("id")
        slug = str(row.get("slug") or row.get("uri") or "").strip("/")
        key = f"post:{post_id}" if post_id else (f"slug:{slug}" if slug else "")
        if not key:
            return
        seo_raw = row.get("seo_score")
        if seo_raw is None:
            seo_raw = row.get("rank_math_seo_score")
        seo_score = _safe_int(seo_raw, -1) if seo_raw is not None else None
        if seo_score is not None and seo_score < 0:
            seo_score = None
        rel = row.get("related_product_id") or row.get("related_product")
        rel_id = _safe_int(rel, 0) if rel else None
        upsert_site_metric(
            key,
            post_id=_safe_int(post_id, 0) or None,
            slug=slug,
            title=str(row.get("title") or slug),
            post_type=str(row.get("post_type") or default_type),
            seo_score=seo_score,
            focus_keyword=str(row.get("focus_keyword") or row.get("rank_math_focus_keyword") or ""),
            traffic_clicks=_safe_int(row.get("traffic_clicks") or row.get("clicks"), 0),
            impressions=_safe_int(row.get("impressions"), 0),
            revenue_inr=_safe_float(row.get("revenue_inr") or row.get("revenue"), 0.0),
            related_product_id=rel_id or None,
            is_404=bool(row.get("is_404", False)),
            notes=str(row.get("notes") or ""),
            db_path=db_path,
        )

    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                _upsert_post_row(item)
                counts["posts"] += 1
        return counts

    if not isinstance(payload, dict):
        return counts

    for item in payload.get("posts") or []:
        if isinstance(item, dict):
            _upsert_post_row(item, default_type="post")
            counts["posts"] += 1

    for item in payload.get("seo_scores") or []:
        if isinstance(item, dict):
            _upsert_post_row(item, default_type="post")
            counts["seo_scores"] += 1

    for item in payload.get("errors_404") or []:
        if isinstance(item, dict):
            uri = str(item.get("uri") or item.get("url") or item.get("slug") or "").strip()
            if not uri:
                continue
            hits = _safe_int(item.get("hits") or item.get("times_accessed"), 1)
            upsert_site_metric(
                f"404:{uri}",
                slug=uri,
                title=f"404: {uri}",
                post_type="404",
                traffic_clicks=hits,
                is_404=True,
                notes=f"404 hit count: {hits}",
                db_path=db_path,
            )
            counts["errors_404"] += 1

    for item in payload.get("products") or []:
        if isinstance(item, dict):
            pid = item.get("product_id") or item.get("id")
            slug = str(item.get("slug") or "").strip("/")
            key = f"product:{pid}" if pid else (f"product_slug:{slug}" if slug else "")
            if not key:
                continue
            upsert_site_metric(
                key,
                post_id=_safe_int(pid, 0) or None,
                slug=slug,
                title=str(item.get("title") or item.get("name") or slug),
                post_type="product",
                traffic_clicks=_safe_int(item.get("orders") or item.get("sales"), 0),
                revenue_inr=_safe_float(item.get("revenue_inr") or item.get("total_revenue") or item.get("revenue"), 0.0),
                related_product_id=_safe_int(pid, 0) or None,
                notes=str(item.get("notes") or ""),
                db_path=db_path,
            )
            counts["products"] += 1

    return counts


def ingest_site_metrics_file(json_path: str, db_path: Optional[str] = None) -> Dict[str, int]:
    with open(json_path, "r", encoding="utf-8") as f:
        payload = json.load(f)
    return ingest_site_metrics(payload, db_path=db_path)


def score_metric_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Compute a deterministic ROI priority score (0-100+) and recommended action."""
    score = 0
    reasons: List[str] = []
    post_type = str(row.get("post_type") or "post")
    clicks = _safe_int(row.get("traffic_clicks"), 0)
    impressions = _safe_int(row.get("impressions"), 0)
    seo_score = row.get("seo_score")
    related_id = row.get("related_product_id")
    revenue = _safe_float(row.get("revenue_inr"), 0.0)
    is_404 = bool(row.get("is_404"))

    if is_404:
        score += 35 + min(30, clicks)
        reasons.append(f"Active 404 ({clicks} hit(s))")
        action = "fix_404"
    elif post_type == "product":
        if revenue > 0:
            score += 25 + min(35, int(revenue / 500))
            reasons.append(f"Revenue-generating bundle (₹{revenue:.0f})")
        action = "expand_bundle_links"
    else:
        action = "review"
        if not related_id and (clicks >= 20 or impressions >= 200):
            score += 40
            reasons.append(f"High traffic ({clicks} clicks / {impressions} impr) with no linked bundle")
            action = "link_bundle"
        elif not related_id:
            score += 15
            reasons.append("Missing related_product bundle link")
            if action == "review":
                action = "link_bundle"

        if seo_score is not None:
            if seo_score < 60:
                score += 30
                reasons.append(f"Low Rank Math SEO score ({seo_score}/100)")
                if action == "review":
                    action = "improve_seo"
            elif seo_score < 75:
                score += 15
                reasons.append(f"Moderate SEO score ({seo_score}/100)")
                if action == "review":
                    action = "improve_seo"

        if clicks >= 50:
            score += 20
            reasons.append(f"Top traffic post ({clicks} clicks)")
        elif impressions >= 500 and clicks < 25:
            score += 20
            reasons.append(f"High impressions ({impressions}) with low CTR")
            if action == "review":
                action = "improve_seo"

    return {
        "post_key": row.get("post_key"),
        "post_id": row.get("post_id"),
        "post_type": post_type,
        "slug": row.get("slug"),
        "title": row.get("title"),
        "roi_score": score,
        "action": action,
        "reasons": reasons,
    }


def get_roi_queue(limit: int = 20, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return top `limit` highest-ROI site updates ordered descending by `roi_score`."""
    rows = list_site_metrics(db_path=db_path)
    scored = [score_metric_row(r) for r in rows]
    scored = [item for item in scored if item["roi_score"] > 0]
    scored.sort(key=lambda x: (-x["roi_score"], str(x.get("title") or "")))
    return scored[: max(1, int(limit))]
