import copy

import pytest

from src.analytics import backtest, observations, series
from tests.analytics_helpers import make_corpus_db


# ------------------------------------------------------------ metric helpers

def test_spearman_is_one_for_the_same_order_minus_one_for_the_reverse():
    assert backtest.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert backtest.spearman([1, 2, 3, 4], [40, 30, 20, 10]) == pytest.approx(-1.0)


def test_spearman_handles_ties_with_average_ranks():
    # ranks of [1, 1, 2] are [1.5, 1.5, 3]
    assert backtest.spearman([1, 1, 2], [5, 5, 9]) == pytest.approx(1.0)
    assert backtest.spearman([1, 1, 2], [1, 2, 3]) == pytest.approx(0.8660254, abs=1e-6)


def test_spearman_is_undefined_for_constant_or_tiny_inputs():
    assert backtest.spearman([1, 1, 1], [1, 2, 3]) is None
    assert backtest.spearman([1, 2], [1, 2]) is None


def test_top_k_overlap_counts_how_many_of_the_real_top_k_were_predicted():
    predicted = {"a": 0.5, "b": 0.4, "c": 0.3, "d": 0.2, "e": 0.1}
    actual = {"a": 0.1, "b": 0.5, "c": 0.4, "d": 0.3, "e": 0.2}

    assert backtest.top_k_overlap(predicted, actual, 2) == pytest.approx(0.5)      # {a,b} vs {b,c}
    assert backtest.top_k_overlap(predicted, actual, 5) == 1.0


def test_ties_in_the_ranking_are_broken_by_name_so_results_are_repeatable():
    assert backtest.top_k_overlap({"b": 0.1, "a": 0.1}, {"a": 0.1, "b": 0.1}, 1) == 1.0


# -------------------------------------------------------------------- verdict

def summary(model, last, mean, coverage=0.8, overlap=0.6, chance=0.2, seasons=6):
    return {
        "test_seasons": seasons, "k": 5, "chance_top_k": chance,
        "model": {"mae": model, "top_k_overlap": overlap, "interval_coverage": coverage, "spearman": 0.7},
        "last_season": {"mae": last, "top_k_overlap": 0.5, "spearman": 0.6},
        "all_time_mean": {"mae": mean, "top_k_overlap": 0.55, "spearman": 0.65},
    }


def test_the_verdict_is_built_mechanically_from_the_numbers():
    text = backtest.make_verdict(summary(model=0.020, last=0.031, mean=0.025, overlap=0.64, chance=0.2))

    assert "6 past" in text
    assert "64%" in text and "chance" in text and "20%" in text
    assert "2.0 percentage points" in text and "3.1" in text and "2.5" in text
    assert "beat both" in text


def test_a_forecast_that_loses_to_a_simple_baseline_says_so_plainly():
    text = backtest.make_verdict(summary(model=0.030, last=0.031, mean=0.025))

    assert "did not beat" in text
    assert "beat both" not in text


def test_poor_interval_calibration_is_stated_not_hidden():
    text = backtest.make_verdict(summary(model=0.02, last=0.03, mean=0.025, coverage=0.45))

    assert "45%" in text and "too narrow" in text


def test_without_test_seasons_the_verdict_asks_for_more_history():
    text = backtest.make_verdict(None)

    assert "Not enough seasons" in text


# --------------------------------------------------------------- the backtest

def build(tmp_path, years, extra=()):
    rows = []

    for index, year in enumerate(years):
        a, b, c = 30, 10 + 4 * index, 30 - 4 * index
        rows += [("physics", "steady", year, a), ("physics", "rising", year, b),
                 ("physics", "falling", year, c), ("physics", "filler", year, 100 - a - b - c)]

    rows += list(extra)

    path = make_corpus_db(tmp_path / f"bt{len(years)}-{len(extra)}.sqlite", rows=rows, papers_per_season=4)

    return series.build_series(observations.load_observations(path).rows)


def test_each_season_after_the_minimum_history_is_a_test_season(tmp_path):
    result = backtest.backtest(build(tmp_path, range(2015, 2021)))

    physics = result["subjects"]["physics"]
    assert physics["test_seasons"] == 3
    assert [s["year"] for s in physics["seasons"]] == [2018, 2019, 2020]
    assert result["overall"]["test_seasons"] == 3


def test_every_season_reports_the_model_and_both_baselines(tmp_path):
    season = backtest.backtest(build(tmp_path, range(2015, 2021)))["subjects"]["physics"]["seasons"][0]

    for method in ("model", "last_season", "all_time_mean"):
        assert 0.0 <= season[method]["mae"] <= 1.0
        assert 0.0 <= season[method]["top_k_overlap"] <= 1.0

    assert 0.0 <= season["model"]["interval_coverage"] <= 1.0
    assert "interval_coverage" not in season["last_season"]
    assert season["n_topics"] == 4


def test_the_forecast_for_a_season_never_sees_that_season_or_later(tmp_path):
    full = build(tmp_path, range(2015, 2021))
    truncated = copy.deepcopy(full)
    physics = truncated["physics"]
    # Cut the data after 2018: the 2018 test must be identical, and later seasons vanish.
    physics.years = [y for y in physics.years if y <= 2018]

    cut = backtest.backtest(truncated)["subjects"]["physics"]["seasons"]
    whole = backtest.backtest(full)["subjects"]["physics"]["seasons"]

    assert cut[0] == whole[0] and len(cut) == 1


def test_a_future_shock_does_not_change_an_earlier_forecast(tmp_path):
    calm = build(tmp_path, range(2015, 2020))
    shocked = build(tmp_path, range(2015, 2020), extra=[("physics", "shock", 2019, 500)])

    early_calm = backtest.backtest(calm)["subjects"]["physics"]["seasons"][0]
    early_shocked = backtest.backtest(shocked)["subjects"]["physics"]["seasons"][0]

    assert early_calm["model"] == early_shocked["model"]


def test_chance_level_is_k_over_the_number_of_topics(tmp_path):
    result = backtest.backtest(build(tmp_path, range(2015, 2021)), k=2)

    assert result["subjects"]["physics"]["chance_top_k"] == pytest.approx(2 / 4)


def test_a_subject_without_enough_seasons_is_reported_not_tested(tmp_path):
    result = backtest.backtest(build(tmp_path, range(2018, 2021)))

    assert result["subjects"]["physics"]["test_seasons"] == 0
    assert result["overall"] is None
    assert "Not enough seasons" in result["verdict"]
    assert result["beats_baselines"] is None


def test_the_overall_result_pools_every_subject_season(tmp_path):
    path = make_corpus_db(tmp_path / "two.sqlite", rows=[
        (subject, topic, year, n)
        for subject in ("physics", "chemistry")
        for year in range(2015, 2020)
        for topic, n in (("a", 60), ("b", 40))
    ])
    result = backtest.backtest(series.build_series(observations.load_observations(path).rows))

    assert result["overall"]["test_seasons"] == 4              # 2 seasons x 2 subjects
    assert result["overall"]["model"]["mae"] == pytest.approx(0.0, abs=1e-9)
    assert result["overall"]["model"]["interval_coverage"] == 1.0
    assert "Tested on 4 past" in result["verdict"]


def test_the_settings_used_are_recorded_with_the_result(tmp_path):
    result = backtest.backtest(build(tmp_path, range(2015, 2021)), k=3, min_train=3, half_life=2.0)

    assert (result["k"], result["min_train"], result["half_life"], result["interval"]) == (3, 3, 2.0, 0.8)


# ------------------------------------------- honesty about uninformative metrics

def test_the_overlap_is_called_uninformative_when_chance_is_already_high():
    text = backtest.make_verdict(summary(model=0.02, last=0.03, mean=0.025, overlap=1.0, chance=1.0))

    assert "not informative" in text


def test_the_overlap_is_not_dismissed_when_there_are_enough_topics():
    text = backtest.make_verdict(summary(model=0.02, last=0.03, mean=0.025, overlap=0.7, chance=0.3))

    assert "not informative" not in text


# ------------------------------------------------------ half-life sensitivity

def test_the_sensitivity_table_shows_how_the_error_changes_with_the_half_life(tmp_path):
    table = backtest.half_life_sensitivity(build(tmp_path, range(2015, 2021)), halves=(1.0, 3.0, 10.0))

    assert [row["half_life"] for row in table] == [1.0, 3.0, 10.0]

    for row in table:
        assert 0.0 <= row["mae"] <= 1.0
        assert 0.0 <= row["interval_coverage"] <= 1.0

    # shares here move steadily, so weighting recent seasons more must reduce the error
    assert table[0]["mae"] < table[2]["mae"]


def test_the_sensitivity_table_is_empty_of_numbers_when_nothing_can_be_tested(tmp_path):
    table = backtest.half_life_sensitivity(build(tmp_path, range(2018, 2021)), halves=(1.0, 3.0))

    assert [row["mae"] for row in table] == [None, None]


def test_the_report_carries_the_sensitivity_table(tmp_path):
    from src.analytics import priorities

    rows = [("physics", t, y, n + 3 * i * s) for i, y in enumerate(range(2014, 2021))
            for t, n, s in (("a", 40, 0), ("b", 20, 1), ("c", 40, 0))]
    path = make_corpus_db(tmp_path / "sens.sqlite", rows=rows)

    report = priorities.build_report(path)

    assert [row["half_life"] for row in report["backtest"]["half_life_sensitivity"]] == [1.0, 2.0, 3.0, 5.0]
