"""Alert rules: operators, hysteresis, sustained breaches, engine state."""

import pytest

from src.alerts import (
    OPERATORS,
    Alert,
    AlertRule,
    RuleEngine,
    compare,
    evaluate_rules,
    normalize_operator,
    parse_rule_spec,
)
from src.errors import ValidationError


class TestOperators:
    @pytest.mark.parametrize(
        "operator,value,threshold,expected",
        [
            ("gt", 5, 5, False), ("gt", 5.1, 5, True),
            ("ge", 5, 5, True), ("ge", 4.9, 5, False),
            ("lt", 4.9, 5, True), ("lt", 5, 5, False),
            ("le", 5, 5, True), ("le", 5.1, 5, False),
            ("eq", 5, 5, True), ("eq", 5, 6, False),
            ("ne", 5, 6, True), ("ne", 6, 6, False),
        ],
    )
    def test_compare(self, operator, value, threshold, expected):
        assert compare(value, operator, threshold) is expected

    def test_all_documented_operators_exist(self):
        assert set(OPERATORS) == {"gt", "ge", "lt", "le", "eq", "ne"}

    @pytest.mark.parametrize("alias,canonical", [(">=", "ge"), ("!", None), ("==", "eq"), ("!=", "ne")])
    def test_aliases(self, alias, canonical):
        if canonical is None:
            with pytest.raises(ValidationError):
                normalize_operator(alias)
        else:
            assert normalize_operator(alias) == canonical

    def test_unknown_operator_reports_choices(self):
        with pytest.raises(ValidationError, match="gt, ge, lt"):
            normalize_operator("≈")


class TestAlertRule:
    def test_defaults(self):
        rule = AlertRule("cpu", 90)
        assert rule.operator == "gt"
        assert rule.severity == "warning"
        assert rule.duration == 1
        assert rule.clear_threshold is None
        assert rule.triggered(91) is True
        assert rule.triggered(89) is False

    def test_original_positional_signature(self):
        rule = AlertRule("cpu", 80.0, "gt")
        assert rule.triggered(92.5) is True
        assert evaluate_rules([rule], {"cpu": 92.5}) == ["cpu breached gt 80.0"]

    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), "high"])
    def test_threshold_must_be_finite(self, bad):
        with pytest.raises(ValidationError):
            AlertRule("cpu", bad)

    def test_validation_errors_carry_path(self):
        with pytest.raises(ValidationError) as exc:
            AlertRule("", 90)
        assert exc.value.path == "rule.metric"
        with pytest.raises(ValidationError) as exc:
            AlertRule("cpu", 90, operator="bogus")
        assert exc.value.path == "rule.operator"
        with pytest.raises(ValidationError) as exc:
            AlertRule("cpu", 90, severity="meh")
        assert exc.value.path == "rule.severity"
        with pytest.raises(ValidationError) as exc:
            AlertRule("cpu", 90, duration=0)
        assert exc.value.path == "rule.duration"

    def test_hysteresis_clear_condition(self):
        rule = AlertRule("cpu", 90, "gt", clear_threshold=80)
        assert rule.triggered(95) is True
        assert rule.should_clear(85) is False   # still above clear point -> stays active
        assert rule.should_clear(79) is True    # below clear point -> clears

    def test_no_hysteresis_clears_when_trigger_stops(self):
        rule = AlertRule("cpu", 90, "gt")
        assert rule.should_clear(95) is False
        assert rule.should_clear(89) is True

    def test_key_is_stable(self):
        assert AlertRule("cpu", 90.5, "gt").key == "cpu:gt:90.5"

    def test_message_includes_description(self):
        rule = AlertRule("cpu", 90, description="saturation")
        assert "saturation" in rule.message(95)

    def test_from_dict_reports_index(self):
        with pytest.raises(ValidationError, match=r"rules\[2\]"):
            AlertRule.from_dict({"metric": "cpu"}, index=2)
        with pytest.raises(ValidationError, match=r"rules\[0\]"):
            AlertRule.from_dict({"metric": "cpu", "threshold": 1, "wut": 1}, index=0)
        rule = AlertRule.from_dict({"metric": "cpu", "threshold": 90, "operator": ">="}, index=0)
        assert rule.operator == "ge"


class TestRuleEngine:
    def test_requires_rules(self):
        with pytest.raises(ValidationError):
            RuleEngine([])

    def test_rejects_duplicate_rules(self):
        with pytest.raises(ValidationError, match="duplicate"):
            RuleEngine([AlertRule("cpu", 90), AlertRule("cpu", 90)])

    def test_fires_once_until_cleared(self):
        engine = RuleEngine([AlertRule("cpu", 90, duration=1)])
        assert len(engine.evaluate("cpu", 95)) == 1
        assert len(engine.evaluate("cpu", 96)) == 0  # already active
        assert len(engine.active()) == 1
        assert engine.evaluate("cpu", 80) == []      # clears (no hysteresis)
        assert engine.active() == []
        assert len(engine.evaluate("cpu", 95)) == 1  # fires again after clear

    def test_duration_requires_consecutive_breaches(self):
        engine = RuleEngine([AlertRule("cpu", 90, duration=3)])
        assert engine.evaluate("cpu", 95) == []
        assert engine.evaluate("cpu", 96) == []
        assert len(engine.evaluate("cpu", 97)) == 1
        # A dip below threshold resets the counter.
        assert engine.evaluate("cpu", 50) == []
        assert engine.evaluate("cpu", 95) == []
        assert engine.evaluate("cpu", 96) == []

    def test_hysteresis_prevents_flapping(self):
        engine = RuleEngine([AlertRule("cpu", 90, "gt", clear_threshold=80)])
        assert len(engine.evaluate("cpu", 95)) == 1
        # Oscillating around 90 but above the clear point: stays active, no re-fire.
        assert engine.evaluate("cpu", 85) == []
        assert engine.evaluate("cpu", 95) == []
        assert len(engine.active()) == 1
        # Dropping below the clear point deactivates.
        engine.evaluate("cpu", 75)
        assert engine.active() == []
        assert len(engine.evaluate("cpu", 95)) == 1

    def test_evaluate_mapping_sorts_by_severity(self):
        engine = RuleEngine(
            [
                AlertRule("cpu", 50, severity="warning"),
                AlertRule("disk", 50, severity="critical"),
            ]
        )
        alerts = engine.evaluate_mapping({"cpu": 99, "disk": 99})
        assert [alert.severity for alert in alerts] == ["critical", "warning"]

    def test_ignores_other_metrics(self):
        engine = RuleEngine([AlertRule("cpu", 90)])
        assert engine.evaluate("memory", 999) == []

    def test_rejects_non_finite_sample(self):
        engine = RuleEngine([AlertRule("cpu", 90)])
        with pytest.raises(ValidationError):
            engine.evaluate("cpu", float("nan"))

    def test_state_round_trip(self):
        engine = RuleEngine([AlertRule("cpu", 90, duration=3)])
        engine.evaluate("cpu", 95)
        engine.evaluate("cpu", 96)
        state = engine.state_dict()

        restored = RuleEngine([AlertRule("cpu", 90, duration=3)])
        restored.load_state_dict(state)
        # One more breach completes the sustained window in the new process.
        alerts = restored.evaluate("cpu", 97)
        assert len(alerts) == 1
        assert restored.state_dict()["cpu:gt:90"]["active"] is True

    def test_load_state_tolerates_unknown_and_missing_keys(self):
        engine = RuleEngine([AlertRule("cpu", 90)])
        engine.load_state_dict({"ghost:gt:1": {"active": True}})
        with pytest.raises(ValidationError):
            engine.load_state_dict(["nope"])
        assert engine.active() == []

    def test_alert_payload_is_json_safe(self):
        engine = RuleEngine([AlertRule("cpu", 90, severity="critical")])
        alert = engine.evaluate("cpu", 95, timestamp=1700000000.0)[0]
        assert isinstance(alert, Alert)
        payload = alert.to_dict()
        assert payload["metric"] == "cpu"
        assert payload["severity"] == "critical"
        assert payload["timestamp"] == 1700000000.0
        assert payload["value"] == 95.0


class TestParseRuleSpec:
    @pytest.mark.parametrize(
        "spec,metric,operator,threshold,severity",
        [
            ("cpu>90", "cpu", "gt", 90.0, "warning"),
            ("cpu >= 85.5", "cpu", "ge", 85.5, "warning"),
            ("disk<10:critical", "disk", "lt", 10.0, "critical"),
            ("memory<=80:info", "memory", "le", 80.0, "info"),
            ("net.io!=0", "net.io", "ne", 0.0, "warning"),
            ("load==1.5", "load", "eq", 1.5, "warning"),
            ("requests-per-sec>1e3", "requests-per-sec", "gt", 1000.0, "warning"),
        ],
    )
    def test_valid_specs(self, spec, metric, operator, threshold, severity):
        rule = parse_rule_spec(spec)
        assert rule.metric == metric
        assert rule.operator == operator
        assert rule.threshold == threshold
        assert rule.severity == severity

    def test_parsed_rule_works_in_engine(self):
        engine = RuleEngine([parse_rule_spec("cpu>90:critical")])
        assert len(engine.evaluate("cpu", 95)) == 1

    @pytest.mark.parametrize(
        "bad",
        ["", "cpu", "cpu>", ">90", "cpu>>90", "cpu > ninety", "  "],
    )
    def test_invalid_specs(self, bad):
        with pytest.raises(ValidationError, match="metric|non-empty"):
            parse_rule_spec(bad)

    def test_invalid_severity_suffix_is_rejected(self):
        with pytest.raises(ValidationError, match="severity"):
            parse_rule_spec("cpu>90:banana")

    def test_error_carries_path(self):
        with pytest.raises(ValidationError) as exc:
            parse_rule_spec("cpu>", path="--rule")
        assert exc.value.path == "--rule"
