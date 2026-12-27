import csv
import json
from pathlib import Path

import pytest

from src.llm.judge import JudgeVerdict
from src.tools import grading_eval as ge

EXAMPLE = Path(__file__).resolve().parent.parent / "data" / "grading_eval" / "example_cases.csv"


def rows():
    with EXAMPLE.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


class TruthJudge:
    """A stand-in judge that always agrees with the human label."""

    def __init__(self, truth):
        self.truth = truth
        self.calls = 0

    def judge(self, question, expected, student, variants=()):
        self.calls += 1
        return JudgeVerdict(correct=self.truth[(expected, student)] == "y", reason="stub", cost_usd=0.0003)


def truth_of(all_rows):
    return {(r["expected"], r["student"]): r["human"] for r in all_rows}


def test_without_a_judge_the_report_shows_what_the_free_tiers_miss():
    report = ge.evaluate(rows())

    assert report["rows"] == 60
    assert report["accuracy"] == pytest.approx(52 / 60)
    assert report["false_accepts"] == []
    assert len(report["false_rejects"]) == 8             # 6 need the judge + 2 known gaps
    assert report["judge_calls"] == 0 and report["cost_usd"] == 0.0


def test_with_a_perfect_judge_only_the_known_gaps_remain():
    judge = TruthJudge(truth_of(rows()))

    report = ge.evaluate(rows(), judge=judge)

    assert report["accuracy"] == pytest.approx(58 / 60)
    assert [r["expected"] for r in report["false_rejects"]] == ["Osmosis", "Carbon dioxide"]
    assert report["judge_calls"] == judge.calls == 10
    assert report["cost_usd"] == pytest.approx(10 * 0.0003)


def test_a_false_accept_is_reported_separately_because_it_is_the_harmful_error():
    sample = [{"question": "", "expected": "nitrate", "variants": "", "student": "nitrate", "human": "n"}]

    report = ge.evaluate(sample)

    assert report["false_accepts"] == [{"expected": "nitrate", "student": "nitrate", "method": "normalised", "reason": ""}]
    assert report["accuracy"] == 0.0


def test_uncertain_grades_count_as_not_correct_and_are_listed():
    class Down:
        def judge(self, *a, **k):
            return JudgeVerdict(correct=None, error="budget")

    report = ge.evaluate(rows(), judge=Down())

    assert report["uncertain"] == 10
    assert report["accuracy"] == pytest.approx(52 / 60)


def test_methods_are_broken_down_with_their_own_accuracy():
    report = ge.evaluate(rows(), judge=TruthJudge(truth_of(rows())))

    assert report["by_method"]["llm"] == {"rows": 10, "correct": 10, "accuracy": 1.0}
    assert report["by_method"]["fuzzy"]["rows"] == 3
    assert report["by_method"]["normalised"]["accuracy"] == 1.0


def test_rows_without_a_human_label_are_skipped_and_counted():
    sample = rows()[:3] + [{"question": "", "expected": "x", "variants": "", "student": "y", "human": ""}]

    report = ge.evaluate(sample)

    assert report["rows"] == 3 and report["skipped"] == 1


def test_the_exit_criterion_needs_200_rows_and_95_percent():
    report = ge.evaluate(rows(), judge=TruthJudge(truth_of(rows())))

    assert report["meets_exit_criterion"] is False
    assert any("only 60 labelled" in w for w in report["warnings"])

    many = rows() * 4
    report = ge.evaluate(many, judge=TruthJudge(truth_of(rows())))

    assert report["rows"] == 240
    assert report["accuracy"] == pytest.approx(58 / 60)
    assert report["meets_exit_criterion"] is True


def test_the_confidence_interval_brackets_the_accuracy():
    report = ge.evaluate(rows(), judge=TruthJudge(truth_of(rows())))

    low, high = report["accuracy_ci95"]
    assert low < report["accuracy"] < high <= 1.0


# ----------------------------------------------------------------------- cli

def test_cli_runs_the_free_tiers_and_writes_a_report(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(ge, "OUTPUT_DIR", tmp_path)

    assert ge.main(["--cases", str(EXAMPLE)]) == 0

    out = capsys.readouterr().out
    assert "Accuracy" in out and "False accepts" in out
    assert json.loads((tmp_path / "grading_eval_report.json").read_text("utf-8"))["rows"] == 60


def test_cli_will_not_spend_without_an_explicit_yes(tmp_path, capsys, monkeypatch):
    class FakeClient:
        def estimate(self, **kwargs):
            return 0.0005

    monkeypatch.setattr(ge, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ge, "make_client", lambda: FakeClient())

    assert ge.main(["--cases", str(EXAMPLE), "--use-llm"]) == 2

    out = capsys.readouterr().out
    assert "10 answer(s)" in out and "$0.0050" in out and "--yes" in out
    assert not (tmp_path / "grading_eval_report.json").exists()


def test_cli_refuses_when_the_estimate_exceeds_the_stated_maximum(tmp_path, capsys, monkeypatch):
    class FakeClient:
        def estimate(self, **kwargs):
            return 0.01

    monkeypatch.setattr(ge, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ge, "make_client", lambda: FakeClient())

    assert ge.main(["--cases", str(EXAMPLE), "--use-llm", "--yes", "--max-cost", "0.05"]) == 2
    assert "exceeds --max-cost" in capsys.readouterr().out
