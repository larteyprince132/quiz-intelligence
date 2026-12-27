"""Assign each question a topic from the taxonomy, and say how.

Every label records its ``method``, in priority order:

  seed        you labelled it (``data/taxonomy/seeds.csv``: question_id,topic)
  weak        one topic has a single clear keyword winner
  classifier  a TF-IDF classifier trained on the seed + weak labels, only when
              it is confident enough
  unknown     none of the above (it is NOT guessed)

(``no_subject`` / ``no_taxonomy_for_subject`` mean the question's subject is
missing or not in the taxonomy.)

The taxonomy is a DRAFT until you approve it; labels carry its version and
status. The corpus is never modified. Writes ``question_topics.jsonl`` and a
report with method counts and a cross-validated evaluation.

    python -m src.analysis.classify_topics
    python -m src.analysis.classify_topics --taxonomy data/taxonomy/my_approved.json
"""

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Allow launching this file directly (python path/to/script.py) as well as
# with `python -m`: make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import config  # noqa: E402
from src.analysis.taxonomy import load_taxonomy  # noqa: E402
from src.analysis.topic_classifier import TfidfCentroidClassifier, cross_validate  # noqa: E402

INPUT = config.CORPUS_PATH
RESOLVED_INPUT = config.PROCESSED_DIR / "question_records_v3_resolved.jsonl"
TAXONOMY_FILE = config.DATA_DIR / "taxonomy" / "nsmq_taxonomy.draft.json"
SEEDS_FILE = config.DATA_DIR / "taxonomy" / "seeds.csv"
OUTPUT = config.PROCESSED_DIR / "question_topics.jsonl"
REPORT_FILE = config.PROCESSED_DIR / "topic_classification_report.json"

SEED_WEIGHT = 3
MIN_EVALUATION_EXAMPLES = 10
EVALUATION_NOTE = (
    "Accuracy here is agreement with the keyword rules and your seed labels, "
    "not correctness against the syllabus. Label a sample of questions by hand "
    "(seeds.csv) to measure real accuracy."
)


def load_records():
    path = RESOLVED_INPUT if RESOLVED_INPUT.exists() else INPUT

    with path.open("r", encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()], path


def load_seeds(path):
    path = Path(path)

    if not path.exists():
        return []

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return [
            (row.get("question_id", "").strip(), row.get("topic", "").strip())
            for row in csv.DictReader(file)
            if (row.get("question_id") or "").strip()
        ]


def text_of(record):
    return f"{record.get('question_text') or ''} {record.get('answer') or ''}"


def subject_of(record):
    subject = (record.get("metadata") or {}).get("subject")

    return str(subject).lower() if subject else None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--taxonomy", help="taxonomy JSON (default: the draft)")
    args = parser.parse_args(argv)

    taxonomy = load_taxonomy(args.taxonomy or TAXONOMY_FILE)
    records, source = load_records()

    by_id = {r.get("question_id"): r for r in records}

    # ---- manual seeds
    seeds = {}
    ignored = []

    for question_id, topic in load_seeds(SEEDS_FILE):
        record = by_id.get(question_id)

        if record is None:
            ignored.append({"question_id": question_id, "reason": "question_id not in corpus"})
            continue

        subject = subject_of(record)

        if subject not in taxonomy.subjects or topic not in taxonomy.topics(subject):
            ignored.append({
                "question_id": question_id,
                "reason": f"unknown topic '{topic}' for {subject}",
            })
            continue

        seeds[question_id] = topic

    # ---- seed + weak labels, per subject
    labels = {}       # question_id -> (topic, method, confidence)
    training = defaultdict(lambda: ([], []))

    for record in records:
        question_id = record.get("question_id")
        subject = subject_of(record)

        if subject is None:
            labels[question_id] = ("unknown", "no_subject", None)
            continue

        if subject not in taxonomy.subjects:
            labels[question_id] = ("unknown", "no_taxonomy_for_subject", None)
            continue

        texts, topics = training[subject]

        if question_id in seeds:
            labels[question_id] = (seeds[question_id], "seed", 1.0)

            for _ in range(SEED_WEIGHT):
                texts.append(text_of(record))
                topics.append(seeds[question_id])

            continue

        scores = taxonomy.weak_scores(text_of(record), subject)
        topic = taxonomy.weak_label(text_of(record), subject)

        if topic:
            labels[question_id] = (topic, "weak", round(scores[topic] / sum(scores.values()), 4))
            texts.append(text_of(record))
            topics.append(topic)

    # ---- classifier for what is still unlabelled; cross-validated evaluation
    evaluation = {}

    for subject, (texts, topics) in sorted(training.items()):
        classifier = None

        if len(set(topics)) >= 2:
            classifier = TfidfCentroidClassifier().fit(texts, topics)

            if len(texts) >= MIN_EVALUATION_EXAMPLES:
                evaluation[subject] = dict(
                    cross_validate(texts, topics, folds=5, seed=1),
                    labelled_examples=len(texts),
                )

        for record in records:
            question_id = record.get("question_id")

            if question_id in labels or subject_of(record) != subject:
                continue

            if classifier is None:
                labels[question_id] = ("unknown", "unknown", None)
                continue

            topic, confidence, _ = classifier.predict(text_of(record))

            labels[question_id] = (
                (topic, "classifier", confidence) if topic else ("unknown", "unknown", None)
            )

    evaluation["note"] = EVALUATION_NOTE

    # ---- write
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    by_method = Counter()
    by_subject = defaultdict(Counter)
    topic_counts = defaultdict(Counter)

    with OUTPUT.open("w", encoding="utf-8") as file:
        for record in records:
            question_id = record.get("question_id")
            topic, method, confidence = labels.get(question_id, ("unknown", "unknown", None))
            subject = subject_of(record)

            by_method[method] += 1
            by_subject[subject or "none"][method] += 1
            topic_counts[subject or "none"][topic] += 1

            file.write(json.dumps({
                "question_id": question_id,
                "subject": subject,
                "topic": topic,
                "method": method,
                "confidence": confidence,
                "taxonomy_version": taxonomy.version,
                "taxonomy_status": taxonomy.status,
            }, ensure_ascii=False) + "\n")

    warnings = []

    if not taxonomy.is_approved:
        warnings.append(
            f"The taxonomy is not approved (status: {taxonomy.status}); "
            "topic labels are provisional."
        )

    if ignored:
        warnings.append(f"{len(ignored)} seed row(s) were ignored (see seeds.ignored).")

    total = len(records)

    report = {
        "input": str(source),
        "records": total,
        "by_method": dict(sorted(by_method.items())),
        "unknown_rate": round(by_method["unknown"] / total, 4) if total else None,
        "by_subject": {s: dict(sorted(c.items())) for s, c in sorted(by_subject.items())},
        "topic_counts": {
            s: dict(sorted(c.items(), key=lambda item: (-item[1], item[0])))
            for s, c in sorted(topic_counts.items())
        },
        "taxonomy": {
            "version": taxonomy.version,
            "status": taxonomy.status,
            "approved": taxonomy.is_approved,
        },
        "seeds": {"used": len(seeds), "ignored": ignored},
        "evaluation": evaluation,
        "warnings": warnings,
    }

    REPORT_FILE.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 70)
    print("TOPIC LABELLING")
    print("=" * 70)
    print(f"Records: {total}   taxonomy: {taxonomy.version} ({taxonomy.status})")

    for method, count in sorted(by_method.items()):
        print(f"  {method:<26} {count:>7}")

    for warning in warnings:
        print(f"\nWARNING: {warning}")

    print(f"\nLabels: {OUTPUT}")
    print(f"Report: {REPORT_FILE}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
