"""Trend analysis over timestamped metric samples.

Gives each metric a direction (``rising`` / ``falling`` / ``stable``) plus the
least-squares slope and percent change, which is what turns "cpu is 87" into
"cpu is climbing toward the threshold". Used by ``check``/``stats`` reports.
"""

from __future__ import annotations

from typing import Iterable, Mapping

from .aggregator import TimeSeries

#: Minimum slope (units/second) and percent change before a trend is not "stable".
DEFAULT_SLOPE_EPSILON = 0.01
DEFAULT_PERCENT_EPSILON = 1.0

DIRECTIONS: tuple[str, ...] = ("rising", "falling", "stable", "insufficient_data")


def linear_slope(points: Iterable[tuple[float, float]]) -> float:
    """Least-squares slope of ``(timestamp, value)`` points (units per second).

    Returns ``0.0`` when fewer than two distinct timestamps exist.
    """
    data = [(float(t), float(v)) for t, v in points]
    if len(data) < 2:
        return 0.0
    n = len(data)
    mean_t = sum(t for t, _ in data) / n
    mean_v = sum(v for _, v in data) / n
    denominator = sum((t - mean_t) ** 2 for t, _ in data)
    if denominator == 0:
        return 0.0
    numerator = sum((t - mean_t) * (v - mean_v) for t, v in data)
    return numerator / denominator


def percent_change(points: Iterable[tuple[float, float]]) -> float:
    """Percent change from the first value to the last (``0.0`` if unknown)."""
    data = list(points)
    if len(data) < 2 or data[0][1] == 0:
        return 0.0
    return (data[-1][1] - data[0][1]) / abs(data[0][1]) * 100.0


def classify_trend(
    points: Iterable[tuple[float, float]],
    *,
    slope_epsilon: float = DEFAULT_SLOPE_EPSILON,
    percent_epsilon: float = DEFAULT_PERCENT_EPSILON,
) -> dict:
    """Classify the trend of ``[(timestamp, value), ...]``.

    A trend is ``stable`` when both the slope and the percent change stay
    within their epsilon; fewer than two points is ``insufficient_data``.
    """
    data = [(float(t), float(v)) for t, v in points]
    if len(data) < 2:
        return {
            "direction": "insufficient_data",
            "slope": 0.0,
            "percent_change": 0.0,
            "points": len(data),
        }
    slope = linear_slope(data)
    change = percent_change(data)
    if slope > slope_epsilon and change > percent_epsilon:
        direction = "rising"
    elif slope < -slope_epsilon and change < -percent_epsilon:
        direction = "falling"
    else:
        direction = "stable"
    return {
        "direction": direction,
        "slope": round(slope, 6),
        "percent_change": round(change, 3),
        "points": len(data),
    }


def trend_for_series(
    series: TimeSeries,
    *,
    slope_epsilon: float = DEFAULT_SLOPE_EPSILON,
    percent_epsilon: float = DEFAULT_PERCENT_EPSILON,
) -> dict:
    """Classify the trend of a :class:`~src.aggregator.TimeSeries`."""
    return classify_trend(
        series.samples(), slope_epsilon=slope_epsilon, percent_epsilon=percent_epsilon
    )


def trend_report(
    series_map: Mapping[str, TimeSeries],
    *,
    slope_epsilon: float = DEFAULT_SLOPE_EPSILON,
    percent_epsilon: float = DEFAULT_PERCENT_EPSILON,
) -> dict:
    """``{metric: trend}`` for every metric, sorted by name."""
    return {
        name: trend_for_series(
            series_map[name],
            slope_epsilon=slope_epsilon,
            percent_epsilon=percent_epsilon,
        )
        for name in sorted(series_map)
    }
