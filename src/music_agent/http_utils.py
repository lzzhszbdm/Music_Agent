from __future__ import annotations

import time
from typing import Any

import httpx

from music_agent.errors import UpstreamServiceError

RETRYABLE_STATUS_CODES = {429, 502, 503, 504}


def request_json_with_retry(
    *,
    provider: str,
    base_url: str,
    method: str,
    path: str,
    headers: dict[str, str],
    timeout: float = 60.0,
    max_attempts: int = 3,
    backoff_seconds: float = 0.5,
    **kwargs: Any,
) -> Any:
    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            with httpx.Client(base_url=base_url, timeout=timeout) as client:
                response = client.request(method, path, headers=headers, **kwargs)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPStatusError as exc:
            last_error = exc
            status_code = exc.response.status_code
            if attempt < max_attempts and status_code in RETRYABLE_STATUS_CODES:
                time.sleep(backoff_seconds * attempt)
                continue
            raise UpstreamServiceError(
                _friendly_error_message(provider, status_code=status_code),
                provider=provider,
                status_code=status_code,
                retryable=status_code in RETRYABLE_STATUS_CODES,
            ) from exc
        except httpx.HTTPError as exc:
            last_error = exc
            if attempt < max_attempts:
                time.sleep(backoff_seconds * attempt)
                continue
            raise UpstreamServiceError(
                _friendly_error_message(provider),
                provider=provider,
                retryable=True,
            ) from exc

    raise UpstreamServiceError(
        _friendly_error_message(provider),
        provider=provider,
        retryable=True,
    ) from last_error


def _friendly_error_message(provider: str, *, status_code: int | None = None) -> str:
    base = f"{provider} upstream is temporarily unavailable. Please retry in a moment."
    if status_code == 429:
        return f"{provider} upstream is rate limiting requests right now. Please retry shortly."
    if status_code in {502, 503, 504}:
        return base
    if status_code is None:
        return base
    return f"{provider} upstream returned an unexpected error ({status_code}). Please retry later."
