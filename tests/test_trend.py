"""Trend analysis: slope, percent change and direction classification."""

import pytest

from src.aggregator import TimeSeries
from src.trend import classify_trend, linear_slope, percent_change, trend_for_series, trend_report


class TestLinearSlope:
    def test_perfect_line(self):
        points = [(0.0, 0.0), (1.0, 2.0), (2.0, 4.0), (3.0, 6.0)]
        assert linear_slope(points) == pytest.approx(2.0)

    def test_negative_slope(self):
        points = [(0.0, 10.0), (1.0, 8.0), (2.0, 6.0)]
        assert linear_slope(points) == pytest.approx(-2.0)

    def test_flat_line_is_zero(self):
        points = [(0.0, 5.0), (1.0, 5.0), (2.0, 5.0)]
        assert linear_slope(points) == pytest.approx(0.0)

    def test_single_point_is_zero(self):
        assert linear_slope([(1.0, 5.0)]) == 0.0

    def test_duplicate_timestamps_is_zero(self):
        assert linear_slope([(1.0, 5.0), (1.0, 7.0)]) == 0.0

    def test_empty_is_zero(self):
        assert linear_slope([]) == 0.0


class TestPercentChange:
    def test_growth(self):
        assert percent_change([(0.0, 50.0), (1.0, 75.0)]) == pytest.approx(50.0)

    def test_decline(self):
        assert percent_change([(0.0, 100.0), (1.0, 80.0)]) == pytest.approx(-20.0)

    def test_zero_baseline(self):
        assert percent_change([(0.0, 0.0), (1.0, 10.0)]) == 0.0

    def test_too_few_points(self):
        assert percent_change([(0.0, 10.0)]) == 0.0


class TestClassifyTrend:
    def test_rising(self):
        points = [(float(i), 50.0 + i * 5) for i in range(6)]
        trend = classify_trend(points)
        assert trend["direction"] == "rising"
        assert trend["slope"] == pytest.approx(5.0)
        assert trend["percent_change"] > 0
        assert trend["points"] == 6

    def test_falling(self):
        points = [(float(i), 90.0 - i * 4) for i in range(6)]
        assert classify_trend(points)["direction"] == "falling"

    def test_stable_small_wobble(self):
        points = [(0.0, 50.0), (1.0, 50.4), (2.0, 49.8), (3.0, 50.1)]
        assert classify_trend(points)["direction"] == "stable"

    def test_insufficient_data(self):
        assert classify_trend([])["direction"] == "insufficient_data"
        assert classify_trend([(1.0, 5.0)])["direction"] == "insufficient_data"

    def test_epsilon_controls_sensitivity(self):
        # Slow drift: not a trend with default epsilons, but rising with tight ones.
        points = [(float(i), 50.0 + i * 0.05) for i in range(10)]
        assert classify_trend(points)["direction"] == "stable"
        assert classify_trend(points, slope_epsilon=0.001, percent_epsilon=0.01)["direction"] == "rising"

    def test_result_is_json_safe(self):
        import json

        json.dumps(classify_trend([(0.0, 1.0), (1.0, 2.0)]))


class TestSeriesIntegration:
    def test_trend_for_series(self):
        series = TimeSeries()
        for i in range(5):
            series.add(float(i), 10.0 + i * 3)
        trend = trend_for_series(series)
        assert trend["direction"] == "rising"
        assert trend["points"] == 5

    def test_trend_report_is_sorted_and_complete(self):
        series_map = {
            "cpu": TimeSeries(),
            "disk": TimeSeries(),
        }
        for i in range(3):
            series_map["cpu"].add(float(i), 80.0 + i * 5)
            series_map["disk"].add(float(i), 40.0)
        report = trend_report(series_map)
        assert list(report) == ["cpu", "disk"]
        assert report["cpu"]["direction"] == "rising"
        assert report["disk"]["direction"] == "stable"

    def test_empty_series_reports_insufficient_data(self):
        assert trend_report({"cpu": TimeSeries()})["cpu"]["direction"] == "insufficient_data"
