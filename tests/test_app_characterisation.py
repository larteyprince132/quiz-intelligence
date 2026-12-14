"""Characterisation tests for app.py (Streamlit), via Streamlit's AppTest.

The corpus and the generator are faked, so no data files or API keys are
needed. ``test_known_bug_*`` tests pin behaviour that is wrong on purpose.
"""

from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.ai import quiz_ai

APP = str(Path(__file__).resolve().parent.parent / "app.py")

QUESTIONS = [
    {"question": "Capital of France?", "answer": "Paris",
     "solution": "It is Paris.", "topic": "geography", "difficulty": 2},
    {"question": "What is 2 + 2?", "answer": "4",
     "topic": "<b>arithmetic</b>", "difficulty": 1},
    {"question": "Solve x^2-5x+6=0", "answer": "2 and 3",
     "topic": "algebra", "difficulty": 3},
]


class FakeCorpus:
    def __init__(self, *args, **kwargs):
        self.records = []


@pytest.fixture
def generate_calls(monkeypatch):
    calls = []

    def fake_generate(corpus, subject, question_type, count, topic=None):
        calls.append({
            "subject": subject, "question_type": question_type,
            "count": count, "topic": topic,
        })
        return {"result": {"questions": [dict(q) for q in QUESTIONS]}}

    monkeypatch.setattr(quiz_ai, "Corpus", FakeCorpus)
    monkeypatch.setattr(quiz_ai, "generate_questions", fake_generate)
    st.cache_resource.clear()
    return calls


def button(at, fragment):
    return next(b for b in at.button if fragment in b.label)


def start(at):
    at.sidebar.button[0].click().run()
    return at


def answer(at, text):
    at.text_area[0].input(text).run()
    button(at, "Submit").click().run()
    return at


@pytest.fixture
def app(generate_calls):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    return at


# ----------------------------------------------------------------- home screen

def test_home_screen_renders_without_error(app):
    assert [m.label for m in app.metric] == ["Question Bank", "Subjects", "AI Powered"]
    assert app.sidebar.button[0].label.endswith("Start Quiz")


def test_known_bug_home_screen_question_bank_count_is_hard_coded(app):
    assert app.metric[0].value == "18,394+"


# ----------------------------------------------------------------- quiz flow

def test_start_quiz_requests_generation_with_sidebar_settings(app, generate_calls):
    app.sidebar.selectbox[0].select("physics")
    app.sidebar.text_input[0].input("optics")
    start(app)

    assert generate_calls == [{
        "subject": "physics", "question_type": "standard", "count": 5, "topic": "optics",
    }]
    assert app.subheader[0].value == "Capital of France?"


def test_app_sends_the_corpus_name_for_problem_of_the_day(app, generate_calls):
    # Regression: the app used to send "problem_of_the_day", which the corpus
    # (and the segmenter) call "problem_of_day".
    app.sidebar.selectbox[1].select("problem_of_day")
    start(app)

    assert generate_calls[0]["question_type"] == "problem_of_day"


def test_quiz_type_options_are_the_canonical_corpus_types(app):
    assert list(app.sidebar.selectbox[1].options) == [
        "standard", "speed_race", "problem_of_day", "riddle", "true_false",
    ]


def test_correct_answer_is_case_and_whitespace_insensitive(app):
    start(app)
    answer(app, "  paris ")

    assert [s.value for s in app.success] == ["Correct! Excellent work."]


def test_wrong_answer_shows_correct_answer_and_explanation(app):
    start(app)
    answer(app, "London")

    assert [e.value for e in app.error] == ["Not quite."]
    markdown = [m.value for m in app.markdown]
    assert "### Correct answer" in markdown
    assert "Paris" in markdown
    assert [i.value for i in app.info] == ["**Explanation**\n\nIt is Paris."]


def test_trailing_punctuation_does_not_make_a_correct_answer_wrong(app):
    # Regression: grading used to be exact string match.
    start(app)
    answer(app, "Paris.")

    assert [s.value for s in app.success] == ["Correct! Excellent work."]


def test_numerically_equivalent_answers_are_marked_correct(app):
    start(app)
    answer(app, "Paris")
    button(app, "Next").click().run()
    answer(app, "4.0")

    assert [s.value for s in app.success] == ["Correct! Excellent work."]


def test_list_answers_are_accepted_in_any_order(app):
    start(app)
    answer(app, "Paris")
    button(app, "Next").click().run()
    answer(app, "4")
    button(app, "Next").click().run()
    answer(app, "3, 2")

    assert [s.value for s in app.success] == ["Correct! Excellent work."]


def test_alternative_accepted_answers_are_honoured(app, monkeypatch):
    question = dict(QUESTIONS[0], answer_variants=[{"answer": "Lutetia", "count": 2}])
    monkeypatch.setattr(
        quiz_ai, "generate_questions",
        lambda *a, **k: {"result": {"questions": [question]}},
    )
    st.cache_resource.clear()

    start(app)
    answer(app, "lutetia")

    assert [s.value for s in app.success] == ["Correct! Excellent work."]


def test_feedback_and_stored_result_agree_on_correctness(app):
    run_whole_quiz(app, ["Paris.", "5", "2 and 3"])

    assert app.metric[0].value == "67%"


def run_whole_quiz(app, answers):
    start(app)
    for position, text in enumerate(answers):
        answer(app, text)
        label = "Next" if position < len(answers) - 1 else "Finish"
        button(app, label).click().run()
    return app


def test_finishing_quiz_shows_score_and_topic_performance(app):
    run_whole_quiz(app, ["Paris", "4", "wrong"])

    assert app.metric[0].value == "67%"
    headers = [h.value for h in app.header]
    assert "🧠 Topic Performance" in headers
    assert "🎯 Recommended Practice" in headers


def topic_cards(app):
    return [m.value for m in app.markdown if 'class="topic-card"' in m.value]


def test_topic_names_are_html_escaped_in_topic_cards(app):
    # Regression: topics come from the model and were interpolated into
    # unsafe_allow_html markup without escaping.
    run_whole_quiz(app, ["Paris", "4", "2 and 3"])

    cards = topic_cards(app)
    assert any("&lt;b&gt;arithmetic&lt;/b&gt;" in card for card in cards)
    assert not any("<b>arithmetic</b>" in card for card in cards)


def test_script_tags_in_topic_names_cannot_reach_the_page(app, monkeypatch):
    payload = "<script>alert(1)</script>"
    question = dict(QUESTIONS[0], topic=payload)
    monkeypatch.setattr(
        quiz_ai, "generate_questions",
        lambda *a, **k: {"result": {"questions": [question]}},
    )
    st.cache_resource.clear()

    run_whole_quiz(app, ["Paris"])

    assert topic_cards(app)
    assert not any("<script>" in card for card in topic_cards(app))
    assert any("&lt;script&gt;" in card for card in topic_cards(app))
