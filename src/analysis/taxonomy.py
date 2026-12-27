"""The NSMQ topic taxonomy: load, validate and weakly label with keywords.

The taxonomy lives in ``data/taxonomy/*.json`` and is meant to be EDITED by the
project owner: rename or remove topics and fix keywords, then change
``status`` to ``approved``. Until then every label produced from it is
provisional and says so.

Keywords match whole words (an optional plural s/es is allowed), exactly like
the tagging in ``src/ai/quiz_ai.py``.
"""

import json
import re
from collections import Counter
from pathlib import Path

# The same whole-word matcher the app's tagging uses (single source of truth).
from src.ai.quiz_ai import _term_pattern

_TOPIC_ID = re.compile(r"^[a-z][a-z0-9_]*$")


def validate(data):
    """Return a list of problems (empty when the taxonomy is well formed)."""

    if not isinstance(data, dict):
        return ["the taxonomy must be a JSON object"]

    problems = []

    for field in ("version", "status"):
        if not str(data.get(field) or "").strip():
            problems.append(f"missing {field}")

    subjects = data.get("subjects")

    if not isinstance(subjects, dict) or not subjects:
        problems.append("subjects must be a non-empty object")
        return problems

    for subject, body in subjects.items():
        topics = (body or {}).get("topics") if isinstance(body, dict) else None

        if not isinstance(topics, dict) or not topics:
            problems.append(f"{subject}: topics must be a non-empty object")
            continue

        for topic, entry in topics.items():
            where = f"{subject}/{topic}"

            if not _TOPIC_ID.match(topic):
                problems.append(f"invalid topic id '{topic}' in {subject} (use lower-case letters, digits, _)")

            keywords = entry.get("keywords") if isinstance(entry, dict) else None

            if not isinstance(keywords, list) or not keywords:
                problems.append(f"{where}: keywords must be a non-empty list")
                continue

            seen = set()

            for keyword in keywords:
                text = str(keyword).strip().lower()

                if not text:
                    problems.append(f"{where}: empty keyword")
                elif text in seen:
                    problems.append(f"{where}: duplicate keyword '{keyword}'")

                seen.add(text)

    return problems


class Taxonomy:

    def __init__(self, data):
        self.version = str(data["version"])
        self.status = str(data["status"])
        self._topics = {
            subject: body["topics"]
            for subject, body in data["subjects"].items()
        }
        self._patterns = {
            subject: {
                topic: [_term_pattern(str(k).strip().lower()) for k in entry["keywords"]]
                for topic, entry in topics.items()
            }
            for subject, topics in self._topics.items()
        }

    @property
    def is_approved(self):
        return self.status.strip().lower().startswith("approved")

    @property
    def subjects(self):
        return list(self._topics)

    def topics(self, subject):
        return list(self._topics.get(subject, {}))

    def topic(self, subject, topic):
        return self._topics[subject][topic]

    def weak_scores(self, text, subject):
        """Keyword hits per topic (only topics with at least one hit)."""

        text = " ".join((text or "").lower().split())

        scores = Counter()

        for topic, patterns in self._patterns.get(subject, {}).items():
            hits = sum(1 for pattern in patterns if pattern.search(text))

            if hits:
                scores[topic] = hits

        return dict(scores)

    def weak_label(self, text, subject):
        """The topic with a single clear keyword winner, else None."""

        scores = self.weak_scores(text, subject)

        if not scores:
            return None

        ranked = sorted(scores.items(), key=lambda item: -item[1])

        if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
            return None

        return ranked[0][0]


def load_taxonomy(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))

    problems = validate(data)

    if problems:
        raise ValueError("Invalid taxonomy: " + "; ".join(problems))

    return Taxonomy(data)
