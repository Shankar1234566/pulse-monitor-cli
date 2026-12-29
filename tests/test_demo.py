"""Synthetic sample generation (deterministic random walk) and rendering."""

import json

import pytest

from src.demo import DEFAULT_METRICS, generate_samples, render_samples
from src.errors import ValidationError


class TestGenerateSamples:
    def test_default_metrics_and_count(self):
        samples = generate_samples(points=5)
        assert len(samples) == 5 * len(DEFAULT_METRICS)
        assert {s.metric for s in samples} == set(DEFAULT_METRICS)

    def test_deterministic_for_same_seed(self):
        first = generate_samples(points=10, seed=7)
        second = generate_samples(points=10, seed=7)
        assert [s.to_dict() for s in first] == [s.to_dict() for s in second]

    def test_different_seed_changes_values(self):
        first = generate_samples(points=10, seed=1)
        second = generate_samples(points=10, seed=2)
        assert [s.value for s in first] != [s.value for s in second]

    def test_values_stay_in_range(self):
        for sample in generate_samples(points=200, spike_rate=0.5, spike_size=80):
            assert 1.0 <= sample.value <= 100.0

    def test_timestamps_step_by_interval(self):
        samples = generate_samples(points=3, metrics=["cpu"], interval=5.0, start_time=1000.0)
        assert [s.timestamp for s in samples] == [1000.0, 1005.0, 1010.0]

    def test_custom_metric_names(self):
        samples = generate_samples(points=2, metrics=["gpu"])
        assert {s.metric for s in samples} == {"gpu"}

    def test_rejects_bad_arguments(self):
        with pytest.raises(ValidationError):
            generate_samples(points=0)
        with pytest.raises(ValueError, match="spike_rate"):
            generate_samples(spike_rate=1.5)
        with pytest.raises(ValueError, match="interval"):
            generate_samples(interval=0)
        with pytest.raises(ValueError, match="volatility"):
            generate_samples(volatility=-1)
        with pytest.raises(ValidationError):
            generate_samples(metrics=[""])

    def test_spike_rate_one_still_valid(self):
        samples = generate_samples(points=20, metrics=["cpu"], spike_rate=1.0, spike_size=40)
        assert all(1.0 <= s.value <= 100.0 for s in samples)


class TestRenderSamples:
    def test_json_round_trip(self):
        samples = generate_samples(points=3, metrics=["cpu"])
        payload = json.loads(render_samples(samples, "json"))
        assert len(payload) == 3
        assert set(payload[0]) == {"metric", "value", "timestamp"}

    def test_jsonl_has_one_object_per_line(self):
        samples = generate_samples(points=4, metrics=["cpu"])
        text = render_samples(samples, "jsonl")
        lines = text.strip().splitlines()
        assert len(lines) == 4
        assert all(json.loads(line)["metric"] == "cpu" for line in lines)

    def test_csv_has_header_and_rows(self):
        samples = generate_samples(points=4, metrics=["cpu"])
        lines = render_samples(samples, "csv").strip().splitlines()
        assert lines[0] == "timestamp,metric,value"
        assert len(lines) == 5
        parts = lines[1].split(",")
        assert float(parts[0]) == 1_700_000_000.0  # full precision, not 1.7e+09
        assert parts[1] == "cpu"

    def test_csv_preserves_timestamp_precision(self):
        from src.metrics import MetricSample

        samples = [MetricSample("cpu", 1.5, 1_700_000_001.0)]
        row = render_samples(samples, "csv").strip().splitlines()[1].split(",")
        assert row[0] == "1700000001"

    def test_unknown_format(self):
        with pytest.raises(ValueError, match="unknown demo format"):
            render_samples([], "xml")
