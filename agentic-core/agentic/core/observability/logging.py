"""Structured JSON logging with trace, tenant and actor correlation.

Message bodies must never contain prompts, documents or secrets; callers log
identifiers and sizes only (PRD-013 redaction requirement).
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone

from agentic.core.observability.context import current_actor, current_tenant, current_trace_id


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "trace_id": current_trace_id() or None,
            "tenant_id": current_tenant() or None,
            "actor_id": current_actor() or None,
        }
        if record.exc_info:
            payload["exc_type"] = record.exc_info[0].__name__ if record.exc_info[0] else None
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    logging.getLogger("uvicorn.access").disabled = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
