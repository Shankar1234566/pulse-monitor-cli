"""Report building and rendering (text / JSON).

A *report* is a plain dict so both renderers see identical data:

    {
      "verdict": "ok" | "alert",
      "generated_at": 1700000000.0,
      "source": "samples.json",
      "window_size": 20,
      "metrics": {"cpu": {"count": 3, "average": 70.0, ...}},
      "alerts": [ {...}, ... ],
      "active": [ {...}, ... ],
    }
"""

from __future__ import annotations

import json
import time
from typing import Any, Iterable, Mapping

from .alerts import SEVERITY_RANK, Alert

VERDICT_OK = "ok"
VERDICT_ALERT = "alert"

#: Column widths for the fixed-width text table.
_COL_WIDTHS = {"metric": 20, "severity": 9, "value": 12, "detail": 48}


def build_report(
    *,
    metrics: Mapping[str, Mapping[str, Any]],
    alerts: Iterable[Alert],
    active: Iterable[Mapping[str, Any]] = (),
    source: str | None = None,
    window_size: int | None = None,
    generated_at: float | None = None,
) -> dict:
    """Assemble the report dict from engine outputs."""
    alert_list = sorted(list(alerts), key=lambda alert: (alert.rank, alert.metric))
    return {
        "verdict": VERDICT_ALERT if alert_list else VERDICT_OK,
        "generated_at": time.time() if generated_at is None else generated_at,
        "source": source,
        "window_size": window_size,
        "metrics": {name: dict(stats) for name, stats in metrics.items()},
        "alerts": [alert.to_dict() for alert in alert_list],
        "active": list(active),
        "alert_count": len(alert_list),
    }


def render_json(report: Mapping[str, Any], *, indent: int = 2) -> str:
    """Render the report as stable, machine-readable JSON."""
    return json.dumps(report, indent=indent, sort_keys=True, default=str)


def render_csv(report: Mapping[str, Any]) -> str:
    """Render the report as CSV with a ``section`` column.

    Two sections share one table so spreadsheets can filter them::

        section,metric,severity,value,detail
        alert,cpu,critical,95,cpu breached gt 90...
        stat,cpu,,73,count=4; average=73; peak=95
    """
    import csv
    import io

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["section", "metric", "severity", "value", "detail"])
    for alert in report.get("alerts", []):
        writer.writerow(
            [
                "alert",
                alert.get("metric", ""),
                alert.get("severity", ""),
                _format_number(alert.get("value")),
                str(alert.get("message", "")),
            ]
        )
    for name in sorted(report.get("metrics", {})):
        stats = report["metrics"][name]
        detail = "; ".join(
            f"{key}={_format_number(value)}"
            for key, value in stats.items()
            if key in ("count", "average", "peak", "last", "p95")
        )
        writer.writerow(["stat", name, "", "", detail])
    return buffer.getvalue()


def _truncate(text: str, width: int) -> str:
    return text if len(text) <= width else text[: width - 3] + "..."


def _format_number(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:g}"
    if value is None:
        return "-"
    return str(value)


def render_text(report: Mapping[str, Any], *, show_metrics: bool = True) -> str:
    """Render the report as a human-readable table.

    ``show_metrics=False`` hides the statistics table (used by ``check``,
    which is alert-focused); JSON output always contains everything.
    """
    lines: list[str] = []
    verdict = report.get("verdict", VERDICT_OK)
    headline = "ALERTS DETECTED" if verdict == VERDICT_ALERT else "OK"
    lines.append(f"pulse-monitor: {headline}")
    if report.get("source"):
        lines.append(f"source: {report['source']}  window: {report.get('window_size', '-')}")
    lines.append("")

    alerts = report.get("alerts", [])
    if alerts:
        header = (
            f"{'metric':<{_COL_WIDTHS['metric']}} "
            f"{'severity':<{_COL_WIDTHS['severity']}} "
            f"{'value':>{_COL_WIDTHS['value']}}  detail"
        )
        lines.append(header)
        lines.append("-" * len(header))
        for alert in alerts:
            detail = _truncate(str(alert.get("message", "")), _COL_WIDTHS["detail"])
            lines.append(
                f"{_truncate(str(alert.get('metric', '')), _COL_WIDTHS['metric']):<{_COL_WIDTHS['metric']}} "
                f"{str(alert.get('severity', '')):<{_COL_WIDTHS['severity']}} "
                f"{_format_number(alert.get('value')):>{_COL_WIDTHS['value']}}  {detail}"
            )
        lines.append("")

    metrics = report.get("metrics", {})
    if metrics and show_metrics:
        header = (
            f"{'metric':<{_COL_WIDTHS['metric']}} {'count':>5} {'last':>10} "
            f"{'average':>10} {'peak':>10} {'p95':>10}"
        )
        lines.append(header)
        lines.append("-" * len(header))
        for name in sorted(metrics):
            stats = metrics[name]
            lines.append(
                f"{_truncate(name, _COL_WIDTHS['metric']):<{_COL_WIDTHS['metric']}} "
                f"{_format_number(stats.get('count')):>5} "
                f"{_format_number(stats.get('last')):>10} "
                f"{_format_number(stats.get('average')):>10} "
                f"{_format_number(stats.get('peak')):>10} "
                f"{_format_number(stats.get('p95')):>10}"
            )
        lines.append("")

    trends = report.get("trends") or {}
    if trends:
        header = f"{'metric':<{_COL_WIDTHS['metric']}} {'direction':<18} {'change':>9}  slope/s"
        lines.append(header)
        lines.append("-" * len(header))
        for name in sorted(trends):
            trend = trends[name]
            lines.append(
                f"{_truncate(name, _COL_WIDTHS['metric']):<{_COL_WIDTHS['metric']}} "
                f"{str(trend.get('direction', '-')):<18} "
                f"{trend.get('percent_change', 0):>8.1f}%  {trend.get('slope', 0):g}"
            )
        lines.append("")

    active = report.get("active", [])
    if active:
        lines.append(f"active alerts: {len(active)}")
        for entry in active:
            lines.append(f"  - {entry.get('rule')} since {entry.get('first_seen')}")
        lines.append("")

    lines.append(f"alerts: {report.get('alert_count', 0)}  metrics: {len(metrics)}")
    return "\n".join(lines) + "\n"


def render(report: Mapping[str, Any], fmt: str = "text", *, show_metrics: bool = True) -> str:
    """Render ``report`` in ``text``, ``json`` or ``csv`` format."""
    if fmt == "json":
        return render_json(report) + "\n"
    if fmt == "csv":
        return render_csv(report)
    if fmt == "text":
        return render_text(report, show_metrics=show_metrics)
    raise ValueError(f"unknown report format {fmt!r}")


def sort_alerts(alerts: Iterable[Alert]) -> list[Alert]:
    """Sort alerts by severity (critical first), then metric name."""
    return sorted(alerts, key=lambda alert: (alert.rank, alert.metric))


def severity_rank(severity: str) -> int:
    """Rank of a severity name (lower is worse); unknown -> worst."""
    return SEVERITY_RANK.get(severity, len(SEVERITY_RANK))
