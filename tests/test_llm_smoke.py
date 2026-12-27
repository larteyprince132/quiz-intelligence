from types import SimpleNamespace

import pytest

from src.llm import factory
from src.llm import smoke_test
from src.llm.errors import LLMUnavailable


class SmokeClient:
    """Behaves like the real client: caches identical requests, records spend."""

    def __init__(self, fail_with=None, break_cache=False):
        self.seen = {}
        self.calls = 0
        self.fail_with = fail_with
        self.break_cache = break_cache

    def estimate(self, **kwargs):
        return 0.0005

    def complete(self, **kwargs):
        if self.fail_with:
            raise self.fail_with

        key = (kwargs["prompt"], kwargs["purpose"])

        if kwargs.get("use_cache", True) and key in self.seen and not self.break_cache:
            first = self.seen[key]
            return SimpleNamespace(data=first.data, cost_usd=0.0, cached=True, model=first.model,
                                   input_tokens=0, output_tokens=0, request_id=None)

        self.calls += 1
        schema = kwargs["schema"]

        if "verdict" in schema["properties"]:
            data = {"verdict": "correct", "reason": "same process"}
        else:
            data = {"questions": [{"question": "What is a force?", "answer": "A push or a pull",
                                   "solution": "x", "topic": "mechanics", "difficulty": 1, "style_notes": "x"}]}

        result = SimpleNamespace(data=data, cost_usd=0.0004, cached=False, model="claude-haiku-5-5",
                                 input_tokens=300, output_tokens=60, request_id="req_x")
        self.seen[key] = result
        return result


def use(monkeypatch, client):
    monkeypatch.setattr(factory, "get_client", lambda: client)
    return client


def test_it_spends_nothing_without_an_explicit_yes(monkeypatch, capsys):
    client = use(monkeypatch, SmokeClient())

    assert smoke_test.main([]) == 2

    out = capsys.readouterr().out
    assert "--yes" in out and "$" in out
    assert client.calls == 0


def test_a_healthy_run_checks_the_judge_the_cache_and_generation(monkeypatch, capsys):
    client = use(monkeypatch, SmokeClient())

    assert smoke_test.main(["--yes"]) == 0

    out = capsys.readouterr().out
    assert client.calls == 2                       # judge once, generation once; the repeat is a cache hit
    for step in ("answer judge", "cache", "generation"):
        assert step in out.lower()
    assert out.count("PASS") == 3 and "FAIL" not in out
    assert "src.llm.status" in out


def test_a_cache_that_does_not_work_is_reported_as_a_failure(monkeypatch, capsys):
    use(monkeypatch, SmokeClient(break_cache=True))

    assert smoke_test.main(["--yes"]) == 1

    assert "FAIL" in capsys.readouterr().out


def test_missing_credentials_give_one_clear_line_and_a_failing_exit_code(monkeypatch, capsys):
    use(monkeypatch, SmokeClient(fail_with=LLMUnavailable("No Anthropic credentials found. Set ANTHROPIC_API_KEY")))

    assert smoke_test.main(["--yes"]) == 1

    out = capsys.readouterr()
    assert "ANTHROPIC_API_KEY" in out.out + out.err
    assert "Traceback" not in out.out + out.err
