"""Structured JSON logs and request correlation for the API and worker.

Logged fields are bounded and non-sensitive by construction: request identifier,
method, matched route template (never the raw path or query string), status,
duration and release. Bodies, cookies, headers, questions and source text are
never passed to the logger.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import time
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .settings import Settings

REQUEST_ID: ContextVar[str | None] = ContextVar("vc_request_id", default=None)
# Protocol constants: header name and the accepted shape of a caller-supplied identifier.
REQUEST_ID_HEADER = "x-request-id"
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{8,64}$")
LOGGER_NAME = "vericommerce"


class JsonFormatter(logging.Formatter):
    def __init__(self, release: str, component: str) -> None:
        super().__init__()
        self.release = release
        self.component = component

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "component": self.component,
            "release": self.release,
            "event": record.getMessage(),
        }
        request_id = REQUEST_ID.get()
        if request_id:
            entry["request_id"] = request_id
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            entry.update({key: value for key, value in fields.items() if key not in entry})
        return json.dumps(entry, separators=(",", ":"), default=str)


class StdoutHandler(logging.Handler):
    """Writes to the current sys.stdout, so container capture and test capture both see lines."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            sys.stdout.write(self.format(record) + "\n")
            sys.stdout.flush()
        except Exception:
            self.handleError(record)


def configure_logging(settings: Settings, component: str) -> logging.Logger:
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(settings.log_level)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
    handler = StdoutHandler()
    handler.setFormatter(JsonFormatter(settings.release_id, component))
    logger.addHandler(handler)
    return logger


def log(level: int, event: str, **fields: Any) -> None:
    logging.getLogger(LOGGER_NAME).log(level, event, extra={"fields": fields})


def accepted_request_id(value: str | None) -> str:
    if value and REQUEST_ID_PATTERN.fullmatch(value):
        return value
    return uuid.uuid4().hex


class RequestContext:
    """Outermost middleware: correlation identifier and one access line per API request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        supplied = None
        for key, value in scope.get("headers", []):
            if key.decode("latin-1").lower() == REQUEST_ID_HEADER:
                supplied = value.decode("latin-1")
                break
        request_id = accepted_request_id(supplied)
        token = REQUEST_ID.set(request_id)
        started = time.perf_counter()
        status = 500

        async def tagged(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
                headers = [
                    (key, value)
                    for key, value in message.get("headers", [])
                    if key.lower() != REQUEST_ID_HEADER.encode()
                ]
                headers.append((REQUEST_ID_HEADER.encode(), request_id.encode()))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, tagged)
        finally:
            path = scope.get("path", "")
            if path.startswith("/api/"):
                route = scope.get("route")
                template = getattr(route, "path", None) or "unmatched"
                log(
                    logging.INFO if status < 500 else logging.ERROR,
                    "http.request",
                    method=scope.get("method"),
                    route=template,
                    status=status,
                    duration_ms=round((time.perf_counter() - started) * 1000, 1),
                )
            REQUEST_ID.reset(token)
