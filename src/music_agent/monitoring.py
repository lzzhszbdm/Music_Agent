from __future__ import annotations

from music_agent.config import Settings
from music_agent.logging_utils import log_json


def initialize_monitoring(settings: Settings) -> None:
    if not settings.sentry_dsn:
        return

    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
    except ImportError:
        log_json(
            "monitoring.sentry_missing",
            detail="SENTRY_DSN is configured but sentry-sdk is not installed.",
        )
        return

    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        integrations=[FastApiIntegration()],
        environment=settings.environment,
    )
