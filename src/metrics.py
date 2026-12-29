"""Metric sample model and parsers (JSON, JSON Lines, CSV).

Every parser returns a list of :class:`MetricSample` and raises
:class:`src.errors.SourceError` with the offending line number, so bad input
fails with exit code 2 and a message that points at the exact record.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from typing import Any, Iterable

from .errors import SourceError, ValidationError
from .validation import ensure_finite, ensure_non_empty_str

SAMPLE_FORMATS: tuple[str, ...] = ("json", "jsonl", "csv")

#: Field aliases accepted for the timestamp / metric / value columns.
TIME_FIELDS: tuple[str, ...] = ("timestamp", "ts", "time", "when")
METRIC_FIELDS: tuple[str, ...] = ("metric", "name", "series")
VALUE_FIELDS: tuple[str, ...] = ("value", "val", "reading")


@dataclass(frozen=True)
class MetricSample:
    """One observation: ``metric`` had ``value`` at ``timestamp``."""

    metric: str
    value: float
    timestamp: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "metric", ensure_non_empty_str(self.metric, "sample.metric"))
        object.__setattr__(self, "value", ensure_finite(self.value, "sample.value"))
        if self.timestamp is not None:
            object.__setattr__(self, "timestamp", ensure_finite(self.timestamp, "sample.timestamp"))

    def to_dict(self) -> dict:
        return {"metric": self.metric, "value": self.value, "timestamp": self.timestamp}


def _first(record: dict, names: Iterable[str]) -> Any:
    for name in names:
        if name in record:
            return record[name]
    return None


def sample_from_record(record: Any, *, index: int, default_metric: str | None = None) -> MetricSample:
    """Convert one JSON record into a :class:`MetricSample`.

    Accepted shapes::

        {"metric": "cpu", "value": 92.5, "timestamp": 1700000000}
        {"name": "cpu", "val": 92.5}
        {"cpu": 92.5}                    # metric name is the key (default_metric)

    ``NaN``/``Infinity`` values are rejected - JSON files produced by other
    tools sometimes contain those literals and they must not poison averages.
    """
    where = f"sample[{index}]"
    if not isinstance(record, dict):
        raise SourceError(f"{where} must be an object, got {type(record).__name__}", line=index + 1)
    metric = _first(record, METRIC_FIELDS)
    value = _first(record, VALUE_FIELDS)
    if metric is None and value is None and len(record) == 1:
        # {"cpu": 92.5} shorthand: the single key is the metric name.
        key, raw = next(iter(record.items()))
        metric, value = key, raw
    if value is None:
        raise SourceError(
            f"{where} is missing a value field ({', '.join(VALUE_FIELDS)})", line=index + 1
        )
    if metric is None:
        if default_metric:
            metric = default_metric
        else:
            raise SourceError(
                f"{where} is missing a metric field ({', '.join(METRIC_FIELDS)})", line=index + 1
            )
    timestamp = _first(record, TIME_FIELDS)
    try:
        return MetricSample(
            metric=str(metric),
            value=value,
            timestamp=None if timestamp is None else float(timestamp),
        )
    except ValidationError as error:
        raise SourceError(f"{where}: {error.message}", line=index + 1) from None


def parse_json_samples(text: str, *, default_metric: str | None = None) -> list[MetricSample]:
    """Parse a JSON array of records, or an object of ``{metric: value}``."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise SourceError(f"invalid JSON: {error.msg}", line=error.lineno) from None
    if isinstance(data, dict):
        # Either {"metrics": {...}} or a bare {metric: value} mapping.
        inner = data.get("metrics") if isinstance(data.get("metrics"), dict) else data
        records = []
        for key, value in inner.items():
            if key in TIME_FIELDS:
                continue
            record: dict = {"metric": key, "value": value}
            for time_name in TIME_FIELDS:
                if time_name in data and isinstance(data[time_name], (int, float)):
                    record["timestamp"] = data[time_name]
                    break
            records.append(record)
        if not records:
            raise SourceError("JSON object contains no metric values")
        return [sample_from_record(record, index=i) for i, record in enumerate(records)]
    if not isinstance(data, list):
        raise SourceError(f"JSON payload must be an array or object, got {type(data).__name__}")
    return [sample_from_record(record, index=i, default_metric=default_metric) for i, record in enumerate(data)]


def parse_jsonl_samples(text: str, *, default_metric: str | None = None) -> list[MetricSample]:
    """Parse newline-delimited JSON; blank lines are skipped."""
    samples: list[MetricSample] = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            record = json.loads(stripped)
        except json.JSONDecodeError as error:
            raise SourceError(f"invalid JSON on line {number}: {error.msg}", line=number) from None
        try:
            samples.append(sample_from_record(record, index=number - 1, default_metric=default_metric))
        except SourceError as error:
            raise SourceError(error.message, line=number) from None
    if not samples:
        raise SourceError("input contains no samples")
    return samples


def parse_csv_samples(
    text: str,
    *,
    default_metric: str | None = None,
    metric_field: str | None = None,
    value_field: str | None = None,
    time_field: str | None = None,
) -> list[MetricSample]:
    """Parse CSV with a header row.

    Column names are auto-detected from the aliases in :data:`METRIC_FIELDS`,
    :data:`VALUE_FIELDS` and :data:`TIME_FIELDS` unless overridden. When the
    metric column is absent, ``default_metric`` names the single series.
    """
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise SourceError("CSV input is empty or has no header row")
    fields = [name.strip() for name in reader.fieldnames if name is not None]
    metric_col = metric_field or next((f for f in fields if f in METRIC_FIELDS), None)
    value_col = value_field or next((f for f in fields if f in VALUE_FIELDS), None)
    time_col = time_field or next((f for f in fields if f in TIME_FIELDS), None)
    if value_col is None:
        raise SourceError(f"CSV header has no value column (looked for {', '.join(VALUE_FIELDS)})")
    if metric_col is None and default_metric is None:
        raise SourceError(
            f"CSV header has no metric column (looked for {', '.join(METRIC_FIELDS)}) "
            "and no default metric was provided"
        )

    samples: list[MetricSample] = []
    for number, row in enumerate(reader, start=2):
        raw_value = (row.get(value_col) or "").strip()
        if raw_value == "":
            raise SourceError(f"line {number}: empty value in column {value_col!r}", line=number)
        try:
            value = float(raw_value)
        except ValueError:
            raise SourceError(
                f"line {number}: value {raw_value!r} in column {value_col!r} is not a number",
                line=number,
            ) from None
        metric = (row.get(metric_col) or "").strip() if metric_col else default_metric
        if not metric:
            raise SourceError(f"line {number}: empty metric name", line=number)
        timestamp = None
        if time_col and (row.get(time_col) or "").strip():
            try:
                timestamp = float(row[time_col])
            except ValueError:
                raise SourceError(
                    f"line {number}: timestamp {row[time_col]!r} is not a number", line=number
                ) from None
        try:
            samples.append(MetricSample(metric=metric, value=value, timestamp=timestamp))
        except ValidationError as error:
            raise SourceError(f"line {number}: {error.message}", line=number) from None
    if not samples:
        raise SourceError("CSV input contains no data rows")
    return samples


def parse_samples(
    text: str,
    fmt: str,
    *,
    default_metric: str | None = None,
    metric_field: str | None = None,
    value_field: str | None = None,
    time_field: str | None = None,
) -> list[MetricSample]:
    """Dispatch to the parser for ``fmt`` (``json`` / ``jsonl`` / ``csv``)."""
    fmt = ensure_non_empty_str(fmt, "format").lower()
    if fmt == "json":
        return parse_json_samples(text, default_metric=default_metric)
    if fmt == "jsonl":
        return parse_jsonl_samples(text, default_metric=default_metric)
    if fmt == "csv":
        return parse_csv_samples(
            text,
            default_metric=default_metric,
            metric_field=metric_field,
            value_field=value_field,
            time_field=time_field,
        )
    raise ValidationError(f"unknown input format {fmt!r}; expected json, jsonl or csv", path="format")
