from __future__ import annotations

from contextlib import contextmanager
import re
import sqlite3
from pathlib import Path
from typing import Any, Iterator

from .config import PROJECT_ROOT, get_db_path
from .ingestor import compute_fingerprint

SQL_DIR = PROJECT_ROOT / "sql"
VALID_CATEGORIES = ("hackathon", "grant", "scholarship", "fellowship", "bounty")
VALID_BOOKMARK_STATUSES = ("bookmarked", "in_progress", "submitted", "won")


@contextmanager
def connect(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    resolved = get_db_path(db_path)
    conn = sqlite3.connect(str(resolved))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> Path:
    resolved = get_db_path(db_path)
    schema_sql = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
    with connect(resolved) as conn:
        conn.executescript(schema_sql)
    return resolved


def load_analytics_queries() -> dict[str, str]:
    raw = (SQL_DIR / "analytics.sql").read_text(encoding="utf-8")
    pattern = re.compile(r"--\s*\[query:\s*([a-zA-Z0-9_]+)\s*\]")
    matches = list(pattern.finditer(raw))
    queries: dict[str, str] = {}
    for idx, m in enumerate(matches):
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
        queries[m.group(1)] = raw[start:end].strip()
    return queries


def seed_demo_data(db_path: str | Path | None = None) -> int:
    init_db(db_path)
    with connect(db_path) as conn:
        existing = conn.execute("SELECT COUNT(*) AS cnt FROM opportunities").fetchone()["cnt"]
        if existing > 0:
            return 0
        seed_sql = (SQL_DIR / "seed.sql").read_text(encoding="utf-8")
        conn.executescript(seed_sql)
        return int(conn.execute("SELECT COUNT(*) AS cnt FROM opportunities").fetchone()["cnt"])


def _upsert_source(conn: sqlite3.Connection, name: str, feed_type: str = "manual", feed_url: str = "") -> int:
    conn.execute(
        """
        INSERT INTO sources (name, feed_type, feed_url, last_synced)
        VALUES (?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
        ON CONFLICT(name) DO UPDATE SET
            last_synced = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
        """,
        (name, feed_type, feed_url),
    )
    row = conn.execute("SELECT id FROM sources WHERE name = ?", (name,)).fetchone()
    return int(row["id"])


def upsert_opportunity(
    record: dict[str, Any],
    *,
    source_name: str = "Manual Entry",
    feed_type: str = "manual",
    feed_url: str = "",
    db_path: str | Path | None = None,
) -> int:
    init_db(db_path)
    category = str(record.get("category", "hackathon")).lower()
    if category not in VALID_CATEGORIES:
        category = "hackathon"
    fingerprint = record.get("fingerprint") or compute_fingerprint(
        str(record.get("title", "")),
        str(record.get("url", "")),
        str(record.get("organization", "")),
    )

    with connect(db_path) as conn:
        source_id = _upsert_source(conn, source_name, feed_type, feed_url)
        conn.execute(
            """
            INSERT INTO opportunities (
                fingerprint, source_id, title, organization, category, prize_amount, currency,
                deadline_date, is_remote, location, eligibility, url, description
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(fingerprint) DO UPDATE SET
                title = excluded.title,
                organization = excluded.organization,
                category = excluded.category,
                prize_amount = MAX(opportunities.prize_amount, excluded.prize_amount),
                deadline_date = excluded.deadline_date,
                location = excluded.location,
                eligibility = excluded.eligibility,
                url = CASE WHEN excluded.url != '' THEN excluded.url ELSE opportunities.url END,
                description = CASE WHEN excluded.description != '' THEN excluded.description ELSE opportunities.description END,
                updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
            """,
            (
                fingerprint,
                source_id,
                str(record["title"]).strip(),
                str(record.get("organization", "Community")).strip() or "Community",
                category,
                float(record.get("prize_amount", 0.0) or 0.0),
                str(record.get("currency", "GBP")).upper(),
                str(record["deadline_date"]).strip()[:10],
                1 if record.get("is_remote", True) else 0,
                str(record.get("location", "UK / Online")).strip() or "UK / Online",
                str(record.get("eligibility", "Open to UK applicants")).strip() or "Open to UK applicants",
                str(record.get("url", "")).strip(),
                str(record.get("description", "")).strip(),
            ),
        )
        opp_id = int(
            conn.execute("SELECT id FROM opportunities WHERE fingerprint = ?", (fingerprint,)).fetchone()["id"]
        )

        for raw_tag in record.get("tags", []):
            tag = str(raw_tag).strip().lower()
            if not tag:
                continue
            conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (tag,))
            tag_id = int(conn.execute("SELECT id FROM tags WHERE name = ?", (tag,)).fetchone()["id"])
            conn.execute(
                "INSERT OR IGNORE INTO opportunity_tags (opportunity_id, tag_id) VALUES (?, ?)",
                (opp_id, tag_id),
            )
    return opp_id


def set_bookmark(
    opportunity_id: int,
    status: str = "bookmarked",
    notes: str = "",
    db_path: str | Path | None = None,
) -> None:
    if status not in VALID_BOOKMARK_STATUSES:
        raise ValueError(f"Invalid status '{status}'. Choose from {VALID_BOOKMARK_STATUSES}")
    init_db(db_path)
    with connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO saved_bookmarks (opportunity_id, status, notes, updated_at)
            VALUES (?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            ON CONFLICT(opportunity_id) DO UPDATE SET
                status = excluded.status,
                notes = CASE WHEN excluded.notes != '' THEN excluded.notes ELSE saved_bookmarks.notes END,
                updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
            """,
            (opportunity_id, status, notes.strip()),
        )


def remove_bookmark(opportunity_id: int, db_path: str | Path | None = None) -> None:
    init_db(db_path)
    with connect(db_path) as conn:
        conn.execute("DELETE FROM saved_bookmarks WHERE opportunity_id = ?", (opportunity_id,))


def _sanitize_fts_query(query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9_+#-]+", query)
    if not tokens:
        return ""
    return " AND ".join(f'"{t}"*' for t in tokens)


def search_opportunities(
    *,
    query: str | None = None,
    category: str | None = None,
    remote_only: bool = False,
    include_expired: bool = False,
    bookmarked_only: bool = False,
    max_days: int | None = None,
    limit: int = 100,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    init_db(db_path)
    clauses: list[str] = ["1 = 1"]
    params: list[Any] = []

    fts_expr = _sanitize_fts_query(query or "")
    if fts_expr:
        clauses.append("v.id IN (SELECT rowid FROM opportunities_fts WHERE opportunities_fts MATCH ?)")
        params.append(fts_expr)
    if category and category in VALID_CATEGORIES:
        clauses.append("v.category = ?")
        params.append(category)
    if remote_only:
        clauses.append("v.is_remote = 1")
    if not include_expired:
        clauses.append("v.urgency != 'expired'")
    if bookmarked_only:
        clauses.append("v.bookmark_status != ''")
    if max_days is not None:
        clauses.append("v.days_remaining <= ?")
        params.append(int(max_days))

    sql = f"""
        SELECT v.*
        FROM v_opportunities_enriched v
        WHERE {' AND '.join(clauses)}
        ORDER BY
            CASE WHEN v.urgency = 'expired' THEN 1 ELSE 0 END ASC,
            v.deadline_date ASC,
            v.prize_amount DESC
        LIMIT ?
    """
    params.append(limit)
    with connect(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def run_named_query(name: str, db_path: str | Path | None = None) -> list[dict[str, Any]]:
    queries = load_analytics_queries()
    if name not in queries:
        raise KeyError(f"Unknown analytics query: {name}")
    init_db(db_path)
    with connect(db_path) as conn:
        rows = conn.execute(queries[name]).fetchall()
    return [dict(r) for r in rows]


def get_dashboard_stats(db_path: str | Path | None = None) -> dict[str, Any]:
    init_db(db_path)
    with connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS open_count,
                SUM(CASE WHEN urgency = 'urgent' THEN 1 ELSE 0 END) AS urgent_count,
                SUM(CASE WHEN bookmark_status != '' THEN 1 ELSE 0 END) AS saved_count,
                ROUND(COALESCE(SUM(prize_amount), 0), 2) AS total_pool
            FROM v_opportunities_enriched
            WHERE urgency != 'expired'
            """
        ).fetchone()
    return {
        "open_count": row["open_count"] or 0,
        "urgent_count": row["urgent_count"] or 0,
        "saved_count": row["saved_count"] or 0,
        "total_pool": row["total_pool"] or 0.0,
    }
