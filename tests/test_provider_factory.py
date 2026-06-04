from __future__ import annotations

import pytest

from music_agent.config import Settings
from music_agent.providers.factory import build_providers
from music_agent.providers.mock_provider import MockLLMProvider, MockMusicProvider
from music_agent.providers.suno_api_io_provider import SunoApiIoProvider


def test_build_providers_supports_mock_mode() -> None:
    llm, music = build_providers(Settings(MUSIC_AGENT_USE_MOCKS=True))

    assert isinstance(llm, MockLLMProvider)
    assert isinstance(music, MockMusicProvider)


def test_build_providers_accepts_suno_api_io() -> None:
    llm, music = build_providers(
        Settings(
            MUSIC_AGENT_USE_MOCKS=False,
            OPENAI_API_KEY="test-openai",
            SUNO_API_KEY="test-suno",
            SUNO_BASE_URL="https://www.suno-api.io",
        )
    )

    assert isinstance(music, SunoApiIoProvider)
    assert llm is not None


def test_build_providers_rejects_callback_style_provider_in_v1() -> None:
    with pytest.raises(ValueError, match="only supports the suno-api.io polling provider"):
        build_providers(
            Settings(
                MUSIC_AGENT_USE_MOCKS=False,
                OPENAI_API_KEY="test-openai",
                SUNO_API_KEY="test-suno",
                SUNO_BASE_URL="https://api.example.com",
            )
        )
