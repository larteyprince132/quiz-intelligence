import pytest

from src.analytics import evidence, style
from src.db import corpus_db
from tests.analytics_helpers import make_corpus_db


# ------------------------------------------------------------------- evidence

@pytest.fixture
def db(tmp_path):
    return make_corpus_db(tmp_path / "e.sqlite", rows=[
        ("physics", "optics", 2019, 2), ("physics", "optics", 2020, 4), ("physics", "optics", 2021, 1, "classifier"),
        ("physics", "mechanics", 2020, 3),
        ("chemistry", "optics", 2020, 5),
    ])


def test_evidence_lists_the_real_questions_behind_a_topic_newest_season_first(db):
    result = evidence.topic_evidence(db, "physics", "optics", per_year=2)

    assert [year for year in result["by_year"]] == [2020, 2019]
    assert result["totals"] == {2020: 4, 2019: 2}
    assert len(result["by_year"][2020]) == 2 and len(result["by_year"][2019]) == 2


def test_each_example_carries_its_provenance(db):
    first = evidence.topic_evidence(db, "physics", "optics", per_year=1)["by_year"][2019][0]

    assert first["question_text"].startswith("Question about optics number")
    assert first["answer"].startswith("answer to")
    assert first["document_path"] == "NSMQ 2019\\PHYSICS\\CONTEST 0.docx"
    assert first["document_id"].startswith("physics-2019-p")
    assert first["method"] == "weak" and first["year"] == 2019


def test_evidence_uses_only_the_requested_subject_topic_and_label_methods(db):
    result = evidence.topic_evidence(db, "physics", "optics", per_year=10)

    assert 2021 not in result["by_year"], "the classifier label is excluded by default"
    assert all(q["question_id"].startswith("physics-optics") for ex in result["by_year"].values() for q in ex)

    including = evidence.topic_evidence(db, "physics", "optics", per_year=10, methods=("seed", "weak", "classifier"))
    assert 2021 in including["by_year"]


def test_evidence_for_an_unknown_topic_is_empty_not_an_error(db):
    assert evidence.topic_evidence(db, "physics", "nothing")["by_year"] == {}


def test_a_missing_database_is_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        evidence.topic_evidence(tmp_path / "x.sqlite", "physics", "optics")


# ---------------------------------------------------------------------- style

@pytest.fixture
def style_db(tmp_path):
    conn = corpus_db.connect(tmp_path / "style.sqlite")
    corpus_db.create_schema(conn)

    rows = [
        ("q1", "standard", "physics", "What is the unit of force?", "Newton", None, 0),
        ("q2", "standard", "physics", "Calculate the force on a 2 kg mass accelerating at 3 m/s2.", "6 N", "F=ma", 0),
        ("q3", "standard", "physics", "State Newton's first law.", "A body remains at rest unless acted on", "", 1),
        ("q4", "standard", "physics", "Name the unit of energy", "Joule", None, 0),
        ("q5", "riddle", "physics", "I am a particle with negative charge. Who am I?", "Electron", None, 0),
    ]

    for question_id, kind, subject, text, answer, solution, images in rows:
        conn.execute("INSERT INTO questions (question_id, question_type, subject, question_text, answer, solution, has_images) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?)", (question_id, kind, subject, text, answer, solution, images))

    conn.commit()
    conn.close()

    return tmp_path / "style.sqlite"


def test_the_style_profile_is_computed_per_subject_and_question_type(style_db):
    profile = style.style_profile(style_db)

    assert sorted(profile["physics"]) == ["riddle", "standard"]
    assert profile["physics"]["standard"]["questions"] == 4
    assert profile["physics"]["riddle"]["questions"] == 1


def test_question_length_answer_shape_and_other_habits_are_measured(style_db):
    standard = style.style_profile(style_db)["physics"]["standard"]

    assert standard["question_words"] == {"median": 5.5, "p25": 4.75, "p75": 7.5}
    assert standard["answer_words"]["median"] == 1.5
    assert standard["share_numeric_answer"] == pytest.approx(0.25)
    assert standard["share_single_word_answer"] == pytest.approx(0.5)
    assert standard["share_with_solution"] == pytest.approx(0.25)
    assert standard["share_ending_in_question_mark"] == pytest.approx(0.25)
    assert standard["share_with_images"] == pytest.approx(0.25)


def test_the_opening_words_show_how_questions_tend_to_start(style_db):
    standard = style.style_profile(style_db)["physics"]["standard"]

    assert standard["top_first_words"] == [["calculate", 1], ["name", 1], ["state", 1], ["what", 1]]


def test_the_style_profile_makes_no_claim_about_difficulty(style_db):
    standard = style.style_profile(style_db)["physics"]["standard"]

    assert "difficulty" not in standard
