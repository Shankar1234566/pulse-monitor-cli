"""Synthetic sample generator for demos, tests and CI smoke runs.

``pulse-monitor demo`` produces a realistic random-walk metric stream with a
seeded RNG, so the same command always produces the same data (deterministic
examples) while still looking like real telemetry.
"""

from __future__ import annotations

import csv
import io
import json
import random
from typing import Iterable, Sequence

from .metrics import MetricSample
from .validation import ensure_finite, ensure_non_empty_str, ensure_positive_int

#: Metric names used when the caller does not pick any.
DEFAULT_METRICS: tuple[str, ...] = ("cpu", "memory", "disk")

#: Starting value and clamp range per default metric (percent-ish values).
DEFAULT_PROFILES: dict[str, tuple[float, float, float]] = {
    # metric: (start, min, max)
    "cpu": (35.0, 1.0, 100.0),
    "memory": (60.0, 1.0, 100.0),
    "disk": (48.0, 1.0, 100.0),
}


def generate_samples(
    *,
    points: int = 24,
    metrics: Sequence[str] | None = None,
    seed: int = 42,
    start: float = 50.0,
    volatility: float = 6.0,
    interval: float = 1.0,
    start_time: float = 1_700_000_000.0,
    spike_rate: float = 0.1,
    spike_size: float = 35.0,
) -> list[MetricSample]:
    """Generate a deterministic random-walk sample stream.

    ``spike_rate`` controls how often a metric jumps by ``spike_size``
    (that is what makes threshold alerts fire in demos). Values are always
    clamped into ``[0, 100]`` so generated data is valid input for the tool.
    """
    points = ensure_positive_int(points, "points", maximum=100_000)
    seed = ensure_positive_int(seed, "seed", minimum=0, maximum=2**32 - 1)
    start = ensure_finite(start, "start")
    volatility = ensure_finite(volatility, "volatility")
    interval = ensure_finite(interval, "interval")
    spike_rate = ensure_finite(spike_rate, "spike_rate")
    spike_size = ensure_finite(spike_size, "spike_size")
    if volatility < 0:
        raise ValueError("volatility must be >= 0")
    if interval <= 0:
        raise ValueError("interval must be > 0")
    if not 0 <= spike_rate <= 1:
        raise ValueError("spike_rate must be between 0 and 1")

    names = [ensure_non_empty_str(name, "metric") for name in (metrics or DEFAULT_METRICS)]
    if not names:
        raise ValueError("at least one metric name is required")

    rng = random.Random(seed)
    samples: list[MetricSample] = []
    for name in names:
        if name in DEFAULT_PROFILES:
            base, floor, ceiling = DEFAULT_PROFILES[name]
        else:
            base, floor, ceiling = start, 0.0, 100.0
        value = base
        # Different metric -> different noise stream but still deterministic.
        metric_rng = random.Random(rng.randrange(2**32))
        for index in range(points):
            value += metric_rng.gauss(0.0, volatility)
            if metric_rng.random() < spike_rate:
                value += spike_size if metric_rng.random() < 0.7 else -spike_size
            value = max(floor, min(ceiling, value))
            samples.append(
                MetricSample(
                    metric=name,
                    value=round(value, 3),
                    timestamp=start_time + index * interval,
                )
            )
    # Keep chronological order across metrics (as real batched telemetry does).
    samples.sort(key=lambda sample: (sample.timestamp or 0.0, sample.metric))
    return samples


def render_samples(samples: Iterable[MetricSample], fmt: str = "json") -> str:
    """Render samples as ``json``, ``jsonl`` or ``csv`` text."""
    rows = list(samples)
    if fmt == "json":
        return json.dumps([row.to_dict() for row in rows], indent=2) + "\n"
    if fmt == "jsonl":
        return "".join(json.dumps(row.to_dict(), sort_keys=True) + "\n" for row in rows)
    if fmt == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(["timestamp", "metric", "value"])
        for row in rows:
            writer.writerow(
                [
                    "" if row.timestamp is None else _trim_float(row.timestamp),
                    row.metric,
                    _trim_float(row.value),
                ]
            )
        return buffer.getvalue()
    raise ValueError(f"unknown demo format {fmt!r}; use json, jsonl or csv")


def _trim_float(value: float) -> str:
    """Full-precision decimal text without trailing zeros (1700000001.0 -> '1700000001')."""
    text = f"{value:.9f}".rstrip("0").rstrip(".")
    return text if text else "0"
