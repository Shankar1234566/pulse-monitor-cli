"""Input source helpers: format detection, file and stdin reading."""

import io

import pytest

from src.errors import SourceError
from src.sources import detect_format, filter_samples, load_samples, read_text


class TestDetectFormat:
    def test_explicit_wins(self):
        assert detect_format("data.csv", "json") == "json"
        assert detect_format(None, "csv") == "csv"

    @pytest.mark.parametrize(
        "path,expected",
        [("a.json", "json"), ("a.jsonl", "jsonl"), ("a.ndjson", "jsonl"), ("a.csv", "csv")],
    )
    def test_by_extension(self, path, expected):
        assert detect_format(path) == expected

    def test_defaults_to_json(self):
        assert detect_format("data.unknown") == "json"
        assert detect_format(None) == "json"
        assert detect_format("noextension") == "json"

    def test_invalid_explicit_format(self):
        with pytest.raises(Exception):
            detect_format(None, "xml")


class TestReadText:
    def test_reads_file(self, tmp_path):
        target = tmp_path / "in.json"
        target.write_text('{"a": 1}', encoding="utf-8")
        text, label = read_text(target)
        assert text == '{"a": 1}'
        assert label == str(target)

    def test_missing_file(self, tmp_path):
        with pytest.raises(SourceError, match="not found"):
            read_text(tmp_path / "missing.json")

    def test_directory_instead_of_file(self, tmp_path):
        with pytest.raises(SourceError, match="directory"):
            read_text(tmp_path)

    def test_non_utf8_file(self, tmp_path):
        target = tmp_path / "bad.json"
        target.write_bytes(b"\xff\xfe\x00")
        with pytest.raises(SourceError, match="UTF-8"):
            read_text(target)

    def test_stdin_dash(self, monkeypatch):
        monkeypatch.setattr("sys.stdin", io.StringIO('{"metric": "cpu", "value": 1}'))
        text, label = read_text("-")
        assert "cpu" in text
        assert label == "<stdin>"


class TestLoadSamples:
    def test_loads_json_file(self, tmp_path):
        target = tmp_path / "samples.json"
        target.write_text('[{"metric": "cpu", "value": 5}]', encoding="utf-8")
        samples, label = load_samples(target)
        assert len(samples) == 1
        assert label == str(target)

    def test_format_follows_extension(self, tmp_path):
        target = tmp_path / "samples.csv"
        target.write_text("metric,value\ncpu,5\n", encoding="utf-8")
        samples, _ = load_samples(target)
        assert samples[0].value == 5.0

    def test_explicit_format_overrides_extension(self, tmp_path):
        target = tmp_path / "samples.csv"
        # File is CSV data but declared json -> parse error proves override.
        target.write_text("metric,value\ncpu,5\n", encoding="utf-8")
        with pytest.raises(SourceError):
            load_samples(target, fmt="json")

    def test_empty_input_is_an_error(self, tmp_path):
        target = tmp_path / "empty.json"
        target.write_text("   \n", encoding="utf-8")
        with pytest.raises(SourceError, match="empty"):
            load_samples(target)

    def test_stdin_via_none_path(self, monkeypatch):
        monkeypatch.setattr("sys.stdin", io.StringIO('[{"metric": "cpu", "value": 3}]'))
        samples, label = load_samples(None)
        assert samples[0].value == 3.0
        assert label == "<stdin>"

    def test_parse_error_keeps_source_label(self, tmp_path):
        target = tmp_path / "broken.json"
        target.write_text("[{oops]", encoding="utf-8")
        with pytest.raises(SourceError) as exc:
            load_samples(target)
        assert exc.value.path == str(target)


class TestFilterSamples:
    def _samples(self):
        from src.metrics import MetricSample

        return [
            MetricSample("cpu", 1.0, 100.0),
            MetricSample("cpu", 2.0, 200.0),
            MetricSample("cpu", 3.0, 300.0),
        ]

    def test_no_filters_returns_all(self):
        assert len(filter_samples(self._samples())) == 3

    def test_since_only(self):
        kept = filter_samples(self._samples(), since=200.0)
        assert [s.timestamp for s in kept] == [200.0, 300.0]

    def test_until_only(self):
        kept = filter_samples(self._samples(), until=200.0)
        assert [s.timestamp for s in kept] == [100.0, 200.0]

    def test_range_is_inclusive(self):
        kept = filter_samples(self._samples(), since=100.0, until=300.0)
        assert len(kept) == 3
        assert len(filter_samples(self._samples(), since=101.0, until=299.0)) == 1

    def test_iso_strings_accepted(self):
        kept = filter_samples(
            self._samples(), since="1970-01-01T00:03:20Z"  # epoch 200
        )
        assert [s.timestamp for s in kept] == [200.0, 300.0]

    def test_inverted_range_rejected(self):
        from src.errors import ValidationError

        with pytest.raises(ValidationError, match="since"):
            filter_samples(self._samples(), since=300.0, until=100.0)

    def test_bad_timestamp_rejected(self):
        from src.errors import ValidationError

        with pytest.raises(ValidationError):
            filter_samples(self._samples(), since="yesterday")

    def test_undated_samples_dropped_when_filtering(self):
        from src.metrics import MetricSample

        samples = [MetricSample("cpu", 1.0), MetricSample("cpu", 2.0, 150.0)]
        kept = filter_samples(samples, since=100.0)
        assert [s.timestamp for s in kept] == [150.0]
        assert len(filter_samples(samples)) == 2  # no filter -> undated kept
