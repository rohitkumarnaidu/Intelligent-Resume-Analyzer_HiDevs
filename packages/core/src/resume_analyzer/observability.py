"""Correlation-ID propagation for logs across CLI, web, and API entry points."""

import logging
from contextvars import ContextVar, Token

_correlation_id: ContextVar[str] = ContextVar("correlation_id", default="-")


def set_correlation_id(value: str) -> Token:
    """Bind a correlation ID to the current context; returns a reset token."""
    return _correlation_id.set(value or "-")


def reset_correlation_id(token: Token) -> None:
    """Restore the previous correlation ID."""
    _correlation_id.reset(token)


def get_correlation_id() -> str:
    """Return the correlation ID bound to the current context ('-' if none)."""
    return _correlation_id.get()


class CorrelationIdFilter(logging.Filter):
    """Injects the current correlation ID onto every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = get_correlation_id()
        return True
