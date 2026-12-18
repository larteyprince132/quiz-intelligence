"""Measure corpus quality: automatic checks, a review sample, error rates.

A real ERROR RATE needs a person to look at a random sample, so this tool has
three steps:

  checks   Cheap automatic checks over the WHOLE corpus (suspect rates).
  sample   Draw a reproducible, stratified random sample (default 200) and write
           ``audit_sample.csv`` with the original source text beside each
           question, plus blank verdict columns.
  report   After you fill the verdict columns, compute error rates with 95%
           confidence intervals, overall and by subject / question type.

Verdicts: y = correct, n = wrong, na = not applicable, blank = not reviewed.

    python -m src.tools.audit_corpus checks
    python -m src.tools.audit_corpus sample --n 200 --seed 1
    python -m src.tools.audit_corpus report

Open the CSV in Excel, LibreOffice or Google Sheets (it is UTF-8 with a BOM).
Nothing here modifies the corpus.
"""

import argparse
import csv
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Allow launching this file directly (python path/to/script.py) as well as
# with `python -m`: make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import config  # noqa: E402

INPUT = config.CORPUS_PATH
RESOLVED_INPUT = config.PROCESSED_DIR / "question_records_v3_resolved.jsonl"
DOCUMENT_DIR = config.PROCESSED_DIR / "documents"
AUDIT_DIR = config.PROCESSED_DIR / "audit"

SAMPLE_FILE_NAME = "audit_sample.csv"

VERDICT_COLUMNS = ["seg_ok", "answer_ok", "subject_ok", "year_ok", "type_ok"]

SAMPLE_COLUMNS = [
    "audit_id", "question_id", "subject", "question_type", "years",
    "source_document_id", "source_path", "source_blocks",
    "question_text", "answer", "solution", "auto_flags", "source_excerpt",
    *VERDICT_COLUMNS, "notes",
]

FIELD_LABELS = {
    "seg_ok": "Segmentation",
    "answer_ok": "Answer",
    "subject_ok": "Subject",
    "year_ok": "Year",
    "type_ok": "Question type",
}

MIN_REVIEWED_ROWS = 30

_HEADING = re.compile(r"\b(?:ROUND\s+[1-5]|CONTEST\s+\d+|PRE\s*C\s*\d+)\b", re.IGNORECASE)
_ANSWER_MARKER = re.compile(r"\b(?:ANSWER|ANS)\s*[:=]", re.IGNORECASE)
_NUMBERING = re.compile(r"^\s*\d{1,3}[.)]\s+\S")
_MOJIBAKE = ("â€", "Ã", "Â")

_YES = {"y", "yes", "1", "true", "ok"}
_NO = {"n", "no", "0", "false"}
_NOT_APPLICABLE = {"na", "n/a"}


# ---------------------------------------------------------------- auto checks

def auto_checks(record):
    question = record.get("question_text") or ""
    answer = record.get("answer") or ""
    metadata = record.get("metadata") or {}

    flags = []

    if len(question.strip()) < 15:
        flags.append("question_too_short")

    if len(question) > 500:
        flags.append("question_very_long")

    if not answer.strip():
        flags.append("no_answer")

    if len(answer) > 300:
        flags.append("answer_very_long")

    if _HEADING.search(question):
        flags.append("heading_in_question")

    if _ANSWER_MARKER.search(question):
        flags.append("answer_marker_in_question")

    if _NUMBERING.match(question):
        flags.append("numbering_in_question")

    if any(marker in question or marker in answer for marker in _MOJIBAKE):
        flags.append("mojibake")

    if not metadata.get("subject"):
        flags.append("subject_unknown")

    years = record.get("years")
    has_year = bool(years) if years is not None else metadata.get("year") is not None

    if not has_year:
        flags.append("year_unknown")

    return flags


def checks_report(records):
    counts = Counter()
    examples = defaultdict(list)
    flagged = 0
    total = 0

    for record in records:
        total += 1
        flags = auto_checks(record)
        flagged += bool(flags)

        for flag in flags:
            counts[flag] += 1

            if len(examples[flag]) < 10:
                examples[flag].append(record.get("question_id"))

    return {
        "records": total,
        "records_with_any_flag": flagged,
        "flags": {
            flag: {"count": count, "rate": round(count / total, 4) if total else None}
            for flag, count in sorted(counts.items())
        },
        "examples": dict(sorted(examples.items())),
    }


# ----------------------------------------------------------------- statistics

def wilson_interval(errors, reviewed, z=1.96):
    """95% Wilson score interval for a proportion; (None, None) if n == 0."""

    if reviewed == 0:
        return (None, None)

    p = errors / reviewed
    denominator = 1 + z * z / reviewed
    centre = (p + z * z / (2 * reviewed)) / denominator
    margin = (
        z * math.sqrt(p * (1 - p) / reviewed + z * z / (4 * reviewed * reviewed))
        / denominator
    )

    return (
        round(max(0.0, centre - margin), 4),
        round(min(1.0, centre + margin), 4),
    )


# ------------------------------------------------------------------- sampling

def _stratum(record):
    return (
        str((record.get("metadata") or {}).get("subject") or "unknown"),
        str(record.get("question_type") or "standard"),
    )


def draw_sample(records, n, seed=1):
    """A reproducible random sample, stratified by subject and question type
    (every non-empty stratum is represented once n allows it)."""

    records = list(records)

    if len(records) <= n:
        return records

    strata = defaultdict(list)

    for record in records:
        strata[_stratum(record)].append(record)

    keys = sorted(strata)
    total = len(records)

    allocation = {key: 0 for key in keys}

    if n >= len(keys):
        allocation = {key: 1 for key in keys}

    target = {key: n * len(strata[key]) / total for key in keys}

    while sum(allocation.values()) < n:
        open_keys = [key for key in keys if allocation[key] < len(strata[key])]

        best = max(open_keys, key=lambda key: (target[key] - allocation[key], key))
        allocation[best] += 1

    rng = random.Random(seed)

    sample = []

    for key in keys:
        sample.extend(rng.sample(strata[key], allocation[key]))

    rng.shuffle(sample)

    return sample


def _first_source(record):
    sources = record.get("sources") or []

    if sources:
        return sources[0]

    return record.get("source") or {}


def sample_row(audit_id, record, get_document):
    source = _first_source(record)
    document_id = source.get("document_id")
    document = get_document(document_id) if document_id else None

    start = source.get("start_block")
    end = source.get("end_block") or start

    excerpt = ""
    path = ""

    if document:
        path = (document.get("source") or {}).get("canonical_path", "")

        if start:
            blocks = document.get("blocks", [])[max(0, start - 2): end + 1]
            excerpt = " ¶ ".join(
                block.get("text", "")
                for block in blocks
                if block.get("type") == "paragraph" and block.get("text")
            )

    years = record.get("years")

    if years is None:
        year = (record.get("metadata") or {}).get("year")
        years = [year] if year is not None else []

    row = dict.fromkeys(SAMPLE_COLUMNS, "")
    row.update(
        audit_id=audit_id,
        question_id=record.get("question_id", ""),
        subject=(record.get("metadata") or {}).get("subject") or "",
        question_type=record.get("question_type") or "standard",
        years=";".join(str(y) for y in years),
        source_document_id=document_id or "",
        source_path=path,
        source_blocks=f"{start}-{end}" if start else "",
        question_text=record.get("question_text") or "",
        answer=record.get("answer") or "",
        solution=record.get("solution") or "",
        auto_flags=";".join(auto_checks(record)),
        source_excerpt=excerpt,
    )

    return row


# --------------------------------------------------------------------- report

def _verdict(value):
    value = (value or "").strip().lower()

    if not value:
        return "unreviewed"

    if value in _YES:
        return "ok"

    if value in _NO:
        return "error"

    if value in _NOT_APPLICABLE:
        return "na"

    return "invalid"


def review_report(rows):
    fields = {}
    by_subject = defaultdict(lambda: defaultdict(lambda: {"reviewed": 0, "errors": 0}))
    by_type = defaultdict(lambda: defaultdict(lambda: {"reviewed": 0, "errors": 0}))
    examples = defaultdict(list)
    invalid = Counter()

    reviewed_rows = sum(
        1 for row in rows
        if any(_verdict(row.get(field)) != "unreviewed" for field in VERDICT_COLUMNS)
    )

    for field in VERDICT_COLUMNS:
        tally = Counter()

        for row in rows:
            verdict = _verdict(row.get(field))
            tally[verdict] += 1

            if verdict in ("ok", "error"):
                subject = row.get("subject") or "unknown"
                question_type = row.get("question_type") or "standard"

                for group, key in ((by_subject, subject), (by_type, question_type)):
                    cell = group[key][field]
                    cell["reviewed"] += 1
                    cell["errors"] += verdict == "error"

            if verdict == "error" and len(examples[field]) < 10:
                examples[field].append({
                    "question_id": row.get("question_id"),
                    "notes": row.get("notes") or "",
                })

            if verdict == "invalid":
                invalid[field] += 1

        reviewed = tally["ok"] + tally["error"]
        low, high = wilson_interval(tally["error"], reviewed)

        fields[field] = {
            "label": FIELD_LABELS[field],
            "reviewed": reviewed,
            "errors": tally["error"],
            "error_rate": round(tally["error"] / reviewed, 4) if reviewed else None,
            "ci95": [low, high],
            "not_applicable": tally["na"],
            "unreviewed": tally["unreviewed"] + tally["invalid"],
        }

    warnings = []

    if reviewed_rows == 0:
        warnings.append(
            "No reviewed rows: fill the verdict columns (y / n / na) in the sample CSV first."
        )
    elif reviewed_rows < MIN_REVIEWED_ROWS:
        warnings.append(
            f"Sample too small: only {reviewed_rows} rows reviewed, so the "
            "confidence intervals are wide (aim for 200)."
        )

    for field, count in invalid.items():
        warnings.append(f"{count} unrecognised verdict(s) in {field} (use y, n or na).")

    return {
        "rows": len(rows),
        "reviewed_rows": reviewed_rows,
        "fields": fields,
        "by_subject": {k: dict(v) for k, v in sorted(by_subject.items())},
        "by_question_type": {k: dict(v) for k, v in sorted(by_type.items())},
        "examples": dict(examples),
        "warnings": warnings,
    }


# ------------------------------------------------------------------------ cli

def load_records():
    path = RESOLVED_INPUT if RESOLVED_INPUT.exists() else INPUT

    with path.open("r", encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()], path


def make_document_loader():
    cache = {}

    def load(document_id):
        if document_id not in cache:
            path = DOCUMENT_DIR / f"{document_id}.json"
            try:
                cache[document_id] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                cache[document_id] = None

        return cache[document_id]

    return load


def _run_checks():
    records, path = load_records()
    report = checks_report(records)
    report["input"] = str(path)

    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    (AUDIT_DIR / "auto_checks.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"Records checked: {report['records']}  (input: {path})")
    print(f"Records with at least one suspect flag: {report['records_with_any_flag']}")

    for flag, data in report["flags"].items():
        print(f"  {flag:<28} {data['count']:>7}  {data['rate']:.1%}")

    print(f"\nReport: {AUDIT_DIR / 'auto_checks.json'}")
    return 0


def _run_sample(n, seed, force):
    sample_path = AUDIT_DIR / SAMPLE_FILE_NAME

    if sample_path.exists() and not force:
        print(
            f"{sample_path} already exists and may contain your review. "
            "Use --force to replace it."
        )
        return 2

    records, path = load_records()
    get_document = make_document_loader()
    sample = draw_sample(records, n, seed)

    AUDIT_DIR.mkdir(parents=True, exist_ok=True)

    with sample_path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=SAMPLE_COLUMNS)
        writer.writeheader()

        for index, record in enumerate(sample, start=1):
            writer.writerow(sample_row(index, record, get_document))

    print(f"Sampled {len(sample)} of {len(records)} records (seed {seed}) from {path}")
    print(f"Review file: {sample_path}")
    print("Fill seg_ok, answer_ok, subject_ok, year_ok, type_ok with y / n / na, then run: report")
    return 0


def _run_report(file_path):
    sample_path = Path(file_path) if file_path else AUDIT_DIR / SAMPLE_FILE_NAME

    if not sample_path.exists():
        print(f"No sample found at {sample_path}. Run the 'sample' step first.")
        return 2

    with sample_path.open("r", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))

    report = review_report(rows)

    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    (AUDIT_DIR / "audit_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"Rows: {report['rows']}   reviewed: {report['reviewed_rows']}\n")

    for data in report["fields"].values():
        if data["reviewed"]:
            low, high = data["ci95"]
            print(
                f"{data['label']:<14} {data['errors']:>3}/{data['reviewed']:<4} wrong "
                f"= {data['error_rate']:.1%}   95% CI {low:.1%} - {high:.1%}"
            )
        else:
            print(f"{data['label']:<14} not reviewed")

    for warning in report["warnings"]:
        print(f"\nWARNING: {warning}")

    print(f"\nReport: {AUDIT_DIR / 'audit_report.json'}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("checks", help="automatic checks over the whole corpus")

    sample = commands.add_parser("sample", help="draw the review sample")
    sample.add_argument("--n", type=int, default=200)
    sample.add_argument("--seed", type=int, default=1)
    sample.add_argument("--force", action="store_true", help="replace an existing sample")

    report = commands.add_parser("report", help="error rates from the reviewed sample")
    report.add_argument("--file", help="reviewed CSV (default: the sample file)")

    args = parser.parse_args(argv)

    if args.command == "checks":
        return _run_checks()

    if args.command == "sample":
        return _run_sample(args.n, args.seed, args.force)

    return _run_report(args.file)


if __name__ == "__main__":
    sys.exit(main())
