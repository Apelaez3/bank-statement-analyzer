import logging
import re
from collections.abc import Mapping
from typing import Any

SENSITIVE_PATTERNS = (
    re.compile(r"(\b(?:account|card|routing)[-_ ]?(?:number|no)?\b\s*[:=]\s*)(\S+)", re.I),
    re.compile(r"(\b(?:password|secret|token|api[-_ ]?key)\b\s*[:=]\s*)(\S+)", re.I),
)


def redact_sensitive(value: object) -> str:
    text = str(value)
    for pattern in SENSITIVE_PATTERNS:
        text = pattern.sub(r"\1[REDACTED]", text)
    return text


def redact_log_arg(value: object) -> object:
    return redact_sensitive(value) if isinstance(value, str) else value


class RedactingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        record.msg = redact_sensitive(record.msg)
        if record.args:
            if isinstance(record.args, Mapping):
                record.args = {key: redact_log_arg(value) for key, value in record.args.items()}
            else:
                record.args = tuple(redact_log_arg(value) for value in record.args)
        return super().format(record)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(RedactingFormatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(level.upper())


def log_extra(**values: Any) -> dict[str, str]:
    return {key: redact_sensitive(value) for key, value in values.items()}
