"""The forecast: how much of next season's paper is likely to be each topic.

Deliberately simple, so its behaviour can be checked and its mistakes measured
(see ``backtest.py``): a recency-weighted average of the topic's past season
shares, with an interval taken from how much that share has actually moved
between seasons.

  weights     w = 0.5 ** (seasons_ago / half_life): the last season counts 1,
              the one before it a bit less, and so on.
  forecast    the weighted mean of the past shares.
  interval    the weighted season-to-season spread (which already contains both
              real change and sampling noise), widened by the uncertainty of the
              mean, then clipped to [0, 1]. 80% by default.

Only seasons BEFORE the target are ever used. With too little history there is
no forecast at all rather than a guess.
"""

import math
from dataclasses import dataclass
from typing import Optional

Z_80 = 1.2816                  # a two-sided 80% interval
DEFAULT_HALF_LIFE = 3.0        # seasons
MIN_SEASONS = 3
TREND_WINDOW = 6
TREND_MIN_SEASONS = 4
TREND_T = 2.0                  # |slope / standard error| needed to call a trend


@dataclass
class Forecast:
    mean: Optional[float]
    low: Optional[float]
    high: Optional[float]
    sd: Optional[float]
    n_seasons: int
    n_eff: Optional[float]
    status: str


@dataclass
class Trend:
    slope: Optional[float]
    se: Optional[float]
    label: str


def forecast_value(values, target_year, half_life=DEFAULT_HALF_LIFE, z=Z_80, min_seasons=MIN_SEASONS):
    """Forecast one series (``{year: value}``) for ``target_year``."""

    past = {year: value for year, value in values.items() if year < target_year}

    if len(past) < min_seasons:
        return Forecast(None, None, None, None, len(past), None, "insufficient_history")

    weights = {year: 0.5 ** ((target_year - 1 - year) / half_life) for year in past}

    total = sum(weights.values())
    total_squares = sum(w * w for w in weights.values())

    mean = sum(weights[y] * past[y] for y in past) / total

    denominator = total - total_squares / total

    variance = (
        sum(weights[y] * (past[y] - mean) ** 2 for y in past) / denominator
        if denominator > 1e-12
        else 0.0
    )

    n_eff = total * total / total_squares

    sd = math.sqrt(variance * (1 + 1 / n_eff))

    return Forecast(
        mean=mean,
        low=max(0.0, mean - z * sd),
        high=min(1.0, mean + z * sd),
        sd=sd,
        n_seasons=len(past),
        n_eff=n_eff,
        status="ok",
    )


def trend(values, window=TREND_WINDOW, min_seasons=TREND_MIN_SEASONS):
    """Direction of the most recent seasons: a least-squares line, called a
    trend only when the slope is clearly larger than its own noise."""

    years = sorted(values)[-window:]

    if len(years) < min_seasons:
        return Trend(None, None, "unknown")

    xs = [float(y) for y in years]
    ys = [values[y] for y in years]

    n = len(xs)
    x_mean = sum(xs) / n
    y_mean = sum(ys) / n

    sxx = sum((x - x_mean) ** 2 for x in xs)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys)) / sxx

    residuals = sum((y - (y_mean + slope * (x - x_mean))) ** 2 for x, y in zip(xs, ys))
    se = math.sqrt(residuals / (n - 2) / sxx)

    if se < 1e-12:
        label = "stable" if abs(slope) < 1e-12 else ("rising" if slope > 0 else "falling")
    else:
        t = slope / se
        label = "rising" if t >= TREND_T else ("falling" if t <= -TREND_T else "stable")

    return Trend(slope, se, label)


def topic_priorities(subject_series, target_year=None, half_life=DEFAULT_HALF_LIFE, z=Z_80, min_seasons=MIN_SEASONS):
    """One row per topic for the target season, most likely first."""

    years = subject_series.years
    target = target_year if target_year is not None else years[-1] + 1

    rows = []

    for topic, data in subject_series.topics.items():
        shares = subject_series.shares(topic)
        papers = subject_series.paper_rates(topic)

        share = forecast_value(shares, target, half_life, z, min_seasons)
        paper = forecast_value(papers, target, half_life, z, min_seasons)
        direction = trend(shares)

        seen = [year for year in years if data.counts[year] > 0]
        last_seen = max(seen)

        rows.append({
            "subject": subject_series.subject,
            "topic": topic,
            "target_year": target,
            "status": share.status,
            "expected_share": share.mean,
            "share_low": share.low,
            "share_high": share.high,
            "paper_rate": paper.mean,
            "paper_low": paper.low,
            "paper_high": paper.high,
            "trend": direction.label,
            "slope": direction.slope,
            "seasons_present": len(seen),
            "seasons_total": len(years),
            "last_seen_year": last_seen,
            "seasons_since_last_seen": sum(1 for year in years if year > last_seen),
            "last_share": shares[years[-1]],
            "total_questions": sum(data.counts.values()),
        })

    rows.sort(key=lambda row: (row["expected_share"] is None, -(row["expected_share"] or 0.0), row["topic"]))

    return rows
