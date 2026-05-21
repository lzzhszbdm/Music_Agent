from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel

from music_agent.models import ArrangementPlan, RenderResult, SongMode

T = TypeVar("T", bound=BaseModel)


class LLMProvider(ABC):
    @abstractmethod
    def generate_structured(self, *, system_prompt: str, user_prompt: str, schema: type[T]) -> T:
        raise NotImplementedError


class MusicProvider(ABC):
    @abstractmethod
    def render(
        self,
        *,
        arrangement: ArrangementPlan,
        lyrics_text: str | None,
        mode: SongMode,
        callback_url: str | None,
        wait_for_completion: bool,
    ) -> RenderResult:
        raise NotImplementedError

    @abstractmethod
    def get_render_status(self, task_id: str) -> RenderResult:
        raise NotImplementedError

    @abstractmethod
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
        raise NotImplementedError

    @abstractmethod
    def extend_track(
        self,
        *,
        audio_id: str,
        arrangement: ArrangementPlan,
        continue_at_seconds: float,
        callback_url: str | None,
        wait_for_completion: bool,
    ) -> RenderResult:
        raise NotImplementedError
