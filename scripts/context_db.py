#!/usr/bin/env python3
"""
BoardStudy Local Context Database (SQLite).

Provides durable, structured context across local and scheduled automation runs:
1. `sources`        - Verified official board/exam PDF portals (no Cloudflare/CAPTCHA).
2. `source_files`   - Individual known PDF files per source with upload status & Drive IDs.
3. `task_context`   - Mirror of the Google Sheet `AI Context` tab for fast local lookup.
4. `audit_findings` - Deduplicated weekly site-health findings so To Do rows never duplicate.

Zero external dependencies (uses Python stdlib `sqlite3`).
Default DB path: `data/boardstudy_context.db`.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import urllib.parse
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Generator, Iterable, List, Optional, Tuple

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(ROOT_DIR, "data", "boardstudy_context.db")


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@contextmanager
def _connect(db_path: Optional[str] = None) -> Generator[sqlite3.Connection, None, None]:
    path = db_path or DEFAULT_DB_PATH
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[str] = None) -> str:
    """Create tables if they do not exist and return the resolved DB path."""
    path = db_path or DEFAULT_DB_PATH
    with _connect(path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sources (
                id TEXT PRIMARY KEY,
                board TEXT NOT NULL,
                grade TEXT NOT NULL,
                stream TEXT NOT NULL DEFAULT 'All',
                resource_type TEXT NOT NULL,
                year TEXT NOT NULL DEFAULT '',
                index_url TEXT NOT NULL,
                base_url TEXT NOT NULL DEFAULT '',
                access_status TEXT NOT NULL DEFAULT 'direct_pdf',
                notes TEXT NOT NULL DEFAULT '',
                last_verified_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS source_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
                subject TEXT NOT NULL,
                filename TEXT NOT NULL,
                file_url TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                drive_file_id TEXT NOT NULL DEFAULT '',
                drive_folder_id TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL,
                UNIQUE(source_id, filename)
            );

            CREATE TABLE IF NOT EXISTS task_context (
                sheet_row INTEGER PRIMARY KEY,
                task_summary TEXT NOT NULL,
                source_url TEXT NOT NULL DEFAULT '',
                drive_folder_id TEXT NOT NULL DEFAULT '',
                completed_task TEXT NOT NULL DEFAULT '',
                remaining_task TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_findings (
                finding_key TEXT PRIMARY KEY,
                post_id TEXT NOT NULL,
                slug TEXT NOT NULL DEFAULT '',
                severity TEXT NOT NULL,
                category TEXT NOT NULL,
                message TEXT NOT NULL,
                queued_in_sheet INTEGER NOT NULL DEFAULT 0,
                resolved INTEGER NOT NULL DEFAULT 0,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS content_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content_type TEXT NOT NULL,
                title TEXT NOT NULL,
                board TEXT NOT NULL DEFAULT '',
                grade TEXT NOT NULL DEFAULT '',
                subject TEXT NOT NULL DEFAULT '',
                year TEXT NOT NULL DEFAULT '',
                source_url TEXT NOT NULL DEFAULT '',
                local_path TEXT NOT NULL DEFAULT '',
                sha256 TEXT NOT NULL DEFAULT '',
                drive_file_id TEXT NOT NULL DEFAULT '',
                drive_folder_id TEXT NOT NULL DEFAULT '',
                wp_post_id INTEGER,
                wp_media_id INTEGER,
                status TEXT NOT NULL DEFAULT 'saved',
                meta_json TEXT NOT NULL DEFAULT '{}',
                text_preview TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_content_sha256
                ON content_items(sha256) WHERE sha256 != '';

            CREATE VIRTUAL TABLE IF NOT EXISTS content_fts USING fts5(
                title,
                content_type,
                board,
                grade,
                subject,
                year,
                text_preview,
                content='content_items',
                content_rowid='id'
            );

            CREATE TRIGGER IF NOT EXISTS content_items_ai AFTER INSERT ON content_items BEGIN
                INSERT INTO content_fts(rowid, title, content_type, board, grade, subject, year, text_preview)
                VALUES (new.id, new.title, new.content_type, new.board, new.grade, new.subject, new.year, new.text_preview);
            END;

            CREATE TRIGGER IF NOT EXISTS content_items_ad AFTER DELETE ON content_items BEGIN
                INSERT INTO content_fts(content_fts, rowid, title, content_type, board, grade, subject, year, text_preview)
                VALUES ('delete', old.id, old.title, old.content_type, old.board, old.grade, old.subject, old.year, old.text_preview);
            END;

            CREATE TRIGGER IF NOT EXISTS content_items_au AFTER UPDATE ON content_items BEGIN
                INSERT INTO content_fts(content_fts, rowid, title, content_type, board, grade, subject, year, text_preview)
                VALUES ('delete', old.id, old.title, old.content_type, old.board, old.grade, old.subject, old.year, old.text_preview);
                INSERT INTO content_fts(rowid, title, content_type, board, grade, subject, year, text_preview)
                VALUES (new.id, new.title, new.content_type, new.board, new.grade, new.subject, new.year, new.text_preview);
            END;
            """
        )
    return path


def upsert_source(
    source_id: str,
    board: str,
    grade: str,
    resource_type: str,
    index_url: str,
    *,
    stream: str = "All",
    year: str = "",
    base_url: str = "",
    access_status: str = "direct_pdf",
    notes: str = "",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    init_db(db_path)
    now = _utc_now()
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO sources
                (id, board, grade, stream, resource_type, year, index_url, base_url, access_status, notes, last_verified_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                board=excluded.board,
                grade=excluded.grade,
                stream=excluded.stream,
                resource_type=excluded.resource_type,
                year=excluded.year,
                index_url=excluded.index_url,
                base_url=excluded.base_url,
                access_status=excluded.access_status,
                notes=excluded.notes,
                last_verified_at=excluded.last_verified_at
            """,
            (source_id, board, grade, stream, resource_type, year, index_url, base_url, access_status, notes, now),
        )
        row = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
    return dict(row)


def list_sources(
    board: Optional[str] = None,
    grade: Optional[str] = None,
    access_status: Optional[str] = None,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    init_db(db_path)
    clauses: List[str] = []
    params: List[Any] = []
    if board:
        clauses.append("LOWER(board) LIKE ?")
        params.append(f"%{board.lower()}%")
    if grade:
        clauses.append("LOWER(grade) LIKE ?")
        params.append(f"%{grade.lower()}%")
    if access_status:
        clauses.append("access_status = ?")
        params.append(access_status)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT s.*,
               COUNT(f.id) AS total_files,
               SUM(CASE WHEN f.status = 'uploaded' THEN 1 ELSE 0 END) AS uploaded_files,
               SUM(CASE WHEN f.status = 'pending' THEN 1 ELSE 0 END) AS pending_files
        FROM sources s
        LEFT JOIN source_files f ON f.source_id = s.id
        {where}
        GROUP BY s.id
        ORDER BY s.board, s.grade, s.year DESC
    """
    with _connect(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def upsert_source_files(
    source_id: str,
    files: Iterable[Tuple[str, str, str, str, str, str]],
    db_path: Optional[str] = None,
) -> int:
    """
    Bulk upsert source files.
    Each tuple: (subject, filename, file_url, status, drive_file_id, drive_folder_id).
    """
    init_db(db_path)
    now = _utc_now()
    count = 0
    with _connect(db_path) as conn:
        for subject, filename, file_url, status, drive_file_id, drive_folder_id in files:
            conn.execute(
                """
                INSERT INTO source_files
                    (source_id, subject, filename, file_url, status, drive_file_id, drive_folder_id, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id, filename) DO UPDATE SET
                    subject=excluded.subject,
                    file_url=excluded.file_url,
                    status=excluded.status,
                    drive_file_id=CASE WHEN excluded.drive_file_id != '' THEN excluded.drive_file_id ELSE source_files.drive_file_id END,
                    drive_folder_id=CASE WHEN excluded.drive_folder_id != '' THEN excluded.drive_folder_id ELSE source_files.drive_folder_id END,
                    updated_at=excluded.updated_at
                """,
                (source_id, subject, filename, file_url, status, drive_file_id, drive_folder_id, now),
            )
            count += 1
    return count


def get_pending_files(
    source_id: Optional[str] = None,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    init_db(db_path)
    with _connect(db_path) as conn:
        if source_id:
            rows = conn.execute(
                "SELECT * FROM source_files WHERE source_id = ? AND status = 'pending' ORDER BY filename",
                (source_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM source_files WHERE status = 'pending' ORDER BY source_id, filename"
            ).fetchall()
    return [dict(r) for r in rows]


def mark_file_uploaded(
    source_id: str,
    filename: str,
    drive_file_id: str,
    drive_folder_id: str = "",
    db_path: Optional[str] = None,
) -> bool:
    init_db(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE source_files
            SET status = 'uploaded', drive_file_id = ?, drive_folder_id = ?, updated_at = ?
            WHERE source_id = ? AND filename = ?
            """,
            (drive_file_id, drive_folder_id, _utc_now(), source_id, filename),
        )
        return cur.rowcount > 0


def upsert_task_context(
    sheet_row: int,
    task_summary: str,
    *,
    source_url: str = "",
    drive_folder_id: str = "",
    completed_task: str = "",
    remaining_task: str = "",
    status: str = "",
    notes: str = "",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    init_db(db_path)
    now = _utc_now()
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO task_context
                (sheet_row, task_summary, source_url, drive_folder_id, completed_task, remaining_task, status, notes, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(sheet_row) DO UPDATE SET
                task_summary=excluded.task_summary,
                source_url=excluded.source_url,
                drive_folder_id=excluded.drive_folder_id,
                completed_task=excluded.completed_task,
                remaining_task=excluded.remaining_task,
                status=excluded.status,
                notes=excluded.notes,
                updated_at=excluded.updated_at
            """,
            (sheet_row, task_summary, source_url, drive_folder_id, completed_task, remaining_task, status, notes, now),
        )
        row = conn.execute("SELECT * FROM task_context WHERE sheet_row = ?", (sheet_row,)).fetchone()
    return dict(row)


def list_task_context(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    init_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM task_context ORDER BY sheet_row").fetchall()
    return [dict(r) for r in rows]


def _make_finding_key(post_id: Any, category: str, message: str) -> str:
    raw = f"{post_id}|{category}|{message.strip().lower()}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def record_audit_findings(
    fix_queue: List[Dict[str, Any]],
    *,
    mark_queued: bool = False,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Stores site-health findings in SQLite and returns only findings that have
    NOT yet been queued into the Google Sheet (`queued_in_sheet = 0`).
    """
    init_db(db_path)
    now = _utc_now()
    new_to_queue: List[Dict[str, Any]] = []
    seen_keys = set()

    with _connect(db_path) as conn:
        for item in fix_queue:
            pid = str(item.get("post_id", ""))
            slug = str(item.get("slug", ""))
            severity = str(item.get("severity", "medium"))
            category = str(item.get("category", "general"))
            message = str(item.get("message", ""))
            key = _make_finding_key(pid, category, message)
            seen_keys.add(key)

            existing = conn.execute(
                "SELECT queued_in_sheet FROM audit_findings WHERE finding_key = ?",
                (key,),
            ).fetchone()

            if existing is None:
                queued_val = 1 if mark_queued else 0
                conn.execute(
                    """
                    INSERT INTO audit_findings
                        (finding_key, post_id, slug, severity, category, message, queued_in_sheet, resolved, first_seen_at, last_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (key, pid, slug, severity, category, message, queued_val, now, now),
                )
                entry = dict(item)
                entry["finding_key"] = key
                new_to_queue.append(entry)
            else:
                conn.execute(
                    """
                    UPDATE audit_findings
                    SET severity = ?, slug = ?, resolved = 0, last_seen_at = ?,
                        queued_in_sheet = CASE WHEN ? = 1 THEN 1 ELSE queued_in_sheet END
                    WHERE finding_key = ?
                    """,
                    (severity, slug, now, 1 if mark_queued else 0, key),
                )
                if not existing["queued_in_sheet"]:
                    entry = dict(item)
                    entry["finding_key"] = key
                    new_to_queue.append(entry)

        # Mark previously seen findings no longer present as resolved
        if seen_keys:
            placeholders = ",".join("?" for _ in seen_keys)
            conn.execute(
                f"UPDATE audit_findings SET resolved = 1 WHERE resolved = 0 AND finding_key NOT IN ({placeholders})",
                tuple(seen_keys),
            )
    return new_to_queue


def find_content_by_hash(sha256: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if not sha256:
        return None
    init_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM content_items WHERE sha256 = ?", (sha256,)).fetchone()
    return dict(row) if row else None


def upsert_content_item(
    content_type: str,
    title: str,
    *,
    board: str = "",
    grade: str = "",
    subject: str = "",
    year: str = "",
    source_url: str = "",
    local_path: str = "",
    sha256: str = "",
    drive_file_id: str = "",
    drive_folder_id: str = "",
    wp_post_id: Optional[int] = None,
    wp_media_id: Optional[int] = None,
    status: str = "saved",
    meta_json: str = "{}",
    text_preview: str = "",
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Insert or update a unified content asset (deduplicated by SHA-256 when provided)."""
    init_db(db_path)
    now = _utc_now()
    preview = (text_preview or "")[:1200]
    with _connect(db_path) as conn:
        existing = (
            conn.execute("SELECT id FROM content_items WHERE sha256 = ?", (sha256,)).fetchone()
            if sha256
            else None
        )
        if existing:
            item_id = existing["id"]
            conn.execute(
                """
                UPDATE content_items
                SET content_type = ?, title = ?, board = ?, grade = ?, subject = ?, year = ?,
                    source_url = CASE WHEN ? != '' THEN ? ELSE source_url END,
                    local_path = CASE WHEN ? != '' THEN ? ELSE local_path END,
                    drive_file_id = CASE WHEN ? != '' THEN ? ELSE drive_file_id END,
                    drive_folder_id = CASE WHEN ? != '' THEN ? ELSE drive_folder_id END,
                    wp_post_id = COALESCE(?, wp_post_id),
                    wp_media_id = COALESCE(?, wp_media_id),
                    status = ?, meta_json = ?,
                    text_preview = CASE WHEN ? != '' THEN ? ELSE text_preview END,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    content_type, title, board, grade, subject, year,
                    source_url, source_url,
                    local_path, local_path,
                    drive_file_id, drive_file_id,
                    drive_folder_id, drive_folder_id,
                    wp_post_id, wp_media_id,
                    status, meta_json,
                    preview, preview,
                    now, item_id,
                ),
            )
            row = conn.execute("SELECT * FROM content_items WHERE id = ?", (item_id,)).fetchone()
            res = dict(row)
            res["duplicate"] = True
            return res

        cur = conn.execute(
            """
            INSERT INTO content_items
                (content_type, title, board, grade, subject, year, source_url, local_path, sha256,
                 drive_file_id, drive_folder_id, wp_post_id, wp_media_id, status, meta_json, text_preview, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                content_type, title, board, grade, subject, year, source_url, local_path, sha256,
                drive_file_id, drive_folder_id, wp_post_id, wp_media_id, status, meta_json, preview, now,
            ),
        )
        row = conn.execute("SELECT * FROM content_items WHERE id = ?", (cur.lastrowid,)).fetchone()
        res = dict(row)
        res["duplicate"] = False
        return res


def list_content_items(
    content_type: Optional[str] = None,
    limit: int = 50,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    init_db(db_path)
    with _connect(db_path) as conn:
        if content_type:
            rows = conn.execute(
                "SELECT * FROM content_items WHERE content_type = ? ORDER BY updated_at DESC LIMIT ?",
                (content_type, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM content_items ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def search_content(
    query: str,
    *,
    content_type: Optional[str] = None,
    board: Optional[str] = None,
    grade: Optional[str] = None,
    limit: int = 20,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Full-text search across all content types via SQLite FTS5."""
    init_db(db_path)
    tokens = [t.strip() for t in query.replace('"', " ").split() if t.strip()]
    if not tokens:
        return list_content_items(content_type=content_type, limit=limit, db_path=db_path)
    fts_expr = " AND ".join(f'"{t}"*' for t in tokens)

    clauses = ["content_fts MATCH ?"]
    params: List[Any] = [fts_expr]
    if content_type:
        clauses.append("c.content_type = ?")
        params.append(content_type)
    if board:
        clauses.append("LOWER(c.board) LIKE ?")
        params.append(f"%{board.lower()}%")
    if grade:
        clauses.append("LOWER(c.grade) LIKE ?")
        params.append(f"%{grade.lower()}%")
    params.append(limit)

    sql = f"""
        SELECT c.*, bm25(content_fts) AS rank
        FROM content_fts
        JOIN content_items c ON c.id = content_fts.rowid
        WHERE {' AND '.join(clauses)}
        ORDER BY rank
        LIMIT ?
    """
    with _connect(db_path) as conn:
        try:
            rows = conn.execute(sql, params).fetchall()
        except sqlite3.OperationalError:
            like_q = f"%{query.strip().lower()}%"
            fb_sql = """
                SELECT * FROM content_items
                WHERE LOWER(title) LIKE ? OR LOWER(subject) LIKE ? OR LOWER(text_preview) LIKE ?
                ORDER BY updated_at DESC LIMIT ?
            """
            rows = conn.execute(fb_sql, (like_q, like_q, like_q, limit)).fetchall()
    return [dict(r) for r in rows]


def seed_verified_sources(db_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Seeds known verified board sources & Bihar Board Class 12 Model Paper 2027
    file statuses (12 uploaded + 21 pending). Idempotent — safe to re-run.
    """
    init_db(db_path)

    # 1. Bihar Board Class 12 Model Paper 2027 (verified direct PDFs)
    bseb_base = "https://biharboardonline.com/files/InterModelPaper/2027/"
    bseb_folder_id = "1Vv8B_jpLfWcgpKoCukCd5YJldx2qoQ4m"
    upsert_source(
        source_id="bseb-class12-model-2027",
        board="Bihar Board (BSEB)",
        grade="Class 12",
        stream="Science / Commerce / Arts / Languages",
        resource_type="Model Paper",
        year="2027",
        index_url="https://biharboardonline.com/modelpaperinter.html",
        base_url=bseb_base,
        access_status="direct_pdf",
        notes="Official BSEB portal; HTTP 200 application/pdf. 2025/2026 archives returned 404.",
        db_path=db_path,
    )

    uploaded_map = {
        "105_English_205_305.pdf": ("English", "1IJoKFfozCwbxrrI2gioM1KuMSxDSM4_m"),
        "106_Hindi_125_206_224.pdf": ("Hindi", "1l9Pj9cayLucsu7iGH-bdr3w7F-eHUWhW"),
        "117_Physics.pdf": ("Physics", "1QJT1Gm2vJPfx3Wkh8hbGz1f3-aF8c71S"),
        "118_Chemistry.pdf": ("Chemistry", "1oL2e_aWuxaAwWI5edEqBt5_O48h5U9Sb"),
        "119_Biology.pdf": ("Biology", "1kgfZjjS-g67wEiPrYzkts6Ew0wrE1_PJ"),
        "121_327_MATH.pdf": ("Mathematics", "10bQkew6b7trQ_MUECEzVw77B36uVXh1S"),
        "217_Business Studies.pdf": ("Business Studies", "1LE3lG1eetGMjKUHofR1CGCzV2DvKrwqx"),
        "219_Economics.pdf": ("Economics (Commerce)", "19yLsAc6HEKXKBo9YX2E1v6Gb1_jE5msp"),
        "220_Accountancy.pdf": ("Accountancy", "1c4FlVlGbB6AiBfZTK2kMbRq1IamW0wqK"),
        "321_History.pdf": ("History", "1e6giXy7UqCyafxG21sv0baQeu3TXWp4H"),
        "322_Political Science.pdf": ("Political Science", "105yN8b2Fg-yapsG6So3dkiZV44iEO9KU"),
        "323_Geography.pdf": ("Geography", "12u8cEKGIxDe5KvnQQCtqAKZ8Eu1yN01M"),
    }
    pending_list = [
        ("Urdu", "107_207_307_503_Urdu.pdf"),
        ("Maithili", "108_Maithli_208_308_504.pdf"),
        ("Sanskrit", "109_Sanskrit_209_309_505.pdf"),
        ("Prakrit", "110_Prakrit_210_310_506.pdf"),
        ("Magahi", "111_Magahi_211_311_507.pdf"),
        ("Bhojpuri", "112_Bhojpuri_212_312_508.pdf"),
        ("Arabic", "113_Arabic_213_313_509.pdf"),
        ("Persian", "114_214_314_510_Persian.pdf"),
        ("Pali", "115_Pali_215_315_511.pdf"),
        ("Bangla", "116_Bangla_216_316_512.pdf"),
        ("Agriculture", "120_Agriculture.pdf"),
        ("Computer Science", "122_Computer Science_221_328.pdf"),
        ("Multimedia & Web Technology", "123_Multimedia  Web Technology_222_329.pdf"),
        ("Entrepreneurship", "218_Entrepenureship.pdf"),
        ("Yoga & Physical Education", "317_Yoga  Physical Education_502.pdf"),
        ("Music", "318_Music.pdf"),
        ("Home Science", "319_Home science.pdf"),
        ("Philosophy", "320_Philosophy.pdf"),
        ("Psychology", "324_Psychology.pdf"),
        ("Sociology", "325_Sociology.pdf"),
        ("Economics (Arts)", "326_Economics.pdf"),
    ]

    file_rows: List[Tuple[str, str, str, str, str, str]] = []
    for fname, (subj, fid) in uploaded_map.items():
        file_rows.append((subj, fname, bseb_base + urllib.parse.quote(fname), "uploaded", fid, bseb_folder_id))
    for subj, fname in pending_list:
        file_rows.append((subj, fname, bseb_base + urllib.parse.quote(fname), "pending", "", bseb_folder_id))
    upsert_source_files("bseb-class12-model-2027", file_rows, db_path=db_path)

    # 2. Known blocked/redirected portals (recorded so AI never wastes time retrying them!)
    upsert_source(
        source_id="aglasem-schools-bseb12",
        board="Bihar Board (BSEB)",
        grade="Class 12",
        resource_type="PYQ",
        index_url="https://schools.aglasem.com/123491/",
        access_status="blocked_cloudflare",
        notes="Returns Cloudflare Turnstile challenge. Do NOT retry or bypass.",
        db_path=db_path,
    )
    upsert_source(
        source_id="bsebportal-pyq",
        board="Bihar Board (BSEB)",
        grade="Class 12",
        resource_type="PYQ",
        index_url="https://www.bsebportal.in/bihar-board-class-12-science-previous-year-papers/",
        access_status="redirect_broken",
        notes="Subject PYQ subpages redirect back to homepage without PDFs.",
        db_path=db_path,
    )

    # 3. Task context mirror of Sheet1 Row 2 / AI Context
    upsert_task_context(
        sheet_row=2,
        task_summary="Bihar Board Class 12 Model Paper 2027 PDFs (12 core subjects uploaded)",
        source_url="https://biharboardonline.com/modelpaperinter.html",
        drive_folder_id=bseb_folder_id,
        completed_task=", ".join(sorted(uploaded_map.keys())),
        remaining_task=", ".join(fname for _, fname in pending_list),
        status="Ready to Review",
        notes="12 core subjects uploaded to Drive; 21 remaining subjects tracked in source_files.",
        db_path=db_path,
    )

    return {
        "db_path": db_path or DEFAULT_DB_PATH,
        "sources": len(list_sources(db_path=db_path)),
        "uploaded": len(uploaded_map),
        "pending": len(pending_list),
    }


def get_resume_queue(
    *,
    max_files_per_source: int = 5,
    max_audit_items: int = 10,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Return a deterministic resume queue across SQLite tables so scheduled
    automation runs automatically drain unfinished work instead of leaving it idle:
    - `pending_sources`: direct_pdf sources with remaining `pending` source_files
    - `unfinished_tasks`: task_context rows with non-empty `remaining_task`
    - `unqueued_audit_findings`: unresolved, unqueued audit_findings
    """
    init_db(db_path)
    pending_sources: List[Dict[str, Any]] = []
    total_pending_files = 0
    for src in list_sources(access_status="direct_pdf", db_path=db_path):
        pending_files = get_pending_files(src["id"], db_path=db_path)
        if not pending_files:
            continue
        total_pending_files += len(pending_files)
        pending_sources.append(
            {
                "source_id": src["id"],
                "board": src["board"],
                "grade": src["grade"],
                "resource_type": src["resource_type"],
                "year": src["year"],
                "index_url": src["index_url"],
                "pending_count": len(pending_files),
                "next_batch": [
                    {
                        "subject": f["subject"],
                        "filename": f["filename"],
                        "file_url": f["file_url"],
                        "drive_folder_id": f["drive_folder_id"],
                    }
                    for f in pending_files[:max_files_per_source]
                ],
            }
        )

    unfinished_tasks = [
        row
        for row in list_task_context(db_path=db_path)
        if (row.get("remaining_task") or "").strip()
    ]

    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    with _connect(db_path) as conn:
        audit_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT finding_key, post_id, slug, severity, category, message, first_seen_at, last_seen_at
                FROM audit_findings
                WHERE resolved = 0 AND queued_in_sheet = 0
                """
            ).fetchall()
        ]
    audit_rows.sort(key=lambda r: (severity_rank.get(r["severity"].lower(), 9), str(r["post_id"])))
    unqueued_audit = audit_rows[:max_audit_items]

    return {
        "db_path": db_path or DEFAULT_DB_PATH,
        "summary": {
            "pending_source_count": len(pending_sources),
            "pending_files_total": total_pending_files,
            "unfinished_tasks_count": len(unfinished_tasks),
            "unqueued_audit_count": len(audit_rows),
        },
        "pending_sources": pending_sources,
        "unfinished_tasks": unfinished_tasks,
        "unqueued_audit_findings": unqueued_audit,
    }
