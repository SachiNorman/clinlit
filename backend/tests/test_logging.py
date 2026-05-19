import json

import structlog

from app.core.logging import configure_logging


def test_logging_emits_json(capsys):
    configure_logging(level="INFO")
    log = structlog.get_logger("test")
    log.info("hello", user_id="u-1")

    captured = capsys.readouterr()
    line = captured.out.strip().splitlines()[-1]
    payload = json.loads(line)

    assert payload["event"] == "hello"
    assert payload["user_id"] == "u-1"
    assert payload["level"] == "info"
    assert "timestamp" in payload


def test_logging_respects_level(capsys):
    configure_logging(level="WARNING")
    log = structlog.get_logger("test")
    log.info("ignored")
    log.warning("kept")

    captured = capsys.readouterr().out
    assert "ignored" not in captured
    assert "kept" in captured
