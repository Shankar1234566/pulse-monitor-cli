"""Alert notifications: JSONL alert log and optional webhook delivery.

Notification failures never fail a monitoring run - a broken webhook or a
full disk is logged as a warning and the check continues, because losing the
*report* is better than losing the *verdict*.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from .errors import ValidationError
from .validation import ensure_choice, ensure_non_empty_str

WEBHOOK_TIMEOUT_SECONDS = 5.0
NOTIFY_FORMATS = ("jsonl",)


class AlertNotifier:
    """Deliver fired alerts to configured sinks.

    Parameters
    ----------
    alert_log:
        Path of a JSONL file that receives one record per fired alert.
    webhook:
        URL that receives an HTTP POST with a JSON body per fired alert.
    post:
        Injectable transport ``post(url, payload_bytes, timeout)`` - tests use
        it to capture requests without touching the network.
    """

    def __init__(
        self,
        *,
        alert_log: str | Path | None = None,
        webhook: str | None = None,
        post: Callable[[str, bytes, float], Any] | None = None,
        logger: Any = None,
    ) -> None:
        if alert_log is not None:
            alert_log = ensure_non_empty_str(str(alert_log), "alert_log")
        if webhook is not None:
            webhook = ensure_non_empty_str(webhook, "webhook")
            if not webhook.startswith(("http://", "https://")):
                raise ValidationError(
                    f"webhook must be an http(s) URL, got {webhook!r}", path="webhook"
                )
        self.alert_log = Path(alert_log) if alert_log else None
        self.webhook = webhook
        self.post = post or _http_post
        self.logger = logger
        self.failures: list[str] = []

    @property
    def enabled(self) -> bool:
        return self.alert_log is not None or self.webhook is not None

    def notify(self, alerts: Iterable[Mapping[str, Any]]) -> int:
        """Deliver every alert to every sink; returns how many were sent.

        Individual sink failures are recorded in :attr:`failures` and logged,
        never raised.
        """
        delivered = 0
        for alert in alerts:
            payload = dict(alert)
            payload.setdefault("delivered_at", time.time())
            if self.alert_log is not None:
                if self._append_log(payload):
                    delivered += 1
            if self.webhook is not None:
                if self._post_webhook(payload):
                    delivered += 1
        return delivered

    def _append_log(self, payload: Mapping[str, Any]) -> bool:
        assert self.alert_log is not None
        try:
            self.alert_log.parent.mkdir(parents=True, exist_ok=True)
            with self.alert_log.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(payload, sort_keys=True, default=str) + "\n")
            return True
        except OSError as error:
            self._record_failure(f"alert log {self.alert_log}: {error}")
            return False

    def _post_webhook(self, payload: Mapping[str, Any]) -> bool:
        assert self.webhook is not None
        try:
            self.post(self.webhook, json.dumps(payload, sort_keys=True, default=str).encode("utf-8"),
                      WEBHOOK_TIMEOUT_SECONDS)
            return True
        except Exception as error:  # noqa: BLE001 - sinks must never crash a run
            self._record_failure(f"webhook {self.webhook}: {error}")
            return False

    def _record_failure(self, message: str) -> None:
        self.failures.append(message)
        if self.logger is not None:
            self.logger.warning("notification failed: %s", message)


def _http_post(url: str, body: bytes, timeout: float) -> int:
    """Default transport: one HTTP POST with a JSON body."""
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": "pulse-monitor/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - user-configured URL
        return response.status


def notifier_from_config(
    data: Any,
    *,
    logger: Any = None,
    post: Callable[[str, bytes, float], Any] | None = None,
) -> AlertNotifier:
    """Build a notifier from the ``[notify]`` config section."""
    if data is None:
        return AlertNotifier(logger=logger, post=post)
    if not isinstance(data, Mapping):
        raise ValidationError("notify must be an object", path="notify")
    allowed = {"alert_log", "webhook", "format"}
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValidationError(
            f"notify has unknown key(s): {', '.join(unknown)}; allowed: {', '.join(sorted(allowed))}",
            path="notify",
        )
    alert_log = data.get("alert_log")
    if alert_log is not None:
        alert_log = ensure_non_empty_str(alert_log, "notify.alert_log")
    webhook = data.get("webhook")
    if webhook is not None:
        webhook = ensure_non_empty_str(webhook, "notify.webhook")
    if "format" in data:
        ensure_choice(data["format"], "notify.format", NOTIFY_FORMATS)
    return AlertNotifier(alert_log=alert_log, webhook=webhook, logger=logger, post=post)


def load_alert_log(path: str | Path) -> list[dict]:
    """Read back an alert log (used by tests and ``inspect``)."""
    file_path = Path(path)
    records: list[dict] = []
    for number, line in enumerate(file_path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            record = json.loads(stripped)
        except json.JSONDecodeError as error:
            raise ValidationError(
                f"alert log {file_path.name} line {number} is not valid JSON: {error.msg}",
                path=str(file_path),
            ) from None
        if not isinstance(record, dict):
            raise ValidationError(
                f"alert log {file_path.name} line {number} must be an object", path=str(file_path)
            )
        records.append(record)
    return records
