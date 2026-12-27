"""Prices, the budget guard and the persistent response cache."""

import json
import sqlite3

import pytest

from src.db import state_db
from src.llm import budget as budget_module
from src.llm import pricing
from src.llm.errors import BudgetExceeded, LLMError

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-6"


# -------------------------------------------------------------------- pricing

def test_cost_uses_per_million_token_prices():
    # Haiku 5.5: $0.10 in / $0.50 out per million tokens (prompts up to 100K tokens)
    assert pricing.estimate_cost(HAIKU, input_tokens=100_000, output_tokens=0) == pytest.approx(0.01)
    assert pricing.estimate_cost(HAIKU, input_tokens=0, output_tokens=1_000_000) == pytest.approx(0.50)
    assert pricing.estimate_cost(SONNET, input_tokens=1000, output_tokens=1000) == pytest.approx(0.012)


def test_cache_reads_are_cheap_and_cache_writes_cost_extra():
    base = pricing.estimate_cost(SONNET, input_tokens=1_000_000, output_tokens=0)

    assert pricing.estimate_cost(SONNET, 0, 0, cache_read_tokens=1_000_000) == pytest.approx(base * 0.1)
    assert pricing.estimate_cost(SONNET, 0, 0, cache_creation_tokens=1_000_000) == pytest.approx(base * 1.25)


def test_haiku_uses_its_higher_rate_beyond_100k_prompt_tokens():
    short = pricing.estimate_cost(HAIKU, input_tokens=100_000, output_tokens=0)
    long = pricing.estimate_cost(HAIKU, input_tokens=100_001, output_tokens=0)

    assert short == pytest.approx(0.01)
    assert long > short * 4.9


def test_an_unpriced_model_is_an_error_not_a_free_call():
    with pytest.raises(pricing.UnknownModel, match="mystery"):
        pricing.estimate_cost("mystery-model", 1, 1)


def test_worst_case_assumes_a_full_output_and_no_caching():
    cost = pricing.worst_case_cost(HAIKU, prompt_chars=3000, max_tokens=1000)

    # >= 1000 input tokens (chars/3) and exactly 1000 output tokens
    assert cost >= pricing.estimate_cost(HAIKU, 1000, 1000)
    assert cost < pricing.estimate_cost(HAIKU, 2000, 1000)


def test_prices_can_be_overridden_from_a_file(tmp_path):
    path = tmp_path / "prices.json"
    path.write_text(json.dumps({"models": {HAIKU: {"input": 1.0, "output": 2.0}}}), encoding="utf-8")

    prices = pricing.load_prices(path)

    assert pricing.estimate_cost(HAIKU, 50_000, 0, prices=prices) == pytest.approx(0.05)
    assert pricing.estimate_cost(SONNET, 1_000_000, 0, prices=prices) == pytest.approx(2.0), "others keep defaults"


def test_the_shipped_defaults_say_when_the_prices_were_checked():
    assert pricing.PRICES_AS_OF
    assert {HAIKU, SONNET} <= set(pricing.PRICES)


# ------------------------------------------------------------------ the guard

@pytest.fixture
def state(tmp_path):
    conn = state_db.connect(tmp_path / "state.sqlite")
    state_db.create_schema(conn)
    return conn


def make_budget(**overrides):
    values = dict(
        total_cap_usd=10.0,
        purposes={"grading_fallback": 2.0, "generation": 6.0},
        warn_fraction=0.8,
        enabled=True,
    )
    values.update(overrides)
    return budget_module.Budget(**values)


def spend(state, purpose, usd):
    state_db.log_usage(state, "anthropic", HAIKU, purpose, cost_usd=usd)


def test_a_call_inside_every_cap_is_allowed(state):
    guard = budget_module.BudgetGuard(state, make_budget())

    guard.check("grading_fallback", 0.01)


def test_a_call_that_would_pass_the_purpose_cap_is_refused(state):
    spend(state, "grading_fallback", 1.995)
    guard = budget_module.BudgetGuard(state, make_budget())

    with pytest.raises(BudgetExceeded, match="grading_fallback"):
        guard.check("grading_fallback", 0.01)

    guard.check("generation", 0.01)    # a different purpose still has room


def test_a_call_that_would_pass_the_total_cap_is_refused_whatever_the_purpose(state):
    spend(state, "generation", 5.0)
    spend(state, "grading_fallback", 1.0)
    guard = budget_module.BudgetGuard(state, make_budget(total_cap_usd=6.05))

    with pytest.raises(BudgetExceeded, match="total"):
        guard.check("generation", 0.10)


def test_the_cap_is_exact_not_approximate(state):
    spend(state, "grading_fallback", 1.9)
    guard = budget_module.BudgetGuard(state, make_budget())

    guard.check("grading_fallback", 0.1)                      # lands exactly on the cap
    with pytest.raises(BudgetExceeded):
        guard.check("grading_fallback", 0.1001)


def test_an_undeclared_purpose_is_refused(state):
    guard = budget_module.BudgetGuard(state, make_budget())

    with pytest.raises(BudgetExceeded, match="no budget.*llm_budget.json"):
        guard.check("something_new", 0.0001)


def test_switching_the_budget_off_stops_every_call(state):
    guard = budget_module.BudgetGuard(state, make_budget(enabled=False))

    with pytest.raises(BudgetExceeded, match="switched off"):
        guard.check("grading_fallback", 0.0)


def test_the_environment_kill_switch_stops_every_call(state, monkeypatch):
    monkeypatch.setenv("QI_LLM_DISABLED", "1")
    guard = budget_module.BudgetGuard(state, make_budget())

    with pytest.raises(BudgetExceeded, match="switched off"):
        guard.check("grading_fallback", 0.0)


def test_budget_errors_are_llm_errors():
    assert issubclass(BudgetExceeded, LLMError)


def test_status_reports_spend_remaining_and_warnings(state):
    spend(state, "grading_fallback", 1.7)       # 85% of its cap
    spend(state, "generation", 1.0)

    status = budget_module.BudgetGuard(state, make_budget()).status()

    assert status["total"] == {"cap": 10.0, "spent": pytest.approx(2.7), "remaining": pytest.approx(7.3)}
    assert status["purposes"]["grading_fallback"]["remaining"] == pytest.approx(0.3)
    assert status["purposes"]["generation"]["spent"] == pytest.approx(1.0)
    assert any("grading_fallback" in w and "85%" in w for w in status["warnings"])
    assert not any("generation" in w for w in status["warnings"])


def test_spend_on_undeclared_purposes_still_counts_towards_the_total(state):
    spend(state, "old_experiment", 4.0)

    status = budget_module.BudgetGuard(state, make_budget()).status()

    assert status["total"]["spent"] == pytest.approx(4.0)
    assert status["undeclared_spend"] == {"old_experiment": pytest.approx(4.0)}


# ---------------------------------------------------------------- budget file

def write_budget(path, **overrides):
    data = {
        "total_cap_usd": 25.0,
        "warn_fraction": 0.8,
        "enabled": True,
        "purposes": {"grading_fallback": 3.0},
    }
    data.update(overrides)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_the_budget_loads_from_a_file(tmp_path):
    budget = budget_module.load_budget(write_budget(tmp_path / "b.json"))

    assert (budget.total_cap_usd, budget.enabled, budget.purposes) == (25.0, True, {"grading_fallback": 3.0})


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"total_cap_usd": -1}, "total_cap_usd"),
        ({"total_cap_usd": "lots"}, "total_cap_usd"),
        ({"purposes": {"x": -0.5}}, "purposes"),
        ({"purposes": {"x": 99.0}}, "exceeds the total"),
        ({"purposes": {}}, "purposes"),
        ({"warn_fraction": 2}, "warn_fraction"),
    ],
)
def test_an_invalid_budget_file_is_rejected_with_a_reason(tmp_path, overrides, message):
    with pytest.raises(ValueError, match=message):
        budget_module.load_budget(write_budget(tmp_path / "b.json", **overrides))


def test_the_shipped_budget_respects_the_25_dollar_credit_and_the_approved_plan():
    budget = budget_module.load_budget(budget_module.BUDGET_FILE)

    assert budget.total_cap_usd == 25.0
    assert sum(budget.purposes.values()) <= 25.0
    # approved roadmap amounts
    assert budget.purposes["generation"] == 6.0
    assert budget.purposes["explanations"] == 3.0
    assert budget.enabled is True


# ------------------------------------------------------------- state db: cache

def test_the_state_database_gains_a_response_cache_without_losing_usage(tmp_path):
    path = tmp_path / "old.sqlite"
    old = sqlite3.connect(path)
    old.executescript(state_db.DDL.split("CREATE TABLE IF NOT EXISTS llm_cache")[0])
    old.execute("PRAGMA user_version = 1")
    old.execute("INSERT INTO llm_usage (created_utc, provider, model, purpose, cost_usd) "
                "VALUES ('2026-01-01T00:00:00Z', 'anthropic', 'm', 'p', 0.25)")
    old.commit()
    old.close()

    conn = state_db.connect(path)
    state_db.create_schema(conn)

    assert conn.execute("PRAGMA user_version").fetchone()[0] == state_db.SCHEMA_VERSION >= 2
    assert state_db.total_cost(conn) == pytest.approx(0.25)
    assert "llm_cache" in {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}


def test_cached_responses_round_trip_and_miss_when_absent(state):
    assert state_db.cache_get(state, "k1") is None

    state_db.cache_put(state, "k1", model=HAIKU, purpose="grading_fallback",
                       response={"verdict": "correct"}, now="2026-01-01T00:00:00Z")

    assert state_db.cache_get(state, "k1") == {"verdict": "correct"}


def test_the_cache_keeps_the_first_answer_for_a_key(state):
    state_db.cache_put(state, "k", HAIKU, "p", {"v": 1})
    state_db.cache_put(state, "k", HAIKU, "p", {"v": 2})

    assert state_db.cache_get(state, "k") == {"v": 1}


# ----------------------------------------------- the "best model" decision (Phase 3)

def test_the_analysis_model_is_the_strongest_one_that_fits_the_narrative_budget():
    from src import config

    assert config.MODELS["analysis"] == "claude-opus-5-6"
    assert config.MODELS["bulk"] == HAIKU, "bulk work and live grading stay on the cheap model"


def test_four_narratives_on_opus_fit_the_narrative_cap_but_fable_would_not():
    narrative_chars, narrative_tokens = 12_000, 3_000        # a generous per-subject narrative call
    cap = budget_module.load_budget(budget_module.BUDGET_FILE).purposes["analysis_narrative"]

    opus = pricing.worst_case_cost("claude-opus-5-6", narrative_chars, narrative_tokens)
    fable = pricing.worst_case_cost("claude-fable-5-2", narrative_chars, narrative_tokens)

    assert 4 * opus <= cap < 4 * fable


def test_the_most_capable_model_is_priced_so_it_can_be_chosen_deliberately():
    assert pricing.PRICES["claude-fable-5-2"] == {"input": 8.00, "output": 40.00}
