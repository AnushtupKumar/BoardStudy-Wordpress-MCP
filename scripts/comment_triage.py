#!/usr/bin/env python3
"""
BoardStudy Automated Comment Triage (100% Real AI Replies — Zero Templates).

Deterministic safety triage classifies pending comments first so spam links,
PII (emails/phones), privacy requests, payment issues, and bare noise are NEVER
sent for auto-reply.

Every reply-worthy comment (`thanks`, `pdf_request`, `doubt`) MUST be answered by
real AI — either:
- The running Antigravity agent via WordPress MCP (`--from-json ... --emit-mcp`, zero .env), OR
- Gemini 3.8 Flash (`GEMINI_API_KEY`) when running standalone (`--live`).

No hardcoded template replies are ever emitted.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

from scripts.wp_client import (
    build_basic_auth_header,
    get_site_url,
    get_wp_credentials,
    http_json,
    load_dotenv,
)

# --- Safety & Classification Patterns ---
LINK_RE = re.compile(
    r"(<a\b|https?://|www\.|\b[a-z0-9-]+\.(?:com|net|org|in|id|edu|ru|xyz|info|biz|top|click|site|online)\b)",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")

PRIVACY_KEYWORDS = (
    "hide my name",
    "name should be hide",
    "hide name",
    "details should not be published",
    "should not be published",
    "don't publish",
    "dont publish",
    "do not publish",
    "delete my comment",
    "remove my comment",
    "remove my name",
    "delete my name",
    "privacy",
)
SUPPORT_KEYWORDS = (
    "payment",
    "refund",
    "money deducted",
    "paid",
    "transaction",
    "upi",
    "order id",
    "razorpay",
    "not received",
    "didn't receive",
    "email not received",
    "download failed",
    "link expired",
)
SPAM_KEYWORDS = (
    "casino",
    "betting",
    "slot gacor",
    "viagra",
    "crypto",
    "seo service",
    "backlink",
    "guest post",
    "whatsapp me",
    "telegram me",
    "loan instant",
)
THANKS_KEYWORDS = (
    "thank",
    "thnx",
    "tq",
    "ty",
    "best note",
    "best notes",
    "very useful",
    "usefull",
    "helpful",
    "awesome",
    "amazing",
    "nice note",
    "nice notes",
    "good note",
    "good notes",
    "great note",
    "bahut acch",
    "bhut acch",
    "dhanyawad",
    "shukriya",
    "mast note",
)
PDF_REQUEST_KEYWORDS = (
    "pdf",
    "notes",
    "hindi medium",
    "english medium",
    "solution",
    "pyq",
    "standard and basic",
    "download",
    "link",
    "chapter",
    "chahiye",
    "send",
    "provide",
    "upload",
    "de do",
    "bhej",
    "milega",
    "नोट्स",
    "पीडीएफ",
    "पिडीयप",
    "दिखाइए",
    "चाहिए",
    "समाधान",
)
DOUBT_MARKERS = (
    "?",
    "what is",
    "how to",
    "why ",
    "explain",
    "difference between",
    "formula for",
    "meaning of",
    "kya hai",
    "kaise",
    "kyu",
    "kyun",
    "samjha",
    "doubt",
    "meaning",
    "define",
    "derive",
    "solve",
)
NOISE_EXACT = {
    "hi", "hii", "hiii", "hiiii", "hello", "hey", "helo", "yes", "no", "ok", "okay", "hmm", "hm", "nice", "good", "wow", "plz", "please",
}

REPLY_CATEGORIES = ("thanks", "pdf_request", "doubt")


def _clean_text(raw: str) -> str:
    txt = html.unescape(raw or "")
    txt = re.sub(r"<br\s*/?>", " ", txt, flags=re.IGNORECASE)
    txt = re.sub(r"<[^>]+>", " ", txt)
    return " ".join(txt.split()).strip()


def detect_language(text: str) -> str:
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "hindi"
    lower = text.lower()
    hints = ("hai", "hain", "kya", "kaise", "kyu", "kyun", "chahiye", "milega", "dono", "ka ", "ki ", "ke ", "bahut", "bhut", "shukriya", "dhanyawad", "bhej", "karo")
    if any(h in lower for h in hints):
        return "hinglish"
    return "english"


def classify_comment(comment: Dict[str, Any]) -> Tuple[str, str]:
    """
    Returns (category, reason).
    Categories: spam, hold_pii, hold_privacy, hold_support, noise, doubt, pdf_request, thanks, hold_manual.
    """
    raw = str(comment.get("content_raw") or comment.get("content") or "")
    if isinstance(comment.get("content"), dict):
        raw = str(comment["content"].get("raw") or comment["content"].get("rendered") or raw)

    # Check explicit HTML anchors / URLs first (before stripping tags)
    if re.search(r"(<a\b|https?://|www\.)", raw, re.IGNORECASE):
        return "spam", "Contains external link or URL (SEO/backlink spam)."

    text = _clean_text(raw)
    lower = text.lower()

    if any(k in lower for k in SPAM_KEYWORDS):
        return "spam", "Matched spam keyword."
    # Check PII BEFORE bare domain regex so `student@gmail.com` is hold_pii, not spam
    if EMAIL_RE.search(text) or PHONE_RE.search(text):
        return "hold_pii", "Contains email address or phone number — hold to protect student privacy."
    if LINK_RE.search(text):
        return "spam", "Contains bare domain (SEO/backlink spam)."
    if any(k in lower for k in PRIVACY_KEYWORDS):
        return "hold_privacy", "Student asked to hide/delete name or details — requires human review."
    if any(k in lower for k in SUPPORT_KEYWORDS):
        return "hold_support", "Payment/order/download support issue — requires human follow-up."

    stripped_alpha = re.sub(r"[^a-zA-Z\u0900-\u097f]+", "", lower)
    if len(stripped_alpha) < 4 or lower.strip(".!?, ") in NOISE_EXACT:
        return "noise", "Short greeting or noise — skip auto-reply."

    is_doubt = ("?" in text and len(text) >= 12) or any(m in lower for m in DOUBT_MARKERS)
    if is_doubt and not any(k in lower for k in ("thank", "thnx")):
        if any(k in lower for k in ("pdf", "notes", "download", "link", "hindi medium", "standard and basic")) and len(text) < 75 and not any(w in lower for w in ("what is", "define", "explain", "difference", "formula", "derive")):
            return "pdf_request", "Short request asking for notes/PDF."
        return "doubt", "Academic doubt or question detected."

    if any(k in lower for k in THANKS_KEYWORDS):
        return "thanks", "Student appreciation comment."
    if any(k in lower for k in PDF_REQUEST_KEYWORDS):
        return "pdf_request", "Notes/PDF/chapter request."

    return "hold_manual", "Unclassified comment — hold for human review."


def generate_ai_reply(
    category: str,
    comment_text: str,
    post_title: str,
    author: str,
    api_key: str,
    model: str = "gemini-3.8-flash",
) -> Optional[str]:
    """Generates a unique, natural reply using Gemini Interactions API (never templates)."""
    url = "https://generativelanguage.googleapis.com/v1beta/interactions"
    lang = detect_language(comment_text)
    prompt = (
        "You are a helpful, genuine NCERT/CBSE/JEE/NEET teacher replying to a student's comment on BoardStudy (boardstudy.in).\n"
        f"Category: {category}\n"
        f"Detected language: {lang}\n"
        f"Post title: {post_title or 'Study Notes'}\n"
        f"Student name: {author or 'Student'}\n"
        f"Student comment: {comment_text}\n\n"
        "Strict rules:\n"
        "- Reply in the exact same language/script as the student (English, Devanagari Hindi, or Hinglish).\n"
        "- Sound like a real human teacher — warm, concise (1 to 3 sentences for thanks/PDF requests, 2 to 4 sentences for academic doubts).\n"
        "- Zero AI clichés (never say 'Great question!', 'delve into', 'embark', 'comprehensive', 'feel free to embark').\n"
        "- For academic doubts, be mathematically/scientifically 100% accurate; if ambiguous, ask which chapter/question they mean.\n"
        "- For PDF/notes requests, mention reading the notes directly on the page or checking https://boardstudy.in/shop/ for complete printable bundles (do NOT invent other URLs).\n"
        "- Never ask for email, phone, or personal details.\n"
        "- Output ONLY the reply text, no quotes or preamble."
    )
    data, _ = http_json(
        url,
        method="POST",
        payload={"model": model, "input": prompt},
        headers={"x-goog-api-key": api_key},
        timeout=30,
        retries=2,
    )
    if isinstance(data, dict):
        if isinstance(data.get("output_text"), str) and data["output_text"].strip():
            return data["output_text"].strip()
        for out in data.get("outputs", []) or []:
            if isinstance(out, dict) and isinstance(out.get("text"), str) and out["text"].strip():
                return out["text"].strip()
    return None


def _parse_iso_dt(value: str) -> Optional[dt.datetime]:
    if not value:
        return None
    v = value.replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(v)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed
    except Exception:
        return None


def triage_comments(
    comments: List[Dict[str, Any]],
    post_titles: Optional[Dict[int, str]] = None,
    gemini_api_key: Optional[str] = None,
    since_days: Optional[int] = 3,
    max_replies: int = 20,
    max_spam: int = 100,
    already_replied_parent_ids: Optional[set[int]] = None,
) -> Dict[str, Any]:
    """
    Classifies pending comments safely.
    - When `gemini_api_key` is provided: generates every reply via Gemini AI (`replies[]`).
    - When no `gemini_api_key` is set (Antigravity MCP mode): places every eligible
      comment into `needs_ai_reply[]` so the Antigravity agent writes each reply itself.
    Never emits hardcoded template replies.
    """
    titles = post_titles or {}
    replied_parents = already_replied_parent_ids or set()
    cutoff = (
        dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=since_days)
        if since_days and since_days > 0
        else None
    )

    spam_ids: List[int] = []
    replies: List[Dict[str, Any]] = []
    needs_ai_reply: List[Dict[str, Any]] = []
    held: List[Dict[str, Any]] = []
    skipped_old = 0
    counts: Dict[str, int] = {}

    for c in comments:
        cid = int(c.get("id", 0))
        if not cid:
            continue
        status = str(c.get("status", "hold")).lower()
        if status not in ("hold", "pending", "0"):
            continue
        if cid in replied_parents:
            continue
        if cutoff is not None:
            c_dt = _parse_iso_dt(str(c.get("date_gmt") or c.get("date") or ""))
            if c_dt and c_dt < cutoff:
                skipped_old += 1
                continue

        post_id = int(c.get("post", 0))
        post_title = titles.get(post_id, "")
        author = str(c.get("author_name") or "")
        raw_text = _clean_text(str(c.get("content_raw") or (c["content"].get("rendered", "") if isinstance(c.get("content"), dict) else c.get("content", ""))))
        cat, reason = classify_comment(c)
        counts[cat] = counts.get(cat, 0) + 1

        if cat == "spam":
            if len(spam_ids) < max_spam:
                spam_ids.append(cid)
            continue

        if cat not in REPLY_CATEGORIES:
            held.append({
                "comment_id": cid,
                "post_id": post_id,
                "author_name": author,
                "category": cat,
                "reason": reason,
                "excerpt": raw_text[:140],
            })
            continue

        if (len(replies) + len(needs_ai_reply)) >= max_replies:
            held.append({
                "comment_id": cid,
                "post_id": post_id,
                "author_name": author,
                "category": "rate_limited",
                "reason": f"Exceeded max_replies={max_replies}; deferred to next run.",
                "excerpt": raw_text[:140],
            })
            continue

        if gemini_api_key:
            try:
                reply_text = generate_ai_reply(cat, raw_text, post_title, author, gemini_api_key)
                if reply_text:
                    replies.append({
                        "comment_id": cid,
                        "post_id": post_id,
                        "author_name": author,
                        "category": cat,
                        "language": detect_language(raw_text),
                        "comment_excerpt": raw_text[:140],
                        "reply_text": reply_text,
                        "reply_source": "gemini-3.8-flash",
                        "approve_parent": True,
                    })
                    continue
            except Exception as e:
                held.append({
                    "comment_id": cid,
                    "post_id": post_id,
                    "author_name": author,
                    "category": "hold_ai_error",
                    "reason": f"AI generation failed ({e}); no template fallback used.",
                    "excerpt": raw_text[:140],
                })
                continue

        # Queue for real AI generation by the Antigravity agent via MCP
        needs_ai_reply.append({
            "comment_id": cid,
            "post_id": post_id,
            "post_title": post_title,
            "author_name": author,
            "category": cat,
            "language": detect_language(raw_text),
            "comment_text": raw_text,
            "approve_parent": True,
        })

    return {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "since_days": since_days,
        "evaluated_total": len(comments),
        "skipped_older_than_window": skipped_old,
        "counts": counts,
        "spam_ids": spam_ids,
        "replies": replies,
        "needs_ai_reply": needs_ai_reply,
        "held": held,
    }


def build_mcp_triage_plan(report: Dict[str, Any]) -> Dict[str, Any]:
    """Converts a triage report into exact WordPress MCP actions + AI reply queue."""
    calls: List[Dict[str, Any]] = []
    if report.get("spam_ids"):
        for i in range(0, len(report["spam_ids"]), 100):
            calls.append({
                "tool": "wp_bulk_moderate_comments",
                "arguments": {
                    "comment_ids": report["spam_ids"][i:i + 100],
                    "action": "spam",
                },
            })
    for r in report.get("replies", []):
        calls.append({
            "tool": "wp_reply_to_comment",
            "arguments": {
                "comment_id": r["comment_id"],
                "content": r["reply_text"],
                "approve_parent": bool(r.get("approve_parent", True)),
            },
        })
    return {
        "schema": "boardstudy-mcp-comment-triage/v2-ai-only",
        "summary": {
            "spam_count": len(report.get("spam_ids", [])),
            "ai_replies_ready": len(report.get("replies", [])),
            "needs_ai_reply_count": len(report.get("needs_ai_reply", [])),
            "held_count": len(report.get("held", [])),
        },
        "calls": calls,
        "needs_ai_reply": report.get("needs_ai_reply", []),
        "held": report.get("held", []),
    }


def run_live_triage(
    site_url: Optional[str] = None,
    username: Optional[str] = None,
    app_password: Optional[str] = None,
    gemini_api_key: Optional[str] = None,
    since_days: int = 3,
    max_replies: int = 20,
    max_spam: int = 100,
    apply: bool = False,
) -> Dict[str, Any]:
    """Fetches pending comments from WordPress REST API and runs AI-only triage."""
    base = get_site_url(site_url)
    user, pwd = get_wp_credentials(username, app_password)
    if not (user and pwd):
        raise RuntimeError("Live triage requires WP_USER and WP_APP_PASSWORD.")
    headers = {"Authorization": build_basic_auth_header(user, pwd)}

    pending, _ = http_json(
        f"{base}/wp-json/wp/v2/comments",
        params={"status": "hold", "per_page": 100, "orderby": "date_gmt", "order": "desc"},
        headers=headers,
        timeout=25,
    )
    comments = pending if isinstance(pending, list) else []

    post_ids = sorted({int(c.get("post", 0)) for c in comments if int(c.get("post", 0)) > 0})
    post_titles: Dict[int, str] = {}
    if post_ids:
        try:
            posts, _ = http_json(
                f"{base}/wp-json/wp/v2/posts",
                params={"include": ",".join(str(i) for i in post_ids[:50]), "per_page": 50},
                headers=headers,
                timeout=20,
            )
            for p in posts if isinstance(posts, list) else []:
                t = p.get("title", "")
                post_titles[int(p["id"])] = t.get("rendered", "") if isinstance(t, dict) else str(t)
        except Exception:
            pass

    report = triage_comments(
        comments=comments,
        post_titles=post_titles,
        gemini_api_key=gemini_api_key or os.environ.get("GEMINI_API_KEY"),
        since_days=since_days,
        max_replies=max_replies,
        max_spam=max_spam,
    )
    report["mode"] = "apply" if apply else "dry_run"
    report["applied"] = {"spam_marked": 0, "replies_posted": 0, "errors": []}

    if apply:
        for cid in report["spam_ids"]:
            try:
                http_json(
                    f"{base}/wp-json/wp/v2/comments/{cid}",
                    method="POST",
                    payload={"status": "spam"},
                    headers=headers,
                    timeout=20,
                )
                report["applied"]["spam_marked"] += 1
            except Exception as e:
                report["applied"]["errors"].append(f"spam {cid}: {e}")

        for r in report["replies"]:
            try:
                http_json(
                    f"{base}/wp-json/wp/v2/comments/{r['comment_id']}",
                    method="POST",
                    payload={"status": "approved"},
                    headers=headers,
                    timeout=20,
                )
                http_json(
                    f"{base}/wp-json/wp/v2/comments",
                    method="POST",
                    payload={
                        "post": r["post_id"],
                        "parent": r["comment_id"],
                        "content": r["reply_text"],
                        "status": "approved",
                    },
                    headers=headers,
                    timeout=20,
                )
                report["applied"]["replies_posted"] += 1
            except Exception as e:
                report["applied"]["errors"].append(f"reply {r['comment_id']}: {e}")

    return report


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="BoardStudy AI-Only Comment Triage")
    parser.add_argument("--from-json", default=None, help="Triage comments exported from MCP wp_list_comments")
    parser.add_argument("--live", action="store_true", help="Fetch pending comments from live WP REST API")
    parser.add_argument("--apply", action="store_true", help="Actually apply actions (default dry-run)")
    parser.add_argument("--emit-mcp", action="store_true", help="Emit MCP spam calls + needs_ai_reply queue")
    parser.add_argument("--since-days", type=int, default=3)
    parser.add_argument("--max-replies", type=int, default=20)
    parser.add_argument("--max-spam", type=int, default=100)
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    if args.live:
        report = run_live_triage(
            since_days=args.since_days,
            max_replies=args.max_replies,
            max_spam=args.max_spam,
            apply=args.apply,
        )
    elif args.from_json:
        with open(args.from_json, "r", encoding="utf-8") as f:
            raw = json.load(f)
        comments = raw if isinstance(raw, list) else raw.get("comments", [])
        report = triage_comments(
            comments=comments,
            gemini_api_key=os.environ.get("GEMINI_API_KEY"),
            since_days=args.since_days,
            max_replies=args.max_replies,
            max_spam=args.max_spam,
        )
    else:
        print("Error: Provide either --from-json <file> or --live.", file=sys.stderr)
        sys.exit(2)

    out_obj = build_mcp_triage_plan(report) if args.emit_mcp else report
    if args.output:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(out_obj, f, indent=2, ensure_ascii=False)
    print(json.dumps(out_obj, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
