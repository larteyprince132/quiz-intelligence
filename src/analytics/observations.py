"""Load the topic observations the trend analysis is built from.

An observation is one APPEARANCE of a question in a season (a question asked in
three seasons gives three observations), labelled with its topic. Every
appearance that cannot be used is counted by reason, so the quality of the
evidence is always visible next to the numbers built on it.
"""

import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

# Only high-precision labels by default: the keyword/seed labels. The classifier
# is unproven (Phase 1) and is included only on request.
DEFAULT_METHODS = ("seed", "weak")

EXCLUSION_REASONS = ("no_year", "no_topic", "unknown_topic", "excluded_method")

QUERY = """
SELECT a.question_id, a.document_id, a.year, a.contest, a.round,
       q.question_type, COALESCE(qt.subject, q.subject), qt.topic, qt.method
FROM appearances a
JOIN questions q ON q.question_id = a.question_id
LEFT JOIN question_topics qt ON qt.question_id = a.question_id
ORDER BY a.appearance_id
"""


@dataclass(frozen=True)
class Observation:
    subject: str
    topic: str
    year: int
    question_id: str
    document_id: str
    question_type: str
    contest: object
    round: object
    method: str


@dataclass
class Observations:
    rows: list = field(default_factory=list)
    quality: dict = field(default_factory=dict)


def load_observations(db_path, methods=DEFAULT_METHODS):
    db_path = Path(db_path)

    if not db_path.exists():
        raise FileNotFoundError(
            f"Corpus database not found: {db_path}. Build it with: python -m src.db.corpus_db"
        )

    conn = sqlite3.connect(db_path)

    try:
        records = conn.execute(QUERY).fetchall()

    finally:
        conn.close()

    rows = []
    excluded = Counter({reason: 0 for reason in EXCLUSION_REASONS})
    by_method = Counter()

    for question_id, document_id, year, contest, round_, question_type, subject, topic, method in records:
        if year is None:
            excluded["no_year"] += 1
        elif topic is None:
            excluded["no_topic"] += 1
        elif topic == "unknown":
            excluded["unknown_topic"] += 1
        elif method not in methods:
            excluded["excluded_method"] += 1
        else:
            rows.append(Observation(
                subject, topic, year, question_id, document_id, question_type,
                contest, round_, method,
            ))
            by_method[method] += 1

    total = len(records)

    return Observations(
        rows=rows,
        quality={
            "appearances_total": total,
            "used": len(rows),
            "used_share": len(rows) / total if total else None,
            "excluded": dict(excluded),
            "by_method": dict(sorted(by_method.items())),
            "methods": list(methods),
        },
    )
