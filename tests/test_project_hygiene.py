"""Packaging checks: a clean clone must be installable from requirements."""

import ast
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# import name -> distribution name, for third-party packages the code uses
DISTRIBUTIONS = {
    "streamlit": "streamlit",
    "anthropic": "anthropic",
    "lxml": "lxml",
    "pymupdf": "pymupdf",
}

FIRST_PARTY = {"src", "app", "tests"}


def requirement_names(path):
    names = set()

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        if line and not line.startswith("#"):
            names.add(re.split(r"[=<>~! \[;]", line, maxsplit=1)[0].lower().replace("_", "-"))

    return names


def imported_top_level_modules():
    modules = set()
    files = [REPO / "app.py", *sorted((REPO / "pages").glob("*.py")), *sorted((REPO / "src").rglob("*.py"))]

    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules.add(node.module.split(".")[0])

    return modules


def test_requirements_are_plain_utf8_text():
    raw = (REPO / "requirements.txt").read_bytes()

    assert not raw.startswith((b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf")), "no BOM / UTF-16"
    assert b"\x00" not in raw
    raw.decode("utf-8")


def test_every_third_party_import_is_declared_in_requirements():
    declared = requirement_names(REPO / "requirements.txt")
    third_party = {
        name for name in imported_top_level_modules()
        if name not in sys.stdlib_module_names and name not in FIRST_PARTY
    }

    unknown = third_party - set(DISTRIBUTIONS)
    assert not unknown, f"add {unknown} to DISTRIBUTIONS in this test and to requirements.txt"

    missing = {DISTRIBUTIONS[name] for name in third_party} - declared
    assert not missing, f"missing from requirements.txt: {sorted(missing)}"


def test_requirements_are_pinned_for_reproducible_installs():
    lines = [
        line.strip()
        for line in (REPO / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    assert lines
    assert all("==" in line for line in lines), lines


def test_dev_requirements_include_the_test_runner():
    dev = REPO / "requirements-dev.txt"

    assert dev.exists()
    assert "pytest" in requirement_names(dev)
    assert "-r requirements.txt" in dev.read_text(encoding="utf-8")


def test_gitignore_keeps_backups_and_caches_out_of_git():
    ignored = (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()

    assert "backups/" in ignored
    assert ".pytest_cache/" in ignored
    assert ".env" in ignored


def test_readme_documents_setup_running_testing_and_configuration():
    readme = (REPO / "README.md").read_text(encoding="utf-8")

    for essential in (
        "pip install -r requirements.txt",
        "streamlit run app.py",
        "pytest",
        "ANTHROPIC_API_KEY",
        "QI_LLM_GRADING",
        "data/llm_budget.json",
        "src.llm.status",
        "src.tools.grading_eval",
        "src.analytics.priorities",
        "backtest",
        "QI_RAW_ROOT",
        "QI_CORPUS_PATH",
        "src.tools.backup_data",
        "src.parsing.segment_v2",
        "src.processing.deduplicate_questions",
    ):
        assert essential in readme, f"README should mention {essential!r}"


def test_requirements_list_only_libraries_the_code_imports():
    # Transitive dependencies (numpy, pandas, ...) are brought in by streamlit
    # itself, so they must not be pinned here unless the code imports them.
    declared = requirement_names(REPO / "requirements.txt")
    needed = {
        DISTRIBUTIONS[name]
        for name in imported_top_level_modules()
        if name not in sys.stdlib_module_names and name not in FIRST_PARTY
    }

    assert declared == needed, f"unused: {sorted(declared - needed)}"


def test_the_repository_no_longer_depends_on_or_mentions_gemini():
    for path in [REPO / "README.md", REPO / "requirements.txt", REPO / "app.py", *(REPO / "src").rglob("*.py")]:
        text = path.read_text(encoding="utf-8-sig").lower()

        assert "gemini" not in text, path
        assert "google-genai" not in text and "google.genai" not in text, path
