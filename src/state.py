"""Persistent alert state between runs.

The state file records which rules are active and since when, so consecutive
``pulse-monitor check`` runs can report alert duration instead of pretending
every run is the first. Writes are atomic (temp file + ``os.replace``) and a
corrupt state file raises :class:`src.errors.StateError` rather than silently
resetting alert history.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping

from .errors import StateError, ValidationError

STATE_VERSION = 1


class StateStore:
    """Load/save a JSON state document at ``path``."""

    def __init__(self, path: str | Path) -> None:
        if not str(path).strip():
            raise ValidationError("state file path must be non-empty", path="state_file")
        self.path = Path(path)

    def load(self) -> dict:
        """Return the stored state; missing file -> fresh state.

        Raises :class:`StateError` when the file exists but is not valid
        state (truncated write, hand-edit mistake, ...).
        """
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return self.fresh()
        except OSError as error:
            raise StateError(f"cannot read state file {self.path}: {error}", path=str(self.path)) from None
        if not text.strip():
            return self.fresh()
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            raise StateError(
                f"state file {self.path.name} is corrupt: {error.msg} (line {error.lineno}). "
                "Delete the file to start fresh.",
                path=str(self.path),
            ) from None
        if not isinstance(data, dict) or data.get("version") != STATE_VERSION:
            raise StateError(
                f"state file {self.path.name} has an unsupported format; "
                "delete the file to start fresh.",
                path=str(self.path),
            )
        if not isinstance(data.get("engine"), dict):
            raise StateError(
                f"state file {self.path.name} is missing the engine section; "
                "delete the file to start fresh.",
                path=str(self.path),
            )
        return data

    @staticmethod
    def fresh() -> dict:
        """A brand-new state document."""
        return {"version": STATE_VERSION, "engine": {}, "runs": 0, "last_run": None}

    def save(self, state: Mapping[str, Any]) -> None:
        """Atomically persist ``state`` (writes to a temp file first)."""
        if not isinstance(state, Mapping):
            raise ValidationError("state must be a mapping", path="state")
        payload = json.dumps(dict(state), indent=2, sort_keys=True, default=str)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle = tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=str(self.path.parent),
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            )
            try:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            finally:
                handle.close()
            os.replace(handle.name, self.path)
        except OSError as error:
            raise StateError(f"cannot write state file {self.path}: {error}", path=str(self.path)) from None

    def update(self, mutate) -> dict:
        """Load, pass to ``mutate(state)`` and save; returns the new state."""
        state = self.load()
        mutate(state)
        self.save(state)
        return state
