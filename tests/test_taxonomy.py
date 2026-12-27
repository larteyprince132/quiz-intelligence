import copy
import json
from pathlib import Path

import pytest

from src.ai.quiz_ai import TOPICS
from src.analysis import taxonomy as tx

DRAFT = Path(__file__).resolve().parent.parent / "data" / "taxonomy" / "nsmq_taxonomy.draft.json"


def small():
    return {
        "version": "t1",
        "status": "approved",
        "subjects": {
            "physics": {"topics": {
                "mechanics": {"label": "Mechanics", "keywords": ["force", "momentum", "velocity"]},
                "optics": {"label": "Optics", "keywords": ["lens", "mirror", "focal length"]},
            }},
        },
    }


# ----------------------------------------------------------------- draft file

def test_the_shipped_draft_is_valid_and_clearly_marked_as_not_approved():
    data = json.loads(DRAFT.read_text(encoding="utf-8"))

    assert tx.validate(data) == []
    assert "not approved" in data["status"].lower()
    assert not tx.load_taxonomy(DRAFT).is_approved


def test_the_draft_keeps_every_topic_the_app_already_uses_unchanged():
    taxonomy = tx.load_taxonomy(DRAFT)

    for subject, topics in TOPICS.items():
        for topic, words in topics.items():
            entry = taxonomy.topic(subject, topic)
            assert entry["keywords"] == words
            assert not entry.get("proposed")


def test_additions_are_flagged_as_proposed_and_cover_all_four_subjects():
    taxonomy = tx.load_taxonomy(DRAFT)

    assert set(taxonomy.subjects) == {"mathematics", "physics", "chemistry", "biology"}

    for subject in taxonomy.subjects:
        proposed = [t for t in taxonomy.topics(subject) if taxonomy.topic(subject, t).get("proposed")]
        assert proposed, f"{subject} has no proposed additions"


# ----------------------------------------------------------------- validation

def test_a_valid_taxonomy_has_no_problems():
    assert tx.validate(small()) == []


@pytest.mark.parametrize(
    "mutate, expected",
    [
        (lambda d: d.pop("version"), "version"),
        (lambda d: d.pop("status"), "status"),
        (lambda d: d.update(subjects={}), "subjects"),
        (lambda d: d["subjects"]["physics"]["topics"]["optics"].update(keywords=[]), "keywords"),
        (lambda d: d["subjects"]["physics"]["topics"]["optics"].update(keywords=["lens", "LENS"]), "duplicate keyword"),
        (lambda d: d["subjects"]["physics"]["topics"]["optics"].update(keywords=["lens", " "]), "empty keyword"),
        (lambda d: d["subjects"]["physics"]["topics"].update({"Bad Name": {"label": "x", "keywords": ["a"]}}), "topic id"),
    ],
)
def test_validation_reports_each_kind_of_problem(mutate, expected):
    data = small()
    mutate(data)

    assert any(expected in problem for problem in tx.validate(data))


def test_loading_an_invalid_taxonomy_raises_with_the_problems(tmp_path):
    data = small()
    data["subjects"]["physics"]["topics"]["optics"]["keywords"] = []
    path = tmp_path / "t.json"
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError, match="keywords"):
        tx.load_taxonomy(path)


def test_approval_follows_the_status_field(tmp_path):
    path = tmp_path / "t.json"
    path.write_text(json.dumps(small()), encoding="utf-8")

    assert tx.load_taxonomy(path).is_approved


# ---------------------------------------------------------------- weak labels

@pytest.fixture
def taxonomy(tmp_path):
    path = tmp_path / "t.json"
    path.write_text(json.dumps(small()), encoding="utf-8")
    return tx.load_taxonomy(path)


def test_weak_label_needs_a_single_clear_winner(taxonomy):
    assert taxonomy.weak_label("State the law relating force and momentum.", "physics") == "mechanics"
    assert taxonomy.weak_label("A concave lens forms an image.", "physics") == "optics"


def test_a_tie_or_no_hit_gives_no_label(taxonomy):
    assert taxonomy.weak_label("Compare the force on a lens.", "physics") is None      # 1 vs 1
    assert taxonomy.weak_label("Name the capital of France.", "physics") is None
    assert taxonomy.weak_label("Anything", "chemistry") is None                         # unknown subject


def test_weak_label_matches_whole_words_and_phrases(taxonomy):
    assert taxonomy.weak_scores("Find the focal length of the mirror", "physics") == {"optics": 2}
    assert taxonomy.weak_scores("The reinforced question", "physics") == {}              # no substring hits
    assert taxonomy.weak_scores("two forces act", "physics") == {"mechanics": 1}         # plural allowed
