"""How NSMQ questions are phrased, measured locally from the corpus.

Per subject and question type: how long questions and answers tend to be, how
often answers are a number or a single word, how often a solution is given, and
how questions tend to open. These are habits of the questions, not a claim about
difficulty (the corpus records none).
"""

import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

QUERY = """
SELECT subject, question_type, question_text, answer, solution, has_images
FROM questions
WHERE subject IS NOT NULL
ORDER BY question_id
"""

_NUMERIC_ANSWER = re.compile(r"^\s*[-+]?\d")


def percentile(sorted_values, fraction):
    """Linear-interpolated percentile of an already sorted list."""

    position = (len(sorted_values) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(sorted_values) - 1)

    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (position - low)


def _spread(values):
    ordered = sorted(values)

    return {
        "median": percentile(ordered, 0.5),
        "p25": percentile(ordered, 0.25),
        "p75": percentile(ordered, 0.75),
    }


def _words(text):
    return len((text or "").split())


def _profile(rows):
    n = len(rows)

    answers = [(answer or "").strip() for _, answer, _, _ in rows]
    openers = Counter(
        words[0].lower().strip(".,:;!?\"'")
        for text, _, _, _ in rows
        if (words := (text or "").split())
    )

    def share(count):
        return count / n

    return {
        "questions": n,
        "question_words": _spread([_words(text) for text, _, _, _ in rows]),
        "answer_words": _spread([_words(a) for a in answers]),
        "share_numeric_answer": share(sum(1 for a in answers if _NUMERIC_ANSWER.match(a))),
        "share_single_word_answer": share(sum(1 for a in answers if _words(a) == 1)),
        "share_with_solution": share(sum(1 for _, _, solution, _ in rows if (solution or "").strip())),
        "share_ending_in_question_mark": share(sum(1 for text, _, _, _ in rows if (text or "").strip().endswith("?"))),
        "share_with_images": share(sum(1 for _, _, _, images in rows if images)),
        "top_first_words": [[word, count] for word, count in sorted(openers.items(), key=lambda i: (-i[1], i[0]))[:5]],
    }


def style_profile(db_path):
    """``{subject: {question_type: profile}}``."""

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

    groups = defaultdict(list)

    for subject, kind, text, answer, solution, images in records:
        groups[(subject, kind or "standard")].append((text, answer, solution, images))

    profile = defaultdict(dict)

    for (subject, kind), rows in sorted(groups.items()):
        profile[subject][kind] = _profile(rows)

    return dict(profile)
