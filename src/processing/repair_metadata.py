"""Resolve question metadata from evidence: a year is known or it is unknown.

The v2 segmenter takes the year from the first four-digit number in a file's
path, which is wrong when a path contains several years, and the dedup stage
keeps ONE metadata record per canonical question even when the question
appeared in several seasons. This stage re-derives metadata per appearance:

* year   : agreeing evidence from the path and from title/header lines in the
           document body. Missing, ambiguous or conflicting evidence leaves it
           UNKNOWN (never guessed) and lists the document for manual review.
* subject, contest, round : taken from the segmenter; the path only fills a
           missing subject, and a disagreement is flagged, not resolved.

It never modifies the v3 corpus. It writes ``question_records_v3_resolved.jsonl``
(the v3 records plus ``appearances`` and ``years``), a summary report and
``metadata_review.csv``. To settle a document yourself, add a row to
``data/metadata_overrides.csv`` (columns: document_id,year,subject) and re-run.

    python -m src.processing.repair_metadata
"""

import argparse
import copy
import csv
import json
import re
import sys
from collections import Counter, namedtuple
from pathlib import Path

# Allow launching this file directly (python path/to/script.py) as well as
# with `python -m`: make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import config  # noqa: E402
from src.parsing.segment_v2 import infer_subject  # noqa: E402

INPUT = config.CORPUS_PATH
DOCUMENT_DIR = config.PROCESSED_DIR / "documents"
OVERRIDES_FILE = config.DATA_DIR / "metadata_overrides.csv"
OUTPUT = config.PROCESSED_DIR / "question_records_v3_resolved.jsonl"
REPORT_FILE = config.PROCESSED_DIR / "metadata_repair_report.json"
REVIEW_FILE = config.PROCESSED_DIR / "metadata_review.csv"

YEAR_MIN = 1990
YEAR_MAX = 2035

# Only the top of a document is searched, and only lines that look like a
# title or header: question text is full of quantities such as "1500 kg".
TITLE_SCAN_LIMIT = 25
TITLE_MAX_LENGTH = 120
TITLE_KEYWORDS = re.compile(
    r"nsmq|national science|science (?:and|&) maths|maths quiz|quiz|contest"
    r"|regional|zonal|season|finals?",
    re.IGNORECASE,
)

_YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")

Evidence = namedtuple("Evidence", "path path_years body_years")

YearResolution = namedtuple(
    "YearResolution", "year source confidence flags candidates"
)

REVIEW_REASONS = ("year_ambiguous", "year_conflict", "year_unknown", "document_missing")


# ------------------------------------------------------------------ evidence

def plausible_years(text):
    return {
        int(match)
        for match in _YEAR.findall(text or "")
        if YEAR_MIN <= int(match) <= YEAR_MAX
    }


def _is_title_line(text):
    text = " ".join((text or "").split())

    return (
        bool(text)
        and len(text) <= TITLE_MAX_LENGTH
        and not text.endswith("?")
        and bool(TITLE_KEYWORDS.search(text))
    )


def document_evidence(document):
    """The year evidence in one extracted document (path + title lines)."""

    path = (document.get("source") or {}).get("canonical_path", "")

    body_years = set()

    sections = document.get("headers_footers") or {}

    for group in ("headers", "footers"):
        for lines in (sections.get(group) or {}).values():
            for line in lines:
                body_years |= plausible_years(line)

    paragraphs = [
        block.get("text", "")
        for block in document.get("blocks", [])
        if block.get("type") == "paragraph" and block.get("text", "").strip()
    ]

    for line in paragraphs[:TITLE_SCAN_LIMIT]:
        if _is_title_line(line):
            body_years |= plausible_years(line)

    return Evidence(path, plausible_years(path), body_years)


# ---------------------------------------------------------------------- year

def resolve_year(path_years, body_years):
    path_years = set(path_years)
    body_years = set(body_years)

    if not path_years and not body_years:
        return YearResolution(None, None, None, ["year_unknown"], [])

    if len(path_years) == 1 and not body_years:
        return YearResolution(next(iter(path_years)), "path", "medium", [], [])

    if not path_years and len(body_years) == 1:
        return YearResolution(next(iter(body_years)), "body", "medium", [], [])

    if len(body_years) == 1 and body_years <= path_years:
        return YearResolution(next(iter(body_years)), "path+body", "high", [], [])

    candidates = sorted(path_years | body_years)

    disjoint = path_years and body_years and not (path_years & body_years)

    flag = "year_conflict" if disjoint else "year_ambiguous"

    return YearResolution(None, None, None, [flag], candidates)


# --------------------------------------------------------------- appearances

def _sources_of(record):
    sources = record.get("sources")

    if sources:
        return sources

    source = record.get("source") or {}

    if not source:
        return []

    return [{
        "question_id": record.get("question_id"),
        "document_id": source.get("document_id"),
        "start_block": source.get("start_block"),
        "end_block": source.get("end_block"),
        "metadata": record.get("metadata") or {},
    }]


def _resolve_appearance(source, evidence, override):
    metadata = source.get("metadata") or {}
    flags = []

    appearance = {
        "question_id": source.get("question_id"),
        "document_id": source.get("document_id"),
        "start_block": source.get("start_block"),
        "end_block": source.get("end_block"),
    }

    # ---- year
    year_candidates = []

    if override.get("year") is not None:
        year, year_source, year_confidence = int(override["year"]), "override", "high"

    elif evidence is None:
        flags.append("document_missing")
        year = metadata.get("year")

        if year is None:
            year_source = year_confidence = None
            flags.append("year_unknown")
        else:
            year_source, year_confidence = "segmenter", "unverified"

    else:
        resolution = resolve_year(evidence.path_years, evidence.body_years)
        year = resolution.year
        year_source = resolution.source
        year_confidence = resolution.confidence
        year_candidates = resolution.candidates
        flags.extend(resolution.flags)

    appearance.update(
        year=year,
        year_source=year_source,
        year_confidence=year_confidence,
    )

    if year_candidates:
        appearance["year_candidates"] = year_candidates

    # ---- subject
    section_subject = metadata.get("subject")
    path_subject = infer_subject(evidence.path) if evidence else None

    if override.get("subject"):
        subject, subject_source = override["subject"], "override"
    elif section_subject:
        subject, subject_source = section_subject, "section"

        if path_subject and path_subject != section_subject:
            flags.append("subject_conflict")
    elif path_subject:
        subject, subject_source = path_subject, "path"
    else:
        subject, subject_source = None, None
        flags.append("subject_unknown")

    appearance.update(subject=subject, subject_source=subject_source)

    # ---- contest and round (segmenter only; unknown stays unknown)
    for field in ("contest", "round"):
        value = metadata.get(field)
        appearance[field] = value

        if value is None:
            flags.append(f"{field}_unknown")

    appearance["flags"] = flags

    return appearance


def repair_record(record, get_evidence, overrides):
    """Return a copy of ``record`` with per-appearance resolved metadata.

    ``get_evidence(document_id)`` returns an ``Evidence`` or ``None``;
    ``overrides`` maps document_id -> {"year": ..., "subject": ...}.
    """

    repaired = copy.deepcopy(record)

    appearances = [
        _resolve_appearance(
            source,
            get_evidence(source.get("document_id")),
            overrides.get(source.get("document_id"), {}),
        )
        for source in _sources_of(record)
    ]

    repaired["appearances"] = appearances
    repaired["years"] = sorted(
        {a["year"] for a in appearances if a["year"] is not None}
    )

    return repaired


# --------------------------------------------------------------------- batch

def load_overrides(path):
    path = Path(path)

    if not path.exists():
        return {}

    overrides = {}

    with path.open("r", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            document_id = (row.get("document_id") or "").strip()

            if not document_id:
                continue

            entry = {}

            if (row.get("year") or "").strip():
                entry["year"] = int(row["year"])

            if (row.get("subject") or "").strip():
                entry["subject"] = row["subject"].strip().lower()

            overrides[document_id] = entry

    return overrides


def make_evidence_loader(document_dir):
    cache = {}

    def load(document_id):
        if document_id in cache:
            return cache[document_id]

        evidence = None
        path = Path(document_dir) / f"{document_id}.json"

        if document_id and path.exists():
            try:
                evidence = document_evidence(
                    json.loads(path.read_text(encoding="utf-8"))
                )

            except (OSError, ValueError):
                evidence = None

        cache[document_id] = evidence

        return evidence

    return load


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.parse_args(argv)

    overrides = load_overrides(OVERRIDES_FILE)
    get_evidence = make_evidence_loader(DOCUMENT_DIR)

    flag_counts = Counter()
    source_counts = Counter()
    review = {}
    documents = set()
    records = appearances = resolved = 0
    records_without_year = 0

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with INPUT.open("r", encoding="utf-8") as source, \
            OUTPUT.open("w", encoding="utf-8") as output:

        for line in source:
            if not line.strip():
                continue

            repaired = repair_record(json.loads(line), get_evidence, overrides)

            output.write(json.dumps(repaired, ensure_ascii=False) + "\n")

            records += 1
            records_without_year += not repaired["years"]

            for appearance in repaired["appearances"]:
                appearances += 1
                documents.add(appearance["document_id"])
                flag_counts.update(appearance["flags"])

                if appearance["year"] is not None:
                    resolved += 1
                    source_counts[appearance["year_source"]] += 1

                for reason in REVIEW_REASONS:
                    if reason in appearance["flags"]:
                        evidence = get_evidence(appearance["document_id"])
                        review[(appearance["document_id"], reason)] = {
                            "document_id": appearance["document_id"],
                            "reason": reason,
                            "path": evidence.path if evidence else "",
                            "candidates": ";".join(
                                str(y) for y in appearance.get("year_candidates", [])
                            ),
                        }

    report = {
        "records": records,
        "records_without_any_year": records_without_year,
        "appearances": appearances,
        "documents": len(documents),
        "year": {
            "resolved": resolved,
            "unresolved": appearances - resolved,
            "by_source": dict(sorted(source_counts.items())),
        },
        "flags": dict(sorted(flag_counts.items())),
        "documents_needing_review": len({d for d, _ in review}),
    }

    REPORT_FILE.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    with REVIEW_FILE.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file, fieldnames=["document_id", "reason", "path", "candidates"]
        )
        writer.writeheader()
        writer.writerows(sorted(review.values(), key=lambda r: (r["document_id"], r["reason"])))

    print("=" * 70)
    print("METADATA RESOLUTION")
    print("=" * 70)
    print(f"Records: {records}   Appearances: {appearances}   Documents: {len(documents)}")
    print(f"Year resolved: {resolved}   unresolved: {appearances - resolved}")
    print(f"Documents needing review: {report['documents_needing_review']}")
    print(f"\nResolved corpus: {OUTPUT}")
    print(f"Report:          {REPORT_FILE}")
    print(f"Review list:     {REVIEW_FILE}")
    print(f"Overrides file:  {OVERRIDES_FILE}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
