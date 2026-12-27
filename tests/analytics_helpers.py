"""Build a small synthetic corpus database for the analytics tests."""

from src.db import corpus_db


def make_corpus_db(path, rows, papers_per_season=4, unlabelled=(), no_year=(), unknown_topic=()):
    """Create ``path`` with one question per synthetic appearance.

    rows:          (subject, topic, year, n[, method]) -> n labelled questions
    unlabelled:    (subject, year, n)                  -> questions with no topic row
    no_year:       (subject, topic, n)                 -> labelled, but the year is unknown
    unknown_topic: (subject, year, n)                  -> labelled with the topic "unknown"

    Questions in a (subject, year) are spread over ``papers_per_season`` documents.
    """

    conn = corpus_db.connect(path)
    corpus_db.create_schema(conn)

    def add(question_id, subject, year, document_index, text, topic=None, method="weak", question_type="standard"):
        document_id = f"{subject}-{year}-p{document_index % papers_per_season}"

        conn.execute("INSERT OR IGNORE INTO documents (document_id, canonical_path, extension, source_type) "
                     "VALUES (?, ?, '.docx', 'loose_file')",
                     (document_id, f"NSMQ {year}\\{subject.upper()}\\CONTEST {document_index % papers_per_season}.docx"))
        conn.execute("INSERT INTO questions (question_id, question_type, subject, question_text, answer) "
                     "VALUES (?, ?, ?, ?, ?)", (question_id, question_type, subject, text, f"answer to {text[:20]}"))
        conn.execute("INSERT INTO appearances (question_id, document_id, year, year_source, contest, round, subject, flags) "
                     "VALUES (?, ?, ?, ?, ?, '1', ?, '[]')",
                     (question_id, document_id, year, "path" if year else None, document_index % papers_per_season, subject))

        if topic is not None:
            conn.execute("INSERT INTO question_topics (question_id, subject, topic, method, confidence) "
                         "VALUES (?, ?, ?, ?, 1.0)", (question_id, subject, topic, method))

    for row in rows:
        subject, topic, year, n, *rest = row
        method = rest[0] if rest else "weak"

        for i in range(n):
            add(f"{subject}-{topic}-{year}-{i}", subject, year, i, f"Question about {topic} number {i} of {year}?",
                topic=topic, method=method)

    for subject, year, n in unlabelled:
        for i in range(n):
            add(f"{subject}-unlabelled-{year}-{i}", subject, year, i, f"Unlabelled question {i} of {year}?")

    for subject, topic, n in no_year:
        for i in range(n):
            add(f"{subject}-{topic}-noyear-{i}", subject, None, i, f"Question without a year {i}?", topic=topic)

    for subject, year, n in unknown_topic:
        for i in range(n):
            add(f"{subject}-unknown-{year}-{i}", subject, year, i, f"Unclassified question {i}?", topic="unknown")

    conn.commit()
    conn.close()

    return path
