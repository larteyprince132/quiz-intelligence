import csv
import json

import pytest

from src.analysis import classify_topics as ct
from tests.helpers import make_record

TAXONOMY = {
    "version": "t1",
    "status": "DRAFT - not approved",
    "subjects": {
        "physics": {"topics": {
            "mechanics": {"label": "Mechanics", "keywords": ["force", "momentum", "velocity", "acceleration"]},
            "optics": {"label": "Optics", "keywords": ["lens", "mirror", "focal length", "refraction"]},
        }},
    },
}

QUESTIONS = (
    [(f"State the relation between force and acceleration, case {i}.", "mechanics") for i in range(8)]
    + [(f"A lens of focal length {i} cm forms an image.", "optics") for i in range(8)]
)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    records = [make_record(text, "answer", subject="physics", question_id=f"p{i:02d}")
               for i, (text, _) in enumerate(QUESTIONS)]
    # a question the keyword rules cannot place but whose wording matches mechanics
    records.append(make_record("What happens to a body when an unbalanced push is applied?", "moves",
                               subject="physics", question_id="hard1"))
    # no keyword, but its wording resembles the (weakly labelled) mechanics questions
    records.append(make_record("State the relation between mass and weight, case 99.", "w = mg",
                               subject="physics", question_id="clf1"))
    records.append(make_record("Name the capital of France in this quiz.", "Paris",
                               subject="physics", question_id="nothing"))
    records.append(make_record("State the force on a charge in a field.", "qE",
                               subject="geography", question_id="othersubject"))
    records.append(make_record("State the force on a body.", "ma", subject=None, question_id="nosubject"))

    corpus = tmp_path / "v3.jsonl"
    corpus.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    taxonomy = tmp_path / "taxonomy.json"
    taxonomy.write_text(json.dumps(TAXONOMY), encoding="utf-8")

    monkeypatch.setattr(ct, "INPUT", corpus)
    monkeypatch.setattr(ct, "RESOLVED_INPUT", tmp_path / "none.jsonl")
    monkeypatch.setattr(ct, "TAXONOMY_FILE", taxonomy)
    monkeypatch.setattr(ct, "SEEDS_FILE", tmp_path / "seeds.csv")
    monkeypatch.setattr(ct, "OUTPUT", tmp_path / "topics.jsonl")
    monkeypatch.setattr(ct, "REPORT_FILE", tmp_path / "report.json")
    return tmp_path


def read_topics(workspace):
    lines = (workspace / "topics.jsonl").read_text("utf-8").splitlines()
    return {row["question_id"]: row for row in map(json.loads, lines)}


def test_every_record_gets_a_topic_a_method_and_the_taxonomy_version(workspace):
    assert ct.main([]) == 0

    topics = read_topics(workspace)
    assert len(topics) == len(QUESTIONS) + 5
    assert topics["p00"]["topic"] == "mechanics" and topics["p00"]["method"] == "weak"
    assert topics["p08"]["topic"] == "optics" and topics["p08"]["method"] == "weak"
    assert topics["p00"]["taxonomy_version"] == "t1"
    assert topics["p00"]["taxonomy_status"].lower().startswith("draft")


def test_questions_that_cannot_be_placed_stay_unknown_and_say_why(workspace):
    ct.main([])
    topics = read_topics(workspace)

    assert (topics["nothing"]["topic"], topics["nothing"]["method"]) == ("unknown", "unknown")
    assert (topics["othersubject"]["topic"], topics["othersubject"]["method"]) == ("unknown", "no_taxonomy_for_subject")
    assert (topics["nosubject"]["topic"], topics["nosubject"]["method"]) == ("unknown", "no_subject")


def test_manual_seeds_override_everything_and_are_marked(workspace):
    with (workspace / "seeds.csv").open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows([
            ["question_id", "topic"],
            ["p00", "optics"],          # deliberately contradicts the keyword rule
            ["hard1", "mechanics"],
            ["p01", "not_a_topic"],     # invalid: ignored and reported
        ])

    ct.main([])
    topics = read_topics(workspace)

    assert (topics["p00"]["topic"], topics["p00"]["method"], topics["p00"]["confidence"]) == ("optics", "seed", 1.0)
    assert topics["hard1"]["topic"] == "mechanics"
    assert topics["p01"]["method"] == "weak"

    report = json.loads((workspace / "report.json").read_text("utf-8"))
    assert report["seeds"]["used"] == 2
    assert report["seeds"]["ignored"] == [{"question_id": "p01", "reason": "unknown topic 'not_a_topic' for physics"}]


def test_the_classifier_places_questions_the_keywords_missed_and_reports_confidence(workspace):
    ct.main([])

    row = read_topics(workspace)["clf1"]

    assert (row["topic"], row["method"]) == ("mechanics", "classifier")
    assert 0 < row["confidence"] <= 1


def test_the_report_counts_methods_warns_about_a_draft_and_evaluates(workspace):
    ct.main([])
    report = json.loads((workspace / "report.json").read_text("utf-8"))

    assert report["records"] == len(QUESTIONS) + 5
    assert report["by_method"]["weak"] == len(QUESTIONS)
    assert report["by_method"]["classifier"] == 1
    assert report["by_method"]["unknown"] == 2          # "nothing" and "hard1": not guessed
    assert report["by_method"]["no_subject"] == 1
    assert report["by_method"]["no_taxonomy_for_subject"] == 1
    assert report["taxonomy"] == {"version": "t1", "status": "DRAFT - not approved", "approved": False}
    assert any("not approved" in w.lower() for w in report["warnings"])
    assert report["evaluation"]["physics"]["accuracy"] == 1.0
    assert "agreement with the keyword rules" in report["evaluation"]["note"]


def test_the_corpus_is_never_modified(workspace):
    before = (workspace / "v3.jsonl").read_bytes()

    ct.main([])

    assert (workspace / "v3.jsonl").read_bytes() == before


def test_output_is_repeatable(workspace):
    ct.main([])
    first = (workspace / "topics.jsonl").read_bytes()

    ct.main([])

    assert (workspace / "topics.jsonl").read_bytes() == first
