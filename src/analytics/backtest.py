"""Score the forecast against what actually happened.

For every season T of a subject that has at least ``min_train`` earlier seasons,
forecast the topic shares for T from the seasons BEFORE T only, then compare with
the real shares. The same is done for two naive baselines a student could apply
without any model:

  last_season     "next season will look like the last one"
  all_time_mean   "next season will look like the long-run average"

Reported per subject and overall: average error (in share points), rank
correlation, overlap of the predicted and real top-k topics (with the overlap
that pure chance would give) and how often the 80% intervals contained the real
share. The verdict sentence is built from those numbers mechanically, so it
cannot be more flattering than the data.
"""

from statistics import mean

from src.analytics.forecast import DEFAULT_HALF_LIFE, Z_80, forecast_value

DEFAULT_K = 5
DEFAULT_MIN_TRAIN = 3
NOMINAL_COVERAGE = 0.8
EPSILON = 1e-9


# ------------------------------------------------------------------- metrics

def _average_ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)

    position = 0

    while position < len(order):
        end = position

        while end + 1 < len(order) and values[order[end + 1]] == values[order[position]]:
            end += 1

        for index in order[position:end + 1]:
            ranks[index] = (position + end) / 2 + 1

        position = end + 1

    return ranks


def spearman(xs, ys):
    """Rank correlation; None when it is undefined (fewer than 3 items or a constant input)."""

    if len(xs) < 3 or len(xs) != len(ys):
        return None

    rx, ry = _average_ranks(list(xs)), _average_ranks(list(ys))
    mx, my = mean(rx), mean(ry)

    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)

    if sxx == 0 or syy == 0:
        return None

    return sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / (sxx * syy) ** 0.5


def _top(values, k):
    return {topic for topic, _ in sorted(values.items(), key=lambda item: (-item[1], item[0]))[:k]}


def top_k_overlap(predicted, actual, k):
    k = min(k, len(actual))

    return len(_top(predicted, k) & _top(actual, k)) / k


def _mae(predicted, actual):
    return mean(abs(predicted[t] - actual[t]) for t in actual)


def _metrics(predicted, actual, k):
    topics = sorted(actual)

    return {
        "mae": _mae(predicted, actual),
        "spearman": spearman([predicted[t] for t in topics], [actual[t] for t in topics]),
        "top_k_overlap": top_k_overlap(predicted, actual, k),
    }


# ------------------------------------------------------------------ the test

def _test_season(subject_series, year, k, half_life, z):
    train = [y for y in subject_series.years if y < year]

    topics = [
        topic for topic, data in sorted(subject_series.topics.items())
        if sum(data.counts[y] for y in train) > 0
    ]

    if len(topics) < 2:
        return None

    actual = {t: subject_series.shares(t)[year] for t in topics}

    model, last, average, forecasts = {}, {}, {}, {}

    for topic in topics:
        history = {y: subject_series.shares(topic)[y] for y in train}

        forecasts[topic] = forecast_value(history, year, half_life, z)
        model[topic] = forecasts[topic].mean
        last[topic] = history[train[-1]]
        average[topic] = mean(history.values())

    covered = [
        forecasts[t].low - EPSILON <= actual[t] <= forecasts[t].high + EPSILON for t in topics
    ]

    return {
        "year": year,
        "n_topics": len(topics),
        "chance_top_k": min(k, len(topics)) / len(topics),
        "model": {**_metrics(model, actual, k), "interval_coverage": sum(covered) / len(covered)},
        "last_season": _metrics(last, actual, k),
        "all_time_mean": _metrics(average, actual, k),
    }


def _average(seasons, method, metric):
    values = [s[method][metric] for s in seasons if s[method].get(metric) is not None]

    return mean(values) if values else None


def _summarise(seasons, k):
    if not seasons:
        return None

    return {
        "test_seasons": len(seasons),
        "k": k,
        "chance_top_k": mean(s["chance_top_k"] for s in seasons),
        "model": {m: _average(seasons, "model", m) for m in ("mae", "spearman", "top_k_overlap", "interval_coverage")},
        "last_season": {m: _average(seasons, "last_season", m) for m in ("mae", "spearman", "top_k_overlap")},
        "all_time_mean": {m: _average(seasons, "all_time_mean", m) for m in ("mae", "spearman", "top_k_overlap")},
    }


def beats_baselines(summary):
    if not summary:
        return None

    return summary["model"]["mae"] < min(summary["last_season"]["mae"], summary["all_time_mean"]["mae"])


def make_verdict(summary):
    """One honest paragraph, built only from the numbers."""

    if not summary:
        return (
            f"Not enough seasons to test the forecast yet: at least {DEFAULT_MIN_TRAIN + 1} seasons "
            "of a subject are needed."
        )

    model = summary["model"]
    points = lambda value: f"{value * 100:.1f}"                      # noqa: E731

    overlap_note = (
        " With so few topics this overlap is not informative."
        if summary["chance_top_k"] >= 0.8 else ""
    )

    parts = [
        f"Tested on {summary['test_seasons']} past subject-seasons: the forecast's top-{summary['k']} "
        f"topics overlapped the real top-{summary['k']} by {model['top_k_overlap']:.0%} "
        f"(chance would be {summary['chance_top_k']:.0%}).{overlap_note}",
        f"Its average error was {points(model['mae'])} percentage points of a season's questions, versus "
        f"{points(summary['last_season']['mae'])} for 'same as last season' and "
        f"{points(summary['all_time_mean']['mae'])} for 'long-run average'.",
        "It beat both simple baselines on error." if beats_baselines(summary)
        else "It did not beat the simple baselines on error.",
    ]

    coverage = model["interval_coverage"]

    if coverage is not None:
        if coverage < 0.65:
            parts.append(
                f"Its 80% intervals contained the real share only {coverage:.0%} of the time: "
                "they are too narrow, so treat them as optimistic."
            )
        else:
            parts.append(f"Its 80% intervals contained the real share {coverage:.0%} of the time (aim: 80%).")

    return " ".join(parts)


def backtest(series_by_subject, k=DEFAULT_K, min_train=DEFAULT_MIN_TRAIN, half_life=DEFAULT_HALF_LIFE, z=Z_80):
    subjects = {}
    pooled = []

    for subject, subject_series in sorted(series_by_subject.items()):
        seasons = [
            season
            for year in subject_series.years[min_train:]
            if (season := _test_season(subject_series, year, k, half_life, z)) is not None
        ]

        pooled.extend(seasons)

        subjects[subject] = {
            "test_seasons": len(seasons),
            "seasons": seasons,
            **(_summarise(seasons, k) or {"chance_top_k": None, "model": None, "last_season": None, "all_time_mean": None}),
        }
        subjects[subject]["test_seasons"] = len(seasons)

    overall = _summarise(pooled, k)

    return {
        "k": k,
        "min_train": min_train,
        "half_life": half_life,
        "interval": NOMINAL_COVERAGE,
        "subjects": subjects,
        "overall": overall,
        "beats_baselines": beats_baselines(overall),
        "verdict": make_verdict(overall),
    }


SENSITIVITY_HALF_LIVES = (1.0, 2.0, 3.0, 5.0)


def half_life_sensitivity(series_by_subject, halves=SENSITIVITY_HALF_LIVES, k=DEFAULT_K, min_train=DEFAULT_MIN_TRAIN):
    """The pooled backtest error for several half-lives.

    A shorter half-life follows recent seasons more closely (better when topics
    drift, worse when they merely fluctuate). The table is for judging how much
    the choice matters, not for picking the best-looking value on the same data
    it was scored on.
    """

    table = []

    for half_life in halves:
        overall = backtest(series_by_subject, k=k, min_train=min_train, half_life=half_life)["overall"]

        table.append({
            "half_life": half_life,
            "mae": overall["model"]["mae"] if overall else None,
            "top_k_overlap": overall["model"]["top_k_overlap"] if overall else None,
            "interval_coverage": overall["model"]["interval_coverage"] if overall else None,
        })

    return table
