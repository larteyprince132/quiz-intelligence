import json

import pytest

from src import config
from src.db import state_db
from src.llm import budget as budget_module
from src.llm import status


@pytest.fixture
def wired(tmp_path, monkeypatch):
    budget_file = tmp_path / "budget.json"
    budget_file.write_text(json.dumps({
        "total_cap_usd": 25.0, "purposes": {"grading_fallback": 2.0, "generation": 6.0},
    }), encoding="utf-8")
    monkeypatch.setattr(config, "STATE_DB", tmp_path / "state.sqlite")
    monkeypatch.setattr(budget_module, "BUDGET_FILE", budget_file)

    conn = state_db.connect(tmp_path / "state.sqlite")
    state_db.create_schema(conn)
    state_db.log_usage(conn, "anthropic", "claude-haiku-5-5", "grading_fallback",
                       input_tokens=500, output_tokens=60, cost_usd=1.7)
    state_db.log_usage(conn, "anthropic", "claude-haiku-5-5", "grading_fallback", status="cache_hit", cost_usd=0.0)
    state_db.log_usage(conn, "anthropic", "claude-haiku-5-5", "grading_fallback", status="refused", cost_usd=0.0)
    return tmp_path


def test_the_dashboard_shows_the_credit_each_purpose_and_warnings(wired, capsys):
    assert status.main([]) == 0

    out = capsys.readouterr().out
    assert "$25.00" in out and "$1.70" in out and "$23.30" in out
    assert "grading_fallback" in out and "generation" in out
    assert "85%" in out                                   # 1.7 / 2.0 triggers the 80% warning
    assert "cache hits: 1" in out and "refused: 1" in out


def test_the_dashboard_can_print_json(wired, capsys):
    status.main(["--json"])

    data = json.loads(capsys.readouterr().out)
    assert data["total"]["spent"] == pytest.approx(1.7)
    assert data["calls"] == {"ok": 1, "cache_hit": 1, "refused": 1}


def test_the_dashboard_works_before_anything_was_spent(tmp_path, monkeypatch, capsys):
    budget_file = tmp_path / "budget.json"
    budget_file.write_text(json.dumps({"total_cap_usd": 25.0, "purposes": {"generation": 6.0}}), encoding="utf-8")
    monkeypatch.setattr(config, "STATE_DB", tmp_path / "fresh" / "state.sqlite")
    monkeypatch.setattr(budget_module, "BUDGET_FILE", budget_file)

    assert status.main([]) == 0
    assert "$0.00" in capsys.readouterr().out
