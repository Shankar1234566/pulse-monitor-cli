"""Configuration loading (JSON or TOML) with aggregated validation.

The config describes the whole run: window size, alert rules, input location
and output preferences. Every problem is collected and reported in a single
:class:`src.errors.ConfigError` so users fix a config in one pass.

Example (TOML)::

    window_size = 20

    [[rules]]
    metric = "cpu"
    threshold = 90
    operator = "gt"
    severity = "critical"
    duration = 3

    [input]
    path = "samples.json"
    format = "json"
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from .alerts import SEVERITIES, AlertRule, normalize_operator
from .errors import ConfigError, ValidationError
from .metrics import SAMPLE_FORMATS
from .validation import (
    ErrorCollector,
    ensure_choice,
    ensure_finite,
    ensure_list,
    ensure_mapping,
    ensure_non_empty_str,
    ensure_positive_int,
)
from .windows import WindowSet

CONFIG_KEYS = ("window_size", "rules", "input", "output", "windows", "notify", "max_age")
INPUT_KEYS = ("path", "format", "default_metric", "metric_field", "value_field", "time_field")
OUTPUT_KEYS = ("format", "log_level", "state_file", "show_stats", "report_file")
OUTPUT_FORMATS = ("text", "json", "csv")
LOG_LEVELS = ("debug", "info", "warning", "error")
NOTIFY_KEYS = ("alert_log", "webhook", "format")


@dataclass(frozen=True)
class InputConfig:
    """Where samples come from and how to parse them."""

    path: str | None = None
    format: str | None = None
    default_metric: str | None = None
    metric_field: str | None = None
    value_field: str | None = None
    time_field: str | None = None


@dataclass(frozen=True)
class OutputConfig:
    """How results are rendered and where state/logs go."""

    format: str = "text"
    log_level: str = "warning"
    state_file: str | None = None
    show_stats: bool = False
    report_file: str | None = None


@dataclass(frozen=True)
class NotifyConfig:
    """Alert delivery targets (JSONL log and/or webhook)."""

    alert_log: str | None = None
    webhook: str | None = None
    format: str = "jsonl"


@dataclass(frozen=True)
class Config:
    """Fully validated runtime configuration."""

    window_size: int = 10
    rules: tuple[AlertRule, ...] = field(default_factory=tuple)
    input: InputConfig = field(default_factory=InputConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    windows: WindowSet = field(default_factory=WindowSet)
    notify: NotifyConfig = field(default_factory=NotifyConfig)
    max_age: float | None = None
    source: str | None = None

    @property
    def rule_map(self) -> dict[str, AlertRule]:
        return {rule.key: rule for rule in self.rules}


def _validate_rule(raw: Any, index: int, errors: ErrorCollector) -> AlertRule | None:
    def build() -> AlertRule:
        if not isinstance(raw, Mapping):
            raise ValidationError(f"rules[{index}] must be an object", path=f"rules[{index}]")
        unknown = sorted(set(raw) - set(AlertRule.__dataclass_fields__))
        if unknown:
            raise ValidationError(
                f"rules[{index}] has unknown key(s): {', '.join(unknown)}",
                path=f"rules[{index}]",
            )
        if "metric" not in raw or "threshold" not in raw:
            missing = [key for key in ("metric", "threshold") if key not in raw]
            raise ValidationError(
                f"rules[{index}] is missing: {', '.join(missing)}", path=f"rules[{index}]"
            )
        return AlertRule.from_dict(dict(raw), index)

    return errors.catch(f"rules[{index}]", build)


def _validate_input(raw: Any, errors: ErrorCollector) -> InputConfig:
    def build() -> InputConfig:
        data = ensure_mapping(raw if raw is not None else {}, "input")
        unknown = sorted(set(data) - set(INPUT_KEYS))
        if unknown:
            raise ValidationError(f"input has unknown key(s): {', '.join(unknown)}", path="input")
        path = data.get("path")
        if path is not None:
            path = ensure_non_empty_str(path, "input.path")
        fmt = data.get("format")
        if fmt is not None:
            fmt = ensure_choice(fmt, "input.format", SAMPLE_FORMATS)
        return InputConfig(
            path=path,
            format=fmt,
            default_metric=_optional_str(data.get("default_metric"), "input.default_metric", errors),
            metric_field=_optional_str(data.get("metric_field"), "input.metric_field", errors),
            value_field=_optional_str(data.get("value_field"), "input.value_field", errors),
            time_field=_optional_str(data.get("time_field"), "input.time_field", errors),
        )

    result = errors.catch("input", build)
    return result if result is not None else InputConfig()


def _optional_str(value: Any, path: str, errors: ErrorCollector) -> str | None:
    if value is None:
        return None
    return errors.catch(path, ensure_non_empty_str, value, path)


def _validate_output(raw: Any, errors: ErrorCollector) -> OutputConfig:
    def build() -> OutputConfig:
        data = ensure_mapping(raw if raw is not None else {}, "output")
        unknown = sorted(set(data) - set(OUTPUT_KEYS))
        if unknown:
            raise ValidationError(f"output has unknown key(s): {', '.join(unknown)}", path="output")
        state_file = data.get("state_file")
        if state_file is not None:
            state_file = ensure_non_empty_str(state_file, "output.state_file")
        report_file = data.get("report_file")
        if report_file is not None:
            report_file = ensure_non_empty_str(report_file, "output.report_file")
        show_stats = data.get("show_stats", False)
        if not isinstance(show_stats, bool):
            raise ValidationError("output.show_stats must be a boolean", path="output.show_stats")
        return OutputConfig(
            format=ensure_choice(data.get("format", "text"), "output.format", OUTPUT_FORMATS),
            log_level=ensure_choice(data.get("log_level", "warning"), "output.log_level", LOG_LEVELS),
            state_file=state_file,
            show_stats=show_stats,
            report_file=report_file,
        )

    result = errors.catch("output", build)
    return result if result is not None else OutputConfig()


def _validate_windows(raw: Any, errors: ErrorCollector) -> WindowSet:
    if raw is None:
        return WindowSet()
    return errors.catch("windows", WindowSet.from_list, raw) or WindowSet()


def _validate_notify(raw: Any, errors: ErrorCollector) -> NotifyConfig:
    def build() -> NotifyConfig:
        data = ensure_mapping(raw if raw is not None else {}, "notify")
        unknown = sorted(set(data) - set(NOTIFY_KEYS))
        if unknown:
            raise ValidationError(f"notify has unknown key(s): {', '.join(unknown)}", path="notify")
        alert_log = data.get("alert_log")
        if alert_log is not None:
            alert_log = ensure_non_empty_str(alert_log, "notify.alert_log")
        webhook = data.get("webhook")
        if webhook is not None:
            webhook = ensure_non_empty_str(webhook, "notify.webhook")
            if not webhook.startswith(("http://", "https://")):
                raise ValidationError(
                    f"notify.webhook must be an http(s) URL, got {webhook!r}", path="notify.webhook"
                )
        return NotifyConfig(
            alert_log=alert_log,
            webhook=webhook,
            format=ensure_choice(data.get("format", "jsonl"), "notify.format", ("jsonl",)),
        )

    result = errors.catch("notify", build)
    return result if result is not None else NotifyConfig()


def parse_config(data: Any, *, source: str | None = None) -> Config:
    """Validate a raw config object; raises one aggregated ConfigError."""
    if not isinstance(data, Mapping):
        raise ConfigError(f"config must be an object, got {type(data).__name__}", path=source)

    errors = ErrorCollector()
    unknown = sorted(set(data) - set(CONFIG_KEYS))
    if unknown:
        errors.errors.append(
            ValidationError(
                f"unknown top-level key(s): {', '.join(unknown)}; allowed: {', '.join(CONFIG_KEYS)}",
                path="config",
            )
        )

    window_size = errors.catch(
        "window_size", ensure_positive_int, data.get("window_size", 10), "window_size", maximum=100_000
    )

    max_age: float | None = None
    if data.get("max_age") is not None:
        max_age = errors.catch("max_age", ensure_finite, data["max_age"], "max_age")
        if max_age is not None and max_age <= 0:
            errors.errors.append(
                ValidationError(f"max_age must be > 0 seconds, got {max_age}", path="max_age")
            )

    raw_rules = data.get("rules", [])
    rules: list[AlertRule] = []
    try:
        ensure_list(raw_rules, "rules")
        if not raw_rules:
            raise ValidationError("at least one rule is required", path="rules")
        for index, raw in enumerate(raw_rules):
            rule = _validate_rule(raw, index, errors)
            if rule is not None:
                rules.append(rule)
    except ValidationError as error:
        errors.errors.append(error)

    input_cfg = _validate_input(data.get("input"), errors)
    output_cfg = _validate_output(data.get("output"), errors)
    windows = _validate_windows(data.get("windows"), errors)
    notify = _validate_notify(data.get("notify"), errors)

    if errors.errors:
        detail = "; ".join(str(error) for error in errors.errors)
        raise ConfigError(f"invalid config{f' ({source})' if source else ''}: {detail}", path=source)

    return Config(
        window_size=window_size,
        rules=tuple(rules),
        input=input_cfg,
        output=output_cfg,
        windows=windows,
        notify=notify,
        max_age=max_age,
        source=source,
    )


def load_config(path: str | Path) -> Config:
    """Load and validate a ``.json`` or ``.toml`` config file."""
    file_path = Path(path)
    try:
        text = file_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfigError(f"config file not found: {file_path}", path=str(file_path)) from None
    except OSError as error:
        raise ConfigError(f"cannot read config {file_path}: {error}", path=str(file_path)) from None

    suffix = file_path.suffix.lower()
    try:
        if suffix == ".toml":
            data = tomllib.loads(text)
        elif suffix == ".json":
            data = json.loads(text)
        else:
            raise ConfigError(
                f"unsupported config extension {suffix or '(none)'}; use .json or .toml",
                path=str(file_path),
            )
    except json.JSONDecodeError as error:
        raise ConfigError(
            f"invalid JSON in {file_path.name}: {error.msg} (line {error.lineno})",
            path=str(file_path),
        ) from None
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"invalid TOML in {file_path.name}: {error}", path=str(file_path)) from None

    return parse_config(data, source=str(file_path))
