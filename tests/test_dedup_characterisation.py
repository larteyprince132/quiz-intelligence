"""Characterisation tests for src/processing/deduplicate_questions.py
(preserved as-is). Provenance fields are the point of these tests."""

import json

import pytest

from src.processing import deduplicate_questions as dq
from tests.helpers import make_record, write_jsonl


# ------------------------------------------------------------------ normalise

def test_normalize_text_folds_case_dashes_and_whitespace():
    assert dq.normalize_text("  What  is  X – Y ? ") == "what is x-y?"


def test_normalize_text_repairs_mojibake_and_nfkc():
    assert dq.normalize_text("Â°C ½") == "°c 1⁄2"


def test_normalize_text_none_is_empty():
    assert dq.normalize_text(None) == ""


def test_fingerprint_ignores_formatting_but_not_question_type():
    a = make_record("What is  the unit of force?", question_type="standard")
    b = make_record("what is the unit of force ?", question_type="standard")
    c = make_record("What is the unit of force?", question_type="riddle")

    assert dq.fingerprint(a) == dq.fingerprint(b)
    assert dq.fingerprint(a) != dq.fingerprint(c)


def test_fingerprint_treats_missing_type_as_standard():
    a = make_record("What is the unit of force?", question_type=None)
    b = make_record("What is the unit of force?", question_type="standard")

    assert dq.fingerprint(a) == dq.fingerprint(b)


def test_choose_canonical_prefers_answer_then_solution_then_length():
    bare = make_record("What is the unit of force?", answer=None)
    answered = make_record("What is the unit of force?", answer="Newton")
    solved = make_record("What is the unit of force?", answer="Newton", solution="F=ma")

    assert dq.choose_canonical([bare, answered]) is answered
    assert dq.choose_canonical([bare, answered, solved]) is solved


# ----------------------------------------------------------------- build/main

@pytest.fixture
def dedup_paths(tmp_path, monkeypatch):
    paths = {
        "input": tmp_path / "v2.jsonl",
        "output": tmp_path / "v3.jsonl",
        "duplicates": tmp_path / "dups.json",
        "conflicts": tmp_path / "conflicts.json",
    }
    monkeypatch.setattr(dq, "INPUT", paths["input"])
    monkeypatch.setattr(dq, "OUTPUT", paths["output"])
    monkeypatch.setattr(dq, "DUPLICATES_OUTPUT", paths["duplicates"])
    monkeypatch.setattr(dq, "CONFLICTS_OUTPUT", paths["conflicts"])
    return paths


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line]


def test_main_merges_duplicates_and_keeps_provenance(dedup_paths):
    write_jsonl(dedup_paths["input"], [
        make_record("What is the unit of force?", answer=None,
                    year=2019, document_id="docA", start_block=4, question_id="a1"),
        make_record("what is the unit of force?", answer="Newton",
                    year=2021, document_id="docB", start_block=9, question_id="b1"),
        make_record("Name the unit of charge.", answer="Coulomb",
                    year=2020, document_id="docC", question_id="c1"),
    ])

    dq.main()

    records = read_jsonl(dedup_paths["output"])
    assert len(records) == 2

    merged = next(r for r in records if "force" in r["question_text"])
    assert merged["answer"] == "Newton", "canonical keeps the answered copy"
    assert merged["duplicate_count"] == 2
    assert merged["source_count"] == 2
    assert {s["document_id"] for s in merged["sources"]} == {"docA", "docB"}
    assert {s["question_id"] for s in merged["sources"]} == {"a1", "b1"}
    assert {s["start_block"] for s in merged["sources"]} == {4, 9}
    assert [m["year"] for m in merged["metadata_variants"]] == [2019, 2021]
    assert merged["answer_variants"] == [{"answer": "newton", "count": 1}]
    assert merged["question_fingerprint"]
    assert merged["normalized_question"] == "what is the unit of force?"

    report = json.loads(dedup_paths["duplicates"].read_text("utf-8"))
    assert [row["count"] for row in report] == [2]


def test_main_reports_answer_conflicts(dedup_paths):
    write_jsonl(dedup_paths["input"], [
        make_record("Which gas supports combustion?", answer="Oxygen", document_id="d1"),
        make_record("Which gas supports combustion?", answer="Air", document_id="d2"),
    ])

    dq.main()

    conflicts = json.loads(dedup_paths["conflicts"].read_text("utf-8"))
    assert len(conflicts) == 1
    variants = {v["answer"] for v in conflicts[0]["answer_variants"]}
    assert variants == {"oxygen", "air"}
    assert len(conflicts[0]["sources"]) == 2


def test_main_orders_output_by_year_then_type_then_text(dedup_paths):
    write_jsonl(dedup_paths["input"], [
        make_record("Zebra question that is long enough.", year=2021),
        make_record("Alpha question that is long enough.", year=2021),
        make_record("Old question that is long enough.", year=2010),
    ])

    dq.main()

    texts = [r["question_text"] for r in read_jsonl(dedup_paths["output"])]
    assert texts == [
        "Old question that is long enough.",
        "Alpha question that is long enough.",
        "Zebra question that is long enough.",
    ]


def test_main_overwrites_an_existing_output_file(dedup_paths):
    dedup_paths["output"].write_text("previous v3 corpus\n", encoding="utf-8")
    write_jsonl(dedup_paths["input"], [make_record("A long enough question here?")])

    dq.main()

    assert "previous v3 corpus" not in dedup_paths["output"].read_text("utf-8")
