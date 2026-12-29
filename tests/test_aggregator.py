"""RollingWindow, TimeSeries and MetricRegistry behaviour."""

import statistics

import pytest

from src.aggregator import MetricRegistry, RollingWindow, TimeSeries
from src.errors import ValidationError


class TestRollingWindow:
    def test_original_contract(self):
        # Kept from the original suite: eviction, average, peak.
        window = RollingWindow(size=3)
        for value in [10, 20, 30, 40]:
            window.push(value)
        assert window.average() == 30.0
        assert window.peak() == 40.0

    def test_invalid_size_rejected(self):
        with pytest.raises(ValidationError):
            RollingWindow(0)
        with pytest.raises(ValidationError):
            RollingWindow(-1)
        with pytest.raises(ValidationError):
            RollingWindow(2.5)

    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
    def test_non_finite_values_rejected(self, bad):
        window = RollingWindow(3)
        with pytest.raises(ValidationError, match="finite|NaN"):
            window.push(bad)

    def test_push_rejects_strings_and_bools(self):
        window = RollingWindow(3)
        with pytest.raises(ValidationError):
            window.push("5")
        with pytest.raises(ValidationError):
            window.push(True)

    def test_empty_window_statistics(self):
        window = RollingWindow(5)
        assert window.is_empty is True
        assert window.is_full is False
        assert window.average() == 0.0
        assert window.peak() == 0.0
        assert window.minimum() == 0.0
        assert window.last() is None
        assert window.stdev() == 0.0
        assert window.percentile(95) == 0.0
        assert len(window) == 0

    def test_single_value_statistics(self):
        window = RollingWindow(5)
        window.push(7.5)
        assert window.stdev() == 0.0
        assert window.percentile(50) == 7.5
        assert window.last() == 7.5
        assert window.total() == 7.5

    def test_percentile_interpolates(self):
        window = RollingWindow(10)
        window.push_many([0, 10, 20, 30, 40, 50, 60, 70, 80, 90])
        assert window.percentile(0) == 0
        assert window.percentile(100) == 90
        assert window.percentile(50) == 45
        assert window.percentile(25) == 22.5
        assert window.percentile(95) == pytest.approx(85.5)

    def test_percentile_validates_range(self):
        window = RollingWindow(3)
        window.push(1)
        with pytest.raises(ValidationError, match="between 0 and 100"):
            window.percentile(101)
        with pytest.raises(ValidationError):
            window.percentile(-1)

    def test_stdev_matches_statistics_module(self):
        window = RollingWindow(10)
        values = [4.0, 8.0, 15.0, 16.0, 23.0, 42.0]
        window.push_many(values)
        assert window.stdev() == pytest.approx(statistics.pstdev(values))

    def test_is_full_and_reset(self):
        window = RollingWindow(2)
        window.push_many([1, 2])
        assert window.is_full is True
        assert window.snapshot() == (1.0, 2.0)
        window.reset()
        assert window.is_empty is True
        assert window.snapshot() == ()

    def test_stats_dictionary(self):
        window = RollingWindow(4)
        window.push_many([10, 20, 30])
        stats = window.stats()
        assert stats["count"] == 3
        assert stats["average"] == 20.0
        assert stats["peak"] == 30.0
        assert stats["minimum"] == 10.0
        assert stats["last"] == 30.0
        assert stats["p50"] == 20.0

    def test_push_many_is_order_preserving(self):
        window = RollingWindow(3)
        window.push_many([1, 2, 3, 4])
        assert window.snapshot() == (2.0, 3.0, 4.0)


class TestTimeSeries:
    def test_add_and_latest(self):
        series = TimeSeries()
        assert series.latest is None
        series.add(100.0, 5.0)
        series.add(101.0, 6.0)
        assert series.latest == (101.0, 6.0)
        assert series.average() == 5.5
        assert len(series) == 2

    def test_eviction_by_age(self):
        series = TimeSeries(max_age=10)
        for i in range(5):
            series.add(float(i), 1.0)
        removed = series.evict(now=100.0)
        assert removed == 5
        assert len(series) == 0

    def test_eviction_keeps_recent(self):
        series = TimeSeries(max_age=10)
        series.add(95.0, 1.0)
        series.add(99.0, 2.0)
        # now=106 -> cutoff 96: the 95 sample ages out, 99 stays.
        assert series.evict(now=106.0) == 1
        assert series.latest == (99.0, 2.0)

    def test_evict_without_max_age_is_noop(self):
        series = TimeSeries()
        series.add(1.0, 1.0)
        assert series.evict(now=999.0) == 0

    def test_rejects_invalid_input(self):
        series = TimeSeries(max_age=5)
        with pytest.raises(ValidationError):
            series.add(-1.0, 1.0)
        with pytest.raises(ValidationError):
            series.add(1.0, float("nan"))
        with pytest.raises(ValidationError):
            TimeSeries(max_age=0)

    def test_stats_include_timestamps(self):
        series = TimeSeries()
        series.add(1.0, 10.0)
        series.add(2.0, 20.0)
        stats = series.stats()
        assert stats["count"] == 2
        assert stats["first_timestamp"] == 1.0
        assert stats["last_timestamp"] == 2.0
        assert stats["average"] == 15.0

    def test_empty_stats_have_none_timestamps(self):
        stats = TimeSeries().stats()
        assert stats["first_timestamp"] is None
        assert stats["last_timestamp"] is None


class TestMetricRegistry:
    def test_lazy_windows_and_snapshot(self):
        registry = MetricRegistry(size=3)
        registry.push("cpu", 10)
        registry.push("cpu", 20)
        registry.push("disk", 5)
        assert "cpu" in registry
        assert len(registry) == 2
        assert registry.names() == ["cpu", "disk"]
        snapshot = registry.snapshot()
        assert snapshot["cpu"]["average"] == 15.0
        assert snapshot["disk"]["count"] == 1

    def test_window_size_applies_to_all_metrics(self):
        registry = MetricRegistry(size=2)
        registry.push("cpu", 1)
        registry.push("cpu", 2)
        registry.push("cpu", 3)
        assert registry.window("cpu").snapshot() == (2.0, 3.0)

    def test_invalid_size_and_name(self):
        with pytest.raises(ValidationError):
            MetricRegistry(0)
        registry = MetricRegistry(3)
        with pytest.raises(ValidationError):
            registry.push("", 1)
        with pytest.raises(ValidationError):
            registry.window("  ")
