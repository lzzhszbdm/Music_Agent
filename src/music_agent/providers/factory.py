from __future__ import annotations

from urllib.parse import urlparse

from music_agent.config import Settings
from music_agent.providers.base import LLMProvider, MusicProvider
from music_agent.providers.mock_provider import MockLLMProvider, MockMusicProvider
from music_agent.providers.openai_provider import OpenAIResponsesProvider
from music_agent.providers.suno_api_io_provider import SunoApiIoProvider
from music_agent.providers.suno_provider import SunoAPIProvider


def build_providers(settings: Settings) -> tuple[LLMProvider, MusicProvider]:
    if settings.use_mocks or not settings.has_openai:
        llm_provider: LLMProvider = MockLLMProvider()
    else:
        llm_provider = OpenAIResponsesProvider(
            api_key=settings.openai_api_key or "",
            model=settings.openai_model,
            base_url=settings.openai_base_url,
            api_style=settings.openai_api_style,
        )

    if settings.use_mocks or not settings.has_suno:
        music_provider: MusicProvider = MockMusicProvider()
    else:
        hostname = urlparse(settings.suno_base_url).netloc.lower()
        if "suno-api.io" in hostname:
            music_provider = SunoApiIoProvider(
                api_key=settings.suno_api_key or "",
                base_url=settings.suno_base_url,
                model=settings.suno_model,
                poll_interval_seconds=settings.suno_poll_interval_seconds,
                max_wait_seconds=settings.suno_max_wait_seconds,
            )
        else:
            music_provider = SunoAPIProvider(
                api_key=settings.suno_api_key or "",
                base_url=settings.suno_base_url,
                model=settings.suno_model,
                poll_interval_seconds=settings.suno_poll_interval_seconds,
                max_wait_seconds=settings.suno_max_wait_seconds,
            )

    return llm_provider, music_provider
