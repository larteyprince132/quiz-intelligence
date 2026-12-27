import json
from types import SimpleNamespace

import pytest

from src.analytics import narrative, priorities
from src.llm.errors import BudgetExceeded
from tests.analytics_helpers import make_corpus_db
from tests.test_analytics_priorities import rows_for


@pytest.fixture
def report(tmp_path):
    rows = rows_for("physics", range(2014, 2021), [("mechanics", 30, 0), ("optics", 10, 3), ("waves", 25, -3), ("heat", 12, 0)])
    rows += rows_for("chemistry", range(2019, 2021), [("gases", 10, 0), ("acids", 10, 0)])
    path = make_corpus_db(tmp_path / "n.sqlite", rows=rows)

    return priorities.build_report(path, now="2026-12-27T00:00:00Z")


class StubClient:
    def __init__(self, data=None, error=None, cost=0.05):
        self.data = data
        self.error = error
        self.cost = cost
        self.calls = []

    def estimate(self, **kwargs):
        return 0.07

    def complete(self, **kwargs):
        self.calls.append(kwargs)

        if self.error:
            raise self.error

        return SimpleNamespace(data=self.data, cost_usd=self.cost, cached=False, model="claude-opus-5-6")


def good(facts_text=""):
    return {"summary": "Mechanics stays the biggest topic.", "study_advice": ["Revise mechanics first."], "caveats": ["Few seasons."]}


# ------------------------------------------------------------------- the facts

def test_the_facts_contain_only_numbers_computed_from_the_data(report):
    facts = narrative.facts_for(report, "physics")

    assert "SUBJECT: physics" in facts
    assert "FORECAST FOR: 2021" in facts
    assert "2014" in facts and "2020" in facts
    top = report["subjects"]["physics"]["priorities"][0]
    assert top["topic"] in facts
    assert f"{top['expected_share']:.0%}" in facts
    assert f"{top['share_low']:.0%}-{top['share_high']:.0%}" in facts
    assert report["backtest"]["verdict"] in facts
    for limit in report["limits"]:
        assert limit in facts


def test_only_the_leading_topics_are_listed(report):
    facts = narrative.facts_for(report, "physics", top=2)

    assert facts.count("expected ") == 2


# --------------------------------------------------------------- verification

def test_numbers_that_are_in_the_facts_pass_the_check(report):
    facts = narrative.facts_for(report, "physics")
    top = report["subjects"]["physics"]["priorities"][0]

    text = f"Expect about {top['expected_share']:.0%} mechanics-like questions, probably in 2021, across 3 topics."

    assert narrative.unsupported_numbers(text, facts) == []


def test_an_invented_percentage_is_caught(report):
    facts = narrative.facts_for(report, "physics")

    assert narrative.unsupported_numbers("Optics will take 72% of the paper.", facts) == ["72%"]


def test_an_invented_year_or_large_count_is_caught(report):
    facts = narrative.facts_for(report, "physics")

    found = narrative.unsupported_numbers("In 2009 there were 480 questions on waves.", facts)

    assert set(found) == {"2009", "480"}


def test_small_counts_and_ordinals_are_not_treated_as_statistics(report):
    facts = narrative.facts_for(report, "physics")

    assert narrative.unsupported_numbers("Start with the top 3 topics and revise 2 each week.", facts) == []


# ------------------------------------------------------------------- the call

def test_the_model_is_asked_through_the_guarded_client_with_explicit_settings(report):
    client = StubClient(data=good())

    narrative.generate_narrative(report, "physics", client)

    call = client.calls[0]
    assert call["purpose"] == "analysis_narrative"
    assert call["model"] == "analysis"
    assert call["effort"] == "medium"
    assert call["max_tokens"] == narrative.MAX_TOKENS
    assert call["use_cache"] is True
    assert call["schema"] is narrative.SCHEMA


def test_the_prompt_forbids_new_numbers_and_exact_question_predictions(report):
    client = StubClient(data=good())

    narrative.generate_narrative(report, "physics", client)

    system = client.calls[0]["system"].lower()
    assert "only the numbers" in system
    assert "never predict" in system and "exact question" in system
    assert "backtest" in system and "uncertain" in system
    assert narrative.facts_for(report, "physics") in client.calls[0]["prompt"]


def test_a_clean_narrative_is_returned_with_its_cost_and_model(report):
    result = narrative.generate_narrative(report, "physics", StubClient(data=good(), cost=0.06))

    assert result["summary"].startswith("Mechanics")
    assert result["study_advice"] == ["Revise mechanics first."]
    assert result["unverified_numbers"] == []
    assert result["withheld"] is False
    assert (result["model"], result["cost_usd"]) == ("claude-opus-5-6", 0.06)


def test_a_narrative_with_an_invented_number_is_withheld_but_recorded(report):
    bad = {"summary": "Optics will take 72% of the paper.", "study_advice": ["Do optics."], "caveats": []}

    result = narrative.generate_narrative(report, "physics", StubClient(data=bad))

    assert result["withheld"] is True
    assert result["unverified_numbers"] == ["72%"]


def test_numbers_hidden_in_the_advice_or_caveats_are_checked_too(report):
    sneaky = {"summary": "Fine.", "study_advice": ["Spend 85% of your time on waves."], "caveats": ["Based on 4000 questions."]}

    result = narrative.generate_narrative(report, "physics", StubClient(data=sneaky))

    assert set(result["unverified_numbers"]) == {"85%", "4000"}


def test_a_budget_or_credential_problem_is_recorded_not_raised(report):
    result = narrative.generate_narrative(report, "physics", StubClient(error=BudgetExceeded("cap used up")))

    assert result["error"] == "cap used up"
    assert "summary" not in result


# -------------------------------------------------------------- whole report

def test_only_forecastable_subjects_get_a_narrative(report):
    client = StubClient(data=good())

    narrative.add_narratives(report, client)

    assert sorted(report["narrative"]) == ["physics"]
    assert len(client.calls) == 1


def test_the_worst_case_cost_is_estimated_before_anything_is_sent(report):
    client = StubClient(data=good())

    assert narrative.estimate_cost(report, client) == pytest.approx(0.07)       # one forecastable subject
    assert client.calls == []


# ----------------------------------------------------------------------- cli

@pytest.fixture
def saved(report, tmp_path):
    path = tmp_path / "topic_priorities.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def test_the_command_line_shows_the_cost_and_spends_nothing_without_yes(saved, monkeypatch, capsys):
    client = StubClient(data=good())
    monkeypatch.setattr(narrative, "make_client", lambda: client)

    assert narrative.main(["--report", str(saved)]) == 2

    out = capsys.readouterr().out
    assert "$0.0700" in out and "--yes" in out
    assert client.calls == []
    assert json.loads(saved.read_text("utf-8"))["narrative"] is None


def test_the_command_line_writes_the_narrative_into_the_report(saved, monkeypatch, capsys):
    client = StubClient(data=good())
    monkeypatch.setattr(narrative, "make_client", lambda: client)

    assert narrative.main(["--report", str(saved), "--yes"]) == 0

    stored = json.loads(saved.read_text("utf-8"))
    assert stored["narrative"]["physics"]["summary"].startswith("Mechanics")
    assert "Narratives written: 1 (withheld: 0)" in capsys.readouterr().out


def test_the_command_line_refuses_when_the_estimate_is_over_the_maximum(saved, monkeypatch, capsys):
    monkeypatch.setattr(narrative, "make_client", lambda: StubClient(data=good()))

    assert narrative.main(["--report", str(saved), "--yes", "--max-cost", "0.01"]) == 2
    assert "exceeds --max-cost" in capsys.readouterr().out


def test_a_missing_report_is_a_clear_message(tmp_path, capsys):
    assert narrative.main(["--report", str(tmp_path / "none.json")]) == 2
    assert "python -m src.analytics.priorities" in capsys.readouterr().out
