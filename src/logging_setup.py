"""Logging configuration for the CLI.

Two formats:

* ``text`` - classic ``LEVEL name: message`` lines for humans.
* ``json`` - one JSON object per line for log shippers.

Levels are validated up front so a typo in the config fails with exit code 2
instead of silently falling back to the default.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

from .errors import ValidationError

LOG_LEVELS: dict[str, int] = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
}

LOGGER_NAME = "pulse"


class JsonFormatter(logging.Formatter):
    """Format records as one JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "time": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(record.created))
            + f".{int(record.msecs):03d}",
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
        }
        extra = getattr(record, "context", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info and record.exc_info[1] is not None:
            payload["exception"] = record.exc_info[0].__name__
        return json.dumps(payload, sort_keys=True, default=str)


def resolve_level(level: str) -> int:
    """Map a level name (or numeric string) to a logging level constant."""
    if isinstance(level, int):
        return level
    name = str(level).strip().lower()
    if name in LOG_LEVELS:
        return LOG_LEVELS[name]
    raise ValidationError(
        f"log level must be one of: {', '.join(LOG_LEVELS)}; got {level!r}", path="log_level"
    )


def setup_logging(
    level: str = "warning",
    *,
    json_logs: bool = False,
    file: str | Path | None = None,
    stream: Any = None,
) -> logging.Logger:
    """Configure and return the ``pulse`` logger.

    The logger is reset on every call (handlers are replaced, not stacked) so
    repeated in-process calls in tests stay deterministic.
    """
    resolved = resolve_level(level)
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(resolved)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter: logging.Formatter
    if json_logs:
        formatter = JsonFormatter()
    else:
        formatter = logging.Formatter("%(levelname)-7s %(name)s: %(message)s")

    target = stream if stream is not None else sys.stderr
    handler: logging.Handler = logging.StreamHandler(target)
    handler.setFormatter(formatter)
    logger.addHandler(handler)

    if file is not None:
        path = Path(file)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(path, encoding="utf-8")
        except OSError as error:
            raise ValidationError(f"cannot open log file {path}: {error}", path="log_file") from None
        file_handler.setFormatter(JsonFormatter() if json_logs else formatter)
        logger.addHandler(file_handler)

    return logger


def get_logger() -> logging.Logger:
    """Return the shared ``pulse`` logger (configured or not)."""
    return logging.getLogger(LOGGER_NAME)
