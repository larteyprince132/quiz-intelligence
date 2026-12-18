import pytest

from tests.helpers import SAMPLE_RECORDS, write_jsonl


@pytest.fixture
def sample_corpus_path(tmp_path):
    return write_jsonl(tmp_path / "records.jsonl", SAMPLE_RECORDS)


@pytest.fixture
def sample_corpus(sample_corpus_path):
    from src.ai.quiz_ai import Corpus

    return Corpus(sample_corpus_path)
