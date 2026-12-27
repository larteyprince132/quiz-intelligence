"""Extraction of the legacy sources the .docx pipeline skipped: .doc and PDF.

Uses REAL files: .doc fixtures are produced with LibreOffice and PDFs with
PyMuPDF. Tests that need LibreOffice are skipped (with a reason) if it is not
installed on the machine running them.
"""

import csv
import hashlib
import json
import shutil
import subprocess
import sys

import pymupdf
import pytest

from src import config
from src.ingestion import batch_extract_docx as bed
from src.ingestion import extract_legacy
from src.parsing import segment_v2 as seg
from tests.helpers import make_docx_bytes

SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")

needs_libreoffice = pytest.mark.skipif(
    SOFFICE is None, reason="LibreOffice (soffice) is not installed"
)

CONTEST_LINES = [
    "CONTEST 3",
    "PHYSICS",
    "ROUND 1",
    "1. State Newton's first law of motion.",
    "Answer: A body stays at rest unless acted on by a force",
    "2. Name the lens used to correct short-sightedness.",
    "Answer: Concave lens",
]


OLE2_HEADER = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def record_for(path, extension, source_type="loose_file"):
    return {
        "canonical_source_type": source_type,
        "canonical_path": path,
        "canonical_filename": path.rsplit("/", 1)[-1],
        "canonical_extension": extension,
    }


@pytest.fixture(scope="module")
def doc_bytes(tmp_path_factory):
    """A genuine binary Word 97 .doc, made by LibreOffice."""

    if SOFFICE is None:
        pytest.skip("LibreOffice (soffice) is not installed")

    work = tmp_path_factory.mktemp("doc_fixture")
    (work / "source.docx").write_bytes(make_docx_bytes(CONTEST_LINES))

    subprocess.run(
        [SOFFICE, "--headless", f"-env:UserInstallation={(work / 'profile').as_uri()}",
         "--convert-to", "doc", "--outdir", str(work), str(work / "source.docx")],
        check=True, capture_output=True, timeout=180,
    )

    data = (work / "source.doc").read_bytes()
    assert data[:4] == b"\xd0\xcf\x11\xe0", "expected an OLE2 .doc file"
    return data


def make_pdf(lines_per_page, image_only_pages=()):
    document = pymupdf.open()

    for number, lines in enumerate(lines_per_page):
        page = document.new_page()

        if number in image_only_pages:
            pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
            page.insert_image(pymupdf.Rect(72, 72, 172, 172), pixmap=pixmap)
            continue

        for index, line in enumerate(lines):
            page.insert_text((72, 72 + index * 16), line, fontsize=11)

    data = document.tobytes()
    document.close()
    return data


# ------------------------------------------------------------------------ .doc

@needs_libreoffice
def test_convert_doc_to_docx_returns_a_word_document(doc_bytes):
    import io
    import zipfile

    converted = extract_legacy.convert_doc_to_docx(doc_bytes)

    with zipfile.ZipFile(io.BytesIO(converted)) as archive:
        assert "word/document.xml" in archive.namelist()


@needs_libreoffice
def test_extract_doc_returns_the_paragraphs_in_the_segmenter_schema(doc_bytes):
    document = extract_legacy.extract_doc(record_for("NSMQ 2019/PHYSICS/CONTEST 3.doc", ".doc"), doc_bytes)

    texts = [b["text"] for b in document["blocks"] if b["type"] == "paragraph"]
    assert texts == CONTEST_LINES
    assert set(document["blocks"][0]) >= {"type", "text", "style", "images"}
    assert document["source"]["extension"] == ".doc"
    assert document["source"]["canonical_path"] == "NSMQ 2019/PHYSICS/CONTEST 3.doc"
    assert document["statistics"]["paragraphs"] == len(CONTEST_LINES)
    assert document["conversion"]["method"] == "libreoffice"


@needs_libreoffice
def test_document_id_comes_from_the_original_file_and_is_stable(doc_bytes):
    record = record_for("a/CONTEST 3.doc", ".doc")

    first = extract_legacy.extract_doc(record, doc_bytes)
    second = extract_legacy.extract_doc(record, doc_bytes)

    assert first["sha256"] == sha(doc_bytes)
    assert first["document_id"] == sha(doc_bytes)[:16]
    assert second["document_id"] == first["document_id"]


@needs_libreoffice
def test_extracted_doc_goes_through_the_unchanged_segmenter(doc_bytes):
    document = extract_legacy.extract_doc(
        record_for("SMQ BIBLES/NSMQ 2019/PHYSICS/CONTEST 3.doc", ".doc"), doc_bytes
    )

    records = seg.flatten(seg.segment(document))

    assert [(r["question_text"], r["answer"]) for r in records] == [
        ("State Newton's first law of motion.", "A body stays at rest unless acted on by a force"),
        ("Name the lens used to correct short-sightedness.", "Concave lens"),
    ]
    assert records[0]["metadata"] == {"year": 2019, "contest": 3, "round": "1", "subject": "physics"}


def test_missing_libreoffice_gives_an_actionable_error():
    with pytest.raises(RuntimeError, match="LibreOffice.*QI_SOFFICE"):
        extract_legacy.convert_doc_to_docx(b"x", soffice="definitely-not-installed-xyz")


@needs_libreoffice
def test_a_corrupt_doc_fails_cleanly(tmp_path):
    with pytest.raises(RuntimeError, match="could not convert"):
        extract_legacy.convert_doc_to_docx(b"this is not a word document", timeout=60)


@pytest.mark.skipif(sys.platform == "win32", reason="uses a POSIX shell script")
def test_a_hanging_conversion_is_stopped_after_the_timeout(tmp_path):
    fake = tmp_path / "soffice"
    fake.write_text("#!/bin/sh\nsleep 30\n")
    fake.chmod(0o755)

    with pytest.raises(RuntimeError, match="timed out"):
        extract_legacy.convert_doc_to_docx(OLE2_HEADER + b"junk", soffice=str(fake), timeout=1)


# ------------------------------------------------------------------------- pdf

def test_extract_pdf_returns_one_paragraph_per_line_with_page_numbers():
    pdf = make_pdf([["CONTEST 3", "PHYSICS"], ["ROUND 1", "1. State Newton's first law."]])

    document = extract_legacy.extract_pdf(record_for("x/Contest 3.pdf", ".pdf"), pdf)

    paragraphs = [b for b in document["blocks"] if b["type"] == "paragraph"]
    assert [b["text"] for b in paragraphs] == [
        "CONTEST 3", "PHYSICS", "ROUND 1", "1. State Newton's first law.",
    ]
    assert [b["page"] for b in paragraphs] == [1, 1, 2, 2]
    assert all(b["images"] == [] and b["style"] is None for b in paragraphs)
    assert document["document_id"] == sha(pdf)[:16]
    assert document["source"]["extension"] == ".pdf"
    assert document["statistics"]["pages"] == 2
    assert document["statistics"]["paragraphs"] == 4
    assert document["conversion"]["method"] == "pymupdf"


def test_pdf_pages_with_only_an_image_are_flagged_as_needing_ocr():
    pdf = make_pdf([["ROUND 1", "1. A question here?"], []], image_only_pages={1})

    document = extract_legacy.extract_pdf(record_for("x/scan.pdf", ".pdf"), pdf)

    assert document["statistics"]["pages_without_text"] == [2]
    assert document["statistics"]["needs_ocr"] is True


def test_a_normal_pdf_does_not_need_ocr():
    pdf = make_pdf([["ROUND 1", "1. A question here?"]])

    document = extract_legacy.extract_pdf(record_for("x/a.pdf", ".pdf"), pdf)

    assert document["statistics"]["pages_without_text"] == []
    assert document["statistics"]["needs_ocr"] is False


def test_a_corrupt_pdf_fails_cleanly():
    with pytest.raises(ValueError, match="PDF"):
        extract_legacy.extract_pdf(record_for("x/bad.pdf", ".pdf"), b"%PDF-1.4 garbage")


def test_extracted_pdf_goes_through_the_unchanged_segmenter():
    pdf = make_pdf([[
        "CONTEST 4", "CHEMISTRY", "ROUND 1",
        "1. Name the gas that turns lime water milky.", "Answer: Carbon dioxide",
    ]])

    document = extract_legacy.extract_pdf(
        record_for("SMQ BIBLES/NSMQ 2018/CHEMISTRY/Contest 4.pdf", ".pdf"), pdf
    )

    records = seg.flatten(seg.segment(document))
    assert [(r["question_text"], r["answer"]) for r in records] == [
        ("Name the gas that turns lime water milky.", "Carbon dioxide"),
    ]
    assert records[0]["metadata"]["year"] == 2018
    assert records[0]["metadata"]["subject"] == "chemistry"


# ----------------------------------------------------------------- batch run

@pytest.fixture
def library(tmp_path, monkeypatch, doc_bytes):
    """A tiny raw collection + unified_corpus.csv, with all paths patched."""

    raw = tmp_path / "raw"
    (raw / "NSMQ 2019" / "PHYSICS").mkdir(parents=True)
    (raw / "NSMQ 2019" / "PHYSICS" / "CONTEST 3.doc").write_bytes(doc_bytes)
    (raw / "NSMQ 2019" / "PHYSICS" / "CONTEST 4.pdf").write_bytes(
        make_pdf([["CONTEST 4", "PHYSICS", "ROUND 1", "1. Name the unit of energy.", "Answer: Joule"]])
    )
    (raw / "NSMQ 2019" / "PHYSICS" / "BROKEN.doc").write_bytes(b"not a word file")
    (raw / "NSMQ 2019" / "PHYSICS" / "CONTEST 5.docx").write_bytes(make_docx_bytes(["x"]))
    (raw / "NSMQ 2019" / "PHYSICS" / "table.xls").write_bytes(b"xls")

    rows = [
        ("NSMQ 2019/PHYSICS/CONTEST 3.doc", ".doc"),
        ("NSMQ 2019/PHYSICS/CONTEST 4.pdf", ".pdf"),
        ("NSMQ 2019/PHYSICS/BROKEN.doc", ".doc"),
        ("NSMQ 2019/PHYSICS/CONTEST 5.docx", ".docx"),
        ("NSMQ 2019/PHYSICS/table.xls", ".xls"),
    ]
    corpus = tmp_path / "unified_corpus.csv"
    with corpus.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=[
            "canonical_source_type", "canonical_path", "canonical_filename", "canonical_extension",
        ])
        writer.writeheader()
        for path, extension in rows:
            writer.writerow(record_for(path, extension))

    monkeypatch.setattr(bed, "RAW_ROOT", raw)
    monkeypatch.setattr(extract_legacy, "CORPUS_FILE", corpus)
    monkeypatch.setattr(extract_legacy, "OUTPUT_DIR", tmp_path / "documents")
    monkeypatch.setattr(extract_legacy, "REPORT_FILE", tmp_path / "legacy_report.csv")
    return tmp_path


def read_report(library):
    with (library / "legacy_report.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@needs_libreoffice
def test_batch_extracts_doc_and_pdf_reports_failures_and_skips_the_rest(library, capsys):
    code = extract_legacy.main([])

    report = {row["source"].rsplit("/", 1)[-1]: row for row in read_report(library)}
    assert report["CONTEST 3.doc"]["status"] == "success"
    assert report["CONTEST 4.pdf"]["status"] == "success"
    assert report["BROKEN.doc"]["status"] == "failed"
    assert "could not convert" in report["BROKEN.doc"]["error"]
    assert set(report) == {"CONTEST 3.doc", "CONTEST 4.pdf", "BROKEN.doc"}, ".docx/.xls are not this tool's job"
    assert code == 1, "a non-zero exit code signals that something failed"
    assert len(list((library / "documents").glob("*.json"))) == 2
    assert "Failed: 1" in capsys.readouterr().out


@needs_libreoffice
def test_batch_output_feeds_the_segmenter_end_to_end(library, monkeypatch):
    extract_legacy.main([])

    monkeypatch.setattr(seg, "DOCUMENT_DIR", library / "documents")
    monkeypatch.setattr(seg, "OUTPUT_DIR", library / "seg")
    monkeypatch.setattr(seg, "FLAT_OUTPUT", library / "v2.jsonl")
    seg.process_all()

    records = [json.loads(line) for line in (library / "v2.jsonl").read_text("utf-8").splitlines()]
    assert sorted(r["question_text"] for r in records) == [
        "Name the lens used to correct short-sightedness.",
        "Name the unit of energy.",
        "State Newton's first law of motion.",
    ]
    assert {r["metadata"]["year"] for r in records} == {2019}


@needs_libreoffice
def test_batch_limit_and_extension_filter(library):
    extract_legacy.main(["--only", ".pdf"])

    assert [r["source"].rsplit("/", 1)[-1] for r in read_report(library)] == ["CONTEST 4.pdf"]

    extract_legacy.main(["--limit", "1"])

    assert len(read_report(library)) == 1


@needs_libreoffice
def test_batch_run_is_repeatable_and_does_not_duplicate_documents(library):
    extract_legacy.main(["--only", ".doc", "--limit", "1"])
    first = sorted(p.name for p in (library / "documents").glob("*.json"))

    extract_legacy.main(["--only", ".doc", "--limit", "1"])

    assert sorted(p.name for p in (library / "documents").glob("*.json")) == first


# ---------------------------------------------------------------------- config

def test_soffice_location_is_configurable(monkeypatch):
    import importlib

    monkeypatch.delenv("QI_SOFFICE", raising=False)
    importlib.reload(config)
    assert config.SOFFICE is None

    monkeypatch.setenv("QI_SOFFICE", "/opt/lo/soffice")
    importlib.reload(config)
    assert config.SOFFICE == "/opt/lo/soffice"

    monkeypatch.delenv("QI_SOFFICE")
    importlib.reload(config)


def test_pdf_documents_use_the_same_headers_footers_shape_as_docx():
    document = extract_legacy.extract_pdf(record_for("x/a.pdf", ".pdf"), make_pdf([["ROUND 1"]]))

    assert document["headers_footers"] == {"headers": {}, "footers": {}}
