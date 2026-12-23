import json
import logging
import sys

import pytest

from app.logging import JsonFormatter, redact


@pytest.mark.parametrize(
    "secret",
    [
        "9876543210",
        "+919876543210",
        "+91 98765 43210",
        "+91-9876543210",
        "09876543210",
        "asha@example.com",
        "Bearer abc.def",
        "sk-ant-abcdefgh123",
    ],
)
def test_sensitive_values_are_redacted(secret):
    assert secret not in redact(f"value {secret} end")
    assert redact(f"value {secret} end").endswith(" end")


@pytest.mark.parametrize("text", ["560001", "2026-12-23", "status 200", "AWB1234567890123"])
def test_ordinary_values_are_kept(text):
    assert redact(text) == text


def test_exception_text_is_not_logged():
    try:
        raise ValueError("customer lives at 12 MG Road")
    except ValueError:
        record = logging.LogRecord("t", logging.ERROR, "f", 1, "Failed", None, sys.exc_info())
    output = JsonFormatter().format(record)
    assert "MG Road" not in output
    assert json.loads(output)["error_type"] == "ValueError"
