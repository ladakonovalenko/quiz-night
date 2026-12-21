"""Keeps secrets out of logs.

WebSocket tokens travel in the query string (?token=...), and uvicorn's access log
prints the full path. This filter replaces token values with *** before writing.
"""

import logging
import re

_TOKEN_IN_QUERY = re.compile(r"((?:token|team_token|screen_token)=)[^&\s\"']+")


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
    for name in ("uvicorn.access", "uvicorn.error", "uvicorn"):
        logger = logging.getLogger(name)
        if not any(isinstance(f, RedactTokensFilter) for f in logger.filters):
            logger.addFilter(redaction)


APP_LOG_FORMAT = "%(levelname)s:     %(name)s: %(message)s"  # looks like uvicorn's lines


def configure_app_logging(level: int = logging.INFO) -> None:
    """Makes the app's own logs (logger "app.*") visible.

    uvicorn configures only its own loggers; the root logger stays at WARNING without a
    handler, so every `logger.info` of the app was silently dropped in production.
    Safe to call many times (tests build many apps): the handler is added once.
    """
    logger = logging.getLogger("app")
    logger.setLevel(level)
    if not any(getattr(h, "quiz_app_handler", False) for h in logger.handlers):
        handler = logging.StreamHandler()
        handler.quiz_app_handler = True  # type: ignore[attr-defined]
        handler.setFormatter(logging.Formatter(APP_LOG_FORMAT))
        handler.addFilter(RedactTokensFilter())
        logger.addHandler(handler)
