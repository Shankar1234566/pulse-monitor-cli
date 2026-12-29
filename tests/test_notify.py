"""Alert notifications: JSONL log, webhook delivery and config parsing."""

import json

import pytest

from src.errors import ValidationError
from src.notify import AlertNotifier, load_alert_log, notifier_from_config

ALERT = {"metric": "cpu", "severity": "critical", "value": 99.0, "message": "cpu breached gt 90"}


class TestAlertNotifier:
    def test_disabled_by_default(self):
        notifier = AlertNotifier()
        assert notifier.enabled is False
        assert notifier.notify([ALERT]) == 0
        assert notifier.failures == []

    def test_alert_log_appends_jsonl(self, tmp_path):
        log = tmp_path / "alerts.jsonl"
        notifier = AlertNotifier(alert_log=log)
        assert notifier.enabled is True
        assert notifier.notify([ALERT, {**ALERT, "metric": "disk"}]) == 2
        records = load_alert_log(log)
        assert len(records) == 2
        assert records[0]["metric"] == "cpu"
        assert "delivered_at" in records[0]
        # Appending keeps history.
        notifier.notify([ALERT])
        assert len(load_alert_log(log)) == 3

    def test_alert_log_creates_parent_dirs(self, tmp_path):
        log = tmp_path / "nested" / "dir" / "alerts.jsonl"
        AlertNotifier(alert_log=log).notify([ALERT])
        assert log.exists()

    def test_webhook_uses_injected_transport(self):
        captured = []

        def post(url, body, timeout):
            captured.append((url, json.loads(body), timeout))
            return 200

        notifier = AlertNotifier(webhook="https://hooks.example.com/x", post=post)
        assert notifier.notify([ALERT]) == 1
        assert len(captured) == 1
        url, payload, timeout = captured[0]
        assert url == "https://hooks.example.com/x"
        assert payload["metric"] == "cpu"
        assert timeout > 0

    def test_webhook_failure_is_recorded_not_raised(self):
        def post(url, body, timeout):
            raise OSError("connection refused")

        notifier = AlertNotifier(webhook="https://x.example.com", post=post)
        assert notifier.notify([ALERT]) == 0  # never raises
        assert len(notifier.failures) == 1
        assert "connection refused" in notifier.failures[0]

    def test_log_failure_is_recorded_not_raised(self, tmp_path):
        blocker = tmp_path / "blocker"
        blocker.mkdir()  # a directory cannot be opened as a file
        notifier = AlertNotifier(alert_log=blocker)
        assert notifier.notify([ALERT]) == 0
        assert len(notifier.failures) == 1

    def test_both_sinks_count_independently(self):
        captured = []
        notifier = AlertNotifier(
            webhook="https://x.example.com", post=lambda u, b, t: captured.append(b), logger=None
        )
        assert notifier.notify([ALERT]) == 1
        assert len(captured) == 1

    def test_rejects_invalid_webhook_scheme(self):
        with pytest.raises(ValidationError, match="http"):
            AlertNotifier(webhook="ftp://example.com")

    def test_rejects_empty_targets(self):
        with pytest.raises(ValidationError):
            AlertNotifier(alert_log="   ")

    def test_logger_receives_failure_warning(self, tmp_path):
        class Spy:
            def __init__(self):
                self.messages = []

            def warning(self, fmt, *args):
                self.messages.append(fmt % args if args else fmt)

        blocker = tmp_path / "blocker"
        blocker.mkdir()
        spy = Spy()
        AlertNotifier(alert_log=blocker, logger=spy).notify([ALERT])
        assert spy.messages and "notification failed" in spy.messages[0]


class TestNotifierFromConfig:
    def test_none_builds_disabled_notifier(self):
        notifier = notifier_from_config(None)
        assert notifier.enabled is False

    def test_valid_section(self, tmp_path):
        notifier = notifier_from_config(
            {"alert_log": str(tmp_path / "a.jsonl"), "webhook": "https://x.example.com"}
        )
        assert notifier.alert_log == tmp_path / "a.jsonl"
        assert notifier.webhook == "https://x.example.com"

    def test_rejects_non_object(self):
        with pytest.raises(ValidationError, match="notify must be an object"):
            notifier_from_config(["nope"])

    def test_rejects_unknown_keys(self):
        with pytest.raises(ValidationError, match="unknown key"):
            notifier_from_config({"alert_log": "x", "colour": "red"})

    def test_rejects_bad_webhook(self):
        with pytest.raises(ValidationError, match="http"):
            notifier_from_config({"webhook": "nope"})

    def test_rejects_bad_format(self):
        with pytest.raises(ValidationError, match="jsonl"):
            notifier_from_config({"format": "xml"})

    def test_rejects_empty_alert_log(self):
        with pytest.raises(ValidationError):
            notifier_from_config({"alert_log": ""})


class TestLoadAlertLog:
    def test_reads_records(self, tmp_path):
        path = tmp_path / "log.jsonl"
        path.write_text(
            json.dumps({"metric": "cpu"}) + "\n\n" + json.dumps({"metric": "disk"}) + "\n",
            encoding="utf-8",
        )
        records = load_alert_log(path)
        assert [r["metric"] for r in records] == ["cpu", "disk"]

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(OSError):
            load_alert_log(tmp_path / "missing.jsonl")

    def test_invalid_json_line_reports_line(self, tmp_path):
        path = tmp_path / "log.jsonl"
        path.write_text('{"a": 1}\n{oops\n', encoding="utf-8")
        with pytest.raises(ValidationError, match="line 2"):
            load_alert_log(path)

    def test_non_object_line_rejected(self, tmp_path):
        path = tmp_path / "log.jsonl"
        path.write_text('"just a string"\n', encoding="utf-8")
        with pytest.raises(ValidationError, match="must be an object"):
            load_alert_log(path)
