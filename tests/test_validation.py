"""Validation helpers: finite-number enforcement and aggregated errors."""

import math

import pytest

from src.errors import ValidationError
from src.validation import (
    ErrorCollector,
    ensure_choice,
    ensure_finite,
    ensure_list,
    ensure_mapping,
    ensure_non_empty_str,
    ensure_positive_int,
)


class TestEnsureFinite:
    @pytest.mark.parametrize("value", [0, -1.5, 42.0, 1e300])
    def test_accepts_real_numbers(self, value):
        assert ensure_finite(value, "v") == float(value)

    @pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
    def test_rejects_nan_and_inf(self, value):
        with pytest.raises(ValidationError) as exc:
            ensure_finite(value, "cpu.value")
        assert "cpu.value" in str(exc.value)

    @pytest.mark.parametrize("value", ["42", True, False, None, [1], {"a": 1}])
    def test_rejects_non_numbers_and_bools(self, value):
        with pytest.raises(ValidationError):
            ensure_finite(value, "v")

    def test_nan_literal_from_json_is_rejected(self):
        # json.loads accepts the non-standard NaN literal; we must not.
        import json

        value = json.loads('{"value": NaN}')["value"]
        assert math.isnan(value)
        with pytest.raises(ValidationError, match="NaN"):
            ensure_finite(value, "value")


class TestEnsurePositiveInt:
    def test_accepts_bounds(self):
        assert ensure_positive_int(1, "n") == 1
        assert ensure_positive_int(5, "n", minimum=2, maximum=10) == 5

    @pytest.mark.parametrize("value", [0, -3])
    def test_rejects_below_minimum(self, value):
        with pytest.raises(ValidationError, match="must be >= 1"):
            ensure_positive_int(value, "n")

    def test_rejects_non_integers_and_bools(self):
        for value in [1.5, "3", True, None]:
            with pytest.raises(ValidationError):
                ensure_positive_int(value, "n")

    def test_rejects_above_maximum(self):
        with pytest.raises(ValidationError, match="must be <= 10"):
            ensure_positive_int(11, "n", maximum=10)


class TestStringChoiceAndContainers:
    def test_non_empty_str_strips(self):
        assert ensure_non_empty_str("  cpu  ", "m") == "cpu"

    @pytest.mark.parametrize("value", ["", "   ", 5, None])
    def test_non_empty_str_rejects(self, value):
        with pytest.raises(ValidationError):
            ensure_non_empty_str(value, "m")

    def test_choice_is_case_insensitive(self):
        assert ensure_choice("JSON", "format", ["json", "csv"]) == "json"

    def test_choice_reports_allowed_values(self):
        with pytest.raises(ValidationError, match="json, csv"):
            ensure_choice("xml", "format", ["json", "csv"])

    def test_mapping_and_list(self):
        assert ensure_mapping({"a": 1}, "cfg") == {"a": 1}
        assert ensure_list([1], "rules") == [1]
        with pytest.raises(ValidationError):
            ensure_mapping([], "cfg")
        with pytest.raises(ValidationError):
            ensure_list({}, "rules")


class TestErrorCollector:
    def test_collects_multiple_errors(self):
        collector = ErrorCollector()
        collector.catch("a", ensure_positive_int, 0, "a")
        collector.catch("b", ensure_finite, float("nan"), "b")
        assert len(collector.errors) == 2
        assert collector.ok is False
        with pytest.raises(ValidationError) as exc:
            collector.raise_if_failed("invalid config")
        assert "a" in str(exc.value) and "b" in str(exc.value)

    def test_returns_value_when_valid(self):
        collector = ErrorCollector()
        assert collector.catch("a", ensure_positive_int, 3, "a") == 3
        assert collector.ok is True
        collector.raise_if_failed("nope")  # does not raise
