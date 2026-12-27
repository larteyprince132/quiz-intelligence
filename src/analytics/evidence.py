"""The evidence behind a topic: the real past questions, by season.

Every priority the report gives can be traced to actual questions, with the
document and the season each came from, so a student (or you) can judge it.
"""

import sqlite3
from pathlib import Path

from src.analytics.observations import DEFAULT_METHODS

QUERY = """
SELECT a.year, q.question_id, q.question_text, q.answer, q.question_type,
       a.document_id, d.canonical_path, a.contest, a.round, a.start_block, qt.method
FROM appearances a
JOIN questions q ON q.question_id = a.question_id
JOIN question_topics qt ON qt.question_id = a.question_id
LEFT JOIN documents d ON d.document_id = a.document_id
WHERE qt.subject = ? AND qt.topic = ? AND a.year IS NOT NULL AND qt.method IN ({placeholders})
ORDER BY a.year DESC, a.appearance_id
"""


def topic_evidence(db_path, subject, topic, per_year=3, methods=DEFAULT_METHODS):
    """``{"by_year": {year: [question, ...]}, "totals": {year: n}}``, newest first.

    At most ``per_year`` examples are listed for each season; ``totals`` always
    gives the true number of questions that season.
    """

    db_path = Path(db_path)

    if not db_path.exists():
        raise FileNotFoundError(
            f"Corpus database not found: {db_path}. Build it with: python -m src.db.corpus_db"
        )

    conn = sqlite3.connect(db_path)

    try:
        records = conn.execute(
            QUERY.format(placeholders=",".join("?" * len(methods))),
            (subject, topic, *methods),
        ).fetchall()

    finally:
        conn.close()

    by_year = {}
    totals = {}

    for year, question_id, text, answer, kind, document_id, path, contest, round_, block, method in records:
        totals[year] = totals.get(year, 0) + 1

        examples = by_year.setdefault(year, [])

        if len(examples) < per_year:
            examples.append({
                "year": year,
                "question_id": question_id,
                "question_text": text,
                "answer": answer,
                "question_type": kind,
                "document_id": document_id,
                "document_path": path,
                "contest": contest,
                "round": round_,
                "start_block": block,
                "method": method,
            })

    return {"subject": subject, "topic": topic, "by_year": by_year, "totals": totals}
