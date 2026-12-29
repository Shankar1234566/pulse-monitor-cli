"""Report building and rendering (text/JSON)."""

import json

import pytest

from src.alerts import Alert
from src.reporting import (
    VERDICT_ALERT,
    VERDICT_OK,
    build_report,
    render,
    render_csv,
    render_json,
    render_text,
    severity_rank,
    sort_alerts,
)


def _alert(metric="cpu", severity="warning", value=95.0, message="cpu breached gt 90"):
    return Alert(
        metric=metric,
        message=message,
        severity=severity,
        value=value,
        operator="gt",
        threshold=90.0,
        timestamp=1700000000.0,
        first_seen=1700000000.0,
    )


METRICS = {"cpu": {"count": 3, "average": 70.0, "peak": 95.0, "last": 95.0, "p95": 94.0}}


class TestBuildReport:
    def test_verdict_ok_without_alerts(self):
        report = build_report(metrics=METRICS, alerts=[])
        assert report["verdict"] == VERDICT_OK
        assert report["alert_count"] == 0

    def test_verdict_alert_with_alerts(self):
        report = build_report(metrics=METRICS, alerts=[_alert()])
        assert report["verdict"] == VERDICT_ALERT
        assert report["alert_count"] == 1

    def test_alerts_sorted_by_severity(self):
        report = build_report(
            metrics={},
            alerts=[_alert(metric="cpu", severity="warning"), _alert(metric="disk", severity="critical")],
        )
        assert [a["metric"] for a in report["alerts"]] == ["disk", "cpu"]

    def test_generated_at_can_be_pinned(self):
        report = build_report(metrics={}, alerts=[], generated_at=42.0)
        assert report["generated_at"] == 42.0


class TestRenderers:
    def test_json_round_trips(self):
        report = build_report(metrics=METRICS, alerts=[_alert()], source="s.json", window_size=10)
        parsed = json.loads(render_json(report))
        assert parsed["verdict"] == "alert"
        assert parsed["source"] == "s.json"
        assert parsed["window_size"] == 10
        assert parsed["metrics"]["cpu"]["average"] == 70.0

    def test_json_ends_with_newline_via_render(self):
        text = render(build_report(metrics={}, alerts=[]), "json")
        assert text.endswith("\n")

    def test_text_contains_alert_table(self):
        report = build_report(metrics=METRICS, alerts=[_alert(message="cpu breached gt 90 (value=95)")])
        text = render_text(report)
        assert "ALERTS DETECTED" in text
        assert "cpu" in text
        assert "warning" in text
        assert "cpu breached gt 90" in text

    def test_text_ok_headline(self):
        text = render_text(build_report(metrics={}, alerts=[]))
        assert "pulse-monitor: OK" in text

    def test_show_metrics_false_hides_table(self):
        report = build_report(metrics=METRICS, alerts=[])
        assert "average" in render_text(report, show_metrics=True)
        assert "average" not in render_text(report, show_metrics=False)

    def test_text_shows_source_and_window(self):
        report = build_report(metrics={}, alerts=[], source="in.csv", window_size=7)
        text = render_text(report)
        assert "in.csv" in text
        assert "window: 7" in text

    def test_long_messages_are_truncated_not_mangled(self):
        report = build_report(
            metrics={}, alerts=[_alert(message="x" * 200)]
        )
        text = render_text(report)
        assert "..." in text
        assert "x" * 40 in text  # detail column is truncated to 48 chars

    def test_unknown_format_raises(self):
        with pytest.raises(ValueError, match="unknown report format"):
            render(build_report(metrics={}, alerts=[]), "xml")


class TestRenderCsv:
    def test_header_and_sections(self):
        report = build_report(metrics=METRICS, alerts=[_alert()])
        text = render_csv(report)
        lines = text.strip().splitlines()
        assert lines[0] == "section,metric,severity,value,detail"
        rows = [line.split(",") for line in lines[1:]]
        assert rows[0][0] == "alert"
        assert rows[0][1] == "cpu"
        assert any(row[0] == "stat" and row[1] == "cpu" for row in rows)

    def test_stat_detail_contains_key_numbers(self):
        report = build_report(metrics=METRICS, alerts=[])
        text = render_csv(report)
        assert "count=3" in text
        assert "average=70" in text

    def test_via_render_dispatch(self):
        report = build_report(metrics=METRICS, alerts=[])
        assert render(report, "csv") == render_csv(report)

    def test_quoting_of_messages_with_commas(self):
        alert = _alert(message="cpu breached gt 90, sustained for 2 samples")
        text = render_csv(build_report(metrics={}, alerts=[alert]))
        assert '"cpu breached gt 90, sustained for 2 samples"' in text


class TestSorting:
    def test_sort_alerts_critical_first_then_metric(self):
        alerts = [
            _alert(metric="z", severity="warning"),
            _alert(metric="b", severity="critical"),
            _alert(metric="a", severity="critical"),
            _alert(metric="m", severity="info"),
        ]
        assert [a.metric for a in sort_alerts(alerts)] == ["a", "b", "z", "m"]

    def test_severity_rank_unknown_is_worst(self):
        assert severity_rank("critical") == 0
        assert severity_rank("bogus") > severity_rank("info")
