"""Central, environment-overridable paths.

Defaults keep today's layout, so nothing changes unless you set a variable:

  QI_RAW_ROOT     folder holding the raw "SMQ BIBLES" collection
  QI_SAMPLE_DOCX  a single sample .docx used by the inspector scripts
  QI_DATA_DIR     data directory (default: ./data)
  QI_CORPUS_PATH  the question corpus JSONL (default: <data>/processed/question_records_v3.jsonl)
"""

import os
from pathlib import Path

DEFAULT_RAW_ROOT = r"C:\Users\Prince\Downloads\SMQ BIBLES"
DEFAULT_SAMPLE_DOCX = (
    DEFAULT_RAW_ROOT
    + r"\SMQ BIBLES"
    + r"\2018 Eastern Regional Contests\CONTEST 1.docx"
)

RAW_ROOT = Path(os.environ.get("QI_RAW_ROOT", DEFAULT_RAW_ROOT))

SAMPLE_DOCX = Path(os.environ.get("QI_SAMPLE_DOCX", DEFAULT_SAMPLE_DOCX))

DATA_DIR = Path(os.environ.get("QI_DATA_DIR", "data"))

PROCESSED_DIR = DATA_DIR / "processed"

CORPUS_PATH = Path(
    os.environ.get(
        "QI_CORPUS_PATH",
        PROCESSED_DIR / "question_records_v3.jsonl",
    )
)

AI_OUTPUT_DIR = PROCESSED_DIR / "ai_outputs"
