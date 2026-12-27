"""Measure the answer grader against YOUR labelled answers.

The Phase 2 target is: at least 95% agreement with a person on 200 labelled
answers, with most of the work done by the free tiers. Provide a CSV with the
columns ``expected, student, human`` (``human`` is y if the student's answer
should be marked correct, n if not) and optionally ``question`` and
``variants`` (alternatives separated by ``;``). ``data/grading_eval/example_cases.csv``
is a small hand-written example of the format (it is NOT an independent test).

    python -m src.tools.grading_eval --cases my_200_answers.csv            # free tiers only
    python -m src.tools.grading_eval --cases my_200_answers.csv --use-llm  # shows the cost
    python -m src.tools.grading_eval --cases ... --use-llm --yes --max-cost 0.25

A false ACCEPT (the grader marks correct what a person marks wrong) is the
harmful error and is listed separately. Nothing is spent without --yes, and
the budget guard still applies.
"""

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

# Allow launching this file directly (python path/to/script.py) as well as
# with `python -m`: make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import config  # noqa: E402
from src.grading import grade_answer  # noqa: E402
from src.llm import judge as judge_module  # noqa: E402
from src.tools.audit_corpus import wilson_interval  # noqa: E402

OUTPUT_DIR = config.PROCESSED_DIR / "audit"

TARGET_ROWS = 200
TARGET_ACCURACY = 0.95
LONGEST_JUDGED_PROMPT_CHARS = 1500


def make_client():
    from src.llm import factory

    return factory.get_client()


def _variants(row):
    return [v.strip() for v in (row.get("variants") or "").split(";") if v.strip()]


def evaluate(rows, judge=None):
    """Grade every labelled row and compare with the human label."""

    graded = []
    skipped = 0

    for row in rows:
        human = (row.get("human") or "").strip().lower()

        if human not in ("y", "n"):
            skipped += 1
            continue

        grade = grade_answer(
            row["student"], row["expected"], _variants(row),
            question=row.get("question") or None, judge=judge,
        )

        graded.append((row, human == "y", grade))

    total = len(graded)
    agreeing = sum(1 for _, truth, grade in graded if (grade.verdict == "correct") == truth)

    def describe(row, grade):
        return {
            "expected": row["expected"], "student": row["student"],
            "method": grade.method, "reason": grade.reason,
        }

    by_method = defaultdict(lambda: {"rows": 0, "correct": 0})

    for _, truth, grade in graded:
        entry = by_method[grade.method]
        entry["rows"] += 1
        entry["correct"] += (grade.verdict == "correct") == truth

    low, high = wilson_interval(agreeing, total)

    accuracy = agreeing / total if total else None

    warnings = []

    if total < TARGET_ROWS:
        warnings.append(
            f"Sample too small: only {total} labelled answers (target {TARGET_ROWS}); "
            "treat the accuracy as a rough guide."
        )

    return {
        "rows": total,
        "skipped": skipped,
        "correct": agreeing,
        "accuracy": accuracy,
        "accuracy_ci95": [low, high],
        "false_accepts": [describe(r, g) for r, truth, g in graded if g.verdict == "correct" and not truth],
        "false_rejects": [describe(r, g) for r, truth, g in graded if g.verdict != "correct" and truth],
        "uncertain": sum(1 for _, _, g in graded if g.verdict == "uncertain"),
        "by_method": {
            method: {**entry, "accuracy": round(entry["correct"] / entry["rows"], 4)}
            for method, entry in sorted(by_method.items())
        },
        "judge_calls": sum(1 for _, _, g in graded if g.method in ("llm", "llm_unavailable")),
        "cost_usd": sum(g.cost_usd for _, _, g in graded),
        "meets_exit_criterion": bool(total >= TARGET_ROWS and accuracy is not None and accuracy >= TARGET_ACCURACY),
        "warnings": warnings,
    }


class _CountingJudge:
    """Counts which rows WOULD reach the judge, without calling anything."""

    def judge(self, *args, **kwargs):
        return judge_module.JudgeVerdict(correct=None, error="dry run")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--cases", required=True, help="CSV of labelled answers")
    parser.add_argument("--use-llm", action="store_true", help="let the judge decide ambiguous answers")
    parser.add_argument("--yes", action="store_true", help="confirm that --use-llm may spend money")
    parser.add_argument("--max-cost", type=float, default=0.50, help="refuse if the worst case exceeds this (USD)")
    args = parser.parse_args(argv)

    with Path(args.cases).open("r", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))

    judge = None

    if args.use_llm:
        client = make_client()

        would_ask = evaluate(rows, judge=_CountingJudge())["judge_calls"]

        per_call = client.estimate(
            model="bulk", prompt="x" * LONGEST_JUDGED_PROMPT_CHARS, system=judge_module.SYSTEM,
            max_tokens=judge_module.MAX_TOKENS, schema=judge_module.SCHEMA,
        )

        worst = would_ask * per_call

        print(f"{would_ask} answer(s) would be sent to the judge; worst case ${worst:.4f} (repeats are free).")

        if worst > args.max_cost:
            print(f"That exceeds --max-cost ${args.max_cost:.2f}: nothing was sent.")
            return 2

        if not args.yes:
            print(f"Re-run with --yes to spend up to ${worst:.4f}.")
            return 2

        judge = judge_module.LLMJudge(client)

    report = evaluate(rows, judge=judge)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "grading_eval_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    low, high = report["accuracy_ci95"]

    print("=" * 70)
    print("GRADING EVALUATION")
    print("=" * 70)

    if report["rows"]:
        print(f"Rows: {report['rows']}  (skipped without a label: {report['skipped']})")
        print(f"Accuracy: {report['accuracy']:.1%}   95% CI {low:.1%} - {high:.1%}   target {TARGET_ACCURACY:.0%}")
        print(f"False accepts (marked right, person says wrong): {len(report['false_accepts'])}")
        print(f"False rejects (marked wrong, person says right): {len(report['false_rejects'])}")
        print(f"Uncertain (judge unavailable): {report['uncertain']}")
        print(f"Judge calls: {report['judge_calls']}   cost: ${report['cost_usd']:.4f}")

        for method, entry in report["by_method"].items():
            print(f"  {method:<20} {entry['correct']:>4}/{entry['rows']:<4} agree  {entry['accuracy']:.1%}")

        print(f"\nExit criterion (>= {TARGET_ROWS} rows, >= {TARGET_ACCURACY:.0%}): "
              f"{'MET' if report['meets_exit_criterion'] else 'not met'}")
    else:
        print("No labelled rows found.")

    for warning in report["warnings"]:
        print(f"WARNING: {warning}")

    print(f"\nReport: {OUTPUT_DIR / 'grading_eval_report.json'}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
