"""Build the topic-priority report and print a summary.

    python -m src.db.corpus_db                     # first: build the corpus database
    python -m src.analytics.priorities             # then: data/processed/analytics/topic_priorities.json

The report holds, per subject: the ranked topics for the next season (expected
share of the paper with an 80% interval, how often a paper contains the topic,
trend, history), the real past questions behind the top topics, and the style of
the questions; plus the backtest that scores the whole method, the quality of the
data it was built on, and a plain-words list of its limits. It never contains a
prediction of an exact question.
"""

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

# Allow launching this file directly (python path/to/script.py) as well as
# with `python -m`: make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import config  # noqa: E402
from src.analytics import backtest as backtest_module  # noqa: E402
from src.analytics import evidence, forecast, observations, series, style  # noqa: E402

OUTPUT_DIR = config.PROCESSED_DIR / "analytics"
REPORT_NAME = "topic_priorities.json"

INTERVAL = 0.8


def _taxonomy(db_path):
    conn = sqlite3.connect(db_path)

    try:
        meta = dict(conn.execute(
            "SELECT key, value FROM meta WHERE key IN ('taxonomy_version', 'taxonomy_status')"
        ).fetchall())

    finally:
        conn.close()

    if "taxonomy_status" not in meta:
        return None

    return {"version": meta.get("taxonomy_version"), "status": meta["taxonomy_status"]}


def _evidence_rows(db_path, subject, topic, per_year, methods):
    found = evidence.topic_evidence(db_path, subject, topic, per_year=per_year, methods=methods)

    return [
        {"year": year, "total": found["totals"][year], "examples": found["by_year"][year]}
        for year in sorted(found["by_year"], reverse=True)
    ]


def _limits(subjects, quality, taxonomy, methods, result):
    if not subjects:
        return ["No usable observations: nothing could be forecast. Check the corpus database and the topic labels."]

    counts = [len(entry["seasons"]) for entry in subjects.values()]

    if min(counts) == max(counts):
        seasons = f"{min(counts)} season{'s' if min(counts) != 1 else ''}"
    else:
        seasons = f"{min(counts)} to {max(counts)} seasons"

    limits = [
        f"Each subject has only {seasons} of data: intervals are wide "
        "and one unusual season moves the forecast.",
    ]

    if quality["used_share"] is not None:
        limits.append(
            f"{quality['used_share']:.0%} of question appearances were usable; the rest have no year, "
            "no topic or an unknown topic."
        )

    if taxonomy is None:
        limits.append("No taxonomy status is recorded in the database: treat topic labels as provisional.")
    elif not taxonomy["status"].strip().lower().startswith("approved"):
        limits.append(
            f"The topic taxonomy is a draft ({taxonomy['status']}): topic names and boundaries may change."
        )

    limits.append(
        "Labels from the topic classifier are included." if "classifier" in methods
        else "Labels from the topic classifier are excluded: only seed and keyword labels are used."
    )

    if result["beats_baselines"] is False:
        limits.append(
            "The backtest shows the forecast does not beat simple baselines: use it as a guide only."
        )

    limits.append(
        "This is a statistical forecast of how much of a paper each topic is likely to take, "
        "never a prediction of exact questions."
    )

    return limits


def build_report(
    db_path,
    methods=observations.DEFAULT_METHODS,
    half_life=forecast.DEFAULT_HALF_LIFE,
    k=backtest_module.DEFAULT_K,
    target_year=None,
    evidence_topics=5,
    evidence_per_year=2,
    now=None,
):
    loaded = observations.load_observations(db_path, methods=methods)
    all_series = series.build_series(loaded.rows)
    styles = style.style_profile(db_path)
    taxonomy = _taxonomy(db_path)

    subjects = {}

    for subject, subject_series in all_series.items():
        rows = forecast.topic_priorities(subject_series, target_year=target_year, half_life=half_life)

        forecastable = bool(rows) and rows[0]["status"] == "ok"

        subjects[subject] = {
            "seasons": subject_series.years,
            "labelled_questions": sum(subject_series.totals.values()),
            "papers_per_season": subject_series.papers,
            "target_year": rows[0]["target_year"] if rows else None,
            "forecastable": forecastable,
            "priorities": rows,
            "evidence": {
                row["topic"]: _evidence_rows(db_path, subject, row["topic"], evidence_per_year, methods)
                for row in rows[:evidence_topics]
            } if forecastable else {},
            "style": styles.get(subject, {}),
        }

    result = backtest_module.backtest(all_series, k=k, half_life=half_life)
    result["half_life_sensitivity"] = backtest_module.half_life_sensitivity(all_series, k=k)

    return {
        "generated_utc": now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "input": str(db_path),
        "settings": {
            "methods": list(methods), "half_life": half_life, "k": k,
            "interval": INTERVAL, "min_seasons": forecast.MIN_SEASONS,
        },
        "taxonomy": taxonomy,
        "data_quality": loaded.quality,
        "subjects": subjects,
        "backtest": result,
        "limits": _limits(subjects, loaded.quality, taxonomy, methods, result),
        "narrative": None,
    }


def _print_summary(report, top):
    print("=" * 70)
    print("TOPIC PRIORITIES")
    print("=" * 70)

    quality = report["data_quality"]

    print(f"Appearances: {quality['appearances_total']}   usable: {quality['used']}   excluded: {quality['excluded']}")

    for subject, entry in report["subjects"].items():
        print(f"\n{subject.upper()}  seasons {entry['seasons'][0]}-{entry['seasons'][-1]} "
              f"({len(entry['seasons'])})  forecast for {entry['target_year']}")

        if not entry["forecastable"]:
            print("  not enough seasons to forecast")
            continue

        for row in entry["priorities"][:top]:
            print(f"  {row['topic']:<26}{row['expected_share']:>7.1%}  "
                  f"({row['share_low']:.1%} - {row['share_high']:.1%})  {row['trend']}")

    print("\nBACKTEST")
    print(report["backtest"]["verdict"])

    if report["backtest"]["overall"]:
        print("\nHalf-life sensitivity (seasons): average error / interval coverage")

        for row in report["backtest"]["half_life_sensitivity"]:
            print(f"  {row['half_life']:>4}  {row['mae'] * 100:.1f} points  {row['interval_coverage']:.0%}")

    print("\nLIMITS")

    for limit in report["limits"]:
        print(f"  - {limit}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--db", default=str(config.CORPUS_DB), help="the corpus database")
    parser.add_argument("--out-dir", default=str(OUTPUT_DIR))
    parser.add_argument("--include-classifier", action="store_true", help="also use classifier topic labels")
    parser.add_argument("--half-life", type=float, default=forecast.DEFAULT_HALF_LIFE, help="seasons")
    parser.add_argument("--target-year", type=int, help="season to forecast (default: the one after the last)")
    parser.add_argument("--evidence-topics", type=int, default=5, help="topics per subject to attach real questions to")
    parser.add_argument("--top", type=int, default=5, help="topics per subject to print")
    args = parser.parse_args(argv)

    methods = observations.DEFAULT_METHODS + (("classifier",) if args.include_classifier else ())

    try:
        report = build_report(
            args.db, methods=methods, half_life=args.half_life, target_year=args.target_year,
            evidence_topics=args.evidence_topics,
        )

    except FileNotFoundError as error:
        print(error)
        return 2

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / REPORT_NAME).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    _print_summary(report, args.top)

    print(f"\nReport: {out_dir / REPORT_NAME}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
