"""Metadata resolution: evidence or unknown, never a guess."""

import copy
import csv
import json

import pytest

from src.processing import repair_metadata as rm
from tests.helpers import make_record


def doc(path, lines=(), headers=(), footers=()):
    return {
        "document_id": "d",
        "source": {"canonical_path": path},
        "blocks": [{"type": "paragraph", "text": t} for t in lines],
        "headers_footers": {
            "headers": {"word/header1.xml": list(headers)},
            "footers": {"word/footer1.xml": list(footers)},
        },
    }


def evidence(path, lines=(), headers=(), footers=()):
    return rm.document_evidence(doc(path, lines, headers, footers))


# ------------------------------------------------------------------ evidence

def test_plausible_years_are_limited_to_the_nsmq_era():
    assert rm.plausible_years("NSMQ 2019, 1850, 2099, 1994") == {2019, 1994}


def test_years_are_read_from_the_path():
    assert evidence("SMQ BIBLES\\NSMQ 2019\\PHYSICS\\CONTEST 3.docx").path_years == {2019}


def test_title_lines_in_the_body_give_years_but_ordinary_text_does_not():
    found = evidence(
        "x.docx",
        lines=[
            "NSMQ 2016 National Finals",
            "The population of the town in 2004 was 1500 people.",   # a question, not a title
            "A mass of 1500 kg is lifted in 2010?",
        ],
    )

    assert found.body_years == {2016}


def test_headers_and_footers_give_years():
    found = evidence("x.docx", headers=["NSMQ 2014"], footers=["Contest 3 - 2014"])

    assert found.body_years == {2014}


def test_only_the_first_part_of_the_body_is_searched_for_titles():
    lines = ["filler"] * 40 + ["NSMQ 2012 Quiz"]

    assert evidence("x.docx", lines=lines).body_years == set()


# ---------------------------------------------------------------- resolve_year

@pytest.mark.parametrize(
    "path_years, body_years, year, source, confidence, flags",
    [
        ({2019}, set(), 2019, "path", "medium", []),
        (set(), {2016}, 2016, "body", "medium", []),
        ({2019}, {2019}, 2019, "path+body", "high", []),
        ({2013, 2014}, {2013}, 2013, "path+body", "high", []),
        ({2013, 2014}, set(), None, None, None, ["year_ambiguous"]),
        ({2013}, {2015}, None, None, None, ["year_conflict"]),
        ({2013, 2014}, {2013, 2014}, None, None, None, ["year_ambiguous"]),
        (set(), {2012, 2013}, None, None, None, ["year_ambiguous"]),
        (set(), set(), None, None, None, ["year_unknown"]),
    ],
)
def test_resolve_year(path_years, body_years, year, source, confidence, flags):
    result = rm.resolve_year(path_years, body_years)

    assert (result.year, result.source, result.confidence, result.flags) == (
        year, source, confidence, flags,
    )


def test_unresolved_years_keep_their_candidates_for_review():
    result = rm.resolve_year({2013, 2014}, set())

    assert result.candidates == [2013, 2014]


# -------------------------------------------------------------- appearances

def canonical(question, sources, **kwargs):
    record = make_record(question, **kwargs)
    record["sources"] = [
        {
            "question_id": f"q{index}", "document_id": document_id,
            "start_block": 1, "end_block": 2,
            "metadata": {"year": meta_year, "contest": 3, "round": "1", "subject": "physics"},
        }
        for index, (document_id, meta_year) in enumerate(sources)
    ]
    record["metadata_variants"] = [s["metadata"] for s in record["sources"]]
    return record


def repair(record, documents, overrides=None):
    return rm.repair_record(record, documents.get, overrides or {})


def test_every_appearance_gets_its_own_resolved_year():
    record = canonical(
        "State Newton's first law of motion.",
        [("docA", 2019), ("docB", 2021)],
        year=2019,
    )
    documents = {
        "docA": evidence("NSMQ 2019\\PHYSICS\\CONTEST 3.docx"),
        "docB": evidence("NSMQ 2021\\PHYSICS\\CONTEST 9.docx"),
    }

    repaired = repair(record, documents)

    assert [(a["document_id"], a["year"], a["year_source"]) for a in repaired["appearances"]] == [
        ("docA", 2019, "path"), ("docB", 2021, "path"),
    ]
    assert repaired["years"] == [2019, 2021]


def test_the_input_record_is_not_modified():
    record = canonical("State Newton's first law.", [("docA", 2019)], year=2019)
    before = copy.deepcopy(record)

    repair(record, {"docA": evidence("NSMQ 2019\\x.docx")})

    assert record == before


def test_the_original_metadata_stays_untouched_in_the_output():
    record = canonical("State Newton's first law.", [("docA", 2018)], year=2018)

    repaired = repair(record, {"docA": evidence("NSMQ 2019\\x.docx")})

    assert repaired["metadata"]["year"] == 2018
    assert repaired["appearances"][0]["year"] == 2019


def test_a_missing_document_falls_back_to_the_segmenter_year_but_says_so():
    record = canonical("State Newton's first law.", [("gone", 2017)], year=2017)

    appearance = repair(record, {})["appearances"][0]

    assert appearance["year"] == 2017
    assert appearance["year_source"] == "segmenter"
    assert appearance["year_confidence"] == "unverified"
    assert "document_missing" in appearance["flags"]


def test_a_missing_document_with_no_segmenter_year_stays_unknown():
    record = canonical("State Newton's first law.", [("gone", None)], year=None)

    appearance = repair(record, {})["appearances"][0]

    assert appearance["year"] is None
    assert {"document_missing", "year_unknown"} <= set(appearance["flags"])


def test_ambiguous_and_conflicting_years_stay_unknown():
    record = canonical("Name the lens.", [("a", 2013), ("b", 2013)], year=2013)
    documents = {
        "a": evidence("NSMQ 2013 and 2014\\x.docx"),
        "b": evidence("NSMQ 2013\\x.docx", lines=["NSMQ 2015 Quiz"]),
    }

    first, second = repair(record, documents)["appearances"]

    assert first["year"] is None and "year_ambiguous" in first["flags"]
    assert first["year_candidates"] == [2013, 2014]
    assert second["year"] is None and "year_conflict" in second["flags"]


def test_manual_override_beats_inference_and_is_marked():
    record = canonical("Name the lens.", [("a", 2013)], year=2013)
    documents = {"a": evidence("NSMQ 2013 and 2014\\x.docx")}

    appearance = repair(record, documents, overrides={"a": {"year": 2014}})["appearances"][0]

    assert (appearance["year"], appearance["year_source"], appearance["year_confidence"]) == (
        2014, "override", "high",
    )
    assert "year_ambiguous" not in appearance["flags"]


# ------------------------------------------------------- subject/contest/round

def test_section_subject_is_kept_and_a_path_subject_fills_a_gap():
    record = canonical("Name the lens.", [("a", 2019), ("b", 2019)], year=2019)
    record["sources"][1]["metadata"]["subject"] = None

    first, second = repair(record, {
        "a": evidence("NSMQ 2019\\PHYSICS\\CONTEST 3.docx"),
        "b": evidence("NSMQ 2019\\CHEMISTRY\\CONTEST 3.docx"),
    })["appearances"]

    assert (first["subject"], first["subject_source"]) == ("physics", "section")
    assert (second["subject"], second["subject_source"]) == ("chemistry", "path")


def test_subject_conflict_between_section_and_path_is_flagged_not_resolved():
    record = canonical("Name the lens.", [("a", 2019)], year=2019)

    appearance = repair(record, {"a": evidence("NSMQ 2019\\CHEMISTRY\\CONTEST 3.docx")})["appearances"][0]

    assert appearance["subject"] == "physics"           # the section header wins
    assert "subject_conflict" in appearance["flags"]


def test_unknown_subject_contest_and_round_are_flagged():
    record = canonical("Name the lens.", [("a", 2019)], year=2019)
    metadata = record["sources"][0]["metadata"]
    metadata.update(subject=None, contest=None, round=None)

    appearance = repair(record, {"a": evidence("NSMQ 2019\\x.docx")})["appearances"][0]

    assert (appearance["subject"], appearance["contest"], appearance["round"]) == (None, None, None)
    assert {"subject_unknown", "contest_unknown", "round_unknown"} <= set(appearance["flags"])


# --------------------------------------------------------------------- batch

def write_documents(directory, items):
    directory.mkdir(parents=True, exist_ok=True)

    for document_id, document in items.items():
        document = dict(document, document_id=document_id)
        (directory / f"{document_id}.json").write_text(json.dumps(document), encoding="utf-8")


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    records = [
        canonical("State Newton's first law of motion.", [("docA", 2019), ("docB", 2021)], year=2019),
        canonical("Name the lens used to correct short-sightedness.", [("docC", 2013)], year=2013),
        canonical("Which unit measures energy in the SI system?", [("docD", None)], year=None),
    ]
    source = tmp_path / "v3.jsonl"
    source.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")

    write_documents(tmp_path / "documents", {
        "docA": doc("NSMQ 2019\\PHYSICS\\CONTEST 3.docx"),
        "docB": doc("NSMQ 2021\\PHYSICS\\CONTEST 9.docx"),
        "docC": doc("NSMQ 2013 and 2014\\PHYSICS\\CONTEST 1.docx"),
        "docD": doc("PHYSICS\\CONTEST 1.docx"),
    })

    monkeypatch.setattr(rm, "INPUT", source)
    monkeypatch.setattr(rm, "DOCUMENT_DIR", tmp_path / "documents")
    monkeypatch.setattr(rm, "OVERRIDES_FILE", tmp_path / "overrides.csv")
    monkeypatch.setattr(rm, "OUTPUT", tmp_path / "resolved.jsonl")
    monkeypatch.setattr(rm, "REPORT_FILE", tmp_path / "report.json")
    monkeypatch.setattr(rm, "REVIEW_FILE", tmp_path / "review.csv")
    return tmp_path


def test_main_writes_resolved_records_a_report_and_a_review_list(workspace):
    rm.main([])

    records = [json.loads(l) for l in (workspace / "resolved.jsonl").read_text("utf-8").splitlines()]
    assert [r["years"] for r in records] == [[2019, 2021], [], []]

    report = json.loads((workspace / "report.json").read_text("utf-8"))
    assert report["records"] == 3
    assert report["appearances"] == 4
    assert report["year"]["resolved"] == 2
    assert report["year"]["unresolved"] == 2
    assert report["year"]["by_source"] == {"path": 2}
    assert report["flags"]["year_ambiguous"] == 1
    assert report["flags"]["year_unknown"] == 1

    with (workspace / "review.csv").open(encoding="utf-8", newline="") as file:
        review = list(csv.DictReader(file))
    assert sorted((r["document_id"], r["reason"]) for r in review) == [
        ("docC", "year_ambiguous"), ("docD", "year_unknown"),
    ]
    assert next(r for r in review if r["document_id"] == "docC")["candidates"] == "2013;2014"


def test_main_never_modifies_the_input_corpus(workspace):
    before = (workspace / "v3.jsonl").read_bytes()

    rm.main([])

    assert (workspace / "v3.jsonl").read_bytes() == before


def test_main_applies_manual_overrides(workspace):
    (workspace / "overrides.csv").write_text("document_id,year\ndocC,2014\n", encoding="utf-8")

    rm.main([])

    records = [json.loads(l) for l in (workspace / "resolved.jsonl").read_text("utf-8").splitlines()]
    assert records[1]["years"] == [2014]
    assert records[1]["appearances"][0]["year_source"] == "override"


def test_main_is_repeatable(workspace):
    rm.main([])
    first = (workspace / "resolved.jsonl").read_bytes()

    rm.main([])

    assert (workspace / "resolved.jsonl").read_bytes() == first


def test_main_tolerates_a_missing_documents_folder(workspace, monkeypatch):
    monkeypatch.setattr(rm, "DOCUMENT_DIR", workspace / "nope")

    rm.main([])

    report = json.loads((workspace / "report.json").read_text("utf-8"))
    assert report["flags"]["document_missing"] == 4
