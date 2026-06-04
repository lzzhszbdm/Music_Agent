from __future__ import annotations

import json
import logging
import time
from typing import Any
from uuid import uuid4

from fastapi import Request
from fastapi.responses import Response

LOGGER_NAME = "music_agent"


def configure_logging() -> logging.Logger:
    logger = logging.getLogger(LOGGER_NAME)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


def new_request_id() -> str:
    return str(uuid4())


def log_json(event: str, **fields: Any) -> None:
    logger = configure_logging()
    payload = {"event": event, **fields}
    logger.info(json.dumps(payload, ensure_ascii=True, default=str))


def request_started_at() -> float:
    return time.perf_counter()


def build_request_log(
    request: Request,
    response: Response | None,
    *,
    started_at: float,
    error: Exception | None = None,
) -> dict[str, Any]:
    duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
    return {
        "request_id": getattr(request.state, "request_id", None),
        "method": request.method,
        "path": request.url.path,
        "status_code": response.status_code if response else 500,
        "duration_ms": duration_ms,
        "user_id": getattr(request.state, "user_id", None),
        "project_id": getattr(request.state, "project_id", None),
        "provider": getattr(request.state, "provider", None),
        "task_id": getattr(request.state, "task_id", None),
        "client_ip": request.client.host if request.client else None,
        "error": str(error) if error else None,
    }
