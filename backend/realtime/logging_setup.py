"""Keeps secrets out of logs.

WebSocket tokens travel in the query string (?token=...), and the server's access log
prints the full path. This filter replaces token values with *** before writing.
"""

import logging
import re

_TOKEN_IN_QUERY = re.compile(r"((?:token|team_token|screen_token|ticket)=)[^&\s\"']+")


def redact(text: str) -> str:
    return _TOKEN_IN_QUERY.sub(r"\1***", text)


class RedactTokensFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.args:
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        return True


def install_log_redaction() -> None:
    redaction = RedactTokensFilter()
    for name in ("uvicorn.access", "uvicorn.error", "uvicorn", "django.request", "django.channels"):
        logger = logging.getLogger(name)
        if not any(isinstance(f, RedactTokensFilter) for f in logger.filters):
            logger.addFilter(redaction)
