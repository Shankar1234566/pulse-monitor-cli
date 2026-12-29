<<<<<<< HEAD
﻿"""Rolling-window metric aggregation.

Three building blocks:

* :class:`RollingWindow` - fixed-size deque of raw values with streaming
  statistics (average, peak, percentile, stdev, ...).
* :class:`TimeSeries` - timestamped samples with age-based eviction, so a
  "last 5 minutes" window behaves correctly when input arrives unevenly.
* :class:`MetricRegistry` - named collection of windows used by the CLI.
"""

from __future__ import annotations

import statistics
from collections import deque
from typing import Deque, Iterable

from .validation import ensure_finite, ensure_positive_int


class RollingWindow:
    """Fixed-size sliding window over raw numeric values.

    The window keeps the most recent ``size`` values; pushing beyond the limit
    silently evicts the oldest one. All inputs are validated as finite floats
    so a single ``NaN`` cannot poison every statistic.
    """

    def __init__(self, size: int = 10) -> None:
        size = ensure_positive_int(size, "window size")
        self.size: int = size
        self.values: Deque[float] = deque(maxlen=size)

    def push(self, value: float) -> None:
        """Append ``value`` (evicting the oldest when full)."""
        self.values.append(ensure_finite(value, "value"))

    def push_many(self, values: Iterable[float]) -> None:
        """Append several values in order."""
        for value in values:
            self.push(value)

    # -- basic statistics -------------------------------------------------
    def average(self) -> float:
        """Mean of the current values, or ``0.0`` for an empty window."""
        return sum(self.values) / len(self.values) if self.values else 0.0

    def peak(self) -> float:
        """Maximum of the current values, or ``0.0`` for an empty window."""
        return max(self.values) if self.values else 0.0

    def minimum(self) -> float:
        """Minimum of the current values, or ``0.0`` for an empty window."""
        return min(self.values) if self.values else 0.0

    def total(self) -> float:
        """Sum of the current values."""
        return sum(self.values)

    def last(self) -> float | None:
        """Most recent value, or ``None`` when the window is empty."""
        return self.values[-1] if self.values else None

    def stdev(self) -> float:
        """Population standard deviation; ``0.0`` when fewer than 2 values."""
        if len(self.values) < 2:
            return 0.0
        return statistics.pstdev(self.values)

    def percentile(self, percent: float) -> float:
        """Linear-interpolated percentile in ``[0, 100]`` of the window.

        Uses the inclusive method (the same definition as Excel's
        ``PERCENTILE.INC``) so results are deterministic for small windows.
        """
        percent = ensure_finite(percent, "percent")
        if not 0 <= percent <= 100:
            from .errors import ValidationError

            raise ValidationError(f"percent must be between 0 and 100, got {percent}", path="percent")
        if not self.values:
            return 0.0
        ordered = sorted(self.values)
        if len(ordered) == 1:
            return ordered[0]
        rank = (percent / 100) * (len(ordered) - 1)
        low = int(rank)
        high = min(low + 1, len(ordered) - 1)
        weight = rank - low
        return ordered[low] * (1 - weight) + ordered[high] * weight

    # -- window state -----------------------------------------------------
    @property
    def count(self) -> int:
        """Number of values currently held."""
        return len(self.values)

    @property
    def is_empty(self) -> bool:
        return not self.values

    @property
    def is_full(self) -> bool:
        return len(self.values) == self.size

    def snapshot(self) -> tuple[float, ...]:
        """Immutable copy of the values in insertion order."""
        return tuple(self.values)

    def reset(self) -> None:
        """Drop every value."""
        self.values.clear()

    def stats(self) -> dict:
        """Dictionary of every statistic (empty window reports zeros)."""
        return {
            "count": self.count,
            "average": self.average(),
            "peak": self.peak(),
            "minimum": self.minimum(),
            "last": self.last(),
            "stdev": self.stdev(),
            "p50": self.percentile(50),
            "p95": self.percentile(95),
        }

    def __len__(self) -> int:
        return len(self.values)

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"RollingWindow(size={self.size}, count={self.count})"


class TimeSeries:
    """Timestamped samples for one metric with age-based eviction."""

    def __init__(self, max_age: float | None = None) -> None:
        if max_age is not None:
            max_age = ensure_finite(max_age, "max_age")
            if max_age <= 0:
                from .errors import ValidationError

                raise ValidationError(f"max_age must be > 0, got {max_age}", path="max_age")
        self.max_age = max_age
        self._samples: list[tuple[float, float]] = []

    def add(self, timestamp: float, value: float) -> None:
        """Record one sample; timestamps must be finite and non-negative."""
        timestamp = ensure_finite(timestamp, "timestamp")
        value = ensure_finite(value, "value")
        if timestamp < 0:
            from .errors import ValidationError

            raise ValidationError(f"timestamp must be >= 0, got {timestamp}", path="timestamp")
        self._samples.append((timestamp, value))

    def evict(self, now: float | None = None) -> int:
        """Drop samples older than ``max_age`` relative to ``now`` (or the
        newest sample). Returns how many samples were removed."""
        if self.max_age is None or not self._samples:
            return 0
        reference = ensure_finite(now, "now") if now is not None else self._samples[-1][0]
        cutoff = reference - self.max_age
        before = len(self._samples)
        self._samples = [sample for sample in self._samples if sample[0] >= cutoff]
        return before - len(self._samples)

    @property
    def latest(self) -> tuple[float, float] | None:
        """Most recent ``(timestamp, value)`` pair."""
        return self._samples[-1] if self._samples else None

    def samples(self) -> list[tuple[float, float]]:
        """Copy of the retained ``(timestamp, value)`` pairs in order."""
        return list(self._samples)

    def average(self) -> float:
        """Mean over the retained samples (``0.0`` when empty)."""
        return sum(v for _, v in self._samples) / len(self._samples) if self._samples else 0.0

    def stats(self) -> dict:
        """Timestamp-aware statistics for the retained samples."""
        values = [v for _, v in self._samples]
        window = RollingWindow(size=max(len(values), 1))
        window.push_many(values)
        payload = window.stats()
        payload["first_timestamp"] = self._samples[0][0] if self._samples else None
        payload["last_timestamp"] = self._samples[-1][0] if self._samples else None
        return payload

    def __len__(self) -> int:
        return len(self._samples)


class MetricRegistry:
    """Named collection of :class:`RollingWindow` objects."""

    def __init__(self, size: int = 10) -> None:
        self.size = ensure_positive_int(size, "window size")
        self._windows: dict[str, RollingWindow] = {}

    def window(self, name: str) -> RollingWindow:
        """Get (or lazily create) the window for ``name``."""
        from .validation import ensure_non_empty_str

        name = ensure_non_empty_str(name, "metric name")
        if name not in self._windows:
            self._windows[name] = RollingWindow(size=self.size)
        return self._windows[name]

    def push(self, name: str, value: float) -> None:
        """Push ``value`` into the window of ``name``."""
        self.window(name).push(value)

    def names(self) -> list[str]:
        """Sorted metric names present in the registry."""
        return sorted(self._windows)

    def snapshot(self) -> dict[str, dict]:
        """``{metric: stats}`` for every metric, sorted by name."""
        return {name: self._windows[name].stats() for name in self.names()}

    def __contains__(self, name: str) -> bool:
        return name in self._windows

    def __len__(self) -> int:
        return len(self._windows)
=======
﻿from collections import deque
from typing import Deque

class RollingWindow:
    def __init__(self, size: int = 10) -> None:
        if size <= 0:
            raise ValueError('Window size must be positive')
        self.values: Deque[float] = deque(maxlen=size)
    def push(self, value: float) -> None:
        self.values.append(float(value))
    def average(self) -> float:
        return sum(self.values) / len(self.values) if self.values else 0.0
    def peak(self) -> float:
        return max(self.values) if self.values else 0.0
>>>>>>> origin/main
