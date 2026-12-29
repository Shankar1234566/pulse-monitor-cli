"""Config loading and aggregated validation (JSON + TOML)."""

import json

import pytest

from src.config import Config, load_config, parse_config
from src.errors import ConfigError, ValidationError

VALID = {
    "window_size": 20,
    "rules": [
        {"metric": "cpu", "threshold": 90, "operator": "gt", "severity": "critical"},
        {"metric": "disk", "threshold": 10, "operator": "lt", "duration": 3},
    ],
    "input": {"path": "samples.json", "format": "json", "default_metric": "cpu"},
    "output": {"format": "json", "log_level": "info", "state_file": ".state.json"},
}


class TestParseConfig:
    def test_valid_config(self):
        config = parse_config(VALID)
        assert isinstance(config, Config)
        assert config.window_size == 20
        assert len(config.rules) == 2
        assert config.rules[0].severity == "critical"
        assert config.rules[1].duration == 3
        assert config.input.path == "samples.json"
        assert config.output.format == "json"
        assert config.output.log_level == "info"

    def test_defaults(self):
        config = parse_config({"rules": [{"metric": "cpu", "threshold": 1}]})
        assert config.window_size == 10
        assert config.output.format == "text"
        assert config.output.log_level == "warning"
        assert config.input.path is None

    def test_requires_rules(self):
        with pytest.raises(ConfigError, match="at least one rule"):
            parse_config({})

    def test_rejects_non_object(self):
        with pytest.raises(ConfigError, match="must be an object"):
            parse_config([1, 2])

    def test_unknown_top_level_key_reported_alongside_rule_errors(self):
        with pytest.raises(ConfigError) as exc:
            parse_config({"rulez": [], "window_size": 0, "rules": [{"threshold": 1}]})
        message = str(exc.value)
        assert "unknown top-level" in message
        assert "window_size" in message
        assert "rules[0]" in message  # missing metric

    def test_aggregates_multiple_rule_errors(self):
        with pytest.raises(ConfigError) as exc:
            parse_config(
                {
                    "rules": [
                        {"threshold": 1},
                        {"metric": "cpu", "threshold": 90, "operator": "≈"},
                        {"metric": "mem", "threshold": 1, "severity": "meh"},
                    ]
                }
            )
        message = str(exc.value)
        assert "rules[0]" in message
        assert "rules[1]" in message
        assert "rules[2]" in message

    def test_unknown_rule_key_rejected(self):
        with pytest.raises(ConfigError, match="unknown key"):
            parse_config({"rules": [{"metric": "cpu", "threshold": 1, "level": 5}]})

    @pytest.mark.parametrize("window", [0, -1, 1.5, "10", True])
    def test_bad_window_size(self, window):
        with pytest.raises(ConfigError, match="window_size"):
            parse_config({"window_size": window, "rules": [{"metric": "a", "threshold": 1}]})

    def test_bad_input_and_output_sections(self):
        with pytest.raises(ConfigError, match="input.format"):
            parse_config({"rules": [{"metric": "a", "threshold": 1}], "input": {"format": "xml"}})
        with pytest.raises(ConfigError, match="output.log_level"):
            parse_config({"rules": [{"metric": "a", "threshold": 1}], "output": {"log_level": "loud"}})
        with pytest.raises(ConfigError, match="output has unknown"):
            parse_config({"rules": [{"metric": "a", "threshold": 1}], "output": {"colour": True}})
        with pytest.raises(ConfigError, match="input has unknown"):
            parse_config({"rules": [{"metric": "a", "threshold": 1}], "input": {"urL": "x"}})

    def test_bad_operator_in_rule(self):
        with pytest.raises(ConfigError, match=r"rules\[0\].*operator"):
            parse_config({"rules": [{"metric": "cpu", "threshold": 90, "operator": "bogus"}]})

    def test_non_list_rules(self):
        with pytest.raises(ConfigError, match="rules must be a list"):
            parse_config({"rules": {"metric": "cpu"}})

    def test_rule_threshold_nan_rejected(self):
        with pytest.raises(ConfigError, match="NaN"):
            parse_config({"rules": [{"metric": "cpu", "threshold": float("nan")}]})

    def test_config_carries_source(self):
        config = parse_config(VALID, source="pulse.toml")
        assert config.source == "pulse.toml"


class TestLoadConfig:
    def test_json_file(self, tmp_path):
        path = tmp_path / "pulse.json"
        path.write_text(json.dumps(VALID), encoding="utf-8")
        config = load_config(path)
        assert config.window_size == 20

    def test_toml_file(self, tmp_path):
        path = tmp_path / "pulse.toml"
        path.write_text(
            """
window_size = 7

[[rules]]
metric = "cpu"
threshold = 90
operator = ">="
severity = "critical"

[output]
format = "json"
""",
            encoding="utf-8",
        )
        config = load_config(path)
        assert config.window_size == 7
        assert config.rules[0].operator == "ge"
        assert config.output.format == "json"

    def test_toml_windows_and_notify_sections(self, tmp_path):
        # Regression: tomllib yields datetime objects for TOML offset date-times.
        path = tmp_path / "pulse.toml"
        path.write_text(
            """
window_size = 20
max_age = 300

[[rules]]
metric = "cpu"
threshold = 90
operator = "gt"
clear_threshold = 80
severity = "critical"
duration = 2

[[windows]]
start = 2026-01-15T02:00:00Z
end   = 2026-01-15T04:00:00Z
metric = "cpu*"
reason = "nightly patching"

[notify]
alert_log = "alerts.jsonl"
""",
            encoding="utf-8",
        )
        config = load_config(path)
        assert config.max_age == 300
        assert len(config.windows) == 1
        window = config.windows.windows[0]
        assert window.metric == "cpu*"
        assert window.reason == "nightly patching"
        assert window.end > window.start
        assert config.notify.alert_log == "alerts.jsonl"

    def test_missing_file(self, tmp_path):
        with pytest.raises(ConfigError, match="not found"):
            load_config(tmp_path / "nope.json")

    def test_unsupported_extension(self, tmp_path):
        path = tmp_path / "pulse.yaml"
        path.write_text("x: 1", encoding="utf-8")
        with pytest.raises(ConfigError, match="unsupported config extension"):
            load_config(path)

    def test_broken_json_reports_location(self, tmp_path):
        path = tmp_path / "pulse.json"
        path.write_text('{"rules": [', encoding="utf-8")
        with pytest.raises(ConfigError, match="invalid JSON"):
            load_config(path)

    def test_broken_toml(self, tmp_path):
        path = tmp_path / "pulse.toml"
        path.write_text("window_size = [", encoding="utf-8")
        with pytest.raises(ConfigError, match="invalid TOML"):
            load_config(path)

    def test_directory_as_config(self, tmp_path):
        with pytest.raises(ConfigError, match="cannot read"):
            load_config(tmp_path)
