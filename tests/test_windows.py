"""Maintenance windows: timestamp parsing, matching and alert suppression."""

import pytest

from src.alerts import Alert
from src.errors import ValidationError
from src.windows import MaintenanceWindow, WindowSet, parse_timestamp


def _alert(metric="cpu", timestamp=100.0, severity="critical"):
    return Alert(
        metric=metric,
        message=f"{metric} breached",
        severity=severity,
        value=99.0,
        operator="gt",
        threshold=90.0,
        timestamp=timestamp,
        first_seen=timestamp,
    )


class TestParseTimestamp:
    def test_numeric_epoch_passes_through(self):
        assert parse_timestamp(1_700_000_000, "w.start") == 1_700_000_000.0

    def test_datetime_object_from_toml(self):
        # tomllib turns TOML offset date-times into datetime objects.
        from datetime import datetime, timezone

        aware = datetime(2026, 1, 15, 2, 0, 0, tzinfo=timezone.utc)
        assert parse_timestamp(aware, "w.start") == aware.timestamp()
        naive = datetime(2026, 1, 15, 2, 0, 0)
        assert parse_timestamp(naive, "w.start") == naive.replace(tzinfo=timezone.utc).timestamp()

    def test_numeric_epoch_string_from_cli(self):
        assert parse_timestamp("1700000001", "--since") == 1_700_000_001.0

    def test_iso_zulu(self):
        assert parse_timestamp("2026-01-15T02:00:00Z", "w.start") == pytest.approx(
            1_768_442_400.0, abs=1
        )

    def test_naive_datetime_is_utc(self):
        aware = parse_timestamp("2026-01-15T02:00:00+00:00", "w")
        naive = parse_timestamp("2026-01-15T02:00:00", "w")
        assert aware == naive

    @pytest.mark.parametrize("bad", ["", "  ", "yesterday", "2026-13-45", None, True])
    def test_rejects_garbage(self, bad):
        with pytest.raises(ValidationError):
            parse_timestamp(bad, "w.start")

    def test_rejects_nan_epoch(self):
        with pytest.raises(ValidationError):
            parse_timestamp(float("nan"), "w.start")


class TestMaintenanceWindow:
    def test_valid_window(self):
        window = MaintenanceWindow(start=100.0, end=200.0, metric="cpu", reason="upgrade")
        assert window.covers(150.0, "cpu") is True
        assert window.covers(250.0, "cpu") is False
        assert window.covers(150.0, "disk") is False

    def test_end_must_be_after_start(self):
        with pytest.raises(ValidationError, match="after"):
            MaintenanceWindow(start=200.0, end=100.0)
        with pytest.raises(ValidationError):
            MaintenanceWindow(start=100.0, end=100.0)

    def test_rejects_non_finite(self):
        with pytest.raises(ValidationError):
            MaintenanceWindow(start=float("nan"), end=200.0)

    def test_metric_pattern_matching(self):
        window = MaintenanceWindow(start=0.0, end=100.0, metric="cpu*")
        assert window.covers(50.0, "cpu") is True
        assert window.covers(50.0, "cpu_wait") is True
        assert window.covers(50.0, "memory") is False

    def test_wildcard_metric_covers_everything(self):
        window = MaintenanceWindow(start=0.0, end=100.0)
        assert window.covers(50.0, "anything") is True

    def test_active_now(self):
        window = MaintenanceWindow(start=100.0, end=200.0)
        assert window.active_now(now=150.0) is True
        assert window.active_now(now=250.0) is False
        assert window.active_now(now=50.0) is False

    def test_describe_is_human_readable(self):
        window = MaintenanceWindow(start=1_700_000_000.0, end=1_700_003_600.0, reason="patching")
        text = window.describe()
        assert "cpu" not in text  # default metric shown
        assert "*" in text
        assert "patching" in text

    def test_from_dict_builds_and_validates(self):
        window = MaintenanceWindow.from_dict(
            {"start": 100, "end": 200, "metric": "disk", "reason": "reboot"}
        )
        assert window.metric == "disk"
        assert window.reason == "reboot"

    def test_from_dict_missing_keys(self):
        with pytest.raises(ValidationError, match=r"windows\[0\] is missing: start, end"):
            MaintenanceWindow.from_dict({}, index=0)

    def test_from_dict_unknown_keys(self):
        with pytest.raises(ValidationError, match="unknown key"):
            MaintenanceWindow.from_dict({"start": 1, "end": 2, "colour": "red"}, index=3)

    def test_from_dict_non_object(self):
        with pytest.raises(ValidationError, match=r"windows\[1\] must be an object"):
            MaintenanceWindow.from_dict("nope", index=1)


class TestWindowSet:
    def test_empty_set_suppresses_nothing(self):
        windows = WindowSet()
        assert windows.suppressed("cpu", 100.0) is None
        assert len(windows) == 0

    def test_from_list_none_and_empty(self):
        assert len(WindowSet.from_list(None)) == 0
        assert len(WindowSet.from_list([])) == 0

    def test_from_list_rejects_non_list(self):
        with pytest.raises(ValidationError, match="windows must be a list"):
            WindowSet.from_list({"start": 1})

    def test_from_list_propagates_indexed_errors(self):
        with pytest.raises(ValidationError, match=r"windows\[1\]"):
            WindowSet.from_list(
                [
                    {"start": 0, "end": 10},
                    {"start": 0},  # missing end
                ]
            )

    def test_suppressed_returns_matching_window(self):
        windows = WindowSet(
            [MaintenanceWindow(start=100.0, end=200.0, metric="cpu", reason="maintenance")]
        )
        hit = windows.suppressed("cpu", 150.0)
        assert hit is not None
        assert hit.reason == "maintenance"
        assert windows.suppressed("disk", 150.0) is None
        assert windows.suppressed("cpu", 250.0) is None

    def test_filter_alerts_splits_kept_and_suppressed(self):
        windows = WindowSet(
            [
                MaintenanceWindow(start=0.0, end=1000.0, metric="cpu"),
                MaintenanceWindow(start=0.0, end=1000.0, metric="disk", reason="raid"),
            ]
        )
        alerts = [
            _alert(metric="cpu", timestamp=500.0),
            _alert(metric="disk", timestamp=500.0),
            _alert(metric="memory", timestamp=500.0),
        ]
        kept, suppressed = windows.filter_alerts(alerts)
        assert [a.metric for a in kept] == ["memory"]
        assert [a.metric for a in suppressed] == ["cpu", "disk"]

    def test_filter_alerts_without_timestamp_falls_back_to_mapping(self):
        windows = WindowSet([MaintenanceWindow(start=0.0, end=1000.0, metric="cpu")])
        alerts = [_alert(metric="cpu", timestamp=None)]
        kept, suppressed = windows.filter_alerts(alerts, timestamps={"cpu": 500.0})
        assert kept == []
        assert len(suppressed) == 1

    def test_filter_alerts_uses_current_time_when_no_timestamp(self):
        windows = WindowSet([MaintenanceWindow(start=0.0, end=1000.0, metric="cpu")])
        alerts = [_alert(metric="cpu", timestamp=None)]
        # No mapping, no timestamp -> falls back to time.time(), far past 1000 -> kept.
        kept, suppressed = windows.filter_alerts(alerts)
        assert len(kept) == 1
        assert suppressed == []

    def test_iteration(self):
        window = MaintenanceWindow(start=0.0, end=10.0)
        assert list(WindowSet([window])) == [window]
