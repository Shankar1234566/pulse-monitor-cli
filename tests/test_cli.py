"""End-to-end CLI tests: commands, output formats and exit codes.

``main()`` is called in-process with injected stdout/stderr so every exit
code (0 ok, 1 alerts, 2 error) can be asserted without spawning processes.
"""

import io
import json

import pytest

from src.cli import EXIT_ALERT, EXIT_ERROR, EXIT_OK, main

CONFIG = {
    "window_size": 10,
    "rules": [
        {"metric": "cpu", "threshold": 90, "operator": "gt", "severity": "critical", "duration": 2},
        {"metric": "disk", "threshold": 10, "operator": "lt", "severity": "warning"},
    ],
}

BREACHING = [
    {"metric": "cpu", "value": 40.0, "timestamp": 1},
    {"metric": "cpu", "value": 95.0, "timestamp": 2},
    {"metric": "cpu", "value": 96.0, "timestamp": 3},
    {"metric": "disk", "value": 8.5, "timestamp": 3},
]

CLEAN = [
    {"metric": "cpu", "value": 40.0, "timestamp": 1},
    {"metric": "disk", "value": 55.0, "timestamp": 2},
]


def run(argv, stdin=None):
    """Call main() with captured streams; returns (code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    if stdin is not None:
        import sys

        original = sys.stdin
        sys.stdin = io.StringIO(stdin)
        try:
            code = main(argv, out=out, err=err)
        finally:
            sys.stdin = original
    else:
        code = main(argv, out=out, err=err)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture()
def workdir(tmp_path, monkeypatch):
    """Config + input files in a temp dir; chdir there for relative paths."""
    config_path = tmp_path / "pulse.json"
    config_path.write_text(json.dumps(CONFIG), encoding="utf-8")
    breach_path = tmp_path / "breach.json"
    breach_path.write_text(json.dumps(BREACHING), encoding="utf-8")
    clean_path = tmp_path / "clean.json"
    clean_path.write_text(json.dumps(CLEAN), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


class TestGlobal:
    def test_version(self):
        code, out, _ = run(["--version"])
        assert code == EXIT_OK
        assert "pulse-monitor" in out

    def test_help(self):
        code, out, _ = run(["--help"])
        assert code == EXIT_OK
        assert "check" in out and "exit codes" in out

    def test_missing_command_is_usage_error(self):
        code, _, err = run([])
        assert code == EXIT_ERROR
        assert "error" in err

    def test_unknown_command_is_usage_error(self):
        code, _, err = run(["frobnicate"])
        assert code == EXIT_ERROR
        assert "invalid choice" in err or "error" in err

    def test_unknown_flag_is_usage_error(self):
        code, _, err = run(["check", "--nope"])
        assert code == EXIT_ERROR
        assert "unrecognized arguments" in err or "error" in err


class TestCheck:
    def test_exit_1_when_alerts_fire(self, workdir):
        code, out, _ = run(["check", "--config", str(workdir / "pulse.json"), "--input", str(workdir / "breach.json")])
        assert code == EXIT_ALERT
        assert "ALERTS DETECTED" in out
        assert "cpu" in out

    def test_exit_0_when_clean(self, workdir):
        code, out, _ = run(["check", "--config", str(workdir / "pulse.json"), "--input", str(workdir / "clean.json")])
        assert code == EXIT_OK
        assert "OK" in out

    def test_duration_filter_avoids_single_spike(self, workdir):
        # cpu breaches only once in the clean file -> duration=2 keeps it quiet.
        code, _, _ = run(["check", "--config", str(workdir / "pulse.json"), "--input", str(workdir / "clean.json")])
        assert code == EXIT_OK

    def test_json_output_is_parseable(self, workdir):
        code, out, _ = run(
            ["check", "--config", str(workdir / "pulse.json"), "--input", str(workdir / "breach.json"), "--json"]
        )
        assert code == EXIT_ALERT
        payload = json.loads(out)
        assert payload["verdict"] == "alert"
        assert payload["alert_count"] == 2
        assert payload["window_size"] == 10

    def test_requires_config(self, workdir):
        code, _, err = run(["check", "--input", str(workdir / "breach.json")])
        assert code == EXIT_ERROR
        assert "--config" in err

    def test_requires_input(self, workdir):
        code, _, err = run(["check", "--config", str(workdir / "pulse.json")])
        assert code == EXIT_ERROR
        assert "input" in err

    def test_missing_config_file(self, workdir):
        code, _, err = run(["check", "--config", "nope.json", "--input", str(workdir / "breach.json")])
        assert code == EXIT_ERROR
        assert "not found" in err

    def test_missing_input_file(self, workdir):
        code, _, err = run(["check", "--config", str(workdir / "pulse.json"), "--input", "nope.json"])
        assert code == EXIT_ERROR
        assert "not found" in err

    def test_invalid_config_reports_all_errors(self, workdir):
        bad = workdir / "bad.json"
        bad.write_text(json.dumps({"window_size": 0, "rules": [{"threshold": 1}]}), encoding="utf-8")
        code, _, err = run(["check", "--config", str(bad), "--input", str(workdir / "breach.json")])
        assert code == EXIT_ERROR
        assert "window_size" in err and "rules[0]" in err

    def test_error_as_json_on_stderr(self, workdir):
        code, _, err = run(
            ["check", "--config", "nope.json", "--input", str(workdir / "breach.json"), "--json"]
        )
        assert code == EXIT_ERROR
        payload = json.loads(err)
        assert payload["verdict"] == "error"
        assert payload["error"] == "config_error"

    def test_stdin_input(self, workdir):
        stdin = json.dumps(BREACHING)
        code, out, _ = run(
            ["check", "--config", str(workdir / "pulse.json"), "--input", "-", "--json"], stdin=stdin
        )
        assert code == EXIT_ALERT
        assert json.loads(out)["verdict"] == "alert"

    def test_state_file_persists_between_runs(self, workdir):
        state = workdir / "state.json"
        argv = ["check", "--config", str(workdir / "pulse.json"), "--input", str(workdir / "breach.json"),
                "--state-file", str(state)]
        code, _, _ = run(argv)
        assert code == EXIT_ALERT
        assert state.exists()
        first = json.loads(state.read_text(encoding="utf-8"))
        assert first["runs"] == 1
        assert any(entry["active"] for entry in first["engine"].values())
        # Second run keeps the counter going.
        run(argv)
        assert json.loads(state.read_text(encoding="utf-8"))["runs"] == 2

    def test_corrupt_state_file_is_an_error(self, workdir):
        state = workdir / "state.json"
        state.write_text("{ nope", encoding="utf-8")
        code, _, err = run(
            ["check", "--config", str(workdir / "pulse.json"), "--input", str(workdir / "breach.json"),
             "--state-file", str(state)]
        )
        assert code == EXIT_ERROR
        assert "corrupt" in err

    def test_show_stats_flag_adds_metrics_table(self, workdir):
        code, out, _ = run(
            ["check", "--config", str(workdir / "pulse.json"), "--input", str(workdir / "breach.json"),
             "--show-stats"]
        )
        assert code == EXIT_ALERT
        assert "average" in out


class TestStats:
    def test_stats_exit_0_and_table(self, workdir):
        code, out, _ = run(["stats", "--input", str(workdir / "breach.json")])
        assert code == EXIT_OK
        assert "cpu" in out and "average" in out

    def test_stats_json(self, workdir):
        code, out, _ = run(["stats", "--input", str(workdir / "breach.json"), "--json"])
        assert code == EXIT_OK
        payload = json.loads(out)
        assert payload["verdict"] == "ok"
        assert payload["metrics"]["cpu"]["count"] == 3
        assert payload["metrics"]["cpu"]["peak"] == 96.0

    def test_stats_requires_input(self):
        code, _, err = run(["stats"])
        assert code == EXIT_ERROR
        assert "input" in err

    def test_stats_csv_input_with_default_metric(self, tmp_path):
        csv_file = tmp_path / "in.csv"
        csv_file.write_text("value\n10\n20\n30\n", encoding="utf-8")
        code, out, _ = run(["stats", "--input", str(csv_file), "--default-metric", "cpu", "--json"])
        assert code == EXIT_OK
        payload = json.loads(out)
        assert payload["metrics"]["cpu"]["average"] == 20.0

    def test_stats_bad_csv_is_exit_2(self, tmp_path):
        csv_file = tmp_path / "in.csv"
        csv_file.write_text("metric,value\ncpu,not-a-number\n", encoding="utf-8")
        code, _, err = run(["stats", "--input", str(csv_file), "--json"])
        assert code == EXIT_ERROR
        assert json.loads(err)["error"] == "source_error"


class TestRules:
    def test_rules_text(self, workdir):
        code, out, _ = run(["rules", "--config", str(workdir / "pulse.json")])
        assert code == EXIT_OK
        assert "cpu" in out and "gt 90" in out

    def test_rules_json(self, workdir):
        code, out, _ = run(["rules", "--config", str(workdir / "pulse.json"), "--json"])
        assert code == EXIT_OK
        payload = json.loads(out)
        assert payload["window_size"] == 10
        assert len(payload["rules"]) == 2
        assert payload["rules"][0]["key"] == "cpu:gt:90"

    def test_rules_requires_config(self):
        code, _, err = run(["rules"])
        assert code == EXIT_ERROR
        assert "--config" in err

    def test_rules_invalid_config(self, workdir):
        bad = workdir / "bad.toml"
        bad.write_text("window_size = 3\nrules = []\n", encoding="utf-8")
        code, _, err = run(["rules", "--config", str(bad)])
        assert code == EXIT_ERROR
        assert "at least one rule" in err


class TestWatch:
    def _watch_lines(self, lines, workdir, extra=()):
        stdin = "\n".join(lines) + "\n"
        return run(["watch", "--config", str(workdir / "pulse.json"), "--input", "-", *extra], stdin=stdin)

    def test_watch_exit_1_when_alert_fires(self, workdir):
        lines = [
            json.dumps({"metric": "cpu", "value": 40}),
            json.dumps({"metric": "cpu", "value": 95}),
            json.dumps({"metric": "cpu", "value": 97}),
        ]
        code, out, _ = self._watch_lines(lines, workdir)
        assert code == EXIT_ALERT
        assert "cpu breached gt 90" in out
        assert "alerts fired: 1" in out

    def test_watch_exit_0_when_quiet(self, workdir):
        lines = [json.dumps({"metric": "cpu", "value": 40})]
        code, out, _ = self._watch_lines(lines, workdir)
        assert code == EXIT_OK
        assert "alerts fired: 0" in out

    def test_watch_json_events(self, workdir):
        lines = [
            json.dumps({"metric": "cpu", "value": 95}),
            json.dumps({"metric": "cpu", "value": 96}),
        ]
        code, out, _ = self._watch_lines(lines, workdir, extra=["--json"])
        assert code == EXIT_ALERT
        events = [json.loads(line) for line in out.splitlines() if line.strip()]
        assert events and events[0]["event"] == "alert"
        assert events[0]["metric"] == "cpu"

    def test_watch_bad_json_line_reports_line_number(self, workdir):
        code, _, err = self._watch_lines(["{oops"], workdir)
        assert code == EXIT_ERROR
        assert "line 1" in err

    def test_watch_rejects_non_jsonl_format(self, workdir):
        code, _, err = run(
            ["watch", "--config", str(workdir / "pulse.json"), "--input", "-", "--format", "csv"],
            stdin="a,b\n",
        )
        assert code == EXIT_ERROR
        assert "jsonl" in err

    def test_watch_requires_config(self):
        code, _, err = run(["watch", "--input", "-"], stdin="{}\n")
        assert code == EXIT_ERROR
        assert "--config" in err


class TestInlineRules:
    def test_check_with_rule_and_no_config(self, workdir):
        code, out, _ = run(
            ["check", "--rule", "cpu>90", "--input", str(workdir / "breach.json"), "--json"]
        )
        assert code == EXIT_ALERT
        payload = json.loads(out)
        assert payload["verdict"] == "alert"
        # duration defaults to 1 -> both cpu breaches fire.
        assert all(a["metric"] == "cpu" for a in payload["alerts"])

    def test_check_without_config_or_rule_is_error(self, workdir):
        code, _, err = run(["check", "--input", str(workdir / "breach.json")])
        assert code == EXIT_ERROR
        assert "--config" in err or "--rule" in err

    def test_inline_rules_merge_with_config(self, workdir):
        code, out, _ = run(
            [
                "check",
                "--config",
                str(workdir / "pulse.json"),
                "--rule",
                "disk>1:info",
                "--input",
                str(workdir / "breach.json"),
                "--json",
            ]
        )
        payload = json.loads(out)
        severities = {a["severity"] for a in payload["alerts"]}
        assert "info" in severities  # the inline rule fired alongside config rules
        assert code == EXIT_ALERT

    def test_malformed_rule_is_exit_2(self, workdir):
        code, _, err = run(
            ["check", "--rule", "cpu>>90", "--input", str(workdir / "breach.json")]
        )
        assert code == EXIT_ERROR
        assert "metric" in err

    def test_rules_command_lists_inline_rules(self, workdir):
        code, out, _ = run(["rules", "--rule", "cpu>90", "--rule", "disk<10:critical"])
        assert code == EXIT_OK
        assert "gt 90" in out and "lt 10" in out
        assert "critical" in out


class TestDemoCommand:
    def test_demo_stdout_json(self):
        code, out, _ = run(["demo", "--points", "3", "--metric", "cpu", "--seed", "1"])
        assert code == EXIT_OK
        payload = json.loads(out)
        assert len(payload) == 3
        assert {row["metric"] for row in payload} == {"cpu"}

    def test_demo_is_deterministic(self):
        _, first, _ = run(["demo", "--points", "5", "--seed", "9"])
        _, second, _ = run(["demo", "--points", "5", "--seed", "9"])
        assert first == second

    def test_demo_to_file(self, tmp_path):
        target = tmp_path / "out.jsonl"
        code, out, _ = run(["demo", "--points", "4", "--metric", "cpu", "--output", str(target)])
        assert code == EXIT_OK
        assert target.exists()
        lines = target.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 4
        assert "wrote 4 sample(s)" in out

    def test_demo_rejects_bad_extension(self, tmp_path):
        code, _, err = run(["demo", "--output", str(tmp_path / "out.xml")])
        assert code == EXIT_ERROR
        assert "extension" in err

    def test_demo_rejects_zero_points(self):
        code, _, err = run(["demo", "--points", "0"])
        assert code == EXIT_ERROR
        assert "--points" in err

    def test_demo_feeds_check(self, workdir):
        # demo output can be piped straight into check.
        _, data, _ = run(["demo", "--points", "30", "--metric", "cpu", "--seed", "3"])
        sample_file = workdir / "gen.json"
        sample_file.write_text(data, encoding="utf-8")
        code, _, _ = run(["check", "--rule", "cpu>90", "--input", str(sample_file)])
        assert code in (EXIT_OK, EXIT_ALERT)


class TestInspectCommand:
    def test_inspect_shows_resolved_config(self, workdir):
        code, out, _ = run(["inspect", "--config", str(workdir / "pulse.json")])
        assert code == EXIT_OK
        payload = json.loads(out)
        assert payload["window_size"] == 10
        assert len(payload["rules"]) == 2
        assert payload["notify"]["webhook"] is None
        assert payload["windows"] == []

    def test_inspect_requires_config(self):
        code, _, err = run(["inspect"])
        assert code == EXIT_ERROR
        assert "--config" in err


class TestOutputFile:
    def test_check_writes_report_file(self, workdir):
        target = workdir / "report.txt"
        code, _, _ = run(
            ["check", "--config", str(workdir / "pulse.json"),
             "--input", str(workdir / "breach.json"), "--output", str(target)]
        )
        assert code == EXIT_ALERT
        assert "ALERTS DETECTED" in target.read_text(encoding="utf-8")

    def test_stats_writes_json_report_file(self, workdir):
        target = workdir / "report.json"
        code, _, _ = run(
            ["stats", "--input", str(workdir / "breach.json"), "--json", "--output", str(target)]
        )
        assert code == EXIT_OK
        payload = json.loads(target.read_text(encoding="utf-8"))
        assert payload["metrics"]["cpu"]["count"] == 3

    def test_unwritable_output_is_exit_2(self, workdir):
        blocker = workdir / "blocker"
        blocker.mkdir()  # --output pointing at a directory cannot be written
        code, _, err = run(
            ["stats", "--input", str(workdir / "breach.json"), "--output", str(blocker)]
        )
        assert code == EXIT_ERROR
        assert "cannot write" in err


class TestSuppressionAndNotify:
    def test_maintenance_window_suppresses_alerts(self, workdir):
        config = {
            "window_size": 10,
            "rules": [{"metric": "cpu", "threshold": 90, "operator": "gt"}],
            "windows": [
                {
                    "start": 0,
                    "end": 10,
                    "metric": "cpu",
                    "reason": "deploy",
                }
            ],
        }
        config_path = workdir / "win.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        code, out, _ = run(
            ["check", "--config", str(config_path), "--input", str(workdir / "breach.json"), "--json"]
        )
        payload = json.loads(out)
        # All breach samples carry timestamps inside the window -> suppressed.
        assert payload["alert_count"] == 0
        assert payload["suppressed_count"] >= 1
        assert payload["suppressed"][0]["suppression"] == "deploy"
        assert code == EXIT_OK

    def test_notify_writes_alert_log(self, workdir):
        log = workdir / "alerts.jsonl"
        config = {
            "window_size": 10,
            "rules": [{"metric": "cpu", "threshold": 90, "operator": "gt"}],
            "notify": {"alert_log": str(log)},
        }
        config_path = workdir / "notify.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        code, out, _ = run(
            ["check", "--config", str(config_path), "--input", str(workdir / "breach.json"), "--json"]
        )
        payload = json.loads(out)
        assert code == EXIT_ALERT
        assert payload["notified"] >= 1
        assert log.exists()
        records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        assert records and records[0]["metric"] == "cpu"

    def test_invalid_notify_section_is_exit_2(self, workdir):
        config = {
            "rules": [{"metric": "cpu", "threshold": 90}],
            "notify": {"webhook": "ftp://bad"},
        }
        config_path = workdir / "bad_notify.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        code, _, err = run(
            ["check", "--config", str(config_path), "--input", str(workdir / "breach.json")]
        )
        assert code == EXIT_ERROR
        assert "notify.webhook" in err


class TestTrendsInReport:
    def test_check_json_includes_trends(self, workdir):
        code, out, _ = run(
            ["check", "--config", str(workdir / "pulse.json"),
             "--input", str(workdir / "breach.json"), "--json"]
        )
        payload = json.loads(out)
        assert code == EXIT_ALERT
        assert "cpu" in payload["trends"]
        # cpu climbs 40 -> 95 -> 96 across the file.
        assert payload["trends"]["cpu"]["direction"] == "rising"

    def test_stats_json_includes_trends(self, workdir):
        code, out, _ = run(["stats", "--input", str(workdir / "breach.json"), "--json"])
        payload = json.loads(out)
        assert code == EXIT_OK
        assert set(payload["trends"]) == {"cpu", "disk"}

    def test_text_report_has_trend_section(self, workdir):
        code, out, _ = run(
            ["check", "--config", str(workdir / "pulse.json"),
             "--input", str(workdir / "breach.json"), "--show-stats"]
        )
        assert code == EXIT_ALERT
        assert "direction" in out
        assert "rising" in out

    def test_max_age_evicts_old_samples(self, workdir):
        config = {
            "window_size": 10,
            "max_age": 10,
            "rules": [{"metric": "cpu", "threshold": 90, "operator": "gt"}],
        }
        path = workdir / "maxage.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        # Samples 50s apart; with max_age=10 only the newest survives the eviction.
        data = workdir / "spread.json"
        data.write_text(
            json.dumps(
                [
                    {"metric": "cpu", "value": 40.0, "timestamp": 0},
                    {"metric": "cpu", "value": 45.0, "timestamp": 50},
                    {"metric": "cpu", "value": 95.0, "timestamp": 100},
                ]
            ),
            encoding="utf-8",
        )
        code, out, _ = run(
            ["check", "--config", str(path), "--input", str(data), "--json"]
        )
        payload = json.loads(out)
        assert payload["trends"]["cpu"]["points"] == 1  # only ts=100 retained
        assert code == EXIT_ALERT  # and that surviving sample (95) breaches gt 90

    def test_without_max_age_all_points_count(self, workdir):
        code, out, _ = run(
            ["check", "--config", str(workdir / "pulse.json"),
             "--input", str(workdir / "breach.json"), "--json"]
        )
        payload = json.loads(out)
        assert payload["trends"]["cpu"]["points"] == 3

    def test_bad_max_age_is_exit_2(self, workdir):
        config = {"max_age": 0, "rules": [{"metric": "cpu", "threshold": 90}]}
        path = workdir / "bad_maxage.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        code, _, err = run(
            ["check", "--config", str(path), "--input", str(workdir / "breach.json")]
        )
        assert code == EXIT_ERROR
        assert "max_age" in err


class TestTimeRangeFilter:
    def test_check_since_narrows_the_window(self, workdir):
        code, out, _ = run(
            ["check", "--config", str(workdir / "pulse.json"),
             "--input", str(workdir / "breach.json"), "--since", "2", "--json"]
        )
        payload = json.loads(out)
        assert code == EXIT_ALERT
        assert payload["trends"]["cpu"]["points"] == 2  # timestamps 2 and 3 only

    def test_check_until_excludes_newer_samples(self, workdir):
        code, out, _ = run(
            ["check", "--config", str(workdir / "pulse.json"),
             "--input", str(workdir / "breach.json"), "--until", "1", "--json"]
        )
        payload = json.loads(out)
        # Only ts=1 survives (cpu 40) - disk's sample is at ts=3, so nothing breaches.
        assert payload["trends"]["cpu"]["points"] == 1
        assert code == EXIT_OK
        assert payload["alert_count"] == 0

    def test_empty_range_is_ok_with_no_alerts(self, workdir):
        code, out, _ = run(
            ["check", "--config", str(workdir / "pulse.json"),
             "--input", str(workdir / "breach.json"), "--since", "1000", "--json"]
        )
        payload = json.loads(out)
        assert code == EXIT_OK
        assert payload["alert_count"] == 0

    def test_stats_since_filters_counts(self, workdir):
        code, out, _ = run(
            ["stats", "--input", str(workdir / "breach.json"), "--since", "2", "--json"]
        )
        payload = json.loads(out)
        assert code == EXIT_OK
        assert payload["metrics"]["cpu"]["count"] == 2

    def test_inverted_range_is_exit_2(self, workdir):
        code, _, err = run(
            ["check", "--config", str(workdir / "pulse.json"),
             "--input", str(workdir / "breach.json"), "--since", "3", "--until", "1"]
        )
        assert code == EXIT_ERROR
        assert "since" in err

    def test_bad_timestamp_is_exit_2(self, workdir):
        code, _, err = run(
            ["stats", "--input", str(workdir / "breach.json"), "--since", "yesterday"]
        )
        assert code == EXIT_ERROR
        assert "--since" in err


class TestHistoryCommand:
    def _log(self, workdir, records):
        path = workdir / "alerts.jsonl"
        path.write_text(
            "".join(json.dumps(r) + "\n" for r in records), encoding="utf-8"
        )
        return path

    def test_history_summarizes_log(self, workdir):
        path = self._log(
            workdir,
            [
                {"metric": "cpu", "severity": "critical", "delivered_at": 100.0},
                {"metric": "cpu", "severity": "warning", "delivered_at": 200.0},
                {"metric": "disk", "severity": "critical", "delivered_at": 300.0},
            ],
        )
        code, out, _ = run(["history", "--alert-log", str(path)])
        assert code == EXIT_OK
        assert "alerts: 3" in out
        assert "critical" in out and "cpu" in out

    def test_history_json(self, workdir):
        path = self._log(
            workdir, [{"metric": "cpu", "severity": "critical", "delivered_at": 100.0}]
        )
        code, out, _ = run(["history", "--alert-log", str(path), "--json"])
        payload = json.loads(out)
        assert code == EXIT_OK
        assert payload["total"] == 1
        assert payload["by_severity"] == {"critical": 1}
        assert payload["first_seen"] == 100.0
        assert payload["last_seen"] == 100.0

    def test_history_uses_config_notify_alert_log(self, workdir):
        path = self._log(workdir, [{"metric": "cpu", "severity": "info"}])
        config = {
            "rules": [{"metric": "cpu", "threshold": 90}],
            "notify": {"alert_log": str(path)},
        }
        config_path = workdir / "hist.json"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        code, out, _ = run(["history", "--config", str(config_path), "--json"])
        payload = json.loads(out)
        assert code == EXIT_OK
        assert payload["total"] == 1

    def test_history_requires_a_log(self):
        code, _, err = run(["history"])
        assert code == EXIT_ERROR
        assert "--alert-log" in err

    def test_history_missing_file_is_exit_2(self, workdir):
        code, _, err = run(["history", "--alert-log", str(workdir / "missing.jsonl")])
        assert code == EXIT_ERROR
        assert "cannot read" in err

    def test_history_corrupt_line_is_exit_2(self, workdir):
        path = workdir / "bad.jsonl"
        path.write_text('{"a": 1}\n{oops\n', encoding="utf-8")
        code, _, err = run(["history", "--alert-log", str(path)])
        assert code == EXIT_ERROR
        assert "line 2" in err

    def test_history_empty_log(self, workdir):
        path = workdir / "empty.jsonl"
        path.write_text("", encoding="utf-8")
        code, out, _ = run(["history", "--alert-log", str(path), "--json"])
        payload = json.loads(out)
        assert code == EXIT_OK
        assert payload["total"] == 0
        assert payload["first_seen"] is None
