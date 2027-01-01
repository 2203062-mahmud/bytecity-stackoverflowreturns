"""Keeps phone numbers out of the logs, whoever writes the line."""

import logging

from app.phones import mask_phones

# Uvicorn has its own handlers, and writes the traceback of a failed request to them.
LOGGERS = (None, "uvicorn", "uvicorn.error", "uvicorn.access")


class PrivateFormatter(logging.Formatter):
    """Masks the finished text. Tracebacks are added last, so a log filter would miss them."""

    def __init__(self, inner: logging.Formatter) -> None:
        super().__init__()
        self._inner = inner

    def format(self, record: logging.LogRecord) -> str:
        return mask_phones(self._inner.format(record))


def set_up_logs() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    for name in LOGGERS:
        for handler in logging.getLogger(name).handlers:
            if not isinstance(handler.formatter, PrivateFormatter):
                handler.setFormatter(PrivateFormatter(handler.formatter or logging.Formatter()))
