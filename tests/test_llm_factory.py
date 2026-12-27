import json

import pytest

from src import config
from src.llm import budget as budget_module
from src.llm import factory
from src.llm.judge import LLMJudge


@pytest.fixture
def wired(tmp_path, monkeypatch):
    budget_file = tmp_path / "budget.json"
    budget_file.write_text(json.dumps({
        "total_cap_usd": 5.0, "purposes": {"grading_fallback": 1.0},
    }), encoding="utf-8")

    monkeypatch.setattr(config, "STATE_DB", tmp_path / "state" / "state.sqlite")
    monkeypatch.setattr(budget_module, "BUDGET_FILE", budget_file)
    monkeypatch.delenv("QI_LLM_GRADING", raising=False)
    return tmp_path


def test_the_client_is_built_from_the_project_configuration(wired):
    client = factory.get_client()

    assert client.guard.budget.total_cap_usd == 5.0
    assert (wired / "state" / "state.sqlite").exists()
    assert client.models == config.MODELS


def test_the_judge_is_off_unless_the_owner_turns_it_on(wired, monkeypatch):
    assert factory.get_judge() is None

    monkeypatch.setenv("QI_LLM_GRADING", "0")
    assert factory.get_judge() is None

    monkeypatch.setenv("QI_LLM_GRADING", "1")
    assert isinstance(factory.get_judge(), LLMJudge)


def test_a_broken_budget_file_switches_the_judge_off_instead_of_crashing_the_app(wired, monkeypatch):
    budget_module.BUDGET_FILE.write_text("{ not json", encoding="utf-8")
    monkeypatch.setenv("QI_LLM_GRADING", "1")

    assert factory.get_judge() is None


def test_the_shipped_budget_file_loads():
    assert budget_module.load_budget(budget_module.BUDGET_FILE).total_cap_usd == 25.0


def test_a_missing_budget_file_blocks_all_spending_with_a_clear_message(wired):
    from src.llm.errors import LLMUnavailable

    budget_module.BUDGET_FILE.unlink()

    with pytest.raises(LLMUnavailable, match="budget file .* is missing"):
        factory.get_client()


def test_an_invalid_budget_file_blocks_all_spending_with_a_clear_message(wired):
    from src.llm.errors import LLMUnavailable

    budget_module.BUDGET_FILE.write_text(json.dumps({"total_cap_usd": -5, "purposes": {"x": 1}}), encoding="utf-8")

    with pytest.raises(LLMUnavailable, match="invalid.*total_cap_usd"):
        factory.get_client()
