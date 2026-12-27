import pytest

from src import constants


def test_canonical_question_types_match_the_segmenter_vocabulary():
    # These are the section types the v2 segmenter emits.
    assert constants.QUESTION_TYPES == (
        "standard", "speed_race", "problem_of_day", "riddle", "true_false",
    )


def test_subjects_are_the_four_nsmq_subjects():
    assert constants.SUBJECTS == ("mathematics", "physics", "chemistry", "biology")


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("problem_of_the_day", "problem_of_day"),
        ("Problem of the Day", "problem_of_day"),
        ("  problem-of-day ", "problem_of_day"),
        ("speed race", "speed_race"),
        ("Speed_Race", "speed_race"),
        ("true or false", "true_false"),
        ("riddles", "riddle"),
        ("standard", "standard"),
    ],
)
def test_normalize_question_type_maps_aliases_to_canonical_names(raw, expected):
    assert constants.normalize_question_type(raw) == expected


def test_normalize_question_type_leaves_empty_and_unknown_values_alone():
    assert constants.normalize_question_type(None) is None
    assert constants.normalize_question_type("") is None
    assert constants.normalize_question_type("mystery") == "mystery"


def test_every_canonical_type_is_its_own_normal_form():
    for question_type in constants.QUESTION_TYPES:
        assert constants.normalize_question_type(question_type) == question_type
