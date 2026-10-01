"""Structured JSON logging with safe defaults.

Rules (docs/ARCHITECTURE.md section 10, AGENTS.md section 10):
- Log identifiers, counts, and durations, never medical content.
- Exceptions are logged as class name plus stack frames, **without the exception message**, because
  messages (for example from database drivers) can contain data values.
"""

import json
import logging
import sys
import traceback
from datetime import UTC, datetime
from typing import Any

from medatlas.platform.request_context import current_request_id

_RESERVED = {"fields"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = current_request_id()
        if request_id:
            entry["request_id"] = request_id
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            entry.update({key: value for key, value in fields.items() if key not in entry})
        if record.exc_info and record.exc_info[0] is not None:
            exc_type, _, exc_tb = record.exc_info
            entry["exception"] = {
                "type": f"{exc_type.__module__}.{exc_type.__qualname__}",
                "frames": [
                    f"{frame.filename}:{frame.lineno} in {frame.name}"
                    for frame in traceback.extract_tb(exc_tb)
                ],
            }
        return json.dumps(entry, default=str)


_HANDLER_MARK = "_medatlas_handler"


def configure_logging(level: str) -> None:
    """Send all logs, including uvicorn's, through one JSON handler on stderr.

    Safe to call repeatedly: it replaces only the handler it installed before.
    """
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    setattr(handler, _HANDLER_MARK, True)
    root = logging.getLogger()
    root.handlers[:] = [h for h in root.handlers if not getattr(h, _HANDLER_MARK, False)]
    root.addHandler(handler)
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers[:] = []
        uvicorn_logger.propagate = True
    # The access log is written by RequestContextMiddleware (no query strings), not by uvicorn.
    logging.getLogger("uvicorn.access").disabled = True
