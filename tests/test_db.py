import json
import sqlite3

import pytest

from src import config
from src.db import corpus_db, state_db
from tests.helpers import make_record


def tables(conn):
    return {
        row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")
    }


# ------------------------------------------------------------- corpus schema

def test_the_corpus_schema_has_every_table_and_the_trend_view(tmp_path):
    conn = corpus_db.connect(tmp_path / "c.sqlite")
    corpus_db.create_schema(conn)

    assert {
        "meta", "documents", "questions", "appearances", "answer_variants",
        "taxonomy_topics", "question_topics", "topic_year_counts",
    } <= tables(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == corpus_db.SCHEMA_VERSION


def test_creating_the_schema_twice_is_harmless(tmp_path):
    conn = corpus_db.connect(tmp_path / "c.sqlite")

    corpus_db.create_schema(conn)
    corpus_db.create_schema(conn)


def test_a_database_from_a_newer_version_is_refused(tmp_path):
    path = tmp_path / "c.sqlite"
    conn = sqlite3.connect(path)
    conn.execute(f"PRAGMA user_version = {corpus_db.SCHEMA_VERSION + 1}")
    conn.close()

    with pytest.raises(RuntimeError, match="newer"):
        corpus_db.create_schema(corpus_db.connect(path))


def test_foreign_keys_are_enforced(tmp_path):
    conn = corpus_db.connect(tmp_path / "c.sqlite")
    corpus_db.create_schema(conn)

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO appearances (question_id, flags) VALUES ('missing', '[]')")


# ----------------------------------------------------------------- the build

def canonical(question_id, text, sources, **kwargs):
    record = make_record(text, kwargs.pop("answer", "an answer"), question_id=question_id, **kwargs)
    record["sources"] = [
        {"question_id": f"{question_id}-{i}", "document_id": doc, "start_block": 3 + i, "end_block": 4 + i,
         "metadata": {"year": year, "contest": 3, "round": "1", "subject": record["metadata"]["subject"]}}
        for i, (doc, year) in enumerate(sources)
    ]
    record["metadata_variants"] = [s["metadata"] for s in record["sources"]]
    record["answer_variants"] = [{"answer": "an answer", "count": len(sources)}]
    record["duplicate_count"] = record["source_count"] = len(sources)
    record["normalized_question"] = text.lower()
    record["question_fingerprint"] = f"fp-{question_id}"
    return record


def resolved(record, years):
    record = json.loads(json.dumps(record))
    record["appearances"] = [
        {"question_id": s["question_id"], "document_id": s["document_id"],
         "start_block": s["start_block"], "end_block": s["end_block"],
         "year": year, "year_source": "path" if year else None,
         "year_confidence": "medium" if year else None,
         "subject": record["metadata"]["subject"], "subject_source": "section",
         "contest": 3, "round": "1", "flags": [] if year else ["year_unknown"]}
        for s, year in zip(record["sources"], years)
    ]
    record["years"] = sorted({y for y in years if y})
    return record


def write_jsonl(path, records):
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")


@pytest.fixture
def inputs(tmp_path):
    q1 = canonical("q1", "State Newton's first law of motion.", [("docA", 2019), ("docB", 2021)])
    q2 = canonical("q2", "Name the lens used to correct short-sightedness.", [("docA", 2019)])
    q3 = canonical("q3", "Which organelle is the site of respiration?", [("docC", None)], subject="biology")

    paths = {
        "corpus": tmp_path / "v3.jsonl",
        "resolved": tmp_path / "resolved.jsonl",
        "topics": tmp_path / "topics.jsonl",
        "taxonomy": tmp_path / "taxonomy.json",
        "documents": tmp_path / "documents",
        "db": tmp_path / "corpus.sqlite",
    }
    write_jsonl(paths["corpus"], [q1, q2, q3])
    write_jsonl(paths["resolved"], [resolved(q1, [2019, 2021]), resolved(q2, [2019]), resolved(q3, [None])])
    write_jsonl(paths["topics"], [
        {"question_id": "q1", "subject": "physics", "topic": "mechanics", "method": "weak",
         "confidence": 1.0, "taxonomy_version": "t1", "taxonomy_status": "draft"},
        {"question_id": "q2", "subject": "physics", "topic": "optics", "method": "seed",
         "confidence": 1.0, "taxonomy_version": "t1", "taxonomy_status": "draft"},
        {"question_id": "stale", "subject": "physics", "topic": "optics", "method": "weak",
         "confidence": 1.0, "taxonomy_version": "t1", "taxonomy_status": "draft"},
    ])
    paths["taxonomy"].write_text(json.dumps({
        "version": "t1", "status": "draft",
        "subjects": {"physics": {"topics": {
            "mechanics": {"label": "Mechanics", "keywords": ["force"]},
            "optics": {"label": "Optics", "keywords": ["lens"], "proposed": True},
        }}},
    }), encoding="utf-8")
    paths["documents"].mkdir()
    (paths["documents"] / "docA.json").write_text(json.dumps({
        "document_id": "docA", "sha256": "abc", "conversion": {"method": "libreoffice"},
        "source": {"canonical_path": "NSMQ 2019\\PHYSICS\\C3.doc", "extension": ".doc", "source_type": "loose_file"},
        "blocks": [],
    }), encoding="utf-8")
    return paths


def run_build(paths, **overrides):
    options = dict(
        corpus_path=paths["corpus"], resolved_path=paths["resolved"], topics_path=paths["topics"],
        taxonomy_path=paths["taxonomy"], document_dir=paths["documents"], db_path=paths["db"],
    )
    options.update(overrides)
    return corpus_db.build(**options)


def rows(db, sql, *args):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def test_build_loads_questions_appearances_variants_topics_and_documents(inputs):
    summary = run_build(inputs)

    assert summary["questions"] == 3
    assert summary["appearances"] == 4
    assert rows(inputs["db"], "SELECT question_id, question_type, subject FROM questions ORDER BY 1") == [
        ("q1", "standard", "physics"), ("q2", "standard", "physics"), ("q3", "standard", "biology"),
    ]
    assert rows(inputs["db"], "SELECT question_id, document_id, year, year_source FROM appearances WHERE question_id='q1' ORDER BY year") == [
        ("q1", "docA", 2019, "path"), ("q1", "docB", 2021, "path"),
    ]
    assert rows(inputs["db"], "SELECT answer, count FROM answer_variants WHERE question_id='q1'") == [("an answer", 2)]
    assert rows(inputs["db"], "SELECT topic, method FROM question_topics ORDER BY question_id") == [
        ("mechanics", "weak"), ("optics", "seed"),
    ]
    assert rows(inputs["db"], "SELECT topic, label, proposed FROM taxonomy_topics ORDER BY topic") == [
        ("mechanics", "Mechanics", 0), ("optics", "Optics", 1),
    ]


def test_provenance_survives_even_when_a_document_file_is_missing(inputs):
    run_build(inputs)

    assert rows(inputs["db"], "SELECT canonical_path, extension, conversion_method FROM documents WHERE document_id='docA'") == [
        ("NSMQ 2019\\PHYSICS\\C3.doc", ".doc", "libreoffice"),
    ]
    # docB/docC have no JSON file: still present so appearances keep a valid link
    assert rows(inputs["db"], "SELECT canonical_path FROM documents WHERE document_id='docB'") == [(None,)]
    assert rows(inputs["db"], "SELECT COUNT(*) FROM appearances a JOIN documents d USING(document_id)")[0][0] == 4


def test_unknown_years_stay_null_and_keep_their_flags(inputs):
    run_build(inputs)

    assert rows(inputs["db"], "SELECT year, year_source, flags FROM appearances WHERE question_id='q3'") == [
        (None, None, '["year_unknown"]'),
    ]


def test_the_trend_view_counts_appearances_per_topic_and_year(inputs):
    run_build(inputs)

    assert rows(inputs["db"], "SELECT subject, topic, year, appearances, questions FROM topic_year_counts ORDER BY topic, year") == [
        ("physics", "mechanics", 2019, 1, 1),
        ("physics", "mechanics", 2021, 1, 1),
        ("physics", "optics", 2019, 1, 1),
    ]


def test_stale_topic_rows_are_skipped_and_reported(inputs):
    summary = run_build(inputs)

    assert summary["topics"] == 2
    assert summary["topics_skipped"] == 1


def test_build_works_from_a_plain_v3_corpus_and_marks_years_unverified(inputs):
    summary = run_build(inputs, resolved_path=inputs["resolved"].with_name("missing.jsonl"))

    assert summary["input"].endswith("v3.jsonl")
    assert rows(inputs["db"], "SELECT year, year_source, year_confidence FROM appearances WHERE question_id='q2'") == [
        (2019, "segmenter", "unverified"),
    ]


def test_build_works_without_topics_taxonomy_or_documents(inputs):
    summary = run_build(
        inputs, topics_path=None, taxonomy_path=None, document_dir=inputs["documents"].with_name("none"),
    )

    assert summary["questions"] == 3
    assert rows(inputs["db"], "SELECT COUNT(*) FROM question_topics") == [(0,)]


def test_duplicate_question_ids_are_reported_not_hidden(inputs):
    records = [json.loads(l) for l in inputs["resolved"].read_text("utf-8").splitlines()]
    write_jsonl(inputs["resolved"], records + [records[0]])

    summary = run_build(inputs)

    assert summary["questions"] == 3
    assert summary["duplicate_question_ids"] == 1


def test_the_jsonl_inputs_are_never_modified(inputs):
    before = {name: inputs[name].read_bytes() for name in ("corpus", "resolved", "topics", "taxonomy")}

    run_build(inputs)

    assert {name: inputs[name].read_bytes() for name in before} == before


def test_a_rebuild_replaces_the_database_with_identical_content(inputs):
    run_build(inputs)
    first = rows(inputs["db"], "SELECT question_id, question_text, answer FROM questions ORDER BY 1")

    run_build(inputs)

    assert rows(inputs["db"], "SELECT question_id, question_text, answer FROM questions ORDER BY 1") == first
    assert rows(inputs["db"], "SELECT COUNT(*) FROM appearances") == [(4,)]


def test_a_failed_build_leaves_the_previous_database_intact(inputs):
    run_build(inputs)
    before = inputs["db"].read_bytes()
    inputs["resolved"].write_text("{not json\n", encoding="utf-8")

    with pytest.raises(ValueError):
        run_build(inputs)

    assert inputs["db"].read_bytes() == before
    assert not list(inputs["db"].parent.glob("*.tmp"))


def test_meta_records_where_the_database_came_from(inputs):
    run_build(inputs)

    meta = dict(rows(inputs["db"], "SELECT key, value FROM meta"))
    assert meta["schema_version"] == str(corpus_db.SCHEMA_VERSION)
    assert meta["input_file"].endswith("resolved.jsonl")
    assert len(meta["input_sha256"]) == 64
    assert meta["taxonomy_version"] == "t1"
    assert meta["built_utc"].endswith("Z")


def test_cli_builds_the_database_from_the_configured_paths(inputs, monkeypatch, capsys):
    monkeypatch.setattr(corpus_db, "INPUT", inputs["corpus"])
    monkeypatch.setattr(corpus_db, "RESOLVED_INPUT", inputs["resolved"])
    monkeypatch.setattr(corpus_db, "TOPICS_FILE", inputs["topics"])
    monkeypatch.setattr(corpus_db, "TAXONOMY_FILE", inputs["taxonomy"])
    monkeypatch.setattr(corpus_db, "DOCUMENT_DIR", inputs["documents"])
    monkeypatch.setattr(corpus_db, "CORPUS_DB", inputs["db"])

    assert corpus_db.main([]) == 0

    out = capsys.readouterr().out
    assert any(line.startswith("Questions") and line.split()[-1] == "3" for line in out.splitlines())
    assert rows(inputs["db"], "SELECT COUNT(*) FROM questions") == [(3,)]


# ------------------------------------------------------------------ state db

@pytest.fixture
def state(tmp_path):
    conn = state_db.connect(tmp_path / "state" / "state.sqlite")
    state_db.create_schema(conn)
    return conn


def test_the_state_schema_has_the_usage_log(state):
    assert "llm_usage" in tables(state)
    assert state.execute("PRAGMA user_version").fetchone()[0] == state_db.SCHEMA_VERSION


def test_usage_is_logged_and_summarised_by_model_and_purpose(state):
    state_db.log_usage(state, provider="anthropic", model="haiku", purpose="tagging",
                       input_tokens=1000, output_tokens=200, cost_usd=0.0002)
    state_db.log_usage(state, provider="anthropic", model="haiku", purpose="tagging",
                       input_tokens=500, output_tokens=100, cache_read_tokens=400, cost_usd=0.0001)
    state_db.log_usage(state, provider="anthropic", model="sonnet", purpose="generation",
                       input_tokens=3000, output_tokens=900, cost_usd=0.015, question_id="q1")

    summary = state_db.usage_summary(state)

    assert summary["calls"] == 3
    assert summary["input_tokens"] == 4500
    assert summary["output_tokens"] == 1200
    assert summary["cost_usd"] == pytest.approx(0.0153)
    assert summary["by_model"]["haiku"]["calls"] == 2
    assert summary["by_purpose"]["generation"]["cost_usd"] == pytest.approx(0.015)


def test_spend_can_be_limited_to_a_period(state):
    state_db.log_usage(state, "anthropic", "haiku", "tagging", cost_usd=1.0, now="2026-01-01T00:00:00Z")
    state_db.log_usage(state, "anthropic", "haiku", "tagging", cost_usd=2.0, now="2026-02-01T00:00:00Z")

    assert state_db.total_cost(state) == pytest.approx(3.0)
    assert state_db.total_cost(state, since="2026-01-15T00:00:00Z") == pytest.approx(2.0)


def test_calls_with_unknown_cost_are_counted_but_do_not_add_spend(state):
    state_db.log_usage(state, "anthropic", "haiku", "tagging", input_tokens=10)

    summary = state_db.usage_summary(state)

    assert summary["calls"] == 1
    assert summary["cost_usd"] == 0.0
    assert summary["calls_without_cost"] == 1


def test_failed_calls_are_logged_with_their_error(state):
    state_db.log_usage(state, "anthropic", "haiku", "tagging", status="error", error="429 rate limited")

    assert state.execute("SELECT status, error FROM llm_usage").fetchall() == [("error", "429 rate limited")]


@pytest.mark.parametrize("field", ["input_tokens", "output_tokens", "cache_read_tokens", "cost_usd"])
def test_negative_numbers_are_rejected(state, field):
    with pytest.raises(sqlite3.IntegrityError):
        state_db.log_usage(state, "anthropic", "haiku", "tagging", **{field: -1})


def test_the_usage_log_survives_a_corpus_rebuild(inputs, tmp_path):
    conn = state_db.connect(tmp_path / "state.sqlite")
    state_db.create_schema(conn)
    state_db.log_usage(conn, "anthropic", "haiku", "tagging", cost_usd=0.5)
    conn.close()

    run_build(inputs)
    run_build(inputs)

    conn = state_db.connect(tmp_path / "state.sqlite")
    assert state_db.total_cost(conn) == pytest.approx(0.5)


def test_a_state_database_from_a_newer_version_is_refused(tmp_path):
    path = tmp_path / "s.sqlite"
    sqlite3.connect(path).execute(f"PRAGMA user_version = {state_db.SCHEMA_VERSION + 1}").connection.close()

    with pytest.raises(RuntimeError, match="newer"):
        state_db.create_schema(state_db.connect(path))


# -------------------------------------------------------------------- config

def test_database_locations_are_configurable_and_git_ignored(monkeypatch):
    import importlib
    import subprocess

    assert config.CORPUS_DB == config.PROCESSED_DIR / "corpus.sqlite"
    assert config.STATE_DB == config.DATA_DIR / "state" / "state.sqlite"

    for path in ("data/state/state.sqlite", "data/processed/corpus.sqlite"):
        result = subprocess.run(["git", "check-ignore", "-q", path], cwd=config.__file__.rsplit("/src/", 1)[0])
        assert result.returncode == 0, f"{path} must be git-ignored"

    monkeypatch.setenv("QI_STATE_DB", "/tmp/other.sqlite")
    importlib.reload(config)
    assert str(config.STATE_DB) == "/tmp/other.sqlite"
    monkeypatch.delenv("QI_STATE_DB")
    importlib.reload(config)
