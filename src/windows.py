"""Maintenance windows: suppress alerts during planned work.

A window matches when the sample timestamp falls inside ``[start, end]`` and
the rule's metric matches the window's metric pattern (fnmatch-style, so
``cpu*`` covers ``cpu_wait`` and ``*`` covers everything). Suppressed alerts
are reported separately so nothing is silently lost.
"""

from __future__ import annotations

import fnmatch
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

from .errors import ValidationError
from .validation import ensure_non_empty_str


def parse_timestamp(value: Any, path: str) -> float:
    """Parse an ISO-8601 string (or numeric epoch) into a Unix timestamp.

    Naive datetimes are interpreted as UTC so configs behave the same on
    every machine.
    """
    if isinstance(value, bool):
        raise ValidationError(f"{path} must be a timestamp", path=path)
    if isinstance(value, datetime):
        # tomllib parses TOML offset date-times into datetime objects.
        parsed = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        from .validation import ensure_finite

        return ensure_finite(parsed.timestamp(), path)
    if isinstance(value, (int, float)):
        from .validation import ensure_finite

        return ensure_finite(value, path)
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{path} must be an ISO-8601 timestamp or epoch number", path=path)
    text = value.strip()
    # Bare epoch numbers arrive as strings from the command line.
    try:
        numeric = float(text)
    except ValueError:
        numeric = None
    if numeric is not None:
        from .validation import ensure_finite

        return ensure_finite(numeric, path)
    text = text.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValidationError(
            f"{path} must be ISO-8601 (e.g. 2026-01-15T02:00:00Z); got {value!r}", path=path
        ) from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


@dataclass(frozen=True)
class MaintenanceWindow:
    """A time range during which matching alerts are suppressed."""

    start: float
    end: float
    metric: str = "*"
    reason: str = ""

    def __post_init__(self) -> None:
        from .validation import ensure_finite

        object.__setattr__(self, "start", ensure_finite(self.start, "window.start"))
        object.__setattr__(self, "end", ensure_finite(self.end, "window.end"))
        object.__setattr__(self, "metric", ensure_non_empty_str(self.metric, "window.metric"))
        if not isinstance(self.reason, str):
            raise ValidationError("window.reason must be a string", path="window.reason")
        if self.end <= self.start:
            raise ValidationError(
                f"window.end must be after window.start (got {self.start} >= {self.end})",
                path="window.end",
            )

    def covers(self, timestamp: float, metric: str) -> bool:
        """Is ``metric`` suppressed at ``timestamp``?"""
        if not (self.start <= timestamp <= self.end):
            return False
        return fnmatch.fnmatch(metric, self.metric)

    def active_now(self, now: float | None = None) -> bool:
        """Is the window open right now (ignoring the metric pattern)?"""
        reference = time.time() if now is None else now
        return self.start <= reference <= self.end

    @classmethod
    def from_dict(cls, data: Any, index: int = 0) -> "MaintenanceWindow":
        """Build a window from config data with a path-aware error."""
        path = f"windows[{index}]"
        if not isinstance(data, Mapping):
            raise ValidationError(f"{path} must be an object", path=path)
        allowed = {"start", "end", "metric", "reason"}
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValidationError(
                f"{path} has unknown key(s): {', '.join(unknown)}; allowed: {', '.join(sorted(allowed))}",
                path=path,
            )
        missing = [key for key in ("start", "end") if key not in data]
        if missing:
            raise ValidationError(f"{path} is missing: {', '.join(missing)}", path=path)
        start = parse_timestamp(data["start"], f"{path}.start")
        end = parse_timestamp(data["end"], f"{path}.end")
        metric = data.get("metric", "*")
        if not isinstance(metric, str) or not metric.strip():
            raise ValidationError(f"{path}.metric must be a non-empty string", path=f"{path}.metric")
        reason = data.get("reason", "")
        if not isinstance(reason, str):
            raise ValidationError(f"{path}.reason must be a string", path=f"{path}.reason")
        return cls(start=start, end=end, metric=metric, reason=reason)

    def describe(self) -> str:
        """One-line human description used by ``inspect`` and reports."""
        start = datetime.fromtimestamp(self.start, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        end = datetime.fromtimestamp(self.end, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        label = f" [{self.reason}]" if self.reason else ""
        return f"{self.metric} {start} -> {end}Z{label}"


class WindowSet:
    """Ordered collection of windows with suppression queries."""

    def __init__(self, windows: list[MaintenanceWindow] | None = None) -> None:
        self.windows: list[MaintenanceWindow] = list(windows or [])

    @classmethod
    def from_list(cls, raw: Any) -> "WindowSet":
        """Validate a config ``windows`` list (empty/missing -> no windows)."""
        if raw is None:
            return cls()
        if not isinstance(raw, list):
            raise ValidationError("windows must be a list", path="windows")
        return cls([MaintenanceWindow.from_dict(entry, index) for index, entry in enumerate(raw)])

    def suppressed(self, metric: str, timestamp: float) -> MaintenanceWindow | None:
        """Return the first window that suppresses ``metric`` at ``timestamp``."""
        for window in self.windows:
            if window.covers(timestamp, metric):
                return window
        return None

    def filter_alerts(self, alerts: list, timestamps: Mapping[str, float] | None = None) -> tuple[list, list]:
        """Split ``alerts`` into ``(kept, suppressed)`` based on their timestamp."""
        kept: list = []
        suppressed: list = []
        for alert in alerts:
            stamp = alert.timestamp if alert.timestamp is not None else (timestamps or {}).get(alert.metric)
            window = self.suppressed(alert.metric, stamp if stamp is not None else time.time())
            if window is None:
                kept.append(alert)
            else:
                suppressed.append(alert)
        return kept, suppressed

    def __len__(self) -> int:
        return len(self.windows)

    def __iter__(self):
        return iter(self.windows)
