import math

import pytest

from src.analytics import forecast, observations, series
from tests.analytics_helpers import make_corpus_db

EQUAL_WEIGHTS = 1e9          # a half-life so long that every season counts the same


# ------------------------------------------------------------- the estimator

def test_a_steady_series_is_forecast_at_its_value_with_no_spread():
    result = forecast.forecast_value({y: 0.30 for y in range(2015, 2020)}, 2020)

    assert result.status == "ok"
    assert (result.mean, result.low, result.high, result.sd) == (pytest.approx(0.30),) * 3 + (pytest.approx(0.0),)


def test_recent_seasons_count_more_with_a_half_life():
    values = {2017: 0.1, 2018: 0.2, 2019: 0.3}

    result = forecast.forecast_value(values, 2020, half_life=1.0)

    # weights 0.25, 0.5, 1  ->  (0.025 + 0.1 + 0.3) / 1.75
    assert result.mean == pytest.approx(0.425 / 1.75)


def test_the_interval_comes_from_the_season_to_season_spread():
    values = {2017: 0.2, 2018: 0.4, 2019: 0.6}

    result = forecast.forecast_value(values, 2020, half_life=EQUAL_WEIGHTS)

    spread = math.sqrt(0.04 * (1 + 1 / 3))        # sd 0.2 across seasons, widened for an uncertain mean
    assert result.mean == pytest.approx(0.4)
    assert result.sd == pytest.approx(spread)
    assert result.low == pytest.approx(0.4 - 1.2816 * spread, abs=1e-4)
    assert result.high == pytest.approx(0.4 + 1.2816 * spread, abs=1e-4)
    assert result.n_seasons == 3 and result.n_eff == pytest.approx(3.0)


def test_a_more_volatile_topic_gets_a_wider_interval():
    steady = forecast.forecast_value({2016: 0.29, 2017: 0.30, 2018: 0.31, 2019: 0.30}, 2020)
    wild = forecast.forecast_value({2016: 0.05, 2017: 0.55, 2018: 0.10, 2019: 0.50}, 2020)

    assert (wild.high - wild.low) > 5 * (steady.high - steady.low)


def test_the_interval_never_leaves_zero_to_one():
    result = forecast.forecast_value({2017: 0.0, 2018: 0.9, 2019: 0.0}, 2020)

    assert result.low == 0.0
    assert 0.0 <= result.high <= 1.0


def test_only_seasons_before_the_target_are_used_so_the_future_cannot_leak_in():
    past = {2016: 0.3, 2017: 0.3, 2018: 0.3, 2019: 0.3}

    assert forecast.forecast_value({**past, 2020: 0.99, 2021: 0.99}, 2020).mean == pytest.approx(0.3)


def test_too_little_history_gives_no_forecast_instead_of_a_guess():
    result = forecast.forecast_value({2018: 0.3, 2019: 0.4}, 2020)

    assert result.status == "insufficient_history"
    assert (result.mean, result.low, result.high) == (None, None, None)
    assert result.n_seasons == 2


# --------------------------------------------------------------------- trend

def test_a_steadily_rising_series_is_labelled_rising():
    result = forecast.trend({2015: 0.10, 2016: 0.15, 2017: 0.20, 2018: 0.25, 2019: 0.30})

    assert result.label == "rising" and result.slope == pytest.approx(0.05)


def test_a_falling_and_a_flat_series():
    assert forecast.trend({2015: 0.3, 2016: 0.25, 2017: 0.2, 2018: 0.15}).label == "falling"
    assert forecast.trend({y: 0.2 for y in range(2015, 2020)}).label == "stable"


def test_noise_around_a_level_is_not_called_a_trend():
    noisy = {2015: 0.30, 2016: 0.22, 2017: 0.35, 2018: 0.21, 2019: 0.33, 2020: 0.24}

    assert forecast.trend(noisy).label == "stable"


def test_a_trend_needs_at_least_four_seasons():
    assert forecast.trend({2017: 0.1, 2018: 0.2, 2019: 0.3}).label == "unknown"


def test_only_the_most_recent_window_counts_for_the_trend():
    old_fall_then_rise = {2010: 0.5, 2011: 0.4, 2012: 0.3, 2013: 0.2, 2014: 0.1,
                          2015: 0.12, 2016: 0.18, 2017: 0.24, 2018: 0.30, 2019: 0.36, 2020: 0.42}

    assert forecast.trend(old_fall_then_rise, window=6).label == "rising"


# --------------------------------------------------------- the priority table

def scenario(tmp_path, years=range(2015, 2021)):
    """100 labelled questions a season: A steady, B rising, C falling, D dying out, plus filler."""

    rows = []

    for index, year in enumerate(years):
        a, b, c, d = 30, 10 + 4 * index, 30 - 4 * index, max(20 - 4 * index, 0)
        rows += [("physics", "steady", year, a), ("physics", "rising", year, b),
                 ("physics", "falling", year, c), ("physics", "dying", year, d),
                 ("physics", "filler", year, 100 - a - b - c - d)]

    path = make_corpus_db(tmp_path / "scenario.sqlite", rows=rows, papers_per_season=5)

    return series.build_series(observations.load_observations(path).rows)["physics"]


def test_the_priority_table_orders_topics_by_expected_share(tmp_path):
    table = forecast.topic_priorities(scenario(tmp_path))
    by_topic = {row["topic"]: row for row in table}

    assert by_topic["steady"]["expected_share"] == pytest.approx(0.30, abs=0.005)
    assert by_topic["rising"]["expected_share"] > 0.20 > by_topic["falling"]["expected_share"]
    assert [row["expected_share"] for row in table] == sorted((r["expected_share"] for r in table), reverse=True)


def test_each_row_carries_interval_trend_history_and_recency(tmp_path):
    by_topic = {row["topic"]: row for row in forecast.topic_priorities(scenario(tmp_path))}

    rising, dying = by_topic["rising"], by_topic["dying"]

    assert rising["trend"] == "rising" and rising["slope"] == pytest.approx(0.04)
    assert by_topic["falling"]["trend"] == "falling"
    assert by_topic["steady"]["trend"] == "stable"
    assert rising["share_low"] < rising["expected_share"] < rising["share_high"]
    assert 0.0 <= rising["paper_low"] <= rising["paper_rate"] <= rising["paper_high"] <= 1.0
    assert rising["seasons_present"] == rising["seasons_total"] == 6
    assert rising["last_seen_year"] == 2020 and rising["seasons_since_last_seen"] == 0
    assert dying["last_seen_year"] == 2019 and dying["seasons_since_last_seen"] == 1
    assert dying["seasons_present"] == 5
    assert rising["last_share"] == pytest.approx(0.30)
    assert rising["total_questions"] == sum(10 + 4 * i for i in range(6))


def test_the_target_season_defaults_to_the_one_after_the_last(tmp_path):
    table = forecast.topic_priorities(scenario(tmp_path))

    assert {row["target_year"] for row in table} == {2021}


def test_a_subject_with_too_few_seasons_is_marked_not_forecast(tmp_path):
    table = forecast.topic_priorities(scenario(tmp_path, years=range(2019, 2021)))

    assert {row["status"] for row in table} == {"insufficient_history"}
    assert all(row["expected_share"] is None for row in table)
