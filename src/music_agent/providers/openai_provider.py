from __future__ import annotations

import json
from typing import Any

import httpx

from music_agent.providers.base import LLMProvider, T


class OpenAIResponsesProvider(LLMProvider):
    def __init__(self, *, api_key: str, model: str, base_url: str, api_style: str = "auto") -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._api_style = api_style.lower()

    def generate_structured(self, *, system_prompt: str, user_prompt: str, schema: type[T]) -> T:
        schema_json = schema.model_json_schema()
        instructions = (
            f"{system_prompt.strip()}\n\n"
            "Return strictly valid JSON matching the provided schema.\n"
            "Do not wrap the JSON in markdown fences.\n"
            f"JSON schema:\n{json.dumps(schema_json, ensure_ascii=False)}"
        )

        text: str
        if self._api_style == "chat_completions":
            text = self._generate_with_chat_completions(instructions=instructions, user_prompt=user_prompt)
        elif self._api_style == "responses":
            text = self._generate_with_responses(instructions=instructions, user_prompt=user_prompt)
        else:
            try:
                text = self._generate_with_responses(instructions=instructions, user_prompt=user_prompt)
            except (httpx.HTTPStatusError, ValueError):
                text = self._generate_with_chat_completions(instructions=instructions, user_prompt=user_prompt)

        parsed = json.loads(self._normalize_json_text(text))
        return schema.model_validate(parsed)

    def _generate_with_responses(self, *, instructions: str, user_prompt: str) -> str:
        payload = {
            "model": self._model,
            "input": [
                {
                    "role": "system",
                    "content": [{"type": "input_text", "text": instructions}],
                },
                {
                    "role": "user",
                    "content": [{"type": "input_text", "text": user_prompt}],
                },
            ],
        }
        response = self._request_json("POST", "/responses", json=payload)
        return self._extract_responses_text(response)

    def _generate_with_chat_completions(self, *, instructions: str, user_prompt: str) -> str:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": user_prompt},
            ],
        }
        response = self._request_json("POST", "/chat/completions", json=payload)
        return self._extract_chat_completions_text(response)

    def _request_json(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        with httpx.Client(base_url=self._base_url, timeout=60.0) as client:
            response = client.request(
                method,
                path,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                **kwargs,
            )
            response.raise_for_status()
            return response.json()

    def _extract_responses_text(self, payload: dict[str, Any]) -> str:
        output_text = payload.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            return output_text

        for item in payload.get("output", []):
            if item.get("type") != "message":
                continue
            for content_item in item.get("content", []):
                if content_item.get("type") in {"output_text", "text"} and content_item.get("text"):
                    return str(content_item["text"])

        raise ValueError("OpenAI response did not include text output.")

    def _extract_chat_completions_text(self, payload: dict[str, Any]) -> str:
        choices = payload.get("choices", [])
        if not choices:
            raise ValueError("Chat completions response did not include choices.")

        message = choices[0].get("message", {})
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content

        if isinstance(content, list):
            text_parts: list[str] = []
            for item in content:
                if isinstance(item, dict) and item.get("type") in {"text", "output_text"} and item.get("text"):
                    text_parts.append(str(item["text"]))
            if text_parts:
                return "\n".join(text_parts)

        raise ValueError("Chat completions response did not include text content.")

    def _normalize_json_text(self, text: str) -> str:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.removeprefix("```json").removeprefix("```JSON").removeprefix("```").strip()
            if cleaned.endswith("```"):
                cleaned = cleaned[:-3].strip()
        return cleaned
