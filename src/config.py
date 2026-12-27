r"""Central, environment-overridable paths.

Defaults are project-relative, so nothing in the repository depends on one
person's machine. Set these variables to point at your own folders:

  QI_RAW_ROOT     folder holding the raw "SMQ BIBLES" collection
                  (default: ./data/raw, which is git-ignored)
  QI_SAMPLE_DOCX  a single sample .docx used by extract_docx.py
                  (default: <raw root>/sample.docx)
  QI_SOFFICE      path to LibreOffice's `soffice` (used to convert legacy .doc
                  files); default: found on PATH or in the usual install folders
  QI_MODEL_BULK / QI_MODEL_ANALYSIS
                  Claude model ids for cheap bulk work (default claude-haiku-5-5) and
                  analysis/generation (default claude-opus-5-6, the strongest model
                  whose cost fits the approved narrative budget; claude-fable-5-2 is
                  more capable but costs twice as much: raise the cap first)
  QI_LLM_GRADING  set to 1 to let the app use Claude for ambiguous answers
                  (off by default; spend is capped by data/llm_budget.json)
  QI_STATE_DB     the persistent state database: LLM usage log now, students
                  later (default: <data>/state/state.sqlite; git-ignored)
  QI_DATA_DIR     data directory (default: ./data)
  QI_CORPUS_PATH  the question corpus JSONL
                  (default: <data>/processed/question_records_v3.jsonl)

Example (PowerShell):  $env:QI_RAW_ROOT = "D:\SMQ BIBLES"
Example (bash):        export QI_RAW_ROOT="$HOME/SMQ BIBLES"
"""

import os
from pathlib import Path

RAW_ROOT = Path(os.environ.get("QI_RAW_ROOT", "data/raw"))

SAMPLE_DOCX = Path(
    os.environ.get("QI_SAMPLE_DOCX", RAW_ROOT / "sample.docx")
)

SOFFICE = os.environ.get("QI_SOFFICE") or None

DATA_DIR = Path(os.environ.get("QI_DATA_DIR", "data"))

PROCESSED_DIR = DATA_DIR / "processed"

CORPUS_PATH = Path(
    os.environ.get(
        "QI_CORPUS_PATH",
        PROCESSED_DIR / "question_records_v3.jsonl",
    )
)

AI_OUTPUT_DIR = PROCESSED_DIR / "ai_outputs"

# Model aliases used by src/llm: "bulk" is cheap and fast, "analysis" is stronger.
MODELS = {
    "bulk": os.environ.get("QI_MODEL_BULK", "claude-haiku-5-5"),
    "analysis": os.environ.get("QI_MODEL_ANALYSIS", "claude-opus-5-6"),
}

# Derived from the JSONL files and safe to delete and rebuild.
CORPUS_DB = PROCESSED_DIR / "corpus.sqlite"

# NOT rebuildable (LLM spend log now, student data later): never regenerated.
STATE_DB = Path(os.environ.get("QI_STATE_DB", DATA_DIR / "state" / "state.sqlite"))
