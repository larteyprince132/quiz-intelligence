"""The student-facing topic-priority page (Streamlit multipage)."""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.analytics import priorities
from tests.analytics_helpers import make_corpus_db
from tests.test_analytics_priorities import rows_for

PAGE = str(Path(__file__).resolve().parent.parent / "pages" / "1_Topic_priorities.py")


@pytest.fixture
def report(tmp_path):
    rows = rows_for("physics", range(2014, 2021), [("mechanics", 30, 0), ("optics", 10, 3), ("waves", 25, -3), ("heat", 12, 0)])
    rows += rows_for("chemistry", range(2019, 2021), [("gases", 10, 0), ("acids", 10, 0)])
    path = make_corpus_db(tmp_path / "page.sqlite", rows=rows)

    return priorities.build_report(path, now="2026-12-27T00:00:00Z")


def open_page(monkeypatch, tmp_path, report=None):
    monkeypatch.setattr(priorities, "OUTPUT_DIR", tmp_path / "analytics")

    if report is not None:
        (tmp_path / "analytics").mkdir(exist_ok=True)
        (tmp_path / "analytics" / priorities.REPORT_NAME).write_text(json.dumps(report), encoding="utf-8")

    at = AppTest.from_file(PAGE, default_timeout=30)
    at.run()

    assert not at.exception, [e.value for e in at.exception]

    return at


def choose(at, subject):
    at.selectbox[0].select(subject).run()

    assert not at.exception, [e.value for e in at.exception]

    return at


def all_text(at):
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption] + [i.value for i in at.info] \
        + [w.value for w in at.warning] + [t.value for t in at.text]

    return "\n".join(parts)


# --------------------------------------------------------------- no report yet

def test_without_a_report_the_page_explains_how_to_build_one(monkeypatch, tmp_path):
    at = open_page(monkeypatch, tmp_path)

    text = all_text(at)
    assert "python -m src.db.corpus_db" in text and "python -m src.analytics.priorities" in text
    assert not at.selectbox


# --------------------------------------------------------------------- the page

def test_the_page_leads_with_how_far_the_forecast_can_be_trusted(monkeypatch, tmp_path, report):
    at = open_page(monkeypatch, tmp_path, report)

    assert "Topic priorities" in at.title[0].value
    assert any("Tested on" in i.value for i in at.info), "the backtest verdict is shown up front"
    assert "never a prediction of exact questions" in all_text(at)


def test_the_limits_are_listed_in_plain_words(monkeypatch, tmp_path, report):
    at = open_page(monkeypatch, tmp_path, report)

    text = " ".join(m.value for e in at.expander for m in e.markdown)
    assert "seasons of data" in text and "provisional" in text.lower()


def test_a_subject_with_too_few_seasons_says_so_instead_of_showing_a_forecast(monkeypatch, tmp_path, report):
    at = open_page(monkeypatch, tmp_path, report)

    assert at.selectbox[0].value == "chemistry"            # first alphabetically
    assert any("Not enough seasons" in w.value for w in at.warning)
    assert not at.dataframe


def test_a_forecastable_subject_shows_a_ranked_table_with_ranges(monkeypatch, tmp_path, report):
    at = choose(open_page(monkeypatch, tmp_path, report), "physics")

    table = at.dataframe[0].value

    assert list(table.columns) == ["Topic", "Expected share", "Likely range (80%)", "In papers", "Trend", "Seasons seen", "Last seen"]
    assert table.iloc[0]["Topic"] == "mechanics"
    assert table.iloc[0]["Expected share"].endswith("%")
    assert "-" in table.iloc[0]["Likely range (80%)"]
    assert table.iloc[0]["Seasons seen"] == "7 of 7"
    assert any("2021" in subheader.value for subheader in at.subheader), "the forecast season is named"


def test_the_real_past_questions_behind_a_topic_can_be_inspected(monkeypatch, tmp_path, report):
    at = choose(open_page(monkeypatch, tmp_path, report), "physics")

    top = report["subjects"]["physics"]["priorities"][0]["topic"]
    assert top in at.selectbox[1].options

    text = all_text(at)
    assert "2020" in text and "Question about" in text and "CONTEST" in text.upper()


def test_choosing_another_topic_shows_its_own_evidence(monkeypatch, tmp_path, report):
    at = choose(open_page(monkeypatch, tmp_path, report), "physics")
    other = [o for o in at.selectbox[1].options if o != at.selectbox[1].value][0]

    at.selectbox[1].select(other).run()

    assert not at.exception
    assert f"about {other} number" in "\n".join(t.value for t in at.text)


def test_the_style_of_the_questions_is_available(monkeypatch, tmp_path, report):
    at = choose(open_page(monkeypatch, tmp_path, report), "physics")

    text = " ".join(m.value for e in at.expander for m in e.markdown)
    assert "words" in text and "standard" in text


# ------------------------------------------------------------------ the AI notes

def with_narrative(report, entry):
    report["narrative"] = {"physics": entry}
    return report


def test_a_verified_ai_summary_is_shown_with_a_label(monkeypatch, tmp_path, report):
    entry = {"summary": "Mechanics dominates.", "study_advice": ["Revise mechanics first."], "caveats": ["Few seasons."],
             "unverified_numbers": [], "withheld": False, "model": "claude-opus-5-6"}
    at = choose(open_page(monkeypatch, tmp_path, with_narrative(report, entry)), "physics")

    text = all_text(at)
    assert "Mechanics dominates." in text and "Revise mechanics first." in text
    assert "written by an ai" in text.lower()


def test_a_summary_with_unsupported_numbers_is_not_shown(monkeypatch, tmp_path, report):
    entry = {"summary": "Optics takes 72% of the paper.", "study_advice": ["Do optics."], "caveats": [],
             "unverified_numbers": ["72%"], "withheld": True, "model": "claude-opus-5-6"}
    at = choose(open_page(monkeypatch, tmp_path, with_narrative(report, entry)), "physics")

    text = all_text(at)
    assert "72%" not in text and "Do optics." not in text
    assert any("withheld" in w.value.lower() for w in at.warning)


def test_a_narrative_error_does_not_break_the_page(monkeypatch, tmp_path, report):
    at = choose(open_page(monkeypatch, tmp_path, with_narrative(report, {"subject": "physics", "error": "cap used up"})), "physics")

    assert at.dataframe, "the statistics are still shown"
    assert "An AI summary is not available (cap used up)" in all_text(at)


def test_the_page_shows_how_the_choice_of_half_life_changes_the_test_results(monkeypatch, tmp_path, report):
    at = open_page(monkeypatch, tmp_path, report)

    text = " ".join(m.value for e in at.expander for m in e.markdown)
    assert "How the forecast was tested" in " ".join(e.label for e in at.expander)
    assert "half-life of 1" in text and "half-life of 5" in text
    assert "average error" in text
