from __future__ import annotations

import time
from typing import Any

import httpx

from music_agent.models import ArrangementPlan, RenderArtifact, RenderResult, RenderStatus, SongMode
from music_agent.providers.base import MusicProvider


TERMINAL_STATUSES = {"completed", "failed"}
UPSTREAM_BUSY_MESSAGE = (
    "Suno upstream is temporarily unavailable while checking the task status. "
    "Your render request may still be processing, so please retry in a moment."
)


class SunoApiIoProvider(MusicProvider):
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        poll_interval_seconds: int,
        max_wait_seconds: int,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._poll_interval_seconds = poll_interval_seconds
        self._max_wait_seconds = max_wait_seconds

    def render(
        self,
        *,
        arrangement: ArrangementPlan,
        lyrics_text: str | None,
        mode: SongMode,
        callback_url: str | None,
        wait_for_completion: bool,
    ) -> RenderResult:
        use_custom = mode != SongMode.instrumental and bool(lyrics_text)
        path = "/api/music/create/custom" if use_custom else "/api/music/create"

        if use_custom:
            payload: dict[str, Any] = {
                "lyrics": lyrics_text,
                "style_tags": self._style_tags(arrangement),
                "song_title": arrangement.title,
                "model": self._model,
                "instrumental": False,
                "wait_completion": wait_for_completion,
            }
        else:
            payload = {
                "description": arrangement.prompt,
                "model": self._model,
                "instrumental": mode == SongMode.instrumental,
                "wait_completion": wait_for_completion,
            }

        response = self._request_json("POST", path, json=payload)
        return self._to_render_result(response)

    def get_render_status(self, task_id: str) -> RenderResult:
        try:
            payload = self._request_json(
                "POST",
                "/api/music/query",
                json={"song_ids": [task_id], "model": self._model},
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in {502, 503, 504}:
                return self._transient_status_result(task_id, exc)
            raise
        except httpx.HTTPError as exc:
            return self._transient_status_result(task_id, exc)
        return self._to_render_result(payload)

    def replace_section(
        self,
        *,
        task_id: str,
        audio_id: str,
        arrangement: ArrangementPlan,
        infill_start_seconds: float,
        infill_end_seconds: float,
        callback_url: str | None,
    ) -> RenderResult:
        raise ValueError(
            "The configured suno-api.io upstream does not expose a documented replace-section API. "
            "Use /extend or /revise + /compose instead."
        )

    def extend_track(
        self,
        *,
        audio_id: str,
        arrangement: ArrangementPlan,
        continue_at_seconds: float,
        callback_url: str | None,
        wait_for_completion: bool,
    ) -> RenderResult:
        payload = {
            "song_id": audio_id,
            "description": arrangement.prompt,
            "model": self._model,
            "start_time": int(round(continue_at_seconds)),
        }
        response = self._request_json("POST", "/api/music/extend", json=payload)
        result = self._to_render_result(response)
        if wait_for_completion and result.task_id:
            return self._wait_for_status(result.task_id)
        return result

    def _wait_for_status(self, task_id: str) -> RenderResult:
        deadline = time.time() + self._max_wait_seconds
        latest = self.get_render_status(task_id)
        while latest.raw_response.get("_status_text") not in TERMINAL_STATUSES and time.time() < deadline:
            time.sleep(self._poll_interval_seconds)
            latest = self.get_render_status(task_id)
        return latest

    def _to_render_result(self, payload: Any) -> RenderResult:
        if not isinstance(payload, list):
            message = payload.get("message", "Unexpected response from suno-api.io.") if isinstance(payload, dict) else "Unexpected response from suno-api.io."
            raise ValueError(message)

        artifacts: list[RenderArtifact] = []
        statuses: list[str] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            status_text = str(item.get("status", "pending")).lower()
            statuses.append(status_text)
            artifacts.append(
                RenderArtifact(
                    audio_id=str(item.get("song_id", "")),
                    title=str(item.get("song_title", "")),
                    audio_url=item.get("audio_url"),
                    image_url=item.get("cover_url"),
                    duration_seconds=item.get("duration"),
                    prompt=item.get("prompt") or item.get("description"),
                    tags=item.get("style_tags"),
                )
            )

        primary_status = self._map_status(statuses)
        task_id = artifacts[0].audio_id if artifacts else ""
        raw_response = {"items": payload, "_status_text": statuses[0] if statuses else "pending"}
        return RenderResult(
            task_id=task_id,
            status=primary_status,
            provider="suno-api-io",
            artifacts=artifacts,
            raw_response=raw_response,
        )

    @staticmethod
    def _style_tags(arrangement: ArrangementPlan) -> str:
        if arrangement.tags:
            return ", ".join(arrangement.tags)
        return arrangement.style

    @staticmethod
    def _map_status(statuses: list[str]) -> RenderStatus:
        if not statuses:
            return RenderStatus.pending
        if all(status == "completed" for status in statuses):
            return RenderStatus.success
        if any(status == "failed" for status in statuses):
            return RenderStatus.failed
        return RenderStatus.pending

    def _request_json(self, method: str, path: str, **kwargs: Any) -> Any:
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

    def _transient_status_result(self, task_id: str, exc: Exception) -> RenderResult:
        return RenderResult(
            task_id=task_id,
            status=RenderStatus.pending,
            provider="suno-api-io",
            artifacts=[],
            raw_response={
                "_status_text": "upstream_unavailable",
                "_recoverable": True,
                "message": UPSTREAM_BUSY_MESSAGE,
                "error": str(exc),
            },
        )
