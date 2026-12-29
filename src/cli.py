"""Command-line interface for pulse-monitor-cli.

Commands
--------
``check``  Evaluate alert rules against an input file (or stdin) and report.
``stats``  Aggregate the input and print window statistics.
``rules``  Validate and list the rules from a config file.
``watch``  Stream JSON Lines input and print alerts as they fire.

Exit codes
----------
``0``  success / no alerts
``1``  alerts detected (``check``/``watch``)
``2``  usage, configuration or input error
``130`` interrupted (Ctrl-C during ``watch``)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Sequence, TextIO

from . import __version__
from .aggregator import MetricRegistry, TimeSeries
from .alerts import RuleEngine
from .config import Config, NotifyConfig, load_config
from .demo import generate_samples, render_samples
from .errors import ConfigError, PulseError, SourceError
from .logging_setup import LOG_LEVELS, setup_logging
from .metrics import SAMPLE_FORMATS
from .notify import AlertNotifier
from .reporting import build_report, render
from .sources import filter_samples, load_samples
from .state import StateStore
from .trend import trend_report
from .windows import WindowSet
EXIT_OK = 0
EXIT_ALERT = 1
EXIT_ERROR = 2
EXIT_INTERRUPTED = 130

USAGE_EPILOGUE = """\
examples:
  pulse-monitor check --config pulse.toml --input samples.json
  pulse-monitor check --rule 'cpu>90:critical' --input samples.json
  pulse-monitor check --config pulse.toml --json < samples.jsonl
  pulse-monitor stats --input metrics.csv --format csv --default-metric cpu
  pulse-monitor rules --config pulse.toml
  pulse-monitor demo --points 48 --output samples.jsonl
  pulse-monitor history --alert-log alerts.jsonl
  tail -f metrics.jsonl | pulse-monitor watch --config pulse.toml

exit codes: 0 = ok, 1 = alerts detected, 2 = usage/config/input error
"""


class _Parser(argparse.ArgumentParser):
    """Argument parser that exits with our code-2 convention."""

    def error(self, message: str) -> Any:  # noqa: D102 - argparse contract
        self.exit(EXIT_ERROR, f"{self.prog}: error: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    """Construct the full CLI parser (also used by tests)."""
    parser = _Parser(
        prog="pulse-monitor",
        description="Threshold-based metric monitoring with rolling-window aggregation.",
        epilog=USAGE_EPILOGUE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"pulse-monitor {__version__}")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", "-c", metavar="FILE", help="JSON or TOML config file")
    common.add_argument("--input", "-i", metavar="FILE", help="metric input file ('-' = stdin)")
    common.add_argument(
        "--format",
        "-f",
        choices=SAMPLE_FORMATS,
        help="input format (default: from extension, else json)",
    )
    common.add_argument(
        "--default-metric",
        metavar="NAME",
        help="metric name for inputs that carry only values",
    )
    common.add_argument("--json", action="store_true", help="emit machine-readable JSON on stdout")
    common.add_argument(
        "--log-level",
        choices=sorted(LOG_LEVELS),
        help="logging verbosity (default: from config, else warning)",
    )
    common.add_argument("--log-file", metavar="FILE", help="also write logs to this file")
    common.add_argument("--json-logs", action="store_true", help="format logs as JSON lines")
    common.add_argument("--state-file", metavar="FILE", help="alert state file between runs")

    subparsers = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)

    check = subparsers.add_parser(
        "check", parents=[common], help="evaluate rules and report (exit 1 on alerts)"
    )
    check.add_argument("--show-stats", action="store_true", help="include the metrics table in text output")
    check.add_argument("--rule", action="append", metavar="SPEC", default=[],
                       help="inline rule (e.g. cpu>90 or disk<10:critical); repeatable, merges with config rules")
    check.add_argument("--output", metavar="FILE", help="also write the report to this file")
    check.add_argument("--since", metavar="TIME", help="only samples at/after this time (ISO-8601 or epoch)")
    check.add_argument("--until", metavar="TIME", help="only samples at/before this time (ISO-8601 or epoch)")
    check.set_defaults(handler=_cmd_check)

    stats = subparsers.add_parser("stats", parents=[common], help="aggregate input and print statistics")
    stats.add_argument("--output", metavar="FILE", help="also write the report to this file")
    stats.add_argument("--since", metavar="TIME", help="only samples at/after this time (ISO-8601 or epoch)")
    stats.add_argument("--until", metavar="TIME", help="only samples at/before this time (ISO-8601 or epoch)")
    stats.set_defaults(handler=_cmd_stats)

    rules = subparsers.add_parser("rules", parents=[common], help="validate and list configured rules")
    rules.add_argument(
        "--rule",
        action="append",
        metavar="SPEC",
        default=[],
        help="inline rule spec to include in the listing (repeatable)",
    )
    rules.set_defaults(handler=_cmd_rules)

    watch = subparsers.add_parser(
        "watch", parents=[common], help="stream JSON Lines input and print alerts as they fire"
    )
    watch.set_defaults(handler=_cmd_watch)

    demo = subparsers.add_parser(
        "demo", parents=[common], help="generate deterministic sample data (json/jsonl/csv)"
    )
    demo.add_argument("--points", type=int, default=24, help="samples per metric (default 24)")
    demo.add_argument(
        "--metric",
        action="append",
        dest="metrics",
        metavar="NAME",
        help="metric to generate (repeatable; default cpu,memory,disk)",
    )
    demo.add_argument("--seed", type=int, default=42, help="RNG seed for reproducible output")
    demo.add_argument("--spike-rate", type=float, default=0.1, help="probability of a spike per point")
    demo.add_argument("--interval", type=float, default=1.0, help="seconds between samples")
    demo.add_argument("--output", metavar="FILE", help="write samples to this file instead of stdout")
    demo.set_defaults(handler=_cmd_demo)

    inspect = subparsers.add_parser(
        "inspect", parents=[common], help="show the resolved configuration (rules, windows, notify)"
    )
    inspect.set_defaults(handler=_cmd_inspect)

    history = subparsers.add_parser(
        "history", parents=[common], help="summarize a JSONL alert log produced by notify.alert_log"
    )
    history.add_argument(
        "--alert-log",
        metavar="FILE",
        help="alert log to read (default: notify.alert_log from the config)",
    )
    history.set_defaults(handler=_cmd_history)

    return parser


# -- helpers ---------------------------------------------------------------


def _load_config_or_none(path: str | None) -> Config | None:
    if path is None:
        return None
    return load_config(path)


def _resolve_input(args: argparse.Namespace, config: Config | None) -> tuple[str | None, str | None]:
    """CLI flags win over config; returns ``(path, format)``."""
    path = args.input if getattr(args, "input", None) else (config.input.path if config else None)
    fmt = args.format if getattr(args, "format", None) else (config.input.format if config else None)
    return path, fmt


def _setup_from_args(args: argparse.Namespace, config: Config | None) -> Any:
    level = args.log_level or (config.output.log_level if config else "warning")
    return setup_logging(level, json_logs=args.json_logs, file=args.log_file)


def _fail(error: PulseError, *, json_mode: bool, err: TextIO) -> int:
    if json_mode:
        import json

        err.write(json.dumps({"verdict": "error", **error.to_dict()}, sort_keys=True) + "\n")
    else:
        err.write(f"error: {error}\n")
    return EXIT_ERROR


def _resolve_state_store(args: argparse.Namespace, config: Config | None) -> StateStore | None:
    path = args.state_file or (config.output.state_file if config else None)
    return StateStore(path) if path else None


def _restore_state(store: StateStore | None, engine: RuleEngine) -> None:
    if store is None:
        return
    state = store.load()
    engine.load_state_dict(state.get("engine", {}))


def _persist_state(store: StateStore | None, engine: RuleEngine) -> None:
    if store is None:
        return

    def mutate(state: dict) -> None:
        state["engine"] = engine.state_dict()
        state["runs"] = int(state.get("runs", 0)) + 1
        import time

        state["last_run"] = time.time()

    store.update(mutate)


def _inline_rules(specs: Sequence[str]) -> list:
    """Parse ``--rule`` specs into AlertRule objects."""
    from .alerts import parse_rule_spec

    return [parse_rule_spec(spec) for spec in specs]


def _merge_rules(config: Config | None, inline: Sequence[str]) -> list:
    """Config rules first, then inline ``--rule`` additions (order preserved)."""
    rules = list(config.rules) if config else []
    rules.extend(_inline_rules(inline))
    if not rules:
        raise ConfigError(
            "no rules: pass --rule SPEC (e.g. --rule 'cpu>90') or provide a --config with [[rules]]",
            path="--rule",
        )
    return rules


def _write_report_file(path: str, text: str) -> None:
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    except OSError as error:
        raise SourceError(f"cannot write report to {target}: {error}", path=str(target)) from None


def _output_format(args: argparse.Namespace, config: Config | None) -> str:
    if getattr(args, "json", False):
        return "json"
    if config is not None and config.output.format != "text":
        return config.output.format
    return "text"


# -- commands --------------------------------------------------------------


def _cmd_check(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    if args.config is None and not args.rule:
        raise ConfigError(
            "check requires --config FILE or at least one --rule SPEC", path="--config"
        )
    config = _load_config_or_none(args.config)
    logger = _setup_from_args(args, config)
    rules = _merge_rules(config, args.rule)
    path, fmt = _resolve_input(args, config)
    if path is None:
        raise ConfigError(
            "no input: pass --input FILE (or set input.path in the config; '-' reads stdin)",
            path="--input",
        )

    samples, label = load_samples(
        path,
        fmt=fmt,
        default_metric=args.default_metric or (config.input.default_metric if config else None),
        metric_field=config.input.metric_field if config else None,
        value_field=config.input.value_field if config else None,
        time_field=config.input.time_field if config else None,
    )
    logger.info("loaded %d sample(s) from %s", len(samples), label)
    if getattr(args, "since", None) or getattr(args, "until", None):
        total_loaded = len(samples)
        samples = filter_samples(samples, since=args.since, until=args.until)
        logger.info("time filter keeps %d/%d sample(s)", len(samples), total_loaded)

    engine = RuleEngine(rules)
    _restore_state(_resolve_state_store(args, config), engine)
    windows = config.windows if config else WindowSet()
    notify_cfg = config.notify if config else NotifyConfig()
    notifier = AlertNotifier(
        alert_log=notify_cfg.alert_log,
        webhook=notify_cfg.webhook,
        logger=logger,
    )
    max_age = config.max_age if config else None
    registry = MetricRegistry(size=config.window_size if config else 10)
    series_map: dict[str, TimeSeries] = {}
    fired = []
    for index, sample in enumerate(samples):
        registry.push(sample.metric, sample.value)
        series = series_map.get(sample.metric)
        if series is None:
            series = series_map[sample.metric] = TimeSeries(max_age=max_age)
        stamp = sample.timestamp if sample.timestamp is not None else float(index)
        series.add(stamp, sample.value)
        series.evict()
        fired.extend(engine.evaluate(sample.metric, sample.value, sample.timestamp))

    kept, suppressed = windows.filter_alerts(fired)
    report = build_report(
        metrics=registry.snapshot(),
        alerts=kept,
        active=engine.active(),
        source=label,
        window_size=config.window_size if config else 10,
    )
    report["trends"] = trend_report(series_map)
    report["suppressed"] = [
        {**alert.to_dict(), "suppression": _suppression_reason(windows, alert)} for alert in suppressed
    ]
    report["suppressed_count"] = len(suppressed)

    if notifier.enabled and kept:
        delivered = notifier.notify([alert.to_dict() for alert in kept])
        report["notified"] = delivered
        report["notify_failures"] = list(notifier.failures)

    _persist_state(_resolve_state_store(args, config), engine)

    fmt_out = _output_format(args, config)
    text = render(report, fmt_out, show_metrics=args.show_stats or (config.output.show_stats if config else False))
    out.write(text)
    if args.output:
        _write_report_file(args.output, render(report, fmt_out, show_metrics=True))
    logger.info("verdict=%s alerts=%d suppressed=%d", report["verdict"], report["alert_count"], len(suppressed))
    if kept:
        return EXIT_ALERT
    return EXIT_OK


def _suppression_reason(windows: WindowSet, alert) -> str:
    window = windows.suppressed(alert.metric, alert.timestamp if alert.timestamp is not None else 0.0)
    if window is None:
        return ""
    return window.reason or "maintenance window"


def _cmd_stats(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    config = _load_config_or_none(args.config)
    logger = _setup_from_args(args, config)
    path, fmt = _resolve_input(args, config)
    if path is None:
        raise ConfigError(
            "no input: pass --input FILE (or set input.path in the config; '-' reads stdin)",
            path="--input",
        )
    samples, label = load_samples(
        path,
        fmt=fmt,
        default_metric=args.default_metric or (config.input.default_metric if config else None),
        metric_field=config.input.metric_field if config else None,
        value_field=config.input.value_field if config else None,
        time_field=config.input.time_field if config else None,
    )
    window_size = config.window_size if config else 10
    max_age = config.max_age if config else None
    if getattr(args, "since", None) or getattr(args, "until", None):
        samples = filter_samples(samples, since=args.since, until=args.until)
    registry = MetricRegistry(size=window_size)
    series_map: dict[str, TimeSeries] = {}
    for index, sample in enumerate(samples):
        registry.push(sample.metric, sample.value)
        series = series_map.get(sample.metric)
        if series is None:
            series = series_map[sample.metric] = TimeSeries(max_age=max_age)
        series.add(sample.timestamp if sample.timestamp is not None else float(index), sample.value)
        series.evict()

    report = build_report(
        metrics=registry.snapshot(),
        alerts=(),
        source=label,
        window_size=window_size,
    )
    report["trends"] = trend_report(series_map)
    fmt_out = _output_format(args, config)
    text = render(report, fmt_out, show_metrics=True)
    out.write(text)
    if args.output:
        _write_report_file(args.output, text)
    logger.debug("aggregated %d sample(s)", len(samples))
    return EXIT_OK


def _cmd_rules(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    if args.config is None and not args.rule:
        raise ConfigError("rules requires --config FILE or --rule SPEC", path="--config")
    config = _load_config_or_none(args.config)
    _setup_from_args(args, config)
    rules = _merge_rules(config, args.rule)
    if args.json:
        import json

        payload = {
            "window_size": config.window_size if config else 10,
            "rules": [
                {
                    "metric": rule.metric,
                    "operator": rule.operator,
                    "threshold": rule.threshold,
                    "clear_threshold": rule.clear_threshold,
                    "severity": rule.severity,
                    "duration": rule.duration,
                    "description": rule.description,
                    "key": rule.key,
                }
                for rule in rules
            ],
        }
        out.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        return EXIT_OK

    out.write(f"window_size: {config.window_size if config else 10}  rules: {len(rules)}\n\n")
    header = f"{'metric':<20} {'rule':<14} {'severity':<9} {'duration':>8}  description"
    out.write(header + "\n")
    out.write("-" * len(header) + "\n")
    for rule in rules:
        operator = f"{rule.operator} {rule.threshold:g}"
        out.write(
            f"{rule.metric:<20} {operator:<14} {rule.severity:<9} {rule.duration:>8}  "
            f"{rule.description or '-'}\n"
        )
    return EXIT_OK


def _cmd_watch(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    """Stream JSONL input line by line; print alerts when they fire."""
    if args.config is None:
        raise ConfigError("watch requires --config FILE (rules live in the config)", path="--config")
    config = _load_config_or_none(args.config)
    logger = _setup_from_args(args, config)
    path, fmt = _resolve_input(args, config)
    # Watch is inherently line-streaming, so a config-declared json format is
    # fine; only an explicit incompatible --format flag is a usage error.
    if getattr(args, "format", None) not in (None, "json", "jsonl"):
        raise ConfigError("watch only supports streaming JSON Lines input (jsonl)", path="--format")

    import json

    from .metrics import sample_from_record

    engine = RuleEngine(config.rules)
    _restore_state(_resolve_state_store(args, config), engine)
    registry = MetricRegistry(size=config.window_size)
    any_alerts = False
    line_no = 0

    stream: TextIO
    close_stream = False
    if path is None or path == "-":
        stream = sys.stdin
    else:
        try:
            stream = open(path, encoding="utf-8")
            close_stream = True
        except OSError as error:
            raise SourceError(f"cannot open {path}: {error}", path=path) from None

    try:
        for line in stream:
            line_no += 1
            stripped = line.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except json.JSONDecodeError as error:
                raise SourceError(
                    f"invalid JSON on line {line_no}: {error.msg}", path=path or "<stdin>", line=line_no
                ) from None
            try:
                sample = sample_from_record(
                    record,
                    index=line_no - 1,
                    default_metric=args.default_metric or config.input.default_metric,
                )
            except SourceError as error:
                raise SourceError(error.message, path=path or "<stdin>", line=line_no) from None
            registry.push(sample.metric, sample.value)
            alerts = engine.evaluate(sample.metric, sample.value, sample.timestamp)
            for alert in alerts:
                any_alerts = True
                payload = {"event": "alert", **alert.to_dict()}
                if args.json:
                    out.write(json.dumps(payload, sort_keys=True, default=str) + "\n")
                else:
                    out.write(
                        f"[{alert.severity}] {alert.metric}: {alert.message}\n"
                    )
                out.flush()
    finally:
        if close_stream:
            stream.close()
        _persist_state(_resolve_state_store(args, config), engine)

    logger.info("watch finished after %d line(s)", line_no)
    if not args.json:
        out.write(f"watch: {line_no} line(s) processed, alerts fired: {int(any_alerts)}\n")
    return EXIT_ALERT if any_alerts else EXIT_OK


def _cmd_demo(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    """Generate deterministic sample data for demos and smoke tests."""
    if args.points < 1:
        raise ConfigError("--points must be >= 1", path="--points")
    samples = generate_samples(
        points=args.points,
        metrics=args.metrics,
        seed=args.seed,
        interval=args.interval,
        spike_rate=args.spike_rate,
    )
    fmt = "json"
    if args.format:
        fmt = args.format
    elif args.output:
        suffix = Path(args.output).suffix.lower()
        fmt = {"": "json", ".json": "json", ".jsonl": "jsonl", ".ndjson": "jsonl", ".csv": "csv"}.get(
            suffix
        )
        if fmt is None:
            raise ConfigError(
                f"unsupported demo output extension {suffix}; use .json, .jsonl or .csv",
                path="--output",
            )
    text = render_samples(samples, fmt)
    if args.output:
        _write_report_file(args.output, text)
        out.write(f"wrote {len(samples)} sample(s) to {args.output} ({fmt})\n")
    else:
        out.write(text)
    return EXIT_OK


def _cmd_inspect(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    """Show the fully resolved configuration as JSON."""
    import json

    if args.config is None:
        raise ConfigError("inspect requires --config FILE", path="--config")
    config = _load_config_or_none(args.config)
    _setup_from_args(args, config)
    payload = {
        "source": config.source,
        "window_size": config.window_size,
        "max_age": config.max_age,
        "rules": [
            {
                "key": rule.key,
                "metric": rule.metric,
                "operator": rule.operator,
                "threshold": rule.threshold,
                "clear_threshold": rule.clear_threshold,
                "severity": rule.severity,
                "duration": rule.duration,
                "description": rule.description,
            }
            for rule in config.rules
        ],
        "input": {
            key: getattr(config.input, key)
            for key in ("path", "format", "default_metric", "metric_field", "value_field", "time_field")
        },
        "output": {
            key: getattr(config.output, key)
            for key in ("format", "log_level", "state_file", "show_stats", "report_file")
        },
        "windows": [
            {
                "metric": window.metric,
                "start": window.start,
                "end": window.end,
                "reason": window.reason,
                "description": window.describe(),
            }
            for window in config.windows
        ],
        "notify": {
            "alert_log": config.notify.alert_log,
            "webhook": config.notify.webhook,
            "format": config.notify.format,
        },
    }
    out.write(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n")
    return EXIT_OK


def _cmd_history(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    """Summarize a JSONL alert log produced by ``notify.alert_log``."""
    import json
    from collections import Counter

    from .notify import load_alert_log

    config = _load_config_or_none(args.config)
    _setup_from_args(args, config)
    path = args.alert_log or (config.notify.alert_log if config else None)
    if path is None:
        raise ConfigError(
            "history requires --alert-log FILE (or notify.alert_log in the config)",
            path="--alert-log",
        )
    try:
        records = load_alert_log(path)
    except OSError as error:
        raise SourceError(f"cannot read alert log {path}: {error}", path=str(path)) from None

    by_severity = Counter(str(r.get("severity", "unknown")) for r in records)
    by_metric = Counter(str(r.get("metric", "unknown")) for r in records)
    stamps = [
        float(r["delivered_at"])
        for r in records
        if isinstance(r.get("delivered_at"), (int, float))
    ]
    payload = {
        "alert_log": str(path),
        "total": len(records),
        "by_severity": dict(sorted(by_severity.items())),
        "by_metric": dict(sorted(by_metric.items(), key=lambda kv: (-kv[1], kv[0]))),
        "first_seen": min(stamps) if stamps else None,
        "last_seen": max(stamps) if stamps else None,
    }

    if args.json:
        out.write(json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n")
        return EXIT_OK

    out.write(f"alert log: {payload['alert_log']}\n")
    out.write(f"alerts: {payload['total']}\n")
    if payload["first_seen"] is not None:
        out.write(
            f"window: {payload['first_seen']:.0f} -> {payload['last_seen']:.0f} "
            "(epoch seconds)\n"
        )
    if payload["by_severity"]:
        out.write("\nby severity:\n")
        for severity, count in payload["by_severity"].items():
            out.write(f"  {severity:<10} {count}\n")
    if payload["by_metric"]:
        out.write("\nby metric:\n")
        for metric, count in payload["by_metric"].items():
            out.write(f"  {metric:<20} {count}\n")
    return EXIT_OK


# -- entry points ----------------------------------------------------------


def main(argv: Sequence[str] | None = None, *, out: TextIO | None = None, err: TextIO | None = None) -> int:
    """Run the CLI; returns the process exit code (never raises SystemExit)."""
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    parser = build_parser()
    # argparse writes --help/--version/usage errors to the real streams;
    # redirect them so in-process callers (and tests) see the output too.
    import contextlib

    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            args = parser.parse_args(list(argv) if argv is not None else None)
        except SystemExit as error:  # --help / --version / usage errors
            code = error.code
            if code in (None, 0):
                return EXIT_OK
            return EXIT_ERROR

    try:
        return args.handler(args, out, err)
    except PulseError as error:
        return _fail(error, json_mode=getattr(args, "json", False), err=err)
    except KeyboardInterrupt:
        err.write("\ninterrupted\n")
        return EXIT_INTERRUPTED


def run() -> None:
    """Console-script entry point: ``pulse-monitor ...``."""
    sys.exit(main())


if __name__ == "__main__":  # pragma: no cover
    run()
