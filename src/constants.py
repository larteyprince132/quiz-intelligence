"""Vocabulary shared by the pipeline, the AI engine and the app.

The canonical question types are the section types the v2 segmenter emits,
so every layer must use these exact names.
"""

import re

SUBJECTS = ("mathematics", "physics", "chemistry", "biology")

QUESTION_TYPES = (
    "standard",
    "speed_race",
    "problem_of_day",
    "riddle",
    "true_false",
)

_ALIASES = {
    "problem_of_the_day": "problem_of_day",
    "true_or_false": "true_false",
    "riddles": "riddle",
}


def normalize_question_type(value):
    """Map user-facing spellings to the canonical corpus name.

    ``None``/empty stay ``None``. Unknown values are returned normalised but
    otherwise unchanged, so callers never lose information.
    """

    if not value:
        return None

    normalized = re.sub(r"[\s\-]+", "_", str(value).strip().lower())

    return _ALIASES.get(normalized, normalized)
