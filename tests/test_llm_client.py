"""The guarded Claude client, tested against a fake SDK (no network, no spend)."""

import json
from types import SimpleNamespace

import anthropic
import httpx2 as httpx
import pytest

from src.db import state_db
from src.llm import budget as budget_module
from src.llm import client as client_module
from src.llm.client import LLMClient
from src.llm.errors import BudgetExceeded, LLMBadOutput, LLMError, LLMRefusal, LLMUnavailable

HAIKU = "claude-haiku-5-5"

SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["correct", "incorrect"]},
        "reason": {"type": "string"},
    },
    "required": ["verdict", "reason"],
    "additionalProperties": False,
}


def response(text='{"verdict": "correct", "reason": "same fact"}', stop_reason="end_turn",
             input_tokens=300, output_tokens=40, cache_read=0, cache_creation=0, request_id="req_1"):
    return SimpleNamespace(
        id="msg_1",
        _request_id=request_id,
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(
            input_tokens=input_tokens, output_tokens=output_tokens,
            cache_read_input_tokens=cache_read, cache_creation_input_tokens=cache_creation,
        ),
    )


class FakeSDK:
    """Replays scripted outcomes (a response or an exception) and records calls."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes) or [response()]
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]

        if isinstance(outcome, Exception):
            raise outcome

        return outcome


@pytest.fixture
def state(tmp_path):
    conn = state_db.connect(tmp_path / "state.sqlite")
    state_db.create_schema(conn)
    return conn


def budget(**overrides):
    values = dict(total_cap_usd=5.0, purposes={"grading_fallback": 1.0, "generation": 2.0},
                  warn_fraction=0.8, enabled=True)
    values.update(overrides)
    return budget_module.Budget(**values)


def make_client(state, sdk, **overrides):
    guard = budget_module.BudgetGuard(state, overrides.pop("budget", budget()))
    return LLMClient(state, guard, sdk_client=sdk, **overrides)


def ask(client, **overrides):
    options = dict(purpose="grading_fallback", prompt="Is 'a force' right?", schema=SCHEMA, max_tokens=500)
    options.update(overrides)
    return client.complete(**options)


def usage_rows(state):
    return state.execute(
        "SELECT purpose, model, status, input_tokens, output_tokens, cost_usd, request_id, error "
        "FROM llm_usage ORDER BY usage_id"
    ).fetchall()


# --------------------------------------------------------------- the request

def test_the_request_uses_the_model_effort_and_structured_output(state):
    sdk = FakeSDK()

    ask(make_client(state, sdk), system="You are a marker.", max_tokens=500)

    call = sdk.calls[0]
    assert call["model"] == HAIKU
    assert call["max_tokens"] == 500
    assert call["system"] == "You are a marker."
    assert call["messages"] == [{"role": "user", "content": "Is 'a force' right?"}]
    assert call["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}}


def test_the_request_never_sends_parameters_these_models_reject(state):
    sdk = FakeSDK()

    ask(make_client(state, sdk))

    call = sdk.calls[0]
    for forbidden in ("temperature", "top_p", "top_k", "thinking", "tool_choice"):
        assert forbidden not in call
    assert call["messages"][-1]["role"] == "user", "no assistant prefill"


def test_without_a_schema_only_the_effort_is_set_and_text_is_returned(state):
    sdk = FakeSDK(response(text="Paris"))

    result = ask(make_client(state, sdk), schema=None)

    assert sdk.calls[0]["output_config"] == {"effort": "low"}
    assert (result.text, result.data) == ("Paris", None)


def test_the_analysis_alias_selects_the_stronger_model(state):
    sdk = FakeSDK()

    ask(make_client(state, sdk), model="analysis")

    assert sdk.calls[0]["model"] == "claude-sonnet-5-6"


def test_a_cached_system_prompt_is_marked_for_prompt_caching(state):
    sdk = FakeSDK()

    ask(make_client(state, sdk), system="long stable instructions", cache_system=True)

    assert sdk.calls[0]["system"] == [
        {"type": "text", "text": "long stable instructions", "cache_control": {"type": "ephemeral"}}
    ]


# ----------------------------------------------------------- result and usage

def test_the_result_carries_parsed_data_usage_and_exact_cost(state):
    sdk = FakeSDK(response(input_tokens=1000, output_tokens=200, cache_read=500, request_id="req_9"))

    result = ask(make_client(state, sdk))

    assert result.data == {"verdict": "correct", "reason": "same fact"}
    assert (result.input_tokens, result.output_tokens, result.cache_read_tokens) == (1000, 200, 500)
    assert result.cost_usd == pytest.approx((1000 * 0.10 + 500 * 0.01 + 200 * 0.50) / 1_000_000)
    assert result.request_id == "req_9"
    assert result.cached is False


def test_every_call_is_written_to_the_usage_log(state):
    ask(make_client(state, FakeSDK(response(input_tokens=400, output_tokens=60, request_id="req_7"))))

    (row,) = usage_rows(state)
    assert row[:4] == ("grading_fallback", HAIKU, "ok", 400)
    assert row[4] == 60
    assert row[5] == pytest.approx((400 * 0.10 + 60 * 0.50) / 1_000_000)
    assert row[6] == "req_7"


def test_spend_accumulates_and_later_calls_are_refused_when_a_cap_is_near(state):
    sdk = FakeSDK(response(input_tokens=2000, output_tokens=400))
    client = make_client(state, sdk, budget=budget(purposes={"grading_fallback": 0.0008}, total_cap_usd=5.0))

    ask(client, max_tokens=400)                       # ~$0.0004 spent

    with pytest.raises(BudgetExceeded, match="grading_fallback"):
        ask(client, prompt="a different question", max_tokens=1500)

    assert len(sdk.calls) == 1, "the refused call never reached the API"


# --------------------------------------------------------------------- cache

def test_an_identical_request_is_answered_from_the_cache_for_free(state):
    sdk = FakeSDK()
    client = make_client(state, sdk)

    first = ask(client)
    second = ask(client)

    assert len(sdk.calls) == 1
    assert second.cached is True and second.cost_usd == 0.0
    assert second.data == first.data
    assert [r[2] for r in usage_rows(state)] == ["ok", "cache_hit"]
    assert state_db.total_cost(state) == pytest.approx(first.cost_usd)


def test_a_different_prompt_model_schema_or_effort_is_a_cache_miss(state):
    sdk = FakeSDK()
    client = make_client(state, sdk)

    ask(client)
    ask(client, prompt="another prompt")
    ask(client, model="analysis")
    ask(client, effort="medium")
    ask(client, max_tokens=700)

    assert len(sdk.calls) == 5


def test_the_cache_can_be_bypassed(state):
    sdk = FakeSDK()
    client = make_client(state, sdk)

    ask(client, use_cache=False)
    ask(client, use_cache=False)

    assert len(sdk.calls) == 2


def test_the_cache_survives_a_new_client_and_needs_no_credentials(state, monkeypatch):
    ask(make_client(state, FakeSDK()))

    def no_sdk():
        raise AssertionError("the SDK must not be created for a cache hit")

    monkeypatch.setattr(client_module, "make_sdk_client", no_sdk)

    result = ask(make_client(state, None))

    assert result.cached is True


# ------------------------------------------------------------------- refusals

def test_a_refused_call_is_logged_and_never_reaches_the_api(state, monkeypatch):
    monkeypatch.setattr(client_module, "make_sdk_client", lambda: pytest.fail("SDK created"))
    client = make_client(state, None, budget=budget(enabled=False))

    with pytest.raises(BudgetExceeded):
        ask(client)

    (row,) = usage_rows(state)
    assert (row[2], row[5]) == ("refused", 0.0)
    assert "switched off" in row[7]


def test_an_unpriced_model_is_refused_with_a_clear_message(state):
    with pytest.raises(LLMError, match="No price for model"):
        ask(make_client(state, FakeSDK()), model="claude-unknown-9")


def test_estimate_returns_the_worst_case_without_calling_or_logging(state):
    sdk = FakeSDK()
    client = make_client(state, sdk)

    cost = client.estimate(model="bulk", prompt="x" * 3000, system="", max_tokens=1000)

    assert cost >= (1000 * 0.10 + 1000 * 0.50) / 1_000_000
    assert sdk.calls == [] and usage_rows(state) == []


# ----------------------------------------------------------------- SDK errors

def sdk_error(cls, code):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("boom", response=httpx.Response(code, request=request), body=None)


@pytest.mark.parametrize(
    "error, expected",
    [
        (sdk_error(anthropic.AuthenticationError, 401), LLMUnavailable),
        (sdk_error(anthropic.PermissionDeniedError, 403), LLMUnavailable),
        (anthropic.APIConnectionError(request=httpx.Request("POST", "https://x")), LLMUnavailable),
        (sdk_error(anthropic.RateLimitError, 429), LLMError),
        (sdk_error(anthropic.BadRequestError, 400), LLMError),
        (sdk_error(anthropic.InternalServerError, 500), LLMError),
        (TypeError("Could not resolve authentication method. Expected one of api_key"), LLMUnavailable),
    ],
)
def test_sdk_errors_become_llm_errors_are_logged_and_not_cached(state, error, expected):
    sdk = FakeSDK(error)
    client = make_client(state, sdk)

    with pytest.raises(expected):
        ask(client)

    (row,) = usage_rows(state)
    assert (row[2], row[5]) == ("error", 0.0)

    sdk.outcomes = [response()]
    assert ask(client).cached is False, "a failure is never cached"


def test_a_missing_key_message_tells_the_user_what_to_do(state):
    sdk = FakeSDK(TypeError("Could not resolve authentication method."))

    with pytest.raises(LLMUnavailable, match="ANTHROPIC_API_KEY"):
        ask(make_client(state, sdk))


def test_unexpected_exceptions_are_not_swallowed(state):
    with pytest.raises(ZeroDivisionError):
        ask(make_client(state, FakeSDK(ZeroDivisionError())))


# ------------------------------------------------------- bad or refused output

def test_a_safety_refusal_is_reported_and_its_cost_is_still_recorded(state):
    sdk = FakeSDK(response(text="", stop_reason="refusal", output_tokens=5))

    with pytest.raises(LLMRefusal):
        ask(make_client(state, sdk))

    assert usage_rows(state)[0][2:4] == ("refusal", 300)
    assert state_db.total_cost(state) > 0


@pytest.mark.parametrize("stop_reason", ["max_tokens", "schema_enforcement_failed", "pause_turn"])
def test_unusable_stops_raise_and_are_not_cached(state, stop_reason):
    sdk = FakeSDK(response(stop_reason=stop_reason))
    client = make_client(state, sdk)

    with pytest.raises(LLMBadOutput, match=stop_reason):
        ask(client)

    assert usage_rows(state)[0][2] == stop_reason
    assert state_db.total_cost(state) > 0, "tokens were used, so they are counted"


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        '{"verdict": "correct"}',                                   # missing a required key
        '{"verdict": "maybe", "reason": "x"}',                       # outside the enum
        '{"verdict": "correct", "reason": 5}',                       # wrong type
        '{"verdict": "correct", "reason": "x", "extra": 1}',         # additional property
        '["correct"]',                                               # wrong top-level type
    ],
)
def test_output_that_breaks_the_schema_is_rejected_even_though_the_api_promised_it(state, text):
    sdk = FakeSDK(response(text=text))

    with pytest.raises(LLMBadOutput):
        ask(make_client(state, sdk))


# --------------------------------------------------------------- the SDK factory

def test_the_real_sdk_is_created_only_when_needed_and_uses_the_environment_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-real")

    sdk = client_module.make_sdk_client()

    assert isinstance(sdk, anthropic.Anthropic)
    assert sdk.max_retries == 2
