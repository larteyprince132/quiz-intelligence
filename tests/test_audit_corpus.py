import csv
import json

import pytest

from src.tools import audit_corpus as audit
from tests.helpers import make_record


def rec(question="Name the unit of force in the SI system.", answer="Newton", **kwargs):
    return make_record(question, answer, **kwargs)


# --------------------------------------------------------------- auto checks

@pytest.mark.parametrize(
    "record, flag",
    [
        (rec("Short?"), "question_too_short"),
        (rec("x" * 600), "question_very_long"),
        (rec(answer=None), "no_answer"),
        (rec(answer=""), "no_answer"),
        (rec(answer="y" * 400), "answer_very_long"),
        (rec("ROUND 3 Name the unit of force in the SI system."), "heading_in_question"),
        (rec("Name the unit of force. CONTEST 4"), "heading_in_question"),
        (rec("Name the unit of force. Answer: Newton"), "answer_marker_in_question"),
        (rec("12. Name the unit of force in the SI system."), "numbering_in_question"),
        (rec("Name the unit of force â€“ in the SI system."), "mojibake"),
        (rec(subject=None), "subject_unknown"),
        (rec(year=None), "year_unknown"),
    ],
)
def test_auto_checks_flag_each_kind_of_suspect_record(record, flag):
    assert flag in audit.auto_checks(record)


def test_a_clean_record_has_no_flags():
    assert audit.auto_checks(rec()) == []


def test_resolved_years_are_used_for_the_year_check_when_present():
    record = rec(year=None)
    record["years"] = [2019]

    assert "year_unknown" not in audit.auto_checks(record)


def test_checks_report_counts_and_rates_over_the_whole_corpus():
    records = [rec(), rec(answer=None), rec(answer=None), rec("Short?")]

    report = audit.checks_report(records)

    assert report["records"] == 4
    assert report["flags"]["no_answer"] == {"count": 2, "rate": 0.5}
    assert report["records_with_any_flag"] == 3
    assert report["examples"]["no_answer"] == [r["question_id"] for r in records[1:3]]


# ------------------------------------------------------------------- wilson

def test_wilson_interval_matches_the_textbook_value():
    low, high = audit.wilson_interval(10, 100)

    assert low == pytest.approx(0.0552, abs=1e-3)
    assert high == pytest.approx(0.1744, abs=1e-3)


def test_wilson_interval_edge_cases():
    assert audit.wilson_interval(0, 0) == (None, None)
    assert audit.wilson_interval(0, 50)[0] == 0.0
    assert audit.wilson_interval(50, 50)[1] == 1.0


# ------------------------------------------------------------------- sampling

def corpus(count=60):
    subjects = ["physics", "chemistry", "biology", "mathematics"]
    types = ["standard", "speed_race", "riddle"]
    return [
        rec(
            f"Question number {i} about something quite specific here?",
            "answer",
            subject=subjects[i % 4],
            question_type=types[i % 3],
            year=2010 + i % 10,
            question_id=f"q{i:03d}",
        )
        for i in range(count)
    ]


def test_sample_has_the_requested_size_without_duplicates():
    sample = audit.draw_sample(corpus(), 20, seed=1)

    ids = [r["question_id"] for r in sample]
    assert len(ids) == 20 and len(set(ids)) == 20


def test_sample_is_reproducible_for_the_same_seed_and_differs_for_another():
    records = corpus()

    first = [r["question_id"] for r in audit.draw_sample(records, 20, seed=7)]
    again = [r["question_id"] for r in audit.draw_sample(records, 20, seed=7)]
    other = [r["question_id"] for r in audit.draw_sample(records, 20, seed=8)]

    assert first == again
    assert first != other


def test_sample_covers_every_subject_and_question_type():
    sample = audit.draw_sample(corpus(), 20, seed=3)

    assert {r["metadata"]["subject"] for r in sample} == {"physics", "chemistry", "biology", "mathematics"}
    assert {r["question_type"] for r in sample} == {"standard", "speed_race", "riddle"}


def test_a_small_corpus_is_sampled_in_full():
    assert len(audit.draw_sample(corpus(5), 200, seed=1)) == 5


# --------------------------------------------------------------------- csv

def test_sample_rows_carry_the_source_text_and_blank_verdict_columns():
    record = rec(question_id="q1", document_id="docA", start_block=2)
    record["sources"] = [{"document_id": "docA", "start_block": 2, "end_block": 3, "metadata": {}}]
    document = {
        "source": {"canonical_path": "NSMQ 2019\\PHYSICS\\C3.docx"},
        "blocks": [{"type": "paragraph", "text": t} for t in ["ROUND 1", "1. Name the unit of force.", "Answer: Newton", "2. Next?"]],
    }

    row = audit.sample_row(1, record, lambda document_id: document)

    assert row["audit_id"] == 1
    assert row["question_id"] == "q1"
    assert row["source_path"] == "NSMQ 2019\\PHYSICS\\C3.docx"
    assert "1. Name the unit of force." in row["source_excerpt"]
    assert "Answer: Newton" in row["source_excerpt"]
    for column in audit.VERDICT_COLUMNS:
        assert row[column] == ""


def test_sample_row_survives_a_missing_source_document():
    row = audit.sample_row(1, rec(question_id="q1"), lambda document_id: None)

    assert row["source_excerpt"] == ""


# -------------------------------------------------------------------- report

def reviewed_rows():
    rows = []

    for index in range(10):
        row = {c: "" for c in audit.SAMPLE_COLUMNS}
        row.update(
            audit_id=index, question_id=f"q{index}",
            subject="physics" if index < 6 else "biology",
            question_type="standard",
            seg_ok="y", answer_ok="y", subject_ok="y", year_ok="y", type_ok="y",
        )
        rows.append(row)

    rows[0]["seg_ok"] = "n"; rows[0]["notes"] = "two questions merged"
    rows[1]["seg_ok"] = "no"
    rows[2]["answer_ok"] = "n"
    rows[3]["answer_ok"] = "na"          # a question with no answer in the source
    rows[4]["year_ok"] = ""              # not reviewed
    rows[7]["subject_ok"] = "N"          # case-insensitive
    return rows


def test_report_computes_error_rates_ignoring_unreviewed_and_not_applicable():
    report = audit.review_report(reviewed_rows())

    seg = report["fields"]["seg_ok"]
    assert (seg["reviewed"], seg["errors"], seg["error_rate"]) == (10, 2, 0.2)
    assert seg["ci95"][0] < 0.2 < seg["ci95"][1]

    answer = report["fields"]["answer_ok"]
    assert (answer["reviewed"], answer["errors"], answer["not_applicable"]) == (9, 1, 1)

    year = report["fields"]["year_ok"]
    assert (year["reviewed"], year["unreviewed"]) == (9, 1)


def test_report_breaks_errors_down_by_subject_and_lists_examples():
    report = audit.review_report(reviewed_rows())

    assert report["by_subject"]["physics"]["seg_ok"] == {"reviewed": 6, "errors": 2}
    assert report["by_subject"]["biology"]["seg_ok"] == {"reviewed": 4, "errors": 0}
    assert report["examples"]["seg_ok"][0] == {"question_id": "q0", "notes": "two questions merged"}


def test_report_warns_when_too_few_rows_are_reviewed():
    assert any("only 10" in w for w in audit.review_report(reviewed_rows())["warnings"])


def test_report_on_an_unreviewed_sample_says_so():
    rows = [{c: "" for c in audit.SAMPLE_COLUMNS} for _ in range(3)]

    report = audit.review_report(rows)

    assert report["reviewed_rows"] == 0
    assert any("no reviewed rows" in w.lower() for w in report["warnings"])


# ----------------------------------------------------------------------- cli

def test_cli_sample_then_report_roundtrip(tmp_path, monkeypatch, capsys):
    corpus_file = tmp_path / "v3.jsonl"
    corpus_file.write_text("".join(json.dumps(r) + "\n" for r in corpus(30)), encoding="utf-8")
    monkeypatch.setattr(audit, "INPUT", corpus_file)
    monkeypatch.setattr(audit, "RESOLVED_INPUT", tmp_path / "none.jsonl")
    monkeypatch.setattr(audit, "DOCUMENT_DIR", tmp_path / "documents")
    monkeypatch.setattr(audit, "AUDIT_DIR", tmp_path / "audit")

    assert audit.main(["checks"]) == 0
    assert (tmp_path / "audit" / "auto_checks.json").exists()

    assert audit.main(["sample", "--n", "12", "--seed", "5"]) == 0
    sample_file = tmp_path / "audit" / "audit_sample.csv"

    with sample_file.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 12

    for row in rows:
        row.update(seg_ok="y", answer_ok="y", subject_ok="y", year_ok="y", type_ok="y")
    rows[0]["seg_ok"] = "n"

    with sample_file.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=audit.SAMPLE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    assert audit.main(["report"]) == 0

    report = json.loads((tmp_path / "audit" / "audit_report.json").read_text("utf-8"))
    assert report["fields"]["seg_ok"]["errors"] == 1
    assert "Segmentation" in capsys.readouterr().out


def test_cli_refuses_to_overwrite_a_reviewed_sample(tmp_path, monkeypatch):
    corpus_file = tmp_path / "v3.jsonl"
    corpus_file.write_text("".join(json.dumps(r) + "\n" for r in corpus(10)), encoding="utf-8")
    monkeypatch.setattr(audit, "INPUT", corpus_file)
    monkeypatch.setattr(audit, "RESOLVED_INPUT", tmp_path / "none.jsonl")
    monkeypatch.setattr(audit, "DOCUMENT_DIR", tmp_path / "documents")
    monkeypatch.setattr(audit, "AUDIT_DIR", tmp_path / "audit")

    audit.main(["sample", "--n", "5"])
    sample_file = tmp_path / "audit" / "audit_sample.csv"
    original = sample_file.read_text("utf-8")

    assert audit.main(["sample", "--n", "5"]) == 2, "an existing sample is protected"
    assert sample_file.read_text("utf-8") == original

    assert audit.main(["sample", "--n", "5", "--force"]) == 0
