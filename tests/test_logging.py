"""Logging setup: levels, JSON formatter, handler replacement."""

import io
import json
import logging

import pytest

from src.errors import ValidationError
from src.logging_setup import JsonFormatter, get_logger, resolve_level, setup_logging


class TestResolveLevel:
    @pytest.mark.parametrize("name,expected", [("debug", 10), ("info", 20), ("warning", 30), ("error", 40)])
    def test_names(self, name, expected):
        assert resolve_level(name) == expected

    def test_case_insensitive(self):
        assert resolve_level(" DEBUG ") == 10

    def test_invalid_level(self):
        with pytest.raises(ValidationError, match="debug, info"):
            resolve_level("verbose")


class TestSetupLogging:
    def test_writes_to_captured_stream(self):
        stream = io.StringIO()
        logger = setup_logging("info", stream=stream)
        logger.info("hello %s", "world")
        assert "hello world" in stream.getvalue()

    def test_level_filters_debug(self):
        stream = io.StringIO()
        logger = setup_logging("warning", stream=stream)
        logger.debug("invisible")
        logger.warning("visible")
        assert "invisible" not in stream.getvalue()
        assert "visible" in stream.getvalue()

    def test_handlers_are_replaced_not_stacked(self):
        stream = io.StringIO()
        setup_logging("info", stream=stream)
        logger = setup_logging("info", stream=stream)
        logger.info("once")
        assert stream.getvalue().count("once") == 1

    def test_json_logs_are_parseable(self):
        stream = io.StringIO()
        logger = setup_logging("info", json_logs=True, stream=stream)
        logger.info("cpu high", extra={"context": {"metric": "cpu", "value": 95}})
        payload = json.loads(stream.getvalue().strip())
        assert payload["msg"] == "cpu high"
        assert payload["level"] == "info"
        assert payload["metric"] == "cpu"
        assert "time" in payload

    def test_file_handler_writes(self, tmp_path):
        log_file = tmp_path / "logs" / "pulse.log"
        logger = setup_logging("info", file=log_file, stream=io.StringIO())
        logger.info("to file")
        for handler in logger.handlers:
            handler.flush()
        assert "to file" in log_file.read_text(encoding="utf-8")

    def test_invalid_file_path_raises(self, tmp_path):
        target = tmp_path / "adir"
        target.mkdir()
        # Opening a directory as a log file must fail with a clear error.
        with pytest.raises(ValidationError, match="log file"):
            setup_logging("info", file=target)

    def test_json_formatter_handles_exceptions(self):
        formatter = JsonFormatter()
        record = logging.LogRecord(
            "pulse", logging.ERROR, __file__, 1, "boom", None, None
        )
        try:
            raise ValueError("kaboom")
        except ValueError:
            import sys

            record.exc_info = sys.exc_info()
        payload = json.loads(formatter.format(record))
        assert payload["exception"] == "ValueError"
        assert payload["level"] == "error"

    def test_get_logger_returns_shared_logger(self):
        assert get_logger() is get_logger()
        assert get_logger().name == "pulse"
