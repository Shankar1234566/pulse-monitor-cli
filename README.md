<<<<<<< HEAD
﻿# Pulse Monitor CLI

Threshold-based metric monitoring with rolling-window aggregation, hysteresis alerting, maintenance windows, trend analysis and machine-readable reports.

`pulse-monitor` reads metric samples (JSON / JSON Lines / CSV), evaluates declarative alert rules against them, and exits `1` when anything is wrong - so it drops straight into cron, CI and shell pipelines.

- **Tested** - 394 tests across 15 test files; 2,282 lines of production code (3,139 lines including docstrings and comments) plus 2,094 lines of tests; **99% statement coverage**.
- **Zero runtime dependencies** - Python 3.11+ standard library only (`pytest` is the only dev dependency).
- **Deterministic** - seeded demo data, stable report JSON, atomic state writes.

## Features

- **6 comparison operators** (`gt ge lt le eq ne`) with symbolic aliases (`> >= < <= == !=`), 3 severities.
- **Hysteresis** - fire at `cpu > 90`, clear only below `clear_threshold = 80`, so values oscillating around the threshold cannot flap.
- **Sustained breaches** - `duration = 3` requires 3 consecutive breaching samples before an alert fires.
- **Rolling windows** - average, peak, minimum, stdev, interpolated percentiles (p50/p95) per metric.
- **Trend analysis** - least-squares slope and percent change classify every metric as `rising` / `falling` / `stable`.
- **Maintenance windows** - suppress alerts during planned work (ISO-8601 ranges, `fnmatch` metric patterns such as `cpu*`); suppressed alerts are still reported, never silently dropped.
- **Notifications** - append fired alerts to a JSONL log and/or POST them to a webhook. Sink failures are logged and recorded, they never fail the run.
- **Three input formats** - JSON, JSON Lines and CSV with auto-detected columns, alias support and line-number-accurate errors.
- **Two config formats** - TOML and JSON, validated with *aggregated* error reporting (every problem in one message).
- **Time-window filtering** - `--since` / `--until` (ISO-8601 or epoch) restrict a run to a slice of the data.
- **Reports** - human-readable text, stable JSON, or CSV; stdout and/or `--output FILE`.
- **Alert state between runs** - atomic JSON state file reports how long rules have been active.
- **Structured logging** - text or JSON lines, optional log file, validated levels.
- **`demo` generator** - seeded random-walk telemetry for demos, tests and smoke checks.

## Installation
=======
# Pulse Monitor CLI

**A Threshold-Based System and Service Metrics Monitoring Tool with Sliding-Window Aggregation.**

Pulse Monitor CLI is a Python-based command-line monitoring utility designed to evaluate system and service metrics against configurable thresholds using rolling metric aggregation.

## ✨ Features

- **Threshold-Based Monitoring:** Evaluate metrics against configured thresholds.
- **System Monitoring:** Monitor system-related metrics.
- **Service Monitoring:** Track service-level metrics.
- **Sliding-Window Aggregation:** Analyze metrics over a rolling observation window.
- **Metric Evaluation:** Support threshold-based monitoring decisions.
- **Command-Line Interface:** Provide a lightweight CLI-based workflow.

## 🛠️ Technology Stack

- Python
- Command-Line Interface
- Sliding-Window Algorithms
- Metric Aggregation
- System Monitoring

## 🏗️ Core Engineering Concepts

- Rolling-window calculations
- Threshold evaluation
- Metric aggregation
- Monitoring logic
- Efficient data processing

## 🚀 Getting Started

Clone the repository:
>>>>>>> origin/main

```bash
git clone https://github.com/Shankar1234566/pulse-monitor-cli.git
cd pulse-monitor-cli
<<<<<<< HEAD

python -m pip install -e .        # installs the `pulse-monitor` console script
python -m pip install -r requirements.txt   # test dependency (pytest)
```

No install? The package also runs straight from the checkout:

```bash
python -m src --version
```

## Quick start

```bash
# What rules does this config define?
pulse-monitor rules --config examples/pulse.toml

# Evaluate them against a sample file (exit 1 when alerts fire)
pulse-monitor check --config examples/pulse.toml --input examples/samples.json

# Machine-readable output
pulse-monitor check --config examples/pulse.toml --input examples/samples.json --json

# One-off rule without any config file
pulse-monitor check --rule 'cpu>90:critical' --input examples/samples.json

# Window statistics only
pulse-monitor stats --input examples/samples.json

# Generate reproducible sample data, then inspect the resolved config
pulse-monitor demo --points 12 --metric cpu --seed 7
pulse-monitor inspect --config examples/pulse.toml
```

## Commands and exit codes

| Command | Purpose |
| --- | --- |
| `check` | Evaluate rules against an input file (or stdin) and report |
| `stats` | Aggregate the input and print window statistics |
| `rules` | Validate and list the configured rules |
| `watch` | Stream JSON Lines input and print alerts as they fire |
| `demo` | Generate deterministic sample data (json / jsonl / csv) |
| `inspect` | Show the fully resolved configuration as JSON |
| `history` | Summarize a JSONL alert log produced by `notify.alert_log` |

| Exit code | Meaning |
| --- | --- |
| `0` | Success, no alerts |
| `1` | Alerts detected (`check` / `watch`) |
| `2` | Usage, configuration or input error |
| `130` | Interrupted (Ctrl-C during `watch`) |

Common flags (all subcommands): `--config/-c`, `--input/-i` (`-` = stdin), `--format/-f`, `--default-metric`, `--json`, `--log-level`, `--log-file`, `--json-logs`, `--state-file`.
`check` and `stats` also accept `--since`/`--until` and `--output FILE`; `check` adds `--rule SPEC` (repeatable) and `--show-stats`.

## Configuration

`examples/pulse.toml`:

```toml
window_size = 20
max_age = 300            # seconds; samples older than this are evicted

[[rules]]
metric = "cpu"
threshold = 90
operator = "gt"
clear_threshold = 80     # hysteresis: clear only below 80
severity = "critical"
duration = 2             # 2 consecutive breaches required
description = "CPU saturation"

[[rules]]
metric = "disk"
threshold = 10
operator = "lt"
severity = "critical"
description = "Disk space running out"

[[windows]]
start = 2026-01-15T02:00:00Z
end   = 2026-01-15T04:00:00Z
metric = "cpu*"
reason = "nightly patching"

[input]
path = "examples/samples.json"
format = "json"

[output]
format = "text"          # text | json | csv
log_level = "warning"
show_stats = true

[notify]
alert_log = "alerts.jsonl"
# webhook = "https://hooks.example.com/pulse"
```

The same structure works in JSON (`.json`). Unknown keys, bad operators, non-finite thresholds and invalid windows are all reported together in a single `config_error` with exit code 2.

### Inline rules

`--rule SPEC` accepts `metric<op><threshold>[:severity]`:

```bash
pulse-monitor check --rule 'cpu>90' --rule 'disk<10:critical' --input samples.json
pulse-monitor rules  --rule 'memory>=85:warning'
```

## Architecture

```
pulse-monitor-cli/
├── src/
│   ├── cli.py            subcommands, exit codes, stream-injected main()
│   ├── config.py         TOML/JSON loading, aggregated validation
│   ├── alerts.py         AlertRule, RuleEngine (hysteresis + duration), --rule parser
│   ├── aggregator.py     RollingWindow, TimeSeries (age eviction), MetricRegistry
│   ├── trend.py          least-squares slope, percent change, direction
│   ├── metrics.py        MetricSample + JSON/JSONL/CSV parsers (line-numbered errors)
│   ├── sources.py        format detection, file/stdin reading, time filtering
│   ├── windows.py        MaintenanceWindow/WindowSet suppression, ISO-8601 parsing
│   ├── notify.py         JSONL alert log + webhook delivery (never fails a run)
│   ├── state.py          atomic alert-state persistence between runs
│   ├── reporting.py      text / JSON / CSV report renderers
│   ├── logging_setup.py  text + JSON formatters, handler reset semantics
│   ├── validation.py     finite-number checks, error collector
│   ├── errors.py         PulseError hierarchy with stable codes
│   ├── demo.py           seeded random-walk sample generator
│   └── __main__.py       `python -m src`
├── tests/                15 files, 394 tests (unit + end-to-end CLI)
├── examples/             pulse.toml, samples.json
└── .github/workflows/ci.yml   CI: Python 3.11 & 3.12, compileall, pytest, CLI smoke test
```

Design rules:

- `main(argv, out=..., err=...)` returns an exit code and never raises `SystemExit`, so the whole CLI is testable in-process.
- Every user-facing failure is a `PulseError` subclass with a stable `code` (`config_error`, `source_error`, `state_error`, `validation_error`) rendered as text or JSON on stderr.
- Metric inputs are validated as *finite* floats: `NaN`/`inf` (including JSON's non-standard `NaN` literal) can never poison an average.

## Testing

```bash
python -m pytest                 # 394 tests
python -m pytest tests/test_cli.py -k check -v
coverage run -m pytest && coverage report   # 99% statements
python -m compileall -q src tests           # syntax check
```

The suite covers window math, percentile interpolation, operator/hysteresis/duration semantics, all three parsers (including line-number errors), config aggregation, atomic state writes, maintenance-window suppression, notification failure paths, trend classification, time filtering, and every CLI exit code end-to-end.

## Repository

https://github.com/Shankar1234566/pulse-monitor-cli

---

Developed by [Dasari Bhavani Shankar](https://github.com/Shankar1234566)
=======
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies if specified in the repository's requirements file.

## 🧪 Testing

Run the test suite:

```bash
pytest
```

## 🎯 Project Objective

To demonstrate practical Python engineering through metric monitoring, sliding-window aggregation, and threshold-based evaluation.

## 👨‍💻 Author

**Dasari Bhavani Shankar**

- GitHub: https://github.com/Shankar1234566

---

*Built with a focus on Python engineering, monitoring systems, and efficient metric processing.*
>>>>>>> origin/main
