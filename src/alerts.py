<<<<<<< HEAD
﻿"""Threshold alert rules with hysteresis and sustained-breach support.

* :class:`AlertRule` - one declarative rule (metric, operator, threshold).
* :class:`RuleEngine` - evaluates rules against incoming samples while
  tracking per-rule state, so alerts can require a *sustained* breach and
  clear only after a hysteresis threshold is crossed (flap protection).
* :func:`evaluate_rules` - original functional API, kept for compatibility.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from .errors import ValidationError
from .validation import ensure_choice, ensure_finite, ensure_non_empty_str, ensure_positive_int

#: Supported comparison operators (canonical names).
OPERATORS: dict[str, str] = {
    "gt": "greater than",
    "ge": "greater than or equal",
    "lt": "less than",
    "le": "less than or equal",
    "eq": "equal",
    "ne": "not equal",
}

#: Convenience aliases accepted in configs and on the command line.
OPERATOR_ALIASES: dict[str, str] = {
    ">": "gt",
    ">=": "ge",
    "<": "lt",
    "<=": "le",
    "==": "eq",
    "=": "eq",
    "!=": "ne",
}

SEVERITIES: tuple[str, ...] = ("info", "warning", "critical")

#: Rank used to order alerts (highest severity first).
SEVERITY_RANK: dict[str, int] = {"critical": 0, "warning": 1, "info": 2}


def normalize_operator(operator: Any, path: str = "operator") -> str:
    """Resolve an operator name or symbol to its canonical form."""
    text = ensure_non_empty_str(operator, path).lower()
    text = OPERATOR_ALIASES.get(text, text)
    return ensure_choice(text, path, OPERATORS)


def compare(value: float, operator: str, threshold: float) -> bool:
    """Apply a canonical operator to ``value`` and ``threshold``."""
    if operator == "gt":
        return value > threshold
    if operator == "ge":
        return value >= threshold
    if operator == "lt":
        return value < threshold
    if operator == "le":
        return value <= threshold
    if operator == "eq":
        return value == threshold
    if operator == "ne":
        return value != threshold
    raise ValidationError(f"unknown operator {operator!r}", path="operator")


@dataclass(frozen=True)
class AlertRule:
    """A single threshold rule.

    ``duration`` requires that many *consecutive* breaching samples before an
    alert fires. ``clear_threshold`` enables hysteresis: once active, the rule
    only clears when the value crosses ``clear_threshold`` back to safety
    (e.g. fire at cpu > 90, clear only when cpu < 80).
    """

    metric: str
    threshold: float
    operator: str = "gt"
    clear_threshold: float | None = None
    severity: str = "warning"
    duration: int = 1
    description: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "metric", ensure_non_empty_str(self.metric, "rule.metric"))
        object.__setattr__(self, "threshold", ensure_finite(self.threshold, "rule.threshold"))
        object.__setattr__(self, "operator", normalize_operator(self.operator, "rule.operator"))
        if self.clear_threshold is not None:
            object.__setattr__(
                self, "clear_threshold", ensure_finite(self.clear_threshold, "rule.clear_threshold")
            )
        object.__setattr__(self, "severity", ensure_choice(self.severity, "rule.severity", SEVERITIES))
        object.__setattr__(self, "duration", ensure_positive_int(self.duration, "rule.duration"))
        if not isinstance(self.description, str):
            raise ValidationError("rule.description must be a string", path="rule.description")

    @property
    def key(self) -> str:
        """Stable identifier used in reports and persisted state."""
        return f"{self.metric}:{self.operator}:{self.threshold:g}"

    def triggered(self, value: float) -> bool:
        """Does ``value`` breach this rule? (Original single-sample API.)"""
        return compare(ensure_finite(value, "value"), self.operator, self.threshold)

    def should_clear(self, value: float) -> bool:
        """Is ``value`` safe enough to deactivate an active alert?

        With ``clear_threshold`` set, the clear condition is the *inverse*
        direction of the trigger (``gt`` clears below ``clear_threshold``).
        Without it, clearing means the trigger simply no longer holds.
        """
        value = ensure_finite(value, "value")
        if self.clear_threshold is None:
            return not self.triggered(value)
        inverse = {"gt": "lt", "ge": "le", "lt": "gt", "le": "ge", "eq": "ne", "ne": "eq"}[self.operator]
        return compare(value, inverse, self.clear_threshold)

    def message(self, value: float) -> str:
        """Human-readable breach message (stable wording)."""
        base = f"{self.metric} breached {self.operator} {self.threshold:g}"
        if self.description:
            return f"{base}: {self.description} (value={value:g})"
        return f"{base} (value={value:g})"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], index: int = 0) -> "AlertRule":
        """Build a rule from config data with aggregated error reporting."""
        if not isinstance(data, dict):
            raise ValidationError(f"rules[{index}] must be an object", path=f"rules[{index}]")
        allowed = {"metric", "threshold", "operator", "clear_threshold", "severity", "duration", "description"}
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValidationError(
                f"rules[{index}] has unknown key(s): {', '.join(unknown)}; "
                f"allowed: {', '.join(sorted(allowed))}",
                path=f"rules[{index}]",
            )
        if "metric" not in data:
            raise ValidationError(f"rules[{index}] is missing 'metric'", path=f"rules[{index}].metric")
        if "threshold" not in data:
            raise ValidationError(f"rules[{index}] is missing 'threshold'", path=f"rules[{index}].threshold")
        try:
            return cls(
                metric=data["metric"],
                threshold=data["threshold"],
                operator=data.get("operator", "gt"),
                clear_threshold=data.get("clear_threshold"),
                severity=data.get("severity", "warning"),
                duration=data.get("duration", 1),
                description=data.get("description", ""),
            )
        except ValidationError as error:
            raise ValidationError(f"rules[{index}]: {error.message}", path=error.path) from None


@dataclass
class Alert:
    """A fired alert produced by :class:`RuleEngine`."""

    metric: str
    message: str
    severity: str
    value: float
    operator: str
    threshold: float
    timestamp: float | None = None
    first_seen: float | None = None

    @property
    def rank(self) -> int:
        return SEVERITY_RANK[self.severity]

    def to_dict(self) -> dict:
        return {
            "metric": self.metric,
            "message": self.message,
            "severity": self.severity,
            "value": self.value,
            "operator": self.operator,
            "threshold": self.threshold,
            "timestamp": self.timestamp,
            "first_seen": self.first_seen,
        }


@dataclass
class _RuleState:
    """Mutable per-rule state inside :class:`RuleEngine`."""

    active: bool = False
    consecutive: int = 0
    first_seen: float | None = None
    last_value: float | None = None


class RuleEngine:
    """Evaluate rules over a stream of samples with cross-sample state.

    The engine is the piece that makes ``duration`` (sustained breach) and
    ``clear_threshold`` (hysteresis) possible: both need memory between
    samples, which a pure function cannot have. State is serialisable via
    :meth:`state_dict` / :meth:`load_state_dict` so the CLI can persist it
    between runs.
    """

    def __init__(self, rules: Iterable[AlertRule]) -> None:
        self.rules: list[AlertRule] = list(rules)
        if not self.rules:
            raise ValidationError("at least one alert rule is required", path="rules")
        keys = [rule.key for rule in self.rules]
        if len(keys) != len(set(keys)):
            dupes = sorted({key for key in keys if keys.count(key) > 1})
            raise ValidationError(f"duplicate rule(s): {', '.join(dupes)}", path="rules")
        self._state: dict[str, _RuleState] = {rule.key: _RuleState() for rule in self.rules}

    def evaluate(self, metric: str, value: float, timestamp: float | None = None) -> list[Alert]:
        """Feed one sample; return alerts that are *newly* firing."""
        value = ensure_finite(value, "value")
        fired: list[Alert] = []
        for rule in self.rules:
            if rule.metric != metric:
                continue
            state = self._state[rule.key]
            state.last_value = value
            if state.active:
                if rule.should_clear(value):
                    state.active = False
                    state.consecutive = 0
                    state.first_seen = None
                continue
            if rule.triggered(value):
                state.consecutive += 1
                if state.consecutive >= rule.duration:
                    state.active = True
                    state.first_seen = timestamp
                    fired.append(
                        Alert(
                            metric=rule.metric,
                            message=rule.message(value),
                            severity=rule.severity,
                            value=value,
                            operator=rule.operator,
                            threshold=rule.threshold,
                            timestamp=timestamp,
                            first_seen=timestamp,
                        )
                    )
            else:
                state.consecutive = 0
        return fired

    def evaluate_mapping(self, metrics: Mapping[str, float], timestamp: float | None = None) -> list[Alert]:
        """Evaluate a batch of ``{metric: value}`` samples."""
        alerts: list[Alert] = []
        for metric, value in metrics.items():
            alerts.extend(self.evaluate(metric, value, timestamp))
        return sorted(alerts, key=lambda alert: (alert.rank, alert.metric))

    def active(self) -> list[dict]:
        """Rules that are currently active (fired, not yet cleared)."""
        return [
            {
                "rule": rule.key,
                "metric": rule.metric,
                "severity": rule.severity,
                "first_seen": self._state[rule.key].first_seen,
                "last_value": self._state[rule.key].last_value,
            }
            for rule in self.rules
            if self._state[rule.key].active
        ]

    def state_dict(self) -> dict:
        """JSON-safe snapshot of the engine state for persistence."""
        return {
            rule.key: {
                "active": state.active,
                "consecutive": state.consecutive,
                "first_seen": state.first_seen,
                "last_value": state.last_value,
            }
            for rule, state in ((rule, self._state[rule.key]) for rule in self.rules)
        }

    def load_state_dict(self, data: Mapping[str, Any]) -> None:
        """Restore state produced by :meth:`state_dict` (unknown keys ignored)."""
        if not isinstance(data, dict):
            raise ValidationError("engine state must be an object", path="state")
        for rule in self.rules:
            entry = data.get(rule.key)
            if not isinstance(entry, dict):
                continue
            state = self._state[rule.key]
            state.active = bool(entry.get("active", False))
            state.consecutive = int(entry.get("consecutive", 0))
            state.first_seen = entry.get("first_seen")
            last = entry.get("last_value")
            state.last_value = float(last) if isinstance(last, (int, float)) else None


def evaluate_rules(rules: list[AlertRule], metrics: dict) -> list[str]:
    """Original functional API: messages of every rule breached by ``metrics``.

    Kept for backwards compatibility; new code should use :class:`RuleEngine`,
    which also supports hysteresis and sustained breaches.
    """
    messages = []
    for rule in rules:
        if rule.metric in metrics and rule.triggered(metrics[rule.metric]):
            messages.append(f"{rule.metric} breached {rule.operator} {rule.threshold}")
    return messages


#: Grammar of an inline rule spec: ``metric<threshold>`` / ``metric>=85:critical``.
RULE_SPEC_PATTERN = re.compile(
    r"^(?P<metric>[A-Za-z0-9_.\-/]+)\s*"
    r"(?P<op>>=|<=|!=|==|>|<|=)\s*"
    r"(?P<threshold>[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)"
    r"(?:\s*:\s*(?P<severity>[A-Za-z]+))?$"
)


def parse_rule_spec(spec: str, *, path: str = "--rule") -> AlertRule:
    """Parse an inline rule spec like ``cpu>90`` or ``disk<10:critical``.

    The optional ``:severity`` suffix defaults to ``warning``. This powers
    ``pulse-monitor check --rule ...`` so one-off checks need no config file.
    """
    text = ensure_non_empty_str(spec, path)
    match = RULE_SPEC_PATTERN.match(text)
    if not match:
        raise ValidationError(
            f'{path} must look like "metric>90", "metric>=85.5" or "metric<10:critical"; got {spec!r}',
            path=path,
        )
    return AlertRule(
        metric=match.group("metric"),
        operator=normalize_operator(match.group("op"), path),
        threshold=float(match.group("threshold")),
        severity=(match.group("severity") or "warning").lower(),
    )
=======
﻿from dataclasses import dataclass
from typing import List

@dataclass
class AlertRule:
    metric: str
    threshold: float
    operator: str = 'gt'
    def triggered(self, value: float) -> bool:
        if self.operator == 'gt': return value > self.threshold
        if self.operator == 'lt': return value < self.threshold
        return value == self.threshold

def evaluate_rules(rules: List[AlertRule], metrics: dict) -> List[str]:
    return [f'{r.metric} breached {r.operator} {r.threshold}' for r in rules if r.metric in metrics and r.triggered(metrics[r.metric])]
>>>>>>> origin/main
