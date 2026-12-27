"""Synthetic documents -> segmentation -> dedup -> Corpus -> retrieval.

Guards the preserved pipeline: provenance must survive every stage.
"""

import json

from src.ai.quiz_ai import Corpus
from src.parsing import segment_v2 as seg
from src.processing import deduplicate_questions as dq
from tests.helpers import make_document


def test_documents_flow_through_to_retrievable_corpus_with_provenance(tmp_path, monkeypatch):
    docs = tmp_path / "documents"
    docs.mkdir()
    flat_v2 = tmp_path / "v2.jsonl"
    v3 = tmp_path / "v3.jsonl"

    monkeypatch.setattr(seg, "DOCUMENT_DIR", docs)
    monkeypatch.setattr(seg, "OUTPUT_DIR", tmp_path / "seg")
    monkeypatch.setattr(seg, "FLAT_OUTPUT", flat_v2)
    monkeypatch.setattr(dq, "INPUT", flat_v2)
    monkeypatch.setattr(dq, "OUTPUT", v3)
    monkeypatch.setattr(dq, "DUPLICATES_OUTPUT", tmp_path / "dups.json")
    monkeypatch.setattr(dq, "CONFLICTS_OUTPUT", tmp_path / "conflicts.json")

    # The same question appears in two different years' papers.
    for doc_id, year in (("docA", 2019), ("docB", 2021)):
        document = make_document(
            [
                "CONTEST 1", "PHYSICS", "ROUND 1",
                "1. State Newton's first law of motion.",
                "Answer: A body stays at rest unless acted on by a force",
                "2. Name the lens used to correct short-sightedness.",
                "Answer: Concave lens",
            ],
            document_id=doc_id,
            canonical_path=f"SMQ BIBLES\\NSMQ {year}\\PHYSICS\\CONTEST 1.docx",
        )
        (docs / f"{doc_id}.json").write_text(json.dumps(document), encoding="utf-8")

    seg.process_all()
    dq.main()

    corpus = Corpus(v3)

    assert len(corpus.records) == 2, "duplicates across years collapse to 2 questions"

    hits = corpus.retrieve("newton first law", k=1, subject="physics")
    assert hits[0]["question_text"] == "State Newton's first law of motion."
    assert hits[0]["duplicate_count"] == 2
    assert {s["document_id"] for s in hits[0]["sources"]} == {"docA", "docB"}
    assert sorted(m["year"] for m in hits[0]["metadata_variants"]) == [2019, 2021]
    assert hits[0]["_topic"] == "mechanics"
