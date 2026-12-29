"""Input sources: read metric samples from a file or stdin.

Format detection prefers an explicit ``--format``, then the file extension,
then ``json`` as the default. All readers enforce UTF-8 and report the file
path in errors so multi-source setups stay debuggable.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Iterable

from .errors import SourceError
from .metrics import SAMPLE_FORMATS, MetricSample, parse_samples
from .validation import ensure_choice

#: Extension -> format mapping used when no explicit format is given.
EXTENSION_FORMATS: dict[str, str] = {
    ".json": "json",
    ".jsonl": "jsonl",
    ".ndjson": "jsonl",
    ".csv": "csv",
}


def detect_format(path: str | Path | None, explicit: str | None = None) -> str:
    """Resolve the input format from ``explicit``, the extension, or ``json``."""
    if explicit is not None:
        return ensure_choice(explicit, "format", SAMPLE_FORMATS)
    if path is not None:
        suffix = Path(path).suffix.lower()
        if suffix in EXTENSION_FORMATS:
            return EXTENSION_FORMATS[suffix]
    return "json"


def read_text(path: str | Path | None) -> tuple[str, str]:
    """Read ``path`` (or stdin when ``None``/``-``); returns ``(text, label)``."""
    if path is None or str(path) == "-":
        try:
            text = sys.stdin.read()
        except (OSError, UnicodeDecodeError) as error:
            raise SourceError(f"cannot read stdin: {error}", path="<stdin>") from None
        return text, "<stdin>"
    file_path = Path(path)
    try:
        return file_path.read_text(encoding="utf-8"), str(file_path)
    except FileNotFoundError:
        raise SourceError(f"input file not found: {file_path}", path=str(file_path)) from None
    except IsADirectoryError:
        raise SourceError(f"input path is a directory: {file_path}", path=str(file_path)) from None
    except UnicodeDecodeError:
        raise SourceError(f"input file is not valid UTF-8: {file_path}", path=str(file_path)) from None
    except OSError as error:
        raise SourceError(f"cannot read {file_path}: {error}", path=str(file_path)) from None


def filter_samples(
    samples: Iterable[MetricSample],
    *,
    since: Any = None,
    until: Any = None,
) -> list[MetricSample]:
    """Keep only samples whose timestamp falls inside ``[since, until]``.

    ``since``/``until`` accept ISO-8601 strings or epoch numbers (the same
    grammar as maintenance windows). Samples without a timestamp are kept
    only when no filter is given. Raises ValidationError when the range is
    empty (``since > until``).
    """
    if since is None and until is None:
        return list(samples)
    from .windows import parse_timestamp

    since_ts = parse_timestamp(since, "--since") if since is not None else None
    until_ts = parse_timestamp(until, "--until") if until is not None else None
    if since_ts is not None and until_ts is not None and since_ts > until_ts:
        from .errors import ValidationError as _VE

        raise _VE(
            f"--since ({since_ts:g}) must be <= --until ({until_ts:g})", path="--since"
        )
    kept: list[MetricSample] = []
    for sample in samples:
        if sample.timestamp is None:
            if since_ts is None and until_ts is None:
                kept.append(sample)
            continue
        if since_ts is not None and sample.timestamp < since_ts:
            continue
        if until_ts is not None and sample.timestamp > until_ts:
            continue
        kept.append(sample)
    return kept


def load_samples(
    path: str | Path | None = None,
    *,
    fmt: str | None = None,
    default_metric: str | None = None,
    metric_field: str | None = None,
    value_field: str | None = None,
    time_field: str | None = None,
) -> tuple[list[MetricSample], str]:
    """Load and parse samples; returns ``(samples, source_label)``.

    ``path`` of ``None`` or ``"-"`` reads stdin.
    """
    resolved = detect_format(path, fmt)
    text, label = read_text(path)
    if not text.strip():
        raise SourceError("input is empty", path=label)
    try:
        samples = parse_samples(
            text,
            resolved,
            default_metric=default_metric,
            metric_field=metric_field,
            value_field=value_field,
            time_field=time_field,
        )
    except SourceError as error:
        # Keep the file path visible next to the line number.
        if error.path is None:
            error.path = label
        raise
    return samples, label
