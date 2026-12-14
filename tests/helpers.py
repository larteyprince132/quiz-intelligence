"""Synthetic fixtures for the Quiz Intelligence test-suite.

Everything here is invented test data. The real NSMQ corpus is not stored in
the repository (data/processed/* is gitignored), so tests must never depend
on it.
"""

import json


def make_record(
    question_text,
    answer=None,
    subject="physics",
    year=2019,
    question_type="standard",
    solution=None,
    contest=1,
    round_="1",
    question_id=None,
    document_id="doc1",
    start_block=1,
):
    """Build a record shaped like the segmenter's flattened output."""

    return {
        "question_id": question_id or f"{document_id}_{abs(hash(question_text)) % 10**6}",
        "competition": "NSMQ",
        "question_type": question_type,
        "metadata": {
            "year": year,
            "contest": contest,
            "round": round_,
            "subject": subject,
        },
        "prompt": None,
        "question_text": question_text,
        "answer": answer,
        "solution": solution,
        "images": [],
        "source": {
            "document_id": document_id,
            "start_block": start_block,
            "end_block": start_block,
        },
    }


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path


def make_document(lines, document_id="d1", canonical_path=None):
    """Build an extracted-document dict (the segmenter's input shape)."""

    if canonical_path is None:
        canonical_path = "SMQ BIBLES\\NSMQ 2019\\PHYSICS\\CONTEST 3.docx"

    return {
        "document_id": document_id,
        "source": {"canonical_path": canonical_path},
        "blocks": [
            {"type": "paragraph", "text": text}
            for text in lines
        ],
    }


# A small, varied corpus used by retrieval / pattern tests.
SAMPLE_RECORDS = [
    make_record(
        "State Newton's first law of motion in terms of force and velocity.",
        "A body stays at rest or in uniform motion unless acted on by a force",
        subject="physics", year=2019, question_id="p1",
    ),
    make_record(
        "Calculate the acceleration of a mass when a resultant force acts on it.",
        "a = F/m",
        subject="physics", year=2020, question_id="p2",
    ),
    make_record(
        "Name the lens used to correct short-sightedness in optics.",
        "Concave lens",
        subject="physics", year=2021, question_id="p3", question_type="speed_race",
    ),
    make_record(
        "Differentiate x squared with respect to x and find the gradient.",
        "2x",
        subject="mathematics", year=2019, question_id="m1",
    ),
    make_record(
        "Solve the quadratic equation x squared minus five x plus six equals zero.",
        "2 and 3",
        subject="mathematics", year=2021, question_id="m2",
    ),
    make_record(
        "Which organelle is the site of respiration in the cell?",
        "Mitochondrion",
        subject="biology", year=2018, question_id="b1",
    ),
    make_record(
        "Name the enzyme that breaks down starch into maltose.",
        "Amylase",
        subject="biology", year=2020, question_id="b2", question_type="speed_race",
    ),
    make_record(
        "State Le Chatelier's principle for a system in equilibrium.",
        "The system shifts to oppose the change",
        subject="chemistry", year=2022, question_id="c1",
    ),
]
