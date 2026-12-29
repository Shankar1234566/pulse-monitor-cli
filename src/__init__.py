<<<<<<< HEAD
﻿"""pulse-monitor-cli: threshold-based metric monitoring with rolling windows.

Public API::

    from src import RollingWindow, AlertRule, evaluate_rules, RuleEngine
"""

from .aggregator import MetricRegistry, RollingWindow, TimeSeries
from .alerts import OPERATORS, SEVERITIES, Alert, AlertRule, RuleEngine, evaluate_rules, parse_rule_spec
from .config import Config, load_config, parse_config
from .demo import generate_samples, render_samples
from .errors import ConfigError, PulseError, SourceError, StateError, ValidationError
from .metrics import MetricSample, parse_samples
from .notify import AlertNotifier, load_alert_log, notifier_from_config
from .reporting import build_report, render_csv, render_json, render_text
from .sources import filter_samples, load_samples
from .windows import MaintenanceWindow, WindowSet

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "RollingWindow",
    "TimeSeries",
    "MetricRegistry",
    "AlertRule",
    "RuleEngine",
    "Alert",
    "evaluate_rules",
    "parse_rule_spec",
    "OPERATORS",
    "SEVERITIES",
    "Config",
    "load_config",
    "parse_config",
    "load_samples",
    "filter_samples",
    "MetricSample",
    "parse_samples",
    "build_report",
    "render_text",
    "render_json",
    "render_csv",
    "generate_samples",
    "render_samples",
    "MaintenanceWindow",
    "WindowSet",
    "AlertNotifier",
    "notifier_from_config",
    "load_alert_log",
    "PulseError",
    "ValidationError",
    "ConfigError",
    "SourceError",
    "StateError",
]
=======
﻿
>>>>>>> origin/main
