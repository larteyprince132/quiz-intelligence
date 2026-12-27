import json
import sqlite3

import pytest

from src.analytics import priorities
from tests.analytics_helpers import make_corpus_db


def rows_for(subject, years, topics):
    out = []

    for index, year in enumerate(years):
        for topic, base, step in topics:
            out.append((subject, topic, year, max(base + step * index, 0)))

    return out


@pytest.fixture
def db(tmp_path):
    years = range(2014, 2021)
    rows = rows_for("physics", years, [("mechanics", 30, 0), ("optics", 10, 3), ("waves", 25, -3), ("heat", 12, 0)])
    rows += rows_for("chemistry", range(2019, 2021), [("gases", 10, 0), ("acids", 10, 0)])       # too short to forecast
    path = make_corpus_db(tmp_path / "corpus.sqlite", rows=rows, unlabelled=[("physics", 2020, 20)], no_year=[("physics", "heat", 5)])

    conn = sqlite3.connect(path)
    conn.executemany("INSERT INTO meta (key, value) VALUES (?, ?)",
                     [("taxonomy_version", "0.1-draft"), ("taxonomy_status", "DRAFT - not approved")])
    conn.commit()
    conn.close()

    return path


def report_for(db, **kwargs):
    return priorities.build_report(db, now="2026-12-27T00:00:00Z", **kwargs)


def test_the_report_has_a_section_per_subject_with_ranked_priorities(db):
    report = report_for(db)

    physics = report["subjects"]["physics"]
    assert physics["seasons"] == list(range(2014, 2021))
    assert physics["target_year"] == 2021 and physics["forecastable"] is True
    shares = [row["expected_share"] for row in physics["priorities"]]
    assert shares == sorted(shares, reverse=True)
    assert physics["priorities"][0]["topic"] == "mechanics"
    assert physics["labelled_questions"] == sum(r[3] for r in rows_for(
        "physics", range(2014, 2021), [("mechanics", 30, 0), ("optics", 10, 3), ("waves", 25, -3), ("heat", 12, 0)]))


def test_a_subject_with_too_little_history_is_listed_but_not_forecast(db):
    chemistry = report_for(db)["subjects"]["chemistry"]

    assert chemistry["forecastable"] is False
    assert {row["status"] for row in chemistry["priorities"]} == {"insufficient_history"}


def test_the_top_topics_come_with_their_real_questions_as_evidence(db):
    physics = report_for(db, evidence_topics=2, evidence_per_year=1)["subjects"]["physics"]

    assert set(physics["evidence"]) == {row["topic"] for row in physics["priorities"][:2]}
    first = next(iter(physics["evidence"].values()))
    assert first[0]["year"] == 2020 and first[0]["total"] > 0
    assert len(first[0]["examples"]) == 1
    assert first[0]["examples"][0]["document_path"].startswith("NSMQ 2020")


def test_style_and_backtest_are_included(db):
    report = report_for(db)

    assert "standard" in report["subjects"]["physics"]["style"]
    assert report["backtest"]["subjects"]["physics"]["test_seasons"] == 4
    assert report["backtest"]["verdict"].startswith("Tested on")


def test_data_quality_and_settings_are_part_of_the_report(db):
    report = report_for(db)

    assert report["data_quality"]["excluded"]["no_year"] == 5
    assert report["data_quality"]["excluded"]["no_topic"] == 20
    assert report["settings"]["methods"] == ["seed", "weak"]
    assert report["settings"]["half_life"] == 3.0 and report["settings"]["interval"] == 0.8
    assert report["taxonomy"] == {"version": "0.1-draft", "status": "DRAFT - not approved"}
    assert report["generated_utc"] == "2026-12-27T00:00:00Z"
    assert report["narrative"] is None


def test_the_limits_are_stated_in_plain_words(db):
    limits = " ".join(report_for(db)["limits"])

    assert "2 to 7 seasons" in limits
    assert "usable" in limits and "%" in limits
    assert "draft" in limits.lower()
    assert "never a prediction of exact questions" in limits
    assert "classifier" in limits


def test_a_forecast_that_loses_to_the_baselines_says_so_in_the_limits(db, monkeypatch):
    from src.analytics import backtest

    monkeypatch.setattr(backtest, "beats_baselines", lambda summary: False)

    assert any("does not beat" in limit for limit in report_for(db)["limits"])


def test_a_missing_taxonomy_status_is_flagged_as_provisional(tmp_path):
    path = make_corpus_db(tmp_path / "plain.sqlite", rows=rows_for("physics", range(2016, 2021), [("a", 30, 0), ("b", 20, 0)]))

    report = priorities.build_report(path)

    assert report["taxonomy"] is None
    assert any("provisional" in limit for limit in report["limits"])


def test_classifier_labels_can_be_included_and_the_report_says_so(tmp_path):
    rows = rows_for("physics", range(2016, 2021), [("a", 30, 0)]) + [("physics", "b", y, 20, "classifier") for y in range(2016, 2021)]
    path = make_corpus_db(tmp_path / "c.sqlite", rows=rows)

    strict = priorities.build_report(path)
    loose = priorities.build_report(path, methods=("seed", "weak", "classifier"))

    assert [r["topic"] for r in strict["subjects"]["physics"]["priorities"]] == ["a"]
    assert {r["topic"] for r in loose["subjects"]["physics"]["priorities"]} == {"a", "b"}
    assert any("excluded" in limit for limit in strict["limits"])
    assert any("included" in limit for limit in loose["limits"])


def test_the_target_season_can_be_chosen(db):
    assert report_for(db, target_year=2022)["subjects"]["physics"]["target_year"] == 2022


def test_the_report_is_plain_json(db):
    json.dumps(report_for(db))


# ----------------------------------------------------------------------- cli

def test_the_command_line_writes_the_report_and_prints_a_summary(db, tmp_path, capsys):
    out = tmp_path / "out"

    assert priorities.main(["--db", str(db), "--out-dir", str(out)]) == 0

    saved = json.loads((out / "topic_priorities.json").read_text("utf-8"))
    assert saved["subjects"]["physics"]["priorities"][0]["topic"] == "mechanics"

    text = capsys.readouterr().out
    assert "physics" in text.lower() and "mechanics" in text and "Tested on" in text


def test_a_missing_database_is_a_clear_message_and_a_failing_exit_code(tmp_path, capsys):
    assert priorities.main(["--db", str(tmp_path / "none.sqlite"), "--out-dir", str(tmp_path)]) == 2

    assert "python -m src.db.corpus_db" in capsys.readouterr().out


def test_an_empty_database_still_produces_an_honest_report(tmp_path, capsys):
    path = make_corpus_db(tmp_path / "empty.sqlite", rows=[])

    assert priorities.main(["--db", str(path), "--out-dir", str(tmp_path / "o")]) == 0

    saved = json.loads((tmp_path / "o" / "topic_priorities.json").read_text("utf-8"))
    assert saved["subjects"] == {}
    assert any("No usable" in limit for limit in saved["limits"])


@pytest.mark.parametrize("years, expected", [(range(2020, 2021), "only 1 season of data"), (range(2016, 2021), "only 5 seasons of data")])
def test_the_season_count_is_worded_naturally(tmp_path, years, expected):
    path = make_corpus_db(tmp_path / f"w{len(years)}.sqlite", rows=rows_for("physics", years, [("a", 30, 0), ("b", 20, 0)]))

    assert expected in " ".join(priorities.build_report(path)["limits"])
