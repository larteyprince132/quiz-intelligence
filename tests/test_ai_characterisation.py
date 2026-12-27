"""Tests for the AI engine's use of Claude: question generation and forecasting.

The model is always faked: no network access, no API key and no spend.
"""

import json
from types import SimpleNamespace

import pytest

from src.ai import quiz_ai
from src.llm import factory
from src.llm.errors import BudgetExceeded


def llm_result(data, cost=0.0007):
    return SimpleNamespace(
        data=data, text=json.dumps(data), model="claude-haiku-5-5", purpose="p",
        cost_usd=cost, request_id="req_1", cached=False,
    )


class StubClient:
    """Stands in for the real LLMClient: records every request."""

    def __init__(self, data=None, error=None):
        self.data = data if data is not None else {"questions": []}
        self.error = error
        self.calls = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)

        if self.error:
            raise self.error

        return llm_result(self.data)


@pytest.fixture
def stub(monkeypatch):
    client = StubClient()
    monkeypatch.setattr(factory, "get_client", lambda: client)
    return client


# ------------------------------------------------------------------- call_llm

def test_call_llm_sends_the_prompt_with_schema_purpose_model_and_limits(stub):
    quiz_ai.call_llm("hello", purpose="generation", schema=quiz_ai.GENERATION_SCHEMA, max_tokens=1234)

    call = stub.calls[0]
    assert call["prompt"] == "hello"
    assert call["purpose"] == "generation"
    assert call["schema"] is quiz_ai.GENERATION_SCHEMA
    assert call["model"] == "bulk"
    assert call["max_tokens"] == 1234
    assert call["effort"] == "low"
    assert call["use_cache"] is False, "generated quizzes must stay varied, so identical prompts are not cached"


def test_call_llm_returns_the_client_result(stub):
    stub.data = {"questions": [{"question": "Q?"}]}

    result = quiz_ai.call_llm("hello", purpose="generation", schema=quiz_ai.GENERATION_SCHEMA)

    assert result.data == {"questions": [{"question": "Q?"}]}
    assert result.cost_usd == pytest.approx(0.0007)


def test_budget_and_other_llm_errors_propagate_to_the_caller(monkeypatch):
    monkeypatch.setattr(factory, "get_client", lambda: StubClient(error=BudgetExceeded("cap reached")))

    with pytest.raises(BudgetExceeded, match="cap reached"):
        quiz_ai.call_llm("hello", purpose="generation", schema=quiz_ai.GENERATION_SCHEMA)


def test_the_corpus_code_loads_without_the_anthropic_sdk(monkeypatch):
    import importlib
    import sys

    monkeypatch.delitem(sys.modules, "src.ai.quiz_ai", raising=False)
    monkeypatch.setitem(sys.modules, "anthropic", None)

    module = importlib.import_module("src.ai.quiz_ai")

    assert hasattr(module, "Corpus")


def test_the_schemas_describe_what_the_app_reads():
    question = quiz_ai.GENERATION_SCHEMA["properties"]["questions"]["items"]

    assert set(question["required"]) == {"question", "answer", "solution", "topic", "difficulty", "style_notes"}
    assert question["properties"]["difficulty"]["type"] == "integer"
    assert question["additionalProperties"] is False

    forecast = quiz_ai.FORECAST_SCHEMA["properties"]["forecast"]["items"]
    assert {"topic", "concept", "likelihood", "reason", "possible_question_direction"} == set(forecast["required"])


def test_nothing_in_the_engine_still_refers_to_gemini():
    import inspect

    source = inspect.getsource(quiz_ai).lower()

    assert "gemini" not in source
    assert "google" not in source


# ----------------------------------------------------------- generate_questions

class PromptList(list):
    """The prompts sent, plus the full keyword arguments of each call."""

    def __init__(self):
        super().__init__()
        self.calls = []


@pytest.fixture
def captured_generation(monkeypatch, tmp_path, sample_corpus):
    prompts = PromptList()

    def fake_call(prompt, **kwargs):
        prompts.append(prompt)
        prompts.calls.append(kwargs)
        return llm_result({"questions": [{"question": "Q?", "answer": "A", "topic": "mechanics"}]})

    monkeypatch.setattr(quiz_ai, "call_llm", fake_call)
    monkeypatch.setattr(quiz_ai, "OUTPUT_DIR", tmp_path / "ai_outputs")
    return prompts


def test_generate_questions_builds_prompt_from_retrieved_examples(
    sample_corpus, captured_generation
):
    output = quiz_ai.generate_questions(
        sample_corpus, subject="physics", question_type="standard", count=3, topic="force"
    )

    prompt = captured_generation[0]
    assert "TARGET SUBJECT:\nphysics" in prompt
    assert "NUMBER OF QUESTIONS:\n3" in prompt
    assert "Newton's first law" in prompt
    assert output["mode"] == "generation"
    assert output["result"]["questions"][0]["question"] == "Q?"
    assert output["historical_examples"], "provenance of examples is returned"


def test_generate_questions_records_example_sources(sample_corpus, captured_generation):
    output = quiz_ai.generate_questions(
        sample_corpus, subject="physics", question_type="standard", count=1
    )

    for example in output["historical_examples"]:
        assert set(example) == {"question", "answer", "source"}


def test_each_generation_gets_its_own_output_file(
    sample_corpus, captured_generation, tmp_path
):
    # Regression: every generation used to overwrite one shared
    # latest_generation.json, so concurrent users lost each other's output.
    first = quiz_ai.generate_questions(sample_corpus, "physics", "standard", 1, topic="force")
    second = quiz_ai.generate_questions(sample_corpus, "biology", "standard", 1, topic="cell")

    assert first["output_path"] != second["output_path"]

    saved = {
        json.loads(open(o["output_path"], encoding="utf-8").read())["subject"]
        for o in (first, second)
    }
    assert saved == {"physics", "biology"}


def test_latest_generation_file_still_points_at_the_newest_output(
    sample_corpus, captured_generation, tmp_path
):
    quiz_ai.generate_questions(sample_corpus, "physics", "standard", 1)
    quiz_ai.generate_questions(sample_corpus, "biology", "standard", 1)

    latest = json.loads((tmp_path / "ai_outputs" / "latest_generation.json").read_text("utf-8"))
    assert latest["subject"] == "biology"
    assert not list((tmp_path / "ai_outputs").glob("*.tmp")), "no temp files left behind"


def test_concurrent_generations_do_not_clobber_each_other(
    sample_corpus, captured_generation, tmp_path
):
    from concurrent.futures import ThreadPoolExecutor

    subjects = ["physics", "mathematics", "biology", "chemistry"] * 3

    with ThreadPoolExecutor(max_workers=6) as pool:
        outputs = list(pool.map(
            lambda subject: quiz_ai.generate_questions(sample_corpus, subject, "standard", 1),
            subjects,
        ))

    paths = {o["output_path"] for o in outputs}
    assert len(paths) == len(subjects)
    for output in outputs:
        saved = json.loads(open(output["output_path"], encoding="utf-8").read())
        assert saved["subject"] == output["subject"]
    json.loads((tmp_path / "ai_outputs" / "latest_generation.json").read_text("utf-8"))


# --------------------------------------------------------------------- forecast

def test_forecast_prompt_uses_pattern_profile_and_recent_examples(
    monkeypatch, tmp_path, sample_corpus
):
    prompts = []
    kwargs_seen = []

    def fake_call(prompt, **kwargs):
        prompts.append(prompt)
        kwargs_seen.append(kwargs)
        return llm_result({"forecast": []})

    monkeypatch.setattr(quiz_ai, "call_llm", fake_call)
    monkeypatch.setattr(quiz_ai, "OUTPUT_DIR", tmp_path / "ai_outputs")

    output = quiz_ai.forecast(sample_corpus, subject="physics", count=4)

    prompt = prompts[0]
    assert "Subject:\nphysics" in prompt
    assert "Return exactly 4 forecast candidates." in prompt
    assert "mechanics" in prompt
    # Newest example for the top topic is listed (year 2020 before 2019).
    assert prompt.index("Calculate the acceleration") < prompt.index("State Newton's first law")
    assert output["mode"] == "forecast"
    assert [row["topic"] for row in output["pattern_profile"]][0] == "mechanics"
    assert (tmp_path / "ai_outputs" / "latest_forecast.json").exists()
    assert output["output_path"].startswith(str(tmp_path / "ai_outputs" / "forecast_"))
    assert kwargs_seen[0]["purpose"] == "analysis_narrative"
    assert kwargs_seen[0]["schema"] is quiz_ai.FORECAST_SCHEMA


def test_generate_questions_normalises_question_type_alias(sample_corpus, captured_generation):
    output = quiz_ai.generate_questions(
        sample_corpus, subject="physics", question_type="speed race", count=1
    )

    assert "TARGET QUESTION TYPE:\nspeed_race" in captured_generation[0]
    assert output["question_type"] == "speed_race"


# ------------------------------------------------- budget purposes and metadata

def test_live_quizzes_use_the_small_live_generation_budget_by_default(sample_corpus, captured_generation):
    quiz_ai.generate_questions(sample_corpus, "physics", "standard", 5)

    call = captured_generation.calls[0]
    assert call["purpose"] == "live_generation"
    assert call["model"] == "bulk"
    assert call["schema"] is quiz_ai.GENERATION_SCHEMA


def test_pool_building_can_use_the_generation_budget_and_the_stronger_model(sample_corpus, captured_generation):
    quiz_ai.generate_questions(sample_corpus, "physics", "standard", 5, purpose="generation", model="analysis")

    call = captured_generation.calls[0]
    assert (call["purpose"], call["model"]) == ("generation", "analysis")


@pytest.mark.parametrize("count, expected", [(1, 1400), (5, 3000), (20, 8000), (100, 8000)])
def test_the_output_limit_grows_with_the_number_of_questions_but_is_capped(
    sample_corpus, captured_generation, count, expected
):
    quiz_ai.generate_questions(sample_corpus, "physics", "standard", count)

    assert captured_generation.calls[0]["max_tokens"] == expected


def test_the_saved_output_records_what_the_model_call_cost(sample_corpus, captured_generation):
    output = quiz_ai.generate_questions(sample_corpus, "physics", "standard", 2)

    assert output["llm"] == {
        "purpose": "live_generation", "model": "claude-haiku-5-5",
        "cost_usd": pytest.approx(0.0007), "request_id": "req_1", "cached": False,
    }
    saved = json.loads(open(output["output_path"], encoding="utf-8").read())
    assert saved["llm"]["cost_usd"] == pytest.approx(0.0007)


def test_the_prompt_no_longer_asks_for_hand_written_json(sample_corpus, captured_generation):
    # The JSON shape is enforced by the schema, not described in the prompt.
    quiz_ai.generate_questions(sample_corpus, "physics", "standard", 2)

    assert "Return ONLY valid JSON" not in captured_generation[0]
    assert "difficulty" in captured_generation[0]


def test_the_command_line_builds_pools_on_the_generation_budget(monkeypatch, sample_corpus, tmp_path, captured_generation):
    monkeypatch.setattr(quiz_ai, "Corpus", lambda: sample_corpus)

    quiz_ai.main(["generate", "--subject", "physics", "--count", "2"])

    assert captured_generation.calls[0]["purpose"] == "generation"


def test_the_command_line_reports_llm_problems_in_one_line_with_a_failing_exit_code(
    monkeypatch, sample_corpus, tmp_path, capsys
):
    monkeypatch.setattr(quiz_ai, "Corpus", lambda: sample_corpus)
    monkeypatch.setattr(quiz_ai, "OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(factory, "get_client", lambda: StubClient(error=BudgetExceeded("the 'generation' cap is used up")))

    code = quiz_ai.main(["generate", "--subject", "physics", "--count", "2"])

    captured = capsys.readouterr()
    assert code == 1
    assert "the 'generation' cap is used up" in captured.err
    assert "Traceback" not in captured.err
