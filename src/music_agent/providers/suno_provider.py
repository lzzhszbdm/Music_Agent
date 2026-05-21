from __future__ import annotations

import time
from typing import Any

import httpx

from music_agent.models import ArrangementPlan, RenderArtifact, RenderResult, RenderStatus, SongMode
from music_agent.providers.base import MusicProvider


TERMINAL_STATUSES = {"SUCCESS", "CREATE_TASK_FAILED", "GENERATE_AUDIO_FAILED", "CALLBACK_EXCEPTION", "SENSITIVE_WORD_ERROR"}


class SunoAPIProvider(MusicProvider):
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
        if not callback_url:
            raise ValueError("Suno rendering requires a callback URL. Set SUNO_CALLBACK_URL or provide one per request.")

        payload: dict[str, Any] = {
            "customMode": True,
            "instrumental": mode == SongMode.instrumental,
            "model": self._model,
            "callBackUrl": callback_url,
            "style": arrangement.style,
            "title": arrangement.title,
            "negativeTags": arrangement.negative_tags,
            "styleWeight": arrangement.style_weight,
            "weirdnessConstraint": arrangement.weirdness_constraint,
            "audioWeight": arrangement.audio_weight,
        }
        if arrangement.vocal_gender:
            payload["vocalGender"] = arrangement.vocal_gender
        if mode != SongMode.instrumental:
            payload["prompt"] = arrangement.prompt

        created = self._request_json("POST", "/generate", json=payload)
        task_id = created["data"]["taskId"]
        if not wait_for_completion:
            return RenderResult(
                task_id=task_id,
                status=RenderStatus.pending,
                raw_response=created,
            )
        return self._wait_for_status(task_id)

    def get_render_status(self, task_id: str) -> RenderResult:
        payload = self._request_json("GET", "/generate/record-info", params={"taskId": task_id})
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
        if not callback_url:
            raise ValueError("Suno replace-section requires a callback URL.")

        payload = {
            "taskId": task_id,
            "audioId": audio_id,
            "prompt": arrangement.prompt,
            "tags": ", ".join(arrangement.tags) or arrangement.style,
            "title": arrangement.title,
            "negativeTags": arrangement.negative_tags,
            "infillStartS": round(infill_start_seconds, 2),
            "infillEndS": round(infill_end_seconds, 2),
            "callBackUrl": callback_url,
        }
        created = self._request_json("POST", "/generate/replace-section", json=payload)
        return RenderResult(task_id=created["data"]["taskId"], status=RenderStatus.pending, raw_response=created)

    def extend_track(
        self,
        *,
        audio_id: str,
        arrangement: ArrangementPlan,
        continue_at_seconds: float,
        callback_url: str | None,
        wait_for_completion: bool,
    ) -> RenderResult:
        if not callback_url:
            raise ValueError("Suno extend-track requires a callback URL.")

        payload = {
            "defaultParamFlag": True,
            "audioId": audio_id,
            "model": self._model,
            "callBackUrl": callback_url,
            "prompt": arrangement.prompt,
            "style": arrangement.style,
            "title": arrangement.title,
            "continueAt": round(continue_at_seconds, 2),
            "negativeTags": arrangement.negative_tags,
            "styleWeight": arrangement.style_weight,
            "weirdnessConstraint": arrangement.weirdness_constraint,
            "audioWeight": arrangement.audio_weight,
        }
        if arrangement.vocal_gender:
            payload["vocalGender"] = arrangement.vocal_gender

        created = self._request_json("POST", "/generate/extend", json=payload)
        task_id = created["data"]["taskId"]
        if not wait_for_completion:
            return RenderResult(task_id=task_id, status=RenderStatus.pending, raw_response=created)
        return self._wait_for_status(task_id)

    def _wait_for_status(self, task_id: str) -> RenderResult:
        deadline = time.time() + self._max_wait_seconds
        latest = self.get_render_status(task_id)
        while latest.status.value not in TERMINAL_STATUSES and time.time() < deadline:
            time.sleep(self._poll_interval_seconds)
            latest = self.get_render_status(task_id)
        return latest

    def _to_render_result(self, payload: dict[str, Any]) -> RenderResult:
        data = payload.get("data", {})
        status_text = data.get("status", "PENDING")
        status = RenderStatus.success if status_text == "SUCCESS" else (
            RenderStatus.first_success if status_text == "FIRST_SUCCESS" else (
                RenderStatus.text_success if status_text == "TEXT_SUCCESS" else (
                    RenderStatus.pending if status_text == "PENDING" else RenderStatus.failed
                )
            )
        )

        artifacts: list[RenderArtifact] = []
        for item in data.get("response", {}).get("sunoData", []):
            artifacts.append(
                RenderArtifact(
                    audio_id=str(item.get("id", "")),
                    title=str(item.get("title", "")),
                    audio_url=item.get("audioUrl"),
                    stream_url=item.get("streamAudioUrl"),
                    image_url=item.get("imageUrl"),
                    duration_seconds=item.get("duration"),
                    prompt=item.get("prompt"),
                    tags=item.get("tags"),
                )
            )

        return RenderResult(
            task_id=str(data.get("taskId", "")),
            status=status,
            artifacts=artifacts,
            raw_response=payload,
        )

    def _request_json(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        with httpx.Client(base_url=self._base_url, timeout=60.0) as client:
            response = client.request(
                method,
                path,
                headers={"Authorization": f"Bearer {self._api_key}"},
                **kwargs,
            )
            response.raise_for_status()
            return response.json()
