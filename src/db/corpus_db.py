"""The CORPUS database (``data/processed/corpus.sqlite``): questions, every
appearance of each question (with its resolved year and exact source blocks),
accepted answer variants, topic labels and the taxonomy.

It is DERIVED from the JSONL files, which remain the source of truth: it is
rebuilt from scratch into a temporary file and swapped in atomically, so a
failed build never damages the previous database. Never store anything in it
that cannot be regenerated; the usage log and (later) student data live in the
separate state database.

    python -m src.db.corpus_db
"""

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

# Allow launching this file directly (python path/to/script.py) as well as
# with `python -m`: make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import config  # noqa: E402

SCHEMA_VERSION = 1

INPUT = config.CORPUS_PATH
RESOLVED_INPUT = config.PROCESSED_DIR / "question_records_v3_resolved.jsonl"
TOPICS_FILE = config.PROCESSED_DIR / "question_topics.jsonl"
TAXONOMY_FILE = config.DATA_DIR / "taxonomy" / "nsmq_taxonomy.draft.json"
DOCUMENT_DIR = config.PROCESSED_DIR / "documents"
CORPUS_DB = config.CORPUS_DB

DDL = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    document_id       TEXT PRIMARY KEY,
    canonical_path    TEXT,
    extension         TEXT,
    source_type       TEXT,
    sha256            TEXT,
    conversion_method TEXT
);

CREATE TABLE IF NOT EXISTS questions (
    question_id          TEXT PRIMARY KEY,
    question_type        TEXT NOT NULL,
    subject              TEXT,
    question_text        TEXT NOT NULL,
    answer               TEXT,
    solution             TEXT,
    prompt               TEXT,
    normalized_question  TEXT,
    question_fingerprint TEXT,
    duplicate_count      INTEGER NOT NULL DEFAULT 1,
    source_count         INTEGER NOT NULL DEFAULT 1,
    has_images           INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS appearances (
    appearance_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id        TEXT NOT NULL REFERENCES questions (question_id) ON DELETE CASCADE,
    document_id        TEXT REFERENCES documents (document_id),
    source_question_id TEXT,
    start_block        INTEGER,
    end_block          INTEGER,
    year               INTEGER,
    year_source        TEXT,
    year_confidence    TEXT,
    contest            INTEGER,
    round              TEXT,
    subject            TEXT,
    subject_source     TEXT,
    flags              TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS answer_variants (
    question_id TEXT NOT NULL REFERENCES questions (question_id) ON DELETE CASCADE,
    answer      TEXT NOT NULL,
    count       INTEGER NOT NULL,
    PRIMARY KEY (question_id, answer)
);

CREATE TABLE IF NOT EXISTS taxonomy_topics (
    subject          TEXT NOT NULL,
    topic            TEXT NOT NULL,
    label            TEXT,
    proposed         INTEGER NOT NULL DEFAULT 0,
    taxonomy_version TEXT,
    PRIMARY KEY (subject, topic)
);

CREATE TABLE IF NOT EXISTS question_topics (
    question_id      TEXT PRIMARY KEY REFERENCES questions (question_id) ON DELETE CASCADE,
    subject          TEXT,
    topic            TEXT NOT NULL,
    method           TEXT NOT NULL,
    confidence       REAL,
    taxonomy_version TEXT,
    taxonomy_status  TEXT
);

CREATE INDEX IF NOT EXISTS idx_questions_subject_type ON questions (subject, question_type);
CREATE INDEX IF NOT EXISTS idx_appearances_question   ON appearances (question_id);
CREATE INDEX IF NOT EXISTS idx_appearances_document   ON appearances (document_id);
CREATE INDEX IF NOT EXISTS idx_appearances_year       ON appearances (year);
CREATE INDEX IF NOT EXISTS idx_question_topics_topic  ON question_topics (subject, topic);

-- How often each topic appeared per year: the basis for trend analysis.
CREATE VIEW IF NOT EXISTS topic_year_counts AS
SELECT qt.subject AS subject,
       qt.topic   AS topic,
       a.year     AS year,
       COUNT(*)                     AS appearances,
       COUNT(DISTINCT a.question_id) AS questions
FROM appearances a
JOIN question_topics qt ON qt.question_id = a.question_id
WHERE a.year IS NOT NULL
GROUP BY qt.subject, qt.topic, a.year;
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
            f"This corpus database is from a newer version of the app "
            f"(schema {current}; this code understands {SCHEMA_VERSION})."
        )

    conn.executescript(DDL)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()


# ---------------------------------------------------------------------- build

def _read_jsonl(path):
    with Path(path).open("r", encoding="utf-8") as file:
        for number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                yield json.loads(line)

            except json.JSONDecodeError as error:
                raise ValueError(f"{path}:{number}: invalid JSON ({error.msg})") from error


def _sha256(path):
    digest = hashlib.sha256()

    with Path(path).open("rb") as file:
        while chunk := file.read(1024 * 1024):
            digest.update(chunk)

    return digest.hexdigest()


def _appearances_of(record):
    """Resolved appearances if present, else derive them from ``sources``
    (years then come from the segmenter and are marked unverified)."""

    if record.get("appearances") is not None:
        return record["appearances"]

    derived = []

    for source in record.get("sources") or []:
        metadata = source.get("metadata") or {}
        year = metadata.get("year")

        derived.append({
            "question_id": source.get("question_id"),
            "document_id": source.get("document_id"),
            "start_block": source.get("start_block"),
            "end_block": source.get("end_block"),
            "year": year,
            "year_source": "segmenter" if year is not None else None,
            "year_confidence": "unverified" if year is not None else None,
            "contest": metadata.get("contest"),
            "round": metadata.get("round"),
            "subject": metadata.get("subject"),
            "subject_source": "section" if metadata.get("subject") else None,
            "flags": [],
        })

    return derived


def _insert_question(conn, record):
    metadata = record.get("metadata") or {}

    conn.execute(
        """
        INSERT INTO questions (
            question_id, question_type, subject, question_text, answer, solution,
            prompt, normalized_question, question_fingerprint, duplicate_count,
            source_count, has_images
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            record["question_id"],
            record.get("question_type") or "standard",
            metadata.get("subject"),
            record.get("question_text") or "",
            record.get("answer"),
            record.get("solution"),
            record.get("prompt"),
            record.get("normalized_question"),
            record.get("question_fingerprint"),
            record.get("duplicate_count") or 1,
            record.get("source_count") or 1,
            1 if record.get("images") else 0,
        ),
    )

    for variant in record.get("answer_variants") or []:
        conn.execute(
            "INSERT OR REPLACE INTO answer_variants (question_id, answer, count) VALUES (?, ?, ?)",
            (record["question_id"], variant["answer"], variant.get("count", 1)),
        )


def _insert_appearance(conn, question_id, appearance):
    document_id = appearance.get("document_id")

    if document_id:
        conn.execute(
            "INSERT OR IGNORE INTO documents (document_id) VALUES (?)", (document_id,)
        )

    conn.execute(
        """
        INSERT INTO appearances (
            question_id, document_id, source_question_id, start_block, end_block,
            year, year_source, year_confidence, contest, round, subject,
            subject_source, flags
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            question_id,
            document_id,
            appearance.get("question_id"),
            appearance.get("start_block"),
            appearance.get("end_block"),
            appearance.get("year"),
            appearance.get("year_source"),
            appearance.get("year_confidence"),
            appearance.get("contest"),
            appearance.get("round"),
            appearance.get("subject"),
            appearance.get("subject_source"),
            json.dumps(appearance.get("flags") or []),
        ),
    )


def _fill_documents(conn, document_dir):
    if not document_dir or not Path(document_dir).is_dir():
        return

    for (document_id,) in conn.execute("SELECT document_id FROM documents").fetchall():
        path = Path(document_dir) / f"{document_id}.json"

        if not path.exists():
            continue

        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue

        source = document.get("source") or {}

        conn.execute(
            """
            UPDATE documents SET canonical_path = ?, extension = ?, source_type = ?,
                                 sha256 = ?, conversion_method = ?
            WHERE document_id = ?
            """,
            (
                source.get("canonical_path"),
                source.get("extension"),
                source.get("source_type"),
                document.get("sha256"),
                (document.get("conversion") or {}).get("method"),
                document_id,
            ),
        )


def _load_taxonomy(conn, taxonomy_path, meta):
    if not taxonomy_path or not Path(taxonomy_path).exists():
        return

    data = json.loads(Path(taxonomy_path).read_text(encoding="utf-8"))
    version = str(data.get("version", ""))

    meta["taxonomy_version"] = version
    meta["taxonomy_status"] = str(data.get("status", ""))

    for subject, body in sorted((data.get("subjects") or {}).items()):
        for topic, entry in sorted((body.get("topics") or {}).items()):
            conn.execute(
                "INSERT INTO taxonomy_topics (subject, topic, label, proposed, taxonomy_version) "
                "VALUES (?, ?, ?, ?, ?)",
                (subject, topic, entry.get("label"), 1 if entry.get("proposed") else 0, version),
            )


def build(
    corpus_path=INPUT,
    resolved_path=RESOLVED_INPUT,
    topics_path=TOPICS_FILE,
    taxonomy_path=TAXONOMY_FILE,
    document_dir=DOCUMENT_DIR,
    db_path=CORPUS_DB,
):
    """Rebuild the corpus database from the JSONL files. Returns a summary."""

    source = Path(resolved_path) if resolved_path and Path(resolved_path).exists() else Path(corpus_path)

    if not source.exists():
        raise FileNotFoundError(f"Corpus not found: {source}")

    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    temporary = db_path.with_name(db_path.name + ".tmp")
    temporary.unlink(missing_ok=True)

    summary = {
        "input": str(source),
        "db": str(db_path),
        "questions": 0,
        "appearances": 0,
        "documents": 0,
        "topics": 0,
        "topics_skipped": 0,
        "duplicate_question_ids": 0,
    }

    conn = connect(temporary)

    try:
        create_schema(conn)

        seen = set()

        for record in _read_jsonl(source):
            question_id = record["question_id"]

            if question_id in seen:
                summary["duplicate_question_ids"] += 1
                continue

            seen.add(question_id)

            _insert_question(conn, record)
            summary["questions"] += 1

            for appearance in _appearances_of(record):
                _insert_appearance(conn, question_id, appearance)
                summary["appearances"] += 1

        _fill_documents(conn, document_dir)

        meta = {}

        _load_taxonomy(conn, taxonomy_path, meta)

        if topics_path and Path(topics_path).exists():
            for row in _read_jsonl(topics_path):
                if row.get("question_id") not in seen:
                    summary["topics_skipped"] += 1
                    continue

                conn.execute(
                    "INSERT OR REPLACE INTO question_topics (question_id, subject, topic, method, "
                    "confidence, taxonomy_version, taxonomy_status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        row["question_id"], row.get("subject"), row["topic"], row["method"],
                        row.get("confidence"), row.get("taxonomy_version"), row.get("taxonomy_status"),
                    ),
                )
                summary["topics"] += 1

        summary["documents"] = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]

        meta.update(
            schema_version=str(SCHEMA_VERSION),
            built_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            input_file=str(source),
            input_sha256=_sha256(source),
            questions=str(summary["questions"]),
        )

        conn.executemany(
            "INSERT INTO meta (key, value) VALUES (?, ?)", sorted(meta.items())
        )

        conn.commit()
        conn.close()

        os.replace(temporary, db_path)

    except BaseException:
        conn.close()
        temporary.unlink(missing_ok=True)
        raise

    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.parse_args(argv)

    summary = build(
        corpus_path=INPUT,
        resolved_path=RESOLVED_INPUT,
        topics_path=TOPICS_FILE,
        taxonomy_path=TAXONOMY_FILE,
        document_dir=DOCUMENT_DIR,
        db_path=CORPUS_DB,
    )

    print("=" * 70)
    print("CORPUS DATABASE")
    print("=" * 70)
    print(f"Input:        {summary['input']}")

    for key in ("questions", "appearances", "documents", "topics", "topics_skipped", "duplicate_question_ids"):
        print(f"{key.replace('_', ' ').capitalize():<26}{summary[key]:>8}")

    print(f"\nDatabase: {summary['db']}  (derived: safe to delete and rebuild)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
