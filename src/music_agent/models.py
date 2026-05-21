from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


class SongMode(str, Enum):
    lyrics_only = "lyrics_only"
    instrumental = "instrumental"
    full_song = "full_song"


class PlanningQuestionKey(str, Enum):
    mode = "mode"
    language = "language"
    vocal = "vocal"
    mood = "mood"
    arrangement_focus = "arrangement_focus"
    hook_strategy = "hook_strategy"
    tempo_feel = "tempo_feel"


class SongSection(str, Enum):
    intro = "intro"
    verse = "verse"
    pre_chorus = "pre_chorus"
    chorus = "chorus"
    bridge = "bridge"
    outro = "outro"


class SongSpec(BaseModel):
    language: str = "zh-CN"
    genre: str
    mood: list[str] = Field(default_factory=list)
    tempo_bpm: int = 100
    key: str = "C Major"
    instruments: list[str] = Field(default_factory=list)
    vocal_style: str = "clear pop vocal"
    song_structure: list[SongSection] = Field(default_factory=lambda: [SongSection.verse, SongSection.chorus, SongSection.verse, SongSection.chorus, SongSection.bridge, SongSection.chorus])
    target_duration_seconds: int = 150
    references: list[str] = Field(default_factory=list)
    negative_tags: list[str] = Field(default_factory=list)


class LyricsSection(BaseModel):
    label: SongSection
    text: str


class LyricsVariant(BaseModel):
    title: str
    hook: str
    sections: list[LyricsSection] = Field(default_factory=list)
    rationale: str


class LyricsDraft(BaseModel):
    summary: str
    candidates: list[LyricsVariant] = Field(default_factory=list)
    selected_index: int = 0

    @property
    def selected(self) -> LyricsVariant:
        if not self.candidates:
            raise ValueError("No lyric candidates available.")
        return self.candidates[self.selected_index]


class ArrangementPlan(BaseModel):
    title: str
    style: str
    prompt: str
    negative_tags: str = ""
    tags: list[str] = Field(default_factory=list)
    vocal_gender: Literal["m", "f"] | None = None
    style_weight: float = 0.65
    weirdness_constraint: float = 0.35
    audio_weight: float = 0.6
    sections: list[str] = Field(default_factory=list)


class RenderArtifact(BaseModel):
    audio_id: str
    title: str
    audio_url: str | None = None
    stream_url: str | None = None
    image_url: str | None = None
    duration_seconds: float | None = None
    prompt: str | None = None
    tags: str | None = None


class RenderStatus(str, Enum):
    pending = "PENDING"
    text_success = "TEXT_SUCCESS"
    first_success = "FIRST_SUCCESS"
    success = "SUCCESS"
    failed = "FAILED"


class RenderResult(BaseModel):
    task_id: str
    status: RenderStatus
    provider: str = "suno"
    artifacts: list[RenderArtifact] = Field(default_factory=list)
    raw_response: dict[str, Any] = Field(default_factory=dict)


class PlanningOption(BaseModel):
    option_id: str
    label: str
    description: str
    value: str


class PlanningQuestion(BaseModel):
    key: PlanningQuestionKey
    label: str
    helper_text: str
    options: list[PlanningOption] = Field(default_factory=list)
    recommended_option_id: str | None = None
    allow_other: bool = True
    other_placeholder: str = "Add a custom direction if none of these fit."


class PlanningDraft(BaseModel):
    summary: str
    creative_brief: str
    working_title: str | None = None
    suggested_mode: SongMode = SongMode.full_song
    suggested_language: str = "zh-CN"
    suggested_references: list[str] = Field(default_factory=list)
    questions: list[PlanningQuestion] = Field(default_factory=list)
    follow_up_prompt: str = "Any other details to lock in before we generate?"
    budget_note: str = "We will refine the brief first and call music generation only after confirmation."


class CompositionRequest(BaseModel):
    idea: str
    mode: SongMode = SongMode.full_song
    language: str = "zh-CN"
    references: list[str] = Field(default_factory=list)
    force_instrumental: bool = False
    render: bool = True
    wait_for_render: bool = False
    custom_title: str | None = None


class RevisionRequest(BaseModel):
    feedback: str
    render: bool = True
    wait_for_render: bool = False


class SectionReplaceRequest(BaseModel):
    feedback: str
    infill_start_seconds: float
    infill_end_seconds: float
    audio_id: str | None = None
    wait_for_render: bool = False


class ExtendTrackRequest(BaseModel):
    feedback: str
    continue_at_seconds: float
    audio_id: str | None = None
    wait_for_render: bool = False


class ProjectRenderRequest(BaseModel):
    mode: SongMode = SongMode.full_song
    wait_for_render: bool = False


class PlanningRequest(BaseModel):
    idea: str
    language_hint: str = "zh-CN"
    mode_hint: SongMode | None = None
    references: list[str] = Field(default_factory=list)


class CompositionProject(BaseModel):
    project_id: str = Field(default_factory=lambda: str(uuid4()))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    original_idea: str
    mode: SongMode
    spec: SongSpec
    lyrics: LyricsDraft | None = None
    arrangement: ArrangementPlan
    latest_render: RenderResult | None = None
    revision_history: list[str] = Field(default_factory=list)

    def touch(self) -> None:
        self.updated_at = datetime.now(timezone.utc)


class CompositionResponse(BaseModel):
    project: CompositionProject
    message: str


class PlanningResponse(BaseModel):
    plan: PlanningDraft
    message: str
