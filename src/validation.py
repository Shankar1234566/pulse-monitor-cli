"""Shared input validation helpers.

All validators raise :class:`src.errors.ValidationError` with a ``path`` that
points at the offending value, so the CLI can aggregate problems instead of
failing on the first one.
"""

from __future__ import annotations

import math
from typing import Any, Iterable

from .errors import ValidationError


def ensure_finite(value: Any, path: str) -> float:
    """Return ``value`` as a float, rejecting bools, NaN and infinities.

    Metric data arrives from files and pipes, so ``NaN``/``inf`` (and JSON's
    non-standard ``NaN`` literal) must never silently poison an average.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{path} must be a number, got {type(value).__name__}", path=path)
    number = float(value)
    if math.isnan(number):
        raise ValidationError(f"{path} must not be NaN", path=path)
    if math.isinf(number):
        raise ValidationError(f"{path} must be finite, got {'-inf' if number < 0 else 'inf'}", path=path)
    return number


def ensure_positive_int(value: Any, path: str, *, minimum: int = 1, maximum: int | None = None) -> int:
    """Return ``value`` as an int in ``[minimum, maximum]``."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{path} must be an integer, got {type(value).__name__}", path=path)
    if value < minimum:
        raise ValidationError(f"{path} must be >= {minimum}, got {value}", path=path)
    if maximum is not None and value > maximum:
        raise ValidationError(f"{path} must be <= {maximum}, got {value}", path=path)
    return value


def ensure_non_empty_str(value: Any, path: str) -> str:
    """Return ``value`` as a non-empty string (after stripping whitespace)."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{path} must be a non-empty string", path=path)
    return value.strip()


def ensure_choice(value: Any, path: str, choices: Iterable[str]) -> str:
    """Return ``value`` if it is one of ``choices`` (case-insensitive)."""
    text = ensure_non_empty_str(value, path).lower()
    allowed = list(choices)
    if text not in allowed:
        raise ValidationError(f"{path} must be one of: {', '.join(allowed)}; got {text!r}", path=path)
    return text


def ensure_mapping(value: Any, path: str) -> dict:
    """Return ``value`` if it is a dict."""
    if not isinstance(value, dict):
        raise ValidationError(f"{path} must be an object, got {type(value).__name__}", path=path)
    return value


def ensure_list(value: Any, path: str) -> list:
    """Return ``value`` if it is a list."""
    if not isinstance(value, list):
        raise ValidationError(f"{path} must be a list, got {type(value).__name__}", path=path)
    return value


class ErrorCollector:
    """Collect every validation problem before raising once.

    ``validate_schedule``-style code uses this so users see *all* mistakes in
    one run instead of playing whack-a-mole.
    """

    def __init__(self) -> None:
        self.errors: list[ValidationError] = []

    def catch(self, path: str, fn, *args, **kwargs):
        """Run ``fn`` and record any :class:`ValidationError` it raises."""
        try:
            return fn(*args, **kwargs)
        except ValidationError as error:
            self.errors.append(error)
            return None

    @property
    def ok(self) -> bool:
        return not self.errors

    def raise_if_failed(self, summary: str) -> None:
        """Raise a single aggregated error when anything was collected."""
        if self.errors:
            detail = "; ".join(str(error) for error in self.errors)
            raise ValidationError(f"{summary}: {detail}")
