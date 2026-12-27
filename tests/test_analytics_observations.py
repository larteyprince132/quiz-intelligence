import pytest

from src.analytics import observations, series
from tests.analytics_helpers import make_corpus_db


@pytest.fixture
def db(tmp_path):
    return make_corpus_db(
        tmp_path / "corpus.sqlite",
        rows=[
            ("physics", "mechanics", 2019, 3),
            ("physics", "optics", 2019, 1, "classifier"),
        ],
        unlabelled=[("physics", 2019, 2)],
        no_year=[("physics", "mechanics", 1)],
        unknown_topic=[("physics", 2019, 2)],
    )


# ------------------------------------------------------------- observations

def test_only_usable_appearances_are_loaded_and_everything_else_is_accounted_for(db):
    loaded = observations.load_observations(db)

    assert [(o.subject, o.topic, o.year) for o in loaded.rows] == [("physics", "mechanics", 2019)] * 3
    assert loaded.quality["appearances_total"] == 9
    assert loaded.quality["used"] == 3
    assert loaded.quality["excluded"] == {"no_year": 1, "no_topic": 2, "unknown_topic": 2, "excluded_method": 1}
    assert loaded.quality["used_share"] == pytest.approx(3 / 9)


def test_the_classifier_can_be_included_on_request(db):
    loaded = observations.load_observations(db, methods=("seed", "weak", "classifier"))

    assert loaded.quality["used"] == 4
    assert loaded.quality["by_method"] == {"classifier": 1, "weak": 3}
    assert loaded.quality["excluded"]["excluded_method"] == 0


def test_each_observation_keeps_its_provenance(db):
    row = observations.load_observations(db).rows[0]

    assert row.question_id.startswith("physics-mechanics-2019-")
    assert row.document_id.startswith("physics-2019-p")
    assert row.question_type == "standard"


def test_an_empty_database_gives_an_empty_result_not_an_error(tmp_path):
    loaded = observations.load_observations(make_corpus_db(tmp_path / "e.sqlite", rows=[]))

    assert loaded.rows == [] and loaded.quality["used"] == 0 and loaded.quality["used_share"] is None


def test_a_missing_database_is_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="python -m src.db.corpus_db"):
        observations.load_observations(tmp_path / "nope.sqlite")


# ------------------------------------------------------------------- series

@pytest.fixture
def physics(tmp_path):
    path = make_corpus_db(tmp_path / "s.sqlite", rows=[
        ("physics", "mechanics", 2019, 10), ("physics", "mechanics", 2020, 12), ("physics", "mechanics", 2021, 14),
        ("physics", "optics", 2019, 5), ("physics", "optics", 2020, 4), ("physics", "optics", 2021, 3),
        ("physics", "waves", 2020, 4), ("physics", "waves", 2021, 3),
        ("chemistry", "gases", 2020, 6),
    ])
    return series.build_series(observations.load_observations(path).rows)


def test_series_are_built_per_subject_with_the_seasons_that_have_data(physics):
    assert sorted(physics) == ["chemistry", "physics"]
    assert physics["physics"].years == [2019, 2020, 2021]
    assert physics["physics"].totals == {2019: 15, 2020: 20, 2021: 20}


def test_a_topic_is_zero_in_a_season_where_the_subject_had_data_but_the_topic_did_not(physics):
    waves = physics["physics"].topics["waves"]

    assert waves.counts == {2019: 0, 2020: 4, 2021: 3}


def test_shares_are_normalised_by_how_many_labelled_questions_the_season_had(physics):
    shares = physics["physics"].shares("mechanics")

    assert shares == {2019: pytest.approx(10 / 15), 2020: pytest.approx(12 / 20), 2021: pytest.approx(14 / 20)}
    for year in (2019, 2020, 2021):
        assert sum(physics["physics"].shares(t)[year] for t in physics["physics"].topics) == pytest.approx(1.0)


def test_paper_rates_say_how_often_a_paper_in_that_season_had_the_topic(physics):
    # 4 papers per season in the synthetic corpus; mechanics (10+ questions) is in all of them,
    # waves 2020 (4 questions) in 4, optics 2021 (3 questions) in 3.
    assert physics["physics"].paper_rates("mechanics") == {2019: 1.0, 2020: 1.0, 2021: 1.0}
    assert physics["physics"].paper_rates("optics")[2021] == pytest.approx(3 / 4)
    assert physics["physics"].paper_rates("waves")[2019] == 0.0


def test_subjects_do_not_leak_into_each_other(physics):
    assert list(physics["chemistry"].topics) == ["gases"]
    assert physics["chemistry"].years == [2020]
