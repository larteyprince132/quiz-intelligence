"""Scripts must import cleanly however they are launched.

The README was empty, so users may run ``python src/ai/quiz_ai.py ...``
(a plain script path) or ``python -m src.ai.quiz_ai``. This emulates the
plain-script case: sys.path[0] is the script's own folder, and the working
directory is NOT the repository root.
"""

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent

SCRIPTS = [
    "src/ai/quiz_ai.py",
    "src/ingestion/inventory.py",
    "src/ingestion/archive_inventory.py",
    "src/ingestion/batch_extract_docx.py",
    "src/ingestion/extract_docx.py",
    "src/ingestion/extract_legacy.py",
    "src/processing/repair_metadata.py",
    "src/analysis/classify_topics.py",
    "src/analytics/priorities.py",
    "src/analytics/narrative.py",
    "src/db/corpus_db.py",
    "src/llm/status.py",
    "src/llm/smoke_test.py",
    "src/tools/audit_corpus.py",
    "src/tools/grading_eval.py",
    "src/tools/backup_data.py",
]

EMULATE_SCRIPT_LAUNCH = (
    "import runpy, sys; "
    "script = sys.argv[1]; "
    "sys.path[0] = str(__import__('pathlib').Path(script).parent); "
    "runpy.run_path(script, run_name='imported_not_main')"
)


@pytest.mark.parametrize("script", SCRIPTS)
def test_script_imports_when_launched_by_path_from_any_directory(script, tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", EMULATE_SCRIPT_LAUNCH, str(REPO / script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr


def test_quiz_ai_help_runs_as_a_module():
    result = subprocess.run(
        [sys.executable, "-m", "src.ai.quiz_ai", "--help"],
        cwd=REPO,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "generate" in result.stdout
