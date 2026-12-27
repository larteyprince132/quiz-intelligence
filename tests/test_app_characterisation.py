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
    record_count = 0

    def __init__(self, *args, **kwargs):
        self.records = [{}] * self.record_count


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


def test_home_screen_shows_the_real_corpus_size(generate_calls, monkeypatch):
    # Regression: the count used to be the hard-coded string "18,394+".
    monkeypatch.setattr(FakeCorpus, "record_count", 1234)
    at = AppTest.from_file(APP, default_timeout=30).run()

    assert not at.exception
    assert at.metric[0].label == "Question Bank"
    assert at.metric[0].value == "1,234"


def test_home_screen_subject_count_comes_from_the_constants(app):
    assert app.metric[1].value == "4"


def missing_corpus(*args, **kwargs):
    raise FileNotFoundError("no corpus here")


def test_missing_corpus_shows_a_helpful_message_instead_of_crashing(
    generate_calls, monkeypatch
):
    monkeypatch.setattr(quiz_ai, "Corpus", missing_corpus)
    st.cache_resource.clear()

    at = AppTest.from_file(APP, default_timeout=30).run()

    assert not at.exception
    message = " ".join(w.value for w in at.warning)
    assert "question corpus" in message.lower()
    assert "QI_CORPUS_PATH" in message
    assert at.metric[0].value == "Not loaded"


def test_starting_a_quiz_without_a_corpus_explains_the_problem(
    generate_calls, monkeypatch
):
    monkeypatch.setattr(quiz_ai, "Corpus", missing_corpus)
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=30).run()

    at.sidebar.button[0].click().run()

    assert not at.exception
    assert generate_calls == [], "no generation is attempted without a corpus"
    assert any("corpus" in e.value.lower() for e in at.error)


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


# ------------------------------------------------------- generation failures

@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("GEMINI_API_KEY is not set."),
        RuntimeError("All Gemini models failed. Last error: 503"),
        ValueError("something unexpected"),
    ],
)
def test_generation_failure_shows_a_message_not_a_traceback(app, monkeypatch, error):
    def failing_generate(*args, **kwargs):
        raise error

    monkeypatch.setattr(quiz_ai, "generate_questions", failing_generate)
    st.cache_resource.clear()

    start(app)

    assert not app.exception
    shown = " ".join(e.value for e in app.error)
    assert "could not generate" in shown.lower()
    assert str(error) in shown
    assert app.session_state["quiz_started"] is False


# ------------------------------------------------ chemical symbols by subject

def one_question(monkeypatch, question):
    monkeypatch.setattr(
        quiz_ai, "generate_questions",
        lambda *a, **k: {"result": {"questions": [dict(question)]}},
    )
    st.cache_resource.clear()


def test_chemistry_quiz_marks_symbols_case_sensitively(app, monkeypatch):
    one_question(monkeypatch, {"question": "Symbol for cobalt?", "answer": "Co", "topic": "elements"})
    app.sidebar.selectbox[0].select("chemistry")
    start(app)
    answer(app, "CO")

    assert [e.value for e in app.error] == ["Not quite."]


def test_chemistry_quiz_accepts_the_right_symbol_case(app, monkeypatch):
    one_question(monkeypatch, {"question": "Symbol for cobalt?", "answer": "Co", "topic": "elements"})
    app.sidebar.selectbox[0].select("chemistry")
    start(app)
    answer(app, "Co")

    assert [s.value for s in app.success] == ["Correct! Excellent work."]


def test_biology_abbreviations_stay_case_insensitive(app, monkeypatch):
    # CNS looks like carbon-nitrogen-sulphur but is the nervous system.
    one_question(monkeypatch, {"question": "Abbreviation?", "answer": "CNS", "topic": "nervous"})
    app.sidebar.selectbox[0].select("biology")
    start(app)
    answer(app, "cns")

    assert [s.value for s in app.success] == ["Correct! Excellent work."]


def test_subject_is_fixed_when_the_quiz_starts(app, monkeypatch):
    # Changing the sidebar subject mid-quiz must not change how it is marked.
    one_question(monkeypatch, {"question": "Symbol for cobalt?", "answer": "Co", "topic": "elements"})
    app.sidebar.selectbox[0].select("chemistry")
    start(app)
    app.sidebar.selectbox[0].select("biology").run()
    answer(app, "co")

    assert [e.value for e in app.error] == ["Not quite."]


# ------------------------------------------------------------ tiered grading UI

class AppJudge:
    def __init__(self, correct=True, reason="same meaning", error=None):
        from src.llm.judge import JudgeVerdict

        self.verdict = JudgeVerdict(correct=correct, reason=reason, cost_usd=0.0003, error=error)
        self.calls = []

    def judge(self, question, expected, student, variants=()):
        self.calls.append((question, expected, student))
        return self.verdict


def use_judge(monkeypatch, judge):
    from src.llm import factory

    monkeypatch.setattr(factory, "get_judge", lambda: judge)


def photosynthesis(monkeypatch):
    one_question(monkeypatch, {
        "question": "Name the process by which plants make food.", "answer": "Photosynthesis", "topic": "plants",
    })


def test_a_small_spelling_slip_is_accepted_and_explained(app, monkeypatch):
    photosynthesis(monkeypatch)
    use_judge(monkeypatch, None)
    start(app)
    answer(app, "photosinthesis")

    assert [s.value for s in app.success] == ["Correct! Excellent work."]
    assert any("spelling" in c.value.lower() and "Photosynthesis" in c.value for c in app.caption)


def test_without_the_judge_a_paraphrase_is_simply_marked_wrong(app, monkeypatch):
    photosynthesis(monkeypatch)
    use_judge(monkeypatch, None)
    start(app)
    answer(app, "the process of photosynthesis")

    assert [e.value for e in app.error] == ["Not quite."]


def test_the_ai_marker_can_accept_a_paraphrase_and_says_so(app, monkeypatch):
    photosynthesis(monkeypatch)
    judge = AppJudge(correct=True, reason="Same process, described in words.")
    use_judge(monkeypatch, judge)
    start(app)
    answer(app, "the process of photosynthesis")

    assert [s.value for s in app.success] == ["Correct! Excellent work."]
    assert len(judge.calls) == 1
    assert any("AI marker" in c.value and "Same process" in c.value for c in app.caption)


def test_the_ai_marker_can_reject_and_the_reason_is_shown(app, monkeypatch):
    photosynthesis(monkeypatch)
    use_judge(monkeypatch, AppJudge(correct=False, reason="Names respiration as well."))
    start(app)
    answer(app, "photosynthesis or respiration")

    assert [e.value for e in app.error] == ["Not quite."]
    assert any("Names respiration as well." in c.value for c in app.caption)


def test_an_answer_that_could_not_be_checked_is_not_counted_and_is_labelled(app, monkeypatch):
    photosynthesis(monkeypatch)
    use_judge(monkeypatch, AppJudge(correct=None, error="budget"))
    start(app)
    answer(app, "the process of photosynthesis")

    assert not app.success
    assert any("could not be checked" in w.value.lower() for w in app.warning)
    assert "Photosynthesis" in [m.value for m in app.markdown], "the correct answer is still shown"


def test_the_judge_is_not_consulted_for_answers_the_free_tiers_decide(app, monkeypatch):
    photosynthesis(monkeypatch)
    judge = AppJudge()
    use_judge(monkeypatch, judge)
    start(app)
    answer(app, "London")

    assert judge.calls == []
    assert [e.value for e in app.error] == ["Not quite."]


def test_the_ai_marker_is_off_unless_the_owner_enables_it(app, monkeypatch):
    # No patch here: the real factory must return None when QI_LLM_GRADING is not set.
    monkeypatch.delenv("QI_LLM_GRADING", raising=False)
    photosynthesis(monkeypatch)
    start(app)
    answer(app, "the process of photosynthesis")

    assert [e.value for e in app.error] == ["Not quite."]
