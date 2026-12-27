"""The persistent STATE database (``data/state/state.sqlite``).

Holds what can NOT be regenerated from the JSONL files, so it is never rebuilt:
today the LLM usage log (every model call, its tokens and cost, so the API
budget can be enforced and audited) and the response cache; later, students and their attempts.
Keep it out of git (it is ignored) and back it up with
``python -m src.tools.backup_data --source data/state``.
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 2

DDL = """
CREATE TABLE IF NOT EXISTS llm_usage (
    usage_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    created_utc           TEXT    NOT NULL,
    provider              TEXT    NOT NULL,
    model                 TEXT    NOT NULL,
    purpose               TEXT    NOT NULL,
    input_tokens          INTEGER NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
    output_tokens         INTEGER NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
    cache_creation_tokens INTEGER NOT NULL DEFAULT 0 CHECK (cache_creation_tokens >= 0),
    cache_read_tokens     INTEGER NOT NULL DEFAULT 0 CHECK (cache_read_tokens >= 0),
    cost_usd              REAL             CHECK (cost_usd IS NULL OR cost_usd >= 0),
    request_id            TEXT,
    batch_id              TEXT,
    question_id           TEXT,
    status                TEXT    NOT NULL DEFAULT 'ok',
    error                 TEXT
);

CREATE INDEX IF NOT EXISTS idx_llm_usage_created ON llm_usage (created_utc);
CREATE INDEX IF NOT EXISTS idx_llm_usage_purpose ON llm_usage (purpose);

-- Identical requests are answered once: a repeated call is free.
CREATE TABLE IF NOT EXISTS llm_cache (
    cache_key     TEXT PRIMARY KEY,
    created_utc   TEXT NOT NULL,
    model         TEXT NOT NULL,
    purpose       TEXT NOT NULL,
    response_json TEXT NOT NULL
);
"""


def connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


def create_schema(conn):
    current = conn.execute("PRAGMA user_version").fetchone()[0]

    if current > SCHEMA_VERSION:
        raise RuntimeError(
            f"This state database is from a newer version of the app "
            f"(schema {current}; this code understands {SCHEMA_VERSION})."
        )

    conn.executescript(DDL)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_usage(
    conn,
    provider,
    model,
    purpose,
    input_tokens=0,
    output_tokens=0,
    cache_creation_tokens=0,
    cache_read_tokens=0,
    cost_usd=None,
    request_id=None,
    batch_id=None,
    question_id=None,
    status="ok",
    error=None,
    now=None,
):
    """Record one model call (successful or not). Returns its usage_id.

    ``cost_usd`` is whatever the caller computed from the provider's current
    price list; it is left NULL when unknown rather than guessed here.
    """

    cursor = conn.execute(
        """
        INSERT INTO llm_usage (
            created_utc, provider, model, purpose, input_tokens, output_tokens,
            cache_creation_tokens, cache_read_tokens, cost_usd, request_id,
            batch_id, question_id, status, error
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            now or _now(), provider, model, purpose, input_tokens, output_tokens,
            cache_creation_tokens, cache_read_tokens, cost_usd, request_id,
            batch_id, question_id, status, error,
        ),
    )

    conn.commit()

    return cursor.lastrowid


def cache_get(conn, cache_key):
    """The cached response for ``cache_key``, or None."""

    row = conn.execute(
        "SELECT response_json FROM llm_cache WHERE cache_key = ?", (cache_key,)
    ).fetchone()

    return json.loads(row[0]) if row else None


def cache_put(conn, cache_key, model, purpose, response, now=None):
    """Remember a response. The FIRST answer for a key is kept."""

    conn.execute(
        "INSERT OR IGNORE INTO llm_cache (cache_key, created_utc, model, purpose, response_json) "
        "VALUES (?, ?, ?, ?, ?)",
        (cache_key, now or _now(), model, purpose, json.dumps(response, ensure_ascii=False)),
    )

    conn.commit()


def total_cost(conn, since=None):
    """Total recorded spend in USD (optionally from an ISO timestamp on)."""

    sql = "SELECT COALESCE(SUM(cost_usd), 0.0) FROM llm_usage"
    args = ()

    if since:
        sql += " WHERE created_utc >= ?"
        args = (since,)

    return conn.execute(sql, args).fetchone()[0]


def _grouped(conn, column, since):
    where = "WHERE created_utc >= ?" if since else ""
    args = (since,) if since else ()

    rows = conn.execute(
        f"""
        SELECT {column}, COUNT(*), SUM(input_tokens), SUM(output_tokens),
               COALESCE(SUM(cost_usd), 0.0)
        FROM llm_usage {where} GROUP BY {column} ORDER BY {column}
        """,
        args,
    ).fetchall()

    return {
        key: {
            "calls": calls,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost,
        }
        for key, calls, input_tokens, output_tokens, cost in rows
    }


def usage_summary(conn, since=None):
    where = "WHERE created_utc >= ?" if since else ""
    args = (since,) if since else ()

    calls, input_tokens, output_tokens, cost, without_cost = conn.execute(
        f"""
        SELECT COUNT(*), COALESCE(SUM(input_tokens), 0), COALESCE(SUM(output_tokens), 0),
               COALESCE(SUM(cost_usd), 0.0),
               COALESCE(SUM(CASE WHEN cost_usd IS NULL THEN 1 ELSE 0 END), 0)
        FROM llm_usage {where}
        """,
        args,
    ).fetchone()

    return {
        "calls": calls,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost,
        "calls_without_cost": without_cost,
        "by_model": _grouped(conn, "model", since),
        "by_purpose": _grouped(conn, "purpose", since),
    }
