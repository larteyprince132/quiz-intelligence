"""Characterisation tests for src/parsing/segment_v2.py (preserved as-is)."""

import json

import pytest

from src.parsing import segment_v2 as seg
from tests.helpers import make_document


# ------------------------------------------------------------------- detectors

@pytest.mark.parametrize(
    "text, expected",
    [
        ("PHYSICS", "physics"),
        ("Maths", "mathematics"),
        ("Biology 2", "biology"),
        ("Physics is fun", None),
    ],
)
def test_detect_subject(text, expected):
    assert seg.detect_subject(text) == expected


def test_detect_round_with_special_label():
    info = seg.detect_round("ROUND 3: Speed Race")

    assert info == {
        "contest": None,
        "round": "3",
        "label": "Speed Race",
        "section_type": "speed_race",
    }


@pytest.mark.parametrize(
    "label, section_type",
    [
        ("Riddles", "riddle"),
        ("True or False", "true_false"),
        ("Problem of the Day", "problem_of_day"),
        ("Introduction", None),
    ],
)
def test_round_label_maps_to_section_type(label, section_type):
    assert seg.detect_round(f"ROUND 2: {label}")["section_type"] == section_type


def test_detect_contest_and_pre_contest():
    assert seg.detect_contest("CONTEST 10A") == {"contest": 10, "variant": "A"}
    assert seg.detect_contest("PRE C 4") == {"contest": 4, "variant": None}
    assert seg.detect_contest("Contest results") is None


def test_infer_year_takes_first_four_digit_year_in_path():
    assert seg.infer_year("SMQ BIBLES\\NSMQ 2019\\CONTEST 3.docx") == 2019
    assert seg.infer_year("no year here") is None


def test_clean_repairs_known_mojibake_and_whitespace():
    assert seg.clean("Â°C  and  âˆš4\xa0units") == "°C and √4 units"


# ------------------------------------------------------------------ segment()

def test_segment_extracts_numbered_items_with_answers_and_metadata():
    document = make_document([
        "CONTEST 3",
        "PHYSICS",
        "ROUND 1",
        "1. What is the SI unit of force?",
        "Answer: Newton",
        "2. State Newton's first law",
        "Answer: A body remains at rest unless acted on",
    ])

    result = seg.segment(document)

    assert result["statistics"] == {
        "groups": 1, "numbered_items": 2, "standalone_questions": 0,
    }
    group = result["groups"][0]
    assert group["group_type"] == "standard"
    assert group["metadata"] == {
        "year": 2019, "contest": 3, "round": "1", "subject": "physics",
    }
    assert [(i["number"], i["question"], i["answer"]) for i in group["items"]] == [
        (1, "What is the SI unit of force?", "Newton"),
        (2, "State Newton's first law", "A body remains at rest unless acted on"),
    ]


def test_segment_starts_new_group_for_each_round_and_keeps_special_types():
    document = make_document([
        "CONTEST 3", "PHYSICS",
        "ROUND 1",
        "1. What is the SI unit of force?", "Answer: Newton",
        "ROUND 3: Speed Race",
        "1. Name the quantity measured in joules.", "Answer: Energy",
        "ROUND 5: Riddles",
        "1. I am a particle with negative charge.",
        "I orbit the nucleus.",
        "Who am I?",
        "Answer: Electron",
    ])

    groups = seg.segment(document)["groups"]

    assert [g["group_type"] for g in groups] == ["standard", "speed_race", "riddle"]
    assert [g["metadata"]["round"] for g in groups] == ["1", "3", "5"]
    assert groups[2]["items"][0]["question"] == (
        "I am a particle with negative charge. I orbit the nucleus. Who am I?"
    )
    assert groups[2]["items"][0]["answer"] == "Electron"


def test_segment_true_false_premise_becomes_group_prompt():
    document = make_document([
        "ROUND 4: True or False",
        "Consider the following statements about waves.",
        "1. Sound is a transverse wave.", "Answer: False",
        "2. Light is an electromagnetic wave.", "Answer: True",
    ])

    group = seg.segment(document)["groups"][0]

    assert group["group_type"] == "true_false"
    assert group["prompt"] == "Consider the following statements about waves."
    assert [i["answer"] for i in group["items"]] == ["False", "True"]


def test_segment_problem_of_the_day_is_a_standalone_question():
    document = make_document([
        "ROUND 2: Problem of the day",
        "Find the value of x if 2x + 3 = 7.",
        "Answer: 2",
    ])

    result = seg.segment(document)

    assert result["statistics"]["standalone_questions"] == 1
    group = result["groups"][0]
    assert group["group_type"] == "problem_of_day"
    assert group["standalone"][0]["question"] == "Find the value of x if 2x + 3 = 7."
    assert group["standalone"][0]["answer"] == "2"


def test_segment_ignores_non_paragraph_blocks_and_blank_paragraphs():
    document = make_document(["ROUND 1", "1. What is a vector?", "Answer: A quantity with direction"])
    document["blocks"].insert(1, {"type": "table", "text": "ignored"})
    document["blocks"].insert(1, {"type": "paragraph", "text": "   "})

    assert seg.segment(document)["statistics"]["numbered_items"] == 1


@pytest.mark.parametrize(
    "line, expected",
    [
        ("Answer: Newton", "Newton"),
        ("ANSWER: Newton", "Newton"),
        ("Answer - Newton", "Newton"),
        ("Answer = Newton", "Newton"),
        ("Answer Newton", "Newton"),
        ("Ans: Newton", "Newton"),
        ("Ans. Newton", "Newton"),
        ("ANS Newton", "Newton"),
        ("A: Newton", "Newton"),
        ("A = Newton", "Newton"),
        ("A. Newton", "Newton"),
        ("Answer:", ""),
    ],
)
def test_detect_answer_accepts_the_real_answer_forms(line, expected):
    assert seg.detect_answer(line) == expected


@pytest.mark.parametrize(
    "line",
    [
        "A student pushes with 5 N",
        "A body of mass 2 kg",
        "An object falls freely",
        "Another body is at rest",
        "Answers may vary",
        "Ansible is a tool",
        "Atoms are made of protons",
        "A-level physics",
        "About 5 metres",
    ],
)
def test_detect_answer_ignores_ordinary_lines_that_start_with_a(line):
    assert seg.detect_answer(line) is None


def test_continuation_line_starting_with_a_stays_in_the_question():
    # Regression: ANSWER_RE accepted a bare "A" with no separator, so a
    # wrapped line such as "A student pushes ..." was read as an answer and
    # its text was lost from the question.
    document = make_document([
        "ROUND 1",
        "1. Calculate the force on a mass",
        "A student pushes with 5 N",
        "Answer: 5 N",
    ])

    item = seg.segment(document)["groups"][0]["items"][0]

    assert item["question"] == "Calculate the force on a mass A student pushes with 5 N"
    assert item["answer"] == "5 N"


def test_wrapped_question_without_an_answer_keeps_all_its_text():
    document = make_document([
        "ROUND 1",
        "1. Name the particle",
        "Another word for this is a lepton",
    ])

    item = seg.segment(document)["groups"][0]["items"][0]

    assert item["question"] == "Name the particle Another word for this is a lepton"
    assert item["answer"] is None


# -------------------------------------------------------------------- flatten

def test_flatten_produces_stable_ids_and_full_record_schema():
    document = make_document([
        "CONTEST 3", "PHYSICS",
        "ROUND 4: True or False",
        "Consider the following statements about waves.",
        "1. Sound is a transverse wave.", "Answer: False",
        "ROUND 2: Problem of the day",
        "Find the value of x if 2x + 3 = 7.", "Answer: 2",
    ])

    records = seg.flatten(seg.segment(document))

    assert [r["question_id"] for r in records] == [
        "d1_g0001_q001", "d1_g0002_s001",
    ]
    first = records[0]
    assert set(first) == {
        "question_id", "competition", "question_type", "metadata", "prompt",
        "question_text", "answer", "solution", "images", "source",
    }
    assert first["competition"] == "NSMQ"
    # The group premise is prepended to every item of the group.
    assert first["question_text"] == (
        "Consider the following statements about waves. Sound is a transverse wave."
    )
    assert first["source"]["document_id"] == "d1"
    assert records[1]["question_type"] == "problem_of_day"


# ---------------------------------------------------------------- process_all

@pytest.fixture
def seg_dirs(tmp_path, monkeypatch):
    documents = tmp_path / "documents"
    documents.mkdir()
    monkeypatch.setattr(seg, "DOCUMENT_DIR", documents)
    monkeypatch.setattr(seg, "OUTPUT_DIR", tmp_path / "segmentation_v2")
    monkeypatch.setattr(seg, "FLAT_OUTPUT", tmp_path / "records_v2.jsonl")
    return documents


def write_document(directory, document):
    path = directory / f"{document['document_id']}.json"
    path.write_text(json.dumps(document), encoding="utf-8")


def test_process_all_writes_group_json_and_flat_jsonl(seg_dirs, tmp_path, capsys):
    write_document(seg_dirs, make_document(
        ["ROUND 1", "1. What is a vector?", "Answer: A quantity with direction"],
        document_id="docA",
    ))
    write_document(seg_dirs, make_document(
        ["ROUND 1", "1. Name the unit of charge.", "Answer: Coulomb"],
        document_id="docB",
    ))

    seg.process_all()

    lines = (tmp_path / "records_v2.jsonl").read_text("utf-8").splitlines()
    records = [json.loads(line) for line in lines]
    assert [r["question_id"] for r in records] == ["docA_g0001_q001", "docB_g0001_q001"]
    assert (tmp_path / "segmentation_v2" / "docA.json").exists()
    assert "Documents processed: 2" in capsys.readouterr().out


def test_process_all_reports_a_bad_document_and_continues(seg_dirs, tmp_path, capsys):
    (seg_dirs / "broken.json").write_text("{not json", encoding="utf-8")
    write_document(seg_dirs, make_document(
        ["ROUND 1", "1. What is a vector?", "Answer: A quantity with direction"],
        document_id="good",
    ))

    seg.process_all()

    out = capsys.readouterr().out
    assert "FAILED broken" in out
    assert "Documents processed: 1" in out


def test_process_all_truncates_an_existing_flat_output(seg_dirs, tmp_path):
    # Re-running overwrites question_records_v2.jsonl: this is why Phase 0 adds
    # a backup tool and why data must be backed up before pipeline re-runs.
    flat = tmp_path / "records_v2.jsonl"
    flat.write_text("previous content\n", encoding="utf-8")

    seg.process_all()

    assert flat.read_text("utf-8") == ""
