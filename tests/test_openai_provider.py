import json

import httpx
import pytest

from music_agent.models import SongSpec
from music_agent.providers.openai_provider import OpenAIResponsesProvider


def test_chat_completions_fallback_after_responses_error(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = OpenAIResponsesProvider(
        api_key="test-key",
        model="test-model",
        base_url="https://example.test/v1",
        api_style="auto",
    )

    responses_error = httpx.HTTPStatusError(
        "bad request",
        request=httpx.Request("POST", "https://example.test/v1/responses"),
        response=httpx.Response(400, request=httpx.Request("POST", "https://example.test/v1/responses")),
    )

    def fake_request_json(method: str, path: str, **kwargs):
        if path == "/responses":
            raise responses_error
        if path == "/chat/completions":
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "language": "zh-CN",
                                    "genre": "Pop",
                                    "mood": ["hopeful"],
                                    "tempo_bpm": 100,
                                    "key": "C Major",
                                    "instruments": ["piano"],
                                    "vocal_style": "female pop vocal",
                                    "song_structure": ["verse", "chorus", "verse", "chorus", "bridge", "chorus"],
                                    "target_duration_seconds": 150,
                                    "references": [],
                                    "negative_tags": [],
                                }
                            )
                        }
                    }
                ]
            }
        raise AssertionError(f"Unexpected path: {path}")

    monkeypatch.setattr(provider, "_request_json", fake_request_json)

    result = provider.generate_structured(
        system_prompt="Return JSON",
        user_prompt="Write a song spec",
        schema=SongSpec,
    )

    assert result.genre == "Pop"


def test_normalize_json_text_strips_code_fences() -> None:
    provider = OpenAIResponsesProvider(
        api_key="test-key",
        model="test-model",
        base_url="https://example.test/v1",
        api_style="chat_completions",
    )

    cleaned = provider._normalize_json_text("```json\n{\"ok\": true}\n```")
    assert cleaned == "{\"ok\": true}"
