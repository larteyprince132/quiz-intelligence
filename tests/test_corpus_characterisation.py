"""Characterisation tests: pin the CURRENT behaviour of src/ai/quiz_ai.Corpus.

Tests named ``test_known_bug_*`` pin behaviour that is wrong on purpose, so
that the fix commits show up as a deliberate change to the test.
"""

import math

import pytest

from src.ai import quiz_ai
from src.ai.quiz_ai import Corpus, clean, tokenize
from tests.helpers import make_record, write_jsonl


# ---------------------------------------------------------------- text utils

def test_tokenize_lowercases_and_keeps_hyphen_and_apostrophe_words():
    assert tokenize("Newton's half-life 2x") == ["newton's", "half-life", "2x"]


def test_tokenize_empty_inputs():
    assert tokenize("") == []
    assert tokenize(None) == []


def test_clean_collapses_whitespace_and_handles_none():
    assert clean("  a \n b\t c ") == "a b c"
    assert clean(None) == ""


# -------------------------------------------------------------------- loading

def test_loading_skips_blank_lines_and_very_short_questions(tmp_path):
    path = tmp_path / "r.jsonl"
    records = [
        make_record("Too short", "x"),
        make_record("This question is long enough to keep.", "y"),
    ]
    write_jsonl(path, records)
    with path.open("a", encoding="utf-8") as file:
        file.write("\n   \n")

    corpus = Corpus(path)

    assert [r["question_text"] for r in corpus.records] == [
        "This question is long enough to keep."
    ]


def test_loading_missing_file_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        Corpus(tmp_path / "nope.jsonl")


# ------------------------------------------------------------------- metadata

def test_subject_of_prefers_metadata_and_lowercases(sample_corpus):
    record = make_record("anything long enough here", subject="Physics")
    assert sample_corpus.subject_of(record) == "physics"


def test_subject_of_falls_back_to_keywords_when_metadata_missing(sample_corpus):
    record = {"question_text": "Calculate the velocity of the moving body."}
    assert sample_corpus.subject_of(record) == "physics"
    assert sample_corpus.subject_of({"question_text": "Name the enzyme in saliva"}) == "biology"


def test_subject_of_is_none_when_nothing_matches(sample_corpus):
    assert sample_corpus.subject_of({"question_text": "zzz qqq"}) is None


def test_primary_topic_picks_highest_scoring_topic(sample_corpus):
    record = make_record(
        "Differentiate the function and find the stationary point gradient.",
        subject="mathematics",
    )
    assert sample_corpus.primary_topic(record) == "calculus"


def test_primary_topic_unknown_when_no_keyword_matches(sample_corpus):
    record = make_record("zzz qqq xxx yyy www", subject="biology")
    assert sample_corpus.primary_topic(record) == "unknown"


# Topic keywords must match whole words (an optional plural is allowed).
# Regression for the substring bug: "ion" matched inside "question", "ap"
# inside "graph", "sin" inside "single", "test" inside "latest", ...

@pytest.mark.parametrize(
    "text, subject, wrong_topic",
    [
        ("Which question is this", "chemistry", "qualitative_analysis"),
        ("Sketch the graph shown", "mathematics", "sequences_series"),
        ("A single line is drawn", "mathematics", "trigonometry"),
        ("What is the latest finding", "chemistry", "qualitative_analysis"),
        ("Generate a list of names", "chemistry", "kinetics"),
        ("Name the phosphorus compound", "chemistry", "acids_bases"),
    ],
)
def test_topic_keywords_do_not_match_inside_other_words(
    sample_corpus, text, subject, wrong_topic
):
    record = make_record(text, subject=subject)

    assert wrong_topic not in sample_corpus.topic_scores(record)


def test_topic_keywords_still_match_whole_words_and_plurals(sample_corpus):
    record = make_record("Identify the ions present using a test", subject="chemistry")

    assert sample_corpus.topic_scores(record) == {"qualitative_analysis": 3}


def test_multi_word_topic_keywords_match_as_phrases(sample_corpus):
    record = make_record(
        "Find the standard deviation of the data set", subject="mathematics"
    )

    assert sample_corpus.topic_scores(record) == {"probability_statistics": 1}


def test_hyphenated_and_short_keywords_match_as_words(sample_corpus):
    assert sample_corpus.topic_scores(
        make_record("State the half-life of radium", subject="physics")
    ) == {"nuclear_physics": 1}
    assert sample_corpus.topic_scores(
        make_record("Calculate the pH of the solution", subject="chemistry")
    ) == {"acids_bases": 1}


def test_subject_of_keyword_fallback_ignores_substrings(sample_corpus):
    assert sample_corpus.subject_of({"question_text": "Sketch the graph shown"}) is None


# ------------------------------------------------------------------ retrieval

def test_retrieve_ranks_best_lexical_match_first(sample_corpus):
    results = sample_corpus.retrieve("newton first law motion", k=3)

    assert results[0]["question_id"] == "p1"
    scores = [r["_retrieval_score"] for r in results]
    assert scores == sorted(scores, reverse=True)


def test_retrieve_adds_annotations_without_mutating_corpus(sample_corpus):
    results = sample_corpus.retrieve("lens optics", k=1)

    assert results[0]["_subject"] == "physics"
    assert results[0]["_topic"] == "optics"
    assert "_retrieval_score" in results[0]
    assert "_retrieval_score" not in sample_corpus.records[2]


def test_retrieve_filters_by_subject(sample_corpus):
    results = sample_corpus.retrieve("name state calculate", k=10, subject="biology")

    assert results
    assert {r["_subject"] for r in results} == {"biology"}


def test_retrieve_filters_by_question_type(sample_corpus):
    results = sample_corpus.retrieve(
        "name", k=10, question_type="speed_race"
    )

    assert {r["question_id"] for r in results} == {"p3", "b2"}


def test_retrieve_treats_missing_question_type_as_standard(tmp_path):
    record = make_record("A long enough untyped question about force.")
    record["question_type"] = None
    corpus = Corpus(write_jsonl(tmp_path / "r.jsonl", [record]))

    assert corpus.retrieve("force", question_type="standard")
    assert corpus.retrieve("force", question_type="riddle") == []


def test_retrieve_empty_query_returns_nothing(sample_corpus):
    assert sample_corpus.retrieve("") == []
    assert sample_corpus.retrieve("   ") == []


def test_retrieve_respects_k(sample_corpus):
    assert len(sample_corpus.retrieve("the", k=2)) <= 2


def test_retrieve_accepts_the_problem_of_the_day_alias(tmp_path):
    # Regression: the app used to send "problem_of_the_day" while the corpus
    # stores "problem_of_day", which silently returned zero examples.
    records = [
        make_record(
            "Find the value of x if two x plus three equals seven.",
            "2", subject="mathematics", question_type="problem_of_day",
        )
    ]
    corpus = Corpus(write_jsonl(tmp_path / "r.jsonl", records))

    assert corpus.retrieve("find value", question_type="problem_of_day")
    assert corpus.retrieve("find value", question_type="problem_of_the_day")


def test_pattern_profile_accepts_the_problem_of_the_day_alias(tmp_path):
    records = [
        make_record(
            "Differentiate x squared and find the gradient at the stationary point.",
            "2x", subject="mathematics", question_type="problem_of_day",
        )
    ]
    corpus = Corpus(write_jsonl(tmp_path / "r.jsonl", records))

    canonical = corpus.pattern_profile(question_type="problem_of_day")

    assert [row["topic"] for row in canonical] == ["calculus"]
    assert corpus.pattern_profile(question_type="problem_of_the_day") == canonical


# ------------------------------------------------------------ pattern profile

def test_pattern_profile_counts_and_scores(sample_corpus):
    profile = sample_corpus.pattern_profile(subject="physics")

    by_topic = {row["topic"]: row for row in profile}
    mechanics = by_topic["mechanics"]

    assert mechanics["frequency"] == 2
    assert mechanics["years_seen"] == [2019, 2020]
    assert mechanics["recurrence"] == 2
    # frequency_score + recurrence + recent_count * 1.5
    expected = round(math.log1p(2) + 2 + 2 * 1.5, 3)
    assert mechanics["forecast_score"] == expected


def test_pattern_profile_sorted_by_score_descending(sample_corpus):
    profile = sample_corpus.pattern_profile(subject="physics")
    scores = [row["forecast_score"] for row in profile]

    assert scores == sorted(scores, reverse=True)


def test_pattern_profile_empty_when_no_records_match(sample_corpus):
    assert sample_corpus.pattern_profile(subject="geography") == []


def test_pattern_profile_filters_by_question_type(sample_corpus):
    profile = sample_corpus.pattern_profile(
        subject="physics", question_type="speed_race"
    )

    assert [row["topic"] for row in profile] == ["optics"]


# ------------------------------------------------- derived values are computed once

def test_subject_and_topic_are_not_recomputed_per_query(sample_corpus, monkeypatch):
    """Regression for the performance bug: subject/topic were recomputed for
    every posting in the BM25 loop and for every record on every quiz."""

    calls = {"subject": 0, "topic": 0}
    real_subject = sample_corpus.subject_of
    real_topic = sample_corpus.primary_topic

    def counting_subject(record):
        calls["subject"] += 1
        return real_subject(record)

    def counting_topic(record):
        calls["topic"] += 1
        return real_topic(record)

    monkeypatch.setattr(sample_corpus, "subject_of", counting_subject)
    monkeypatch.setattr(sample_corpus, "primary_topic", counting_topic)

    sample_corpus.retrieve("name state calculate", k=5, subject="physics")
    sample_corpus.pattern_profile(subject="physics")

    assert calls == {"subject": 0, "topic": 0}


def test_record_with_an_unknown_subject_does_not_break_loading(tmp_path):
    # Subject/topic are computed at load time, so an unexpected metadata
    # subject must degrade to "unknown" rather than crash the whole app.
    records = [make_record("Name the capital city of France please.", subject="geography")]

    corpus = Corpus(write_jsonl(tmp_path / "r.jsonl", records))

    assert corpus.subjects == ["geography"]
    assert corpus.topics == ["unknown"]
