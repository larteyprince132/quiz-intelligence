"""Characterisation tests for the Gemini caller and question generation.

No network access and no API key are needed: the client is faked.
"""

import json

import pytest
from google.genai import errors

from src.ai import quiz_ai


class FakeResponse:
    def __init__(self, text):
        self.text = text


class FakeClient:
    """Replays a scripted list of outcomes (text or Exception)."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []
        self.models = self

    def generate_content(self, model, contents, config=None):
        self.calls.append(model)
        outcome = self.outcomes.pop(0) if self.outcomes else self.outcomes_default
        if isinstance(outcome, Exception):
            raise outcome
        return FakeResponse(outcome)

    outcomes_default = '{"questions": []}'


@pytest.fixture
def sleeps(monkeypatch):
    recorded = []
    monkeypatch.setattr(quiz_ai.time, "sleep", lambda s: recorded.append(s))
    return recorded


def use_client(monkeypatch, client):
    monkeypatch.setattr(quiz_ai, "get_client", lambda: client)
    return client


# ----------------------------------------------------------------- get_client

def test_get_client_requires_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        quiz_ai.get_client()


# ---------------------------------------------------------------- call_gemini

def server_error(code=503):
    return errors.ServerError(code, {"error": {"message": "boom", "status": "UNAVAILABLE"}})


def client_error(code, message="bad"):
    return errors.ClientError(code, {"error": {"message": message, "status": "ERR"}})


def test_call_gemini_returns_parsed_json(monkeypatch, sleeps):
    client = use_client(monkeypatch, FakeClient(['{"questions": [1]}']))

    assert quiz_ai.call_gemini("prompt") == {"questions": [1]}
    assert client.calls == [quiz_ai.FALLBACK_MODELS[0]]


def test_call_gemini_extracts_json_object_from_surrounding_text(monkeypatch, sleeps):
    use_client(monkeypatch, FakeClient(['Sure! {"a": 1} Hope that helps.']))

    assert quiz_ai.call_gemini("prompt") == {"a": 1}


def test_call_gemini_extracts_json_array_from_surrounding_text(monkeypatch, sleeps):
    # Regression: an embedded array used to be mangled by the object regex.
    use_client(monkeypatch, FakeClient(['Here: [{"q": 1}, {"q": 2}] done']))

    assert quiz_ai.call_gemini("prompt") == [{"q": 1}, {"q": 2}]


def test_call_gemini_retries_transient_error_with_backoff(monkeypatch, sleeps):
    client = use_client(
        monkeypatch,
        FakeClient([server_error(503), server_error(503), '{"ok": true}']),
    )

    assert quiz_ai.call_gemini("prompt") == {"ok": True}
    assert sleeps == [1, 2]
    assert len(client.calls) == 3
    assert set(client.calls) == {quiz_ai.FALLBACK_MODELS[0]}


@pytest.mark.parametrize("code", [429, 500, 502, 503, 504])
def test_call_gemini_retries_every_transient_status(monkeypatch, sleeps, code):
    error = client_error(code) if code == 429 else server_error(code)
    client = use_client(monkeypatch, FakeClient([error, '{"ok": 1}']))

    assert quiz_ai.call_gemini("prompt") == {"ok": 1}
    assert len(client.calls) == 2


def test_call_gemini_retries_network_errors(monkeypatch, sleeps):
    client = use_client(
        monkeypatch, FakeClient([ConnectionError("reset"), TimeoutError("slow"), '{"ok": 1}'])
    )

    assert quiz_ai.call_gemini("prompt") == {"ok": 1}
    assert len(client.calls) == 3


def test_call_gemini_falls_back_to_next_model_after_three_failures(monkeypatch, sleeps):
    outcomes = [client_error(429)] * 3 + ['{"ok": 1}']
    client = use_client(monkeypatch, FakeClient(outcomes))

    assert quiz_ai.call_gemini("prompt") == {"ok": 1}
    assert client.calls[:3] == [quiz_ai.FALLBACK_MODELS[0]] * 3
    assert client.calls[3] == quiz_ai.FALLBACK_MODELS[1]


def test_call_gemini_raises_non_retryable_error_immediately(monkeypatch, sleeps):
    client = use_client(monkeypatch, FakeClient([ValueError("API key not valid")]))

    with pytest.raises(ValueError):
        quiz_ai.call_gemini("prompt")

    assert len(client.calls) == 1
    assert sleeps == []


@pytest.mark.parametrize("code", [400, 401, 403, 404])
def test_call_gemini_does_not_retry_client_errors(monkeypatch, sleeps, code):
    client = use_client(monkeypatch, FakeClient([client_error(code)] * 99))

    with pytest.raises(errors.ClientError):
        quiz_ai.call_gemini("prompt")

    assert len(client.calls) == 1


def test_retryability_is_not_decided_by_digits_in_the_message(monkeypatch, sleeps):
    # Regression: "5000" contains "500", which used to make a non-transient
    # error look retryable and burn 15 calls across every fallback model.
    error = client_error(400, "Invalid argument: max 5000 items")
    client = use_client(monkeypatch, FakeClient([error] * 99))

    with pytest.raises(errors.ClientError):
        quiz_ai.call_gemini("prompt")

    assert len(client.calls) == 1

    client = use_client(monkeypatch, FakeClient([Exception("Invalid: 5000 items")] * 99))

    with pytest.raises(Exception, match="5000 items"):
        quiz_ai.call_gemini("prompt")

    assert len(client.calls) == 1


def test_call_gemini_gives_up_after_all_models_fail(monkeypatch, sleeps):
    client = use_client(monkeypatch, FakeClient([server_error(500)] * 99))

    with pytest.raises(RuntimeError, match="All Gemini models failed"):
        quiz_ai.call_gemini("prompt")

    assert len(client.calls) == 3 * len(quiz_ai.FALLBACK_MODELS)


def test_invalid_json_is_retried(monkeypatch, sleeps):
    # Regression: a malformed reply used to abort the whole call.
    client = use_client(monkeypatch, FakeClient(["not json at all", '{"ok": 1}']))

    assert quiz_ai.call_gemini("prompt") == {"ok": 1}
    assert len(client.calls) == 2
    assert sleeps == [1]


def test_empty_response_is_retried(monkeypatch, sleeps):
    client = use_client(monkeypatch, FakeClient(["", '{"ok": 1}']))

    assert quiz_ai.call_gemini("prompt") == {"ok": 1}
    assert len(client.calls) == 2


def test_persistently_invalid_json_ends_with_a_clear_error(monkeypatch, sleeps):
    client = use_client(monkeypatch, FakeClient(["nope"] * 99))

    with pytest.raises(RuntimeError, match="All Gemini models failed.*invalid JSON"):
        quiz_ai.call_gemini("prompt")

    assert len(client.calls) == 3 * len(quiz_ai.FALLBACK_MODELS)


def test_quiz_ai_imports_without_the_gemini_sdk(monkeypatch):
    # The app should start (and the corpus/analytics code should be usable)
    # even if the Gemini SDK is missing or later replaced.
    import importlib
    import sys

    monkeypatch.delitem(sys.modules, "src.ai.quiz_ai", raising=False)
    monkeypatch.setitem(sys.modules, "google", None)
    monkeypatch.setitem(sys.modules, "google.genai", None)

    module = importlib.import_module("src.ai.quiz_ai")

    assert hasattr(module, "Corpus")


# ----------------------------------------------------------- generate_questions

@pytest.fixture
def captured_generation(monkeypatch, tmp_path, sample_corpus):
    prompts = []

    def fake_call(prompt):
        prompts.append(prompt)
        return {"questions": [{"question": "Q?", "answer": "A", "topic": "mechanics"}]}

    monkeypatch.setattr(quiz_ai, "call_gemini", fake_call)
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
    monkeypatch.setattr(
        quiz_ai, "call_gemini",
        lambda prompt: prompts.append(prompt) or {"forecast": []},
    )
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


def test_generate_questions_normalises_question_type_alias(sample_corpus, captured_generation):
    output = quiz_ai.generate_questions(
        sample_corpus, subject="physics", question_type="speed race", count=1
    )

    assert "TARGET QUESTION TYPE:\nspeed_race" in captured_generation[0]
    assert output["question_type"] == "speed_race"
