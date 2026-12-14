import importlib
import re
from pathlib import Path

import pytest

from src import config

REPO = Path(__file__).resolve().parent.parent

DEFAULT_RAW_ROOT = r"C:\Users\Prince\Downloads\SMQ BIBLES"

RAW_ROOT_MODULES = [
    "src.ingestion.inventory",
    "src.ingestion.archive_inventory",
    "src.ingestion.batch_extract_docx",
    "src.ingestion.inspect_archives",
    "src.ingestion.sample_docx_inspector",
]

SAMPLE_FILE_MODULES = [
    ("src.ingestion.inspect_docx", "FILE"),
    ("src.ingestion.inspect_document", "FILE"),
    ("src.ingestion.extract_docx", "RAW_FILE"),
]


def reload_config_and_dependents():
    importlib.reload(config)

    for name in RAW_ROOT_MODULES + [m for m, _ in SAMPLE_FILE_MODULES] + ["src.ai.quiz_ai"]:
        importlib.reload(importlib.import_module(name))


@pytest.fixture
def clean_env(monkeypatch):
    for name in ("QI_RAW_ROOT", "QI_SAMPLE_DOCX", "QI_DATA_DIR", "QI_CORPUS_PATH"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def with_env(monkeypatch, **values):
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    reload_config_and_dependents()


@pytest.fixture(autouse=True)
def restore_modules():
    yield
    # Undo any environment changes (monkeypatch is torn down after this
    # fixture's setup order, so reload explicitly with a clean environment).
    import os

    for name in ("QI_RAW_ROOT", "QI_SAMPLE_DOCX", "QI_DATA_DIR", "QI_CORPUS_PATH"):
        os.environ.pop(name, None)
    reload_config_and_dependents()


def test_defaults_preserve_the_existing_layout(clean_env):
    reload_config_and_dependents()

    assert config.RAW_ROOT == Path(DEFAULT_RAW_ROOT)
    assert config.DATA_DIR == Path("data")
    assert config.PROCESSED_DIR == Path("data/processed")
    assert config.CORPUS_PATH == Path("data/processed/question_records_v3.jsonl")
    assert config.AI_OUTPUT_DIR == Path("data/processed/ai_outputs")
    assert config.SAMPLE_DOCX == Path(
        DEFAULT_RAW_ROOT + r"\SMQ BIBLES" + r"\2018 Eastern Regional Contests\CONTEST 1.docx"
    )


def test_environment_overrides_the_raw_root(clean_env, tmp_path):
    with_env(clean_env, QI_RAW_ROOT=str(tmp_path / "raw"))

    assert config.RAW_ROOT == tmp_path / "raw"


def test_data_dir_override_moves_processed_corpus_and_ai_outputs(clean_env, tmp_path):
    with_env(clean_env, QI_DATA_DIR=str(tmp_path / "d"))

    assert config.PROCESSED_DIR == tmp_path / "d" / "processed"
    assert config.CORPUS_PATH == tmp_path / "d" / "processed" / "question_records_v3.jsonl"
    assert config.AI_OUTPUT_DIR == tmp_path / "d" / "processed" / "ai_outputs"


def test_corpus_path_override_wins_over_data_dir(clean_env, tmp_path):
    with_env(clean_env, QI_DATA_DIR=str(tmp_path / "d"), QI_CORPUS_PATH=str(tmp_path / "c.jsonl"))

    assert config.CORPUS_PATH == tmp_path / "c.jsonl"


@pytest.mark.parametrize("module_name", RAW_ROOT_MODULES)
def test_ingestion_scripts_take_the_raw_root_from_config(clean_env, tmp_path, module_name):
    with_env(clean_env, QI_RAW_ROOT=str(tmp_path / "raw"))

    assert importlib.import_module(module_name).RAW_ROOT == tmp_path / "raw"


@pytest.mark.parametrize("module_name, attribute", SAMPLE_FILE_MODULES)
def test_sample_file_scripts_take_the_path_from_config(clean_env, tmp_path, module_name, attribute):
    with_env(clean_env, QI_SAMPLE_DOCX=str(tmp_path / "sample.docx"))

    assert getattr(importlib.import_module(module_name), attribute) == tmp_path / "sample.docx"


def test_ai_module_takes_corpus_and_output_paths_from_config(clean_env, tmp_path):
    with_env(clean_env, QI_DATA_DIR=str(tmp_path / "d"))

    quiz_ai = importlib.import_module("src.ai.quiz_ai")
    assert quiz_ai.CORPUS == tmp_path / "d" / "processed" / "question_records_v3.jsonl"
    assert quiz_ai.OUTPUT_DIR == tmp_path / "d" / "processed" / "ai_outputs"


def test_the_windows_user_path_is_defined_in_exactly_one_place():
    offenders = [
        str(path.relative_to(REPO))
        for path in (REPO / "src").rglob("*.py")
        if path.name != "config.py"
        and re.search(r"C:\\+Users", path.read_text(encoding="utf-8-sig"))
    ]

    assert offenders == []
