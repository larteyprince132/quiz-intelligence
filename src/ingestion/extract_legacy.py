"""Extract the legacy sources the .docx pipeline skips: Word 97 ``.doc`` and PDF.

The output is the SAME document JSON that ``batch_extract_docx`` writes
(``data/processed/documents/<id>.json``), so the unchanged segmenter and
deduplication stages pick these files up with no other change.

* ``.doc``  -> converted to ``.docx`` with LibreOffice (headless), then read by
  the existing ``.docx`` extractor. Install LibreOffice, or point
  ``QI_SOFFICE`` at ``soffice`` / ``soffice.exe``.
* ``.pdf``  -> text read locally with PyMuPDF, one paragraph per text line.
  Pages that contain only images (scans) are reported as needing OCR; they are
  NOT guessed at.

The document id is derived from the ORIGINAL file's bytes, so re-running gives
the same ids. Nothing here calls any online service.

    python -m src.ingestion.extract_legacy                 # all .doc and .pdf
    python -m src.ingestion.extract_legacy --only .pdf --limit 5
"""

import argparse
import csv
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

# Allow launching this file directly (python path/to/script.py) as well as
# with `python -m`: make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import config  # noqa: E402
from src.ingestion import batch_extract_docx as bed  # noqa: E402

CORPUS_FILE = config.DATA_DIR / "unified_corpus.csv"
OUTPUT_DIR = config.PROCESSED_DIR / "documents"
REPORT_FILE = config.PROCESSED_DIR / "legacy_extraction_report.csv"

SUPPORTED_EXTENSIONS = (".doc", ".pdf")

_WINDOWS_SOFFICE_PATHS = (
    r"C:\Program Files\LibreOffice\program\soffice.exe",
    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
)

# A ".doc" is normally an OLE2 compound file; some are really RTF or .docx.
_WORD_SIGNATURES = (
    b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",
    b"{\\rtf",
    b"PK\x03\x04",
)

REPORT_COLUMNS = [
    "status", "extension", "document_id", "source_type", "source",
    "paragraphs", "pages", "needs_ocr", "output", "error",
]


# ---------------------------------------------------------------------- .doc

def find_soffice(explicit=None):
    requested = explicit or config.SOFFICE

    if requested:
        found = shutil.which(requested) or (
            requested if Path(requested).exists() else None
        )

        if found:
            return found

    else:
        for name in ("soffice", "libreoffice"):
            found = shutil.which(name)

            if found:
                return found

        for candidate in _WINDOWS_SOFFICE_PATHS:
            if Path(candidate).exists():
                return candidate

    raise RuntimeError(
        "LibreOffice (soffice) was not found. Install LibreOffice, or set "
        "QI_SOFFICE to the full path of soffice (Windows example: "
        r"C:\Program Files\LibreOffice\program\soffice.exe)."
    )


def _kill(process):
    try:
        if os.name == "nt":
            process.kill()
        else:
            os.killpg(process.pid, signal.SIGKILL)

    except ProcessLookupError:
        pass

    process.communicate()


def convert_doc_to_docx(source_bytes, soffice=None, timeout=180):
    """Convert one legacy Word file to .docx bytes with headless LibreOffice."""

    executable = find_soffice(soffice)

    if not source_bytes.startswith(_WORD_SIGNATURES):
        raise RuntimeError(
            "LibreOffice could not convert this file: it is not a Word "
            "document (unrecognised file signature)."
        )

    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        source = work / "input.doc"
        output_dir = work / "out"

        source.write_bytes(source_bytes)

        command = [
            executable,
            "--headless",
            "--norestore",
            f"-env:UserInstallation={(work / 'profile').as_uri()}",
            "--convert-to", "docx",
            "--outdir", str(output_dir),
            str(source),
        ]

        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=(os.name != "nt"),
        )

        try:
            _, stderr = process.communicate(timeout=timeout)

        except subprocess.TimeoutExpired:
            _kill(process)

            raise RuntimeError(
                f"LibreOffice timed out after {timeout}s converting a .doc file."
            ) from None

        converted = output_dir / "input.docx"

        if not converted.exists():
            raise RuntimeError(
                "LibreOffice could not convert this .doc file"
                + (f": {stderr.strip()[:300]}" if stderr and stderr.strip() else ".")
            )

        return converted.read_bytes()


def extract_doc(record, source_bytes, soffice=None, timeout=180):
    converted = convert_doc_to_docx(source_bytes, soffice=soffice, timeout=timeout)

    document = bed.extract_docx(record, converted)

    # Identify the document by the ORIGINAL file, not by the converted bytes
    # (a .docx zip is not byte-for-byte reproducible between conversions).
    original_hash = bed.sha256_bytes(source_bytes)

    document["sha256"] = original_hash
    document["document_id"] = original_hash[:16]
    document["conversion"] = {
        "method": "libreoffice",
        "from": ".doc",
        "to": ".docx",
    }

    return document


# ----------------------------------------------------------------------- pdf

def extract_pdf(record, source_bytes):
    try:
        import pymupdf

    except ImportError as error:  # pragma: no cover - requirements cover this
        raise RuntimeError(
            "PyMuPDF is required to read PDF files: pip install pymupdf"
        ) from error

    try:
        pdf = pymupdf.open(stream=source_bytes, filetype="pdf")

    except Exception as error:
        raise ValueError(f"Could not read this PDF: {error}") from error

    with pdf:

        if pdf.page_count == 0:
            raise ValueError("Could not read this PDF: it has no pages.")

        blocks = []
        pages_without_text = []
        image_count = 0

        for page_number, page in enumerate(pdf, start=1):

            lines = [
                " ".join(line.split())
                for line in page.get_text("text").splitlines()
            ]

            lines = [line for line in lines if line]

            images = page.get_images(full=True)

            image_count += len(images)

            if not lines and images:
                pages_without_text.append(page_number)

            for line in lines:
                blocks.append({
                    "type": "paragraph",
                    "text": line,
                    "style": None,
                    "images": [],
                    "page": page_number,
                })

        page_count = pdf.page_count

    source_hash = bed.sha256_bytes(source_bytes)

    return {
        "document_id": source_hash[:16],
        "sha256": source_hash,
        "source": {
            "source_type": record["canonical_source_type"],
            "canonical_path": record["canonical_path"],
            "canonical_filename": record["canonical_filename"],
            "extension": record["canonical_extension"],
        },
        "blocks": blocks,
        "headers_footers": {"headers": {}, "footers": {}},
        "media": [],
        "conversion": {"method": "pymupdf"},
        "statistics": {
            "paragraphs": len(blocks),
            "tables": 0,
            "media_files": image_count,
            "paragraphs_with_images": 0,
            "pages": page_count,
            "pages_without_text": pages_without_text,
            "needs_ocr": bool(pages_without_text),
        },
    }


# --------------------------------------------------------------------- batch

def process_record(record, soffice=None, timeout=180):
    extension = record["canonical_extension"].lower()
    source_bytes = bed.read_source_bytes(record)

    if extension == ".doc":
        document = extract_doc(record, source_bytes, soffice=soffice, timeout=timeout)

    elif extension == ".pdf":
        document = extract_pdf(record, source_bytes)

    else:
        raise ValueError(f"Unsupported extension: {extension}")

    document["metadata_hints"] = {
        "years_from_path": bed.extract_year_hints(
            record["canonical_path"] + " " + record["canonical_filename"]
        ),
    }

    output_file = OUTPUT_DIR / f"{document['document_id']}.json"

    with output_file.open("w", encoding="utf-8") as file:
        json.dump(document, file, ensure_ascii=False, indent=2)

    return document, output_file


def load_records(extensions, limit=None):
    with CORPUS_FILE.open("r", encoding="utf-8", newline="") as file:
        records = [
            row for row in csv.DictReader(file)
            if row["canonical_extension"].lower() in extensions
        ]

    return records[:limit] if limit else records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--only", action="append", choices=SUPPORTED_EXTENSIONS,
        help="process only this extension (repeatable); default: .doc and .pdf",
    )
    parser.add_argument("--limit", type=int, help="process at most N documents")
    parser.add_argument("--soffice", help="path to soffice (overrides QI_SOFFICE)")
    parser.add_argument("--timeout", type=int, default=180, help="seconds per .doc conversion")
    args = parser.parse_args(argv)

    extensions = set(args.only or SUPPORTED_EXTENSIONS)
    records = load_records(extensions, args.limit)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)

    print("=" * 70)
    print("LEGACY EXTRACTION (.doc via LibreOffice, .pdf via PyMuPDF)")
    print("=" * 70)
    print(f"\nDocuments to process: {len(records)}")

    rows = []
    succeeded = failed = needs_ocr = 0

    for record in records:
        row = dict.fromkeys(REPORT_COLUMNS, "")
        row.update(
            extension=record["canonical_extension"].lower(),
            source_type=record["canonical_source_type"],
            source=record["canonical_path"],
        )

        try:
            document, output_file = process_record(
                record, soffice=args.soffice, timeout=args.timeout
            )

            statistics = document["statistics"]

            row.update(
                status="success",
                document_id=document["document_id"],
                paragraphs=statistics["paragraphs"],
                pages=statistics.get("pages", ""),
                needs_ocr=statistics.get("needs_ocr", False),
                output=str(output_file),
            )

            succeeded += 1
            needs_ocr += bool(statistics.get("needs_ocr"))

        except Exception as error:
            row.update(status="failed", error=f"{type(error).__name__}: {error}")
            failed += 1
            print(f"FAILED {record['canonical_path']}: {error}")

        rows.append(row)

    with REPORT_FILE.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=REPORT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nSucceeded: {succeeded}")
    print(f"Failed: {failed}")
    print(f"PDFs needing OCR (scanned pages): {needs_ocr}")
    print(f"Report: {REPORT_FILE}")
    print(f"JSON directory: {OUTPUT_DIR}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
