"""Exception hierarchy for pulse-monitor-cli.

Every error carries a stable ``code`` and an optional ``path`` (the config or
input location that caused the problem) so the CLI can report machine-readable
failures and map them onto exit code 2.
"""

from __future__ import annotations


class PulseError(Exception):
    """Base class for all pulse-monitor errors."""

    code = "pulse_error"

    def __init__(self, message: str, *, path: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.path = path

    def to_dict(self) -> dict:
        """JSON-safe representation used by ``--json`` error output."""
        payload = {"error": self.code, "message": self.message}
        if self.path is not None:
            payload["path"] = self.path
        return payload

    def __str__(self) -> str:  # pragma: no cover - trivial
        if self.path:
            return f"{self.message} ({self.path})"
        return self.message


class ValidationError(PulseError):
    """Invalid user input: bad metric values, unknown operators, wrong types."""

    code = "validation_error"


class ConfigError(PulseError):
    """The configuration file is missing, unreadable or structurally invalid."""

    code = "config_error"


class SourceError(PulseError):
    """The metric input (file/stdin) could not be read or parsed."""

    code = "source_error"

    def __init__(self, message: str, *, path: str | None = None, line: int | None = None) -> None:
        super().__init__(message, path=path)
        self.line = line

    def to_dict(self) -> dict:
        payload = super().to_dict()
        if self.line is not None:
            payload["line"] = self.line
        return payload


class StateError(PulseError):
    """The alert state file exists but cannot be used."""

    code = "state_error"
