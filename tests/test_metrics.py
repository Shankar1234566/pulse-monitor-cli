"""Sample model and JSON/JSONL/CSV parsers."""

import pytest

from src.errors import SourceError, ValidationError
from src.metrics import (
    MetricSample,
    parse_csv_samples,
    parse_json_samples,
    parse_jsonl_samples,
    parse_samples,
    sample_from_record,
)


class TestMetricSample:
    def test_valid_sample(self):
        sample = MetricSample("cpu", 42.0, 1700000000.0)
        assert sample.to_dict() == {"metric": "cpu", "value": 42.0, "timestamp": 1700000000.0}

    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
    def test_rejects_non_finite_values(self, bad):
        with pytest.raises(ValidationError):
            MetricSample("cpu", bad)

    def test_rejects_empty_metric(self):
        with pytest.raises(ValidationError):
            MetricSample("  ", 1.0)

    def test_timestamp_is_optional_but_validated(self):
        assert MetricSample("cpu", 1.0).timestamp is None
        with pytest.raises(ValidationError):
            MetricSample("cpu", 1.0, float("nan"))


class TestJsonParser:
    def test_array_of_records(self):
        text = '[{"metric": "cpu", "value": 10, "timestamp": 1}, {"metric": "mem", "value": 20}]'
        samples = parse_json_samples(text)
        assert len(samples) == 2
        assert samples[0].metric == "cpu"
        assert samples[1].timestamp is None

    def test_bare_object_mapping(self):
        samples = parse_json_samples('{"cpu": 10, "disk": 20}')
        assert [(s.metric, s.value) for s in samples] == [("cpu", 10.0), ("disk", 20.0)]

    def test_metrics_wrapper_with_shared_timestamp(self):
        text = '{"timestamp": 1700000000, "metrics": {"cpu": 10, "mem": 20}}'
        samples = parse_json_samples(text)
        assert all(s.timestamp == 1700000000.0 for s in samples)

    def test_default_metric_for_value_only_records(self):
        samples = parse_json_samples('[{"value": 5}, {"value": 6}]', default_metric="cpu")
        assert {s.metric for s in samples} == {"cpu"}

    def test_rejects_nan_literal(self):
        with pytest.raises(SourceError, match="NaN"):
            parse_json_samples('[{"metric": "cpu", "value": NaN}]')

    def test_rejects_invalid_json_with_line(self):
        with pytest.raises(SourceError) as exc:
            parse_json_samples('[{"metric": "cpu", "value": 1},\n{oops]')
        assert exc.value.line == 2

    def test_rejects_missing_value_and_metric(self):
        with pytest.raises(SourceError, match="missing a value"):
            parse_json_samples('[{"metric": "cpu"}]')
        with pytest.raises(SourceError, match="missing a metric"):
            parse_json_samples('[{"value": 1}]')
        with pytest.raises(SourceError, match="missing a metric"):
            parse_json_samples('[{"value": 1}]', default_metric=None)

    def test_rejects_non_object_records_and_bad_shapes(self):
        with pytest.raises(SourceError, match="must be an object"):
            parse_json_samples("[1, 2]")
        with pytest.raises(SourceError, match="array or object"):
            parse_json_samples('"just a string"')
        with pytest.raises(SourceError, match="no metric values"):
            parse_json_samples("{}")

    def test_record_error_carries_index(self):
        with pytest.raises(SourceError) as exc:
            parse_json_samples('[{"metric": "a", "value": 1}, {"metric": "b", "value": "x"}]')
        assert exc.value.line == 2


class TestJsonlParser:
    def test_skips_blank_lines(self):
        text = '\n{"metric": "cpu", "value": 1}\n\n{"metric": "cpu", "value": 2}\n'
        assert len(parse_jsonl_samples(text)) == 2

    def test_bad_line_reports_line_number(self):
        text = '{"metric": "cpu", "value": 1}\nnot json\n'
        with pytest.raises(SourceError) as exc:
            parse_jsonl_samples(text)
        assert exc.value.line == 2

    def test_empty_input_rejected(self):
        with pytest.raises(SourceError, match="no samples"):
            parse_jsonl_samples("\n\n")

    def test_value_errors_get_line_numbers(self):
        text = '{"metric": "cpu", "value": 1}\n{"metric": "cpu", "value": NaN}\n'
        with pytest.raises(SourceError) as exc:
            parse_jsonl_samples(text)
        assert exc.value.line == 2


class TestCsvParser:
    HEADER = "metric,value,timestamp\n"

    def test_auto_detects_columns(self):
        text = self.HEADER + "cpu,10,1700000000\ncpu,20,1700000001\n"
        samples = parse_csv_samples(text)
        assert len(samples) == 2
        assert samples[0].metric == "cpu"
        assert samples[0].value == 10.0
        assert samples[0].timestamp == 1700000000.0

    def test_default_metric_when_no_metric_column(self):
        text = "value\n10\n20\n"
        samples = parse_csv_samples(text, default_metric="cpu")
        assert [s.value for s in samples] == [10.0, 20.0]

    def test_missing_metric_column_is_an_error(self):
        with pytest.raises(SourceError, match="no metric column"):
            parse_csv_samples("value\n10\n")

    def test_missing_value_column_is_an_error(self):
        with pytest.raises(SourceError, match="no value column"):
            parse_csv_samples("metric,timestamp\ncpu,1\n")

    def test_non_numeric_value_reports_line(self):
        text = self.HEADER + "cpu,10,1\ncpu,high,2\n"
        with pytest.raises(SourceError) as exc:
            parse_csv_samples(text)
        assert exc.value.line == 3

    def test_non_numeric_timestamp_reports_line(self):
        text = self.HEADER + "cpu,10,yesterday\n"
        with pytest.raises(SourceError) as exc:
            parse_csv_samples(text)
        assert exc.value.line == 2

    def test_empty_value_cell_rejected(self):
        text = self.HEADER + "cpu,,1\n"
        with pytest.raises(SourceError, match="empty value"):
            parse_csv_samples(text)

    def test_empty_input_rejected(self):
        with pytest.raises(SourceError):
            parse_csv_samples("")
        with pytest.raises(SourceError, match="no data rows"):
            parse_csv_samples("metric,value\n")

    def test_nan_value_rejected(self):
        text = self.HEADER + "cpu,nan,1\n"
        with pytest.raises(SourceError, match="NaN"):
            parse_csv_samples(text)


class TestDispatch:
    def test_routes_by_format(self):
        assert len(parse_samples('[{"metric":"a","value":1}]', "json")) == 1
        assert len(parse_samples('{"metric":"a","value":1}\n', "jsonl")) == 1
        assert len(parse_samples("metric,value\na,1\n", "csv")) == 1

    def test_unknown_format(self):
        with pytest.raises(ValidationError, match="json, jsonl or csv"):
            parse_samples("x", "xml")

    def test_sample_from_record_directly(self):
        sample = sample_from_record({"name": "cpu", "val": 3}, index=0)
        assert sample.metric == "cpu"
        with pytest.raises(SourceError):
            sample_from_record("nope", index=4)
