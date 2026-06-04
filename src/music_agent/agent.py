from __future__ import annotations

import json

from music_agent.config import Settings
from music_agent.models import (
    ArrangementPlan,
    CompositionProject,
    CompositionRequest,
    CompositionResponse,
    ExtendTrackRequest,
    LyricsDraft,
    PlanningDraft,
    PlanningRequest,
    PlanningResponse,
    ProjectRenderRequest,
    RenderResult,
    RenderStatus,
    RevisionRequest,
    ScoreDraft,
    SectionReplaceRequest,
    SongMode,
    SongSpec,
)
from music_agent.prompts import (
    ARRANGEMENT_SYSTEM_PROMPT,
    INTENT_SYSTEM_PROMPT,
    LYRICS_SYSTEM_PROMPT,
    PLANNING_SYSTEM_PROMPT,
    REVISION_SYSTEM_PROMPT,
    SCORE_SYSTEM_PROMPT,
)
from music_agent.providers.base import LLMProvider, MusicProvider
from music_agent.store import InMemoryProjectStore, ProjectStore


class MusicCreationAgent:
    def __init__(
        self,
        *,
        settings: Settings,
        llm_provider: LLMProvider,
        music_provider: MusicProvider,
        store: ProjectStore | None = None,
    ) -> None:
        self.settings = settings
        self.llm_provider = llm_provider
        self.music_provider = music_provider
        self.store = store or InMemoryProjectStore()

    def plan(self, request: PlanningRequest) -> PlanningResponse:
        plan = self.llm_provider.generate_structured(
            system_prompt=PLANNING_SYSTEM_PROMPT,
            user_prompt=(
                "Create a planning draft before any music rendering.\n"
                f"Idea: {request.idea}\n"
                f"Language hint: {request.language_hint}\n"
                f"Mode hint: {request.mode_hint.value if request.mode_hint else 'auto'}\n"
                f"References: {request.references}"
            ),
            schema=PlanningDraft,
        )
        return PlanningResponse(plan=plan, message="Planning options prepared successfully.")

    def compose(self, owner_user_id: str, request: CompositionRequest) -> CompositionResponse:
        project_mode = SongMode.instrumental if request.force_instrumental else request.mode
        spec = self.intent_parser(request)
        lyrics = None if self._skip_lyrics(request.mode, request.force_instrumental) else self.lyric_writer(request, spec)
        arrangement = self.arrangement_planner(request, spec, lyrics)
        score = self.score_planner(
            original_idea=request.idea,
            mode=project_mode,
            spec=spec,
            lyrics=lyrics,
            arrangement=arrangement,
        )
        render_result = self.render_track(request, arrangement, lyrics) if request.render and request.mode != SongMode.lyrics_only else None

        project = CompositionProject(
            owner_user_id=owner_user_id,
            original_idea=request.idea,
            mode=project_mode,
            spec=spec,
            lyrics=lyrics,
            arrangement=arrangement,
            score=score,
            latest_render=render_result,
        )
        self.store.save_project(project)
        return CompositionResponse(project=project, message="Composition project created successfully.")

    def revise(self, project_id: str, request: RevisionRequest) -> CompositionResponse:
        project = self.store.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        revision_payload = {
            "original_idea": project.original_idea,
            "current_spec": project.spec.model_dump(mode="json"),
            "current_lyrics": project.lyrics.model_dump(mode="json") if project.lyrics else None,
            "current_arrangement": project.arrangement.model_dump(mode="json"),
            "feedback": request.feedback,
        }

        revised_spec = self.llm_provider.generate_structured(
            system_prompt=REVISION_SYSTEM_PROMPT,
            user_prompt=(
                "Apply the user's feedback and return a revised song specification only.\n"
                f"{json.dumps(revision_payload, ensure_ascii=False)}"
            ),
            schema=SongSpec,
        )

        revised_lyrics = None
        if project.mode != SongMode.instrumental:
            revised_lyrics = self.llm_provider.generate_structured(
                system_prompt=REVISION_SYSTEM_PROMPT,
                user_prompt=(
                    "Apply the user's feedback and return revised lyrics only.\n"
                    f"{json.dumps(revision_payload, ensure_ascii=False)}"
                ),
                schema=LyricsDraft,
            )

        revised_arrangement = self.llm_provider.generate_structured(
            system_prompt=REVISION_SYSTEM_PROMPT,
            user_prompt=(
                "Apply the user's feedback and return a revised arrangement plan only.\n"
                f"{json.dumps(revision_payload, ensure_ascii=False)}"
            ),
            schema=ArrangementPlan,
        )

        project.spec = revised_spec
        project.lyrics = revised_lyrics
        project.arrangement = revised_arrangement
        project.score = self.score_planner(
            original_idea=project.original_idea,
            mode=project.mode,
            spec=project.spec,
            lyrics=project.lyrics,
            arrangement=project.arrangement,
        )
        project.revision_history.append(request.feedback)
        project.touch()

        if request.render and project.mode != SongMode.lyrics_only:
            project.latest_render = self.music_provider.render(
                arrangement=project.arrangement,
                lyrics_text=self._lyrics_text(project.lyrics),
                mode=project.mode,
                callback_url=self.settings.suno_callback_url,
                wait_for_completion=request.wait_for_render,
            )

        self.store.save_project(project)
        return CompositionResponse(project=project, message="Revision applied successfully.")

    def get_project(self, project_id: str) -> CompositionProject | None:
        return self.store.get_project(project_id)

    def ensure_project_score(self, project_id: str) -> CompositionProject:
        project = self.store.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        if project.score is None:
            project.score = self.score_planner(
                original_idea=project.original_idea,
                mode=project.mode,
                spec=project.spec,
                lyrics=project.lyrics,
                arrangement=project.arrangement,
            )
            project.touch()
            self.store.save_project(project)

        return project

    def get_render_status(self, task_id: str) -> RenderResult:
        return self.music_provider.get_render_status(task_id)

    def sync_render_status(self, project_id: str, latest_status: RenderResult) -> CompositionProject:
        project = self.store.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        project.latest_render = self._merge_render_result(project.latest_render, latest_status)
        project.touch()
        self.store.save_project(project)
        return project

    def render_project(self, project_id: str, request: ProjectRenderRequest) -> CompositionResponse:
        project = self.store.get_project(project_id)
        if not project:
            raise KeyError(project_id)
        if request.mode == SongMode.lyrics_only:
            raise ValueError("Render mode must be full_song or instrumental.")
        if request.mode == SongMode.full_song and not project.lyrics:
            raise ValueError("This project does not have lyrics yet. Add lyrics first or render as instrumental.")

        project.mode = request.mode
        project.latest_render = self.music_provider.render(
            arrangement=project.arrangement,
            lyrics_text=None if request.mode == SongMode.instrumental else self._lyrics_text(project.lyrics),
            mode=request.mode,
            callback_url=self.settings.suno_callback_url,
            wait_for_completion=request.wait_for_render,
        )
        project.touch()
        self.store.save_project(project)
        return CompositionResponse(project=project, message="Track render requested successfully.")

    def replace_section(self, project_id: str, request: SectionReplaceRequest) -> CompositionResponse:
        project = self.store.get_project(project_id)
        if not project:
            raise KeyError(project_id)
        if not project.latest_render or not project.latest_render.artifacts:
            raise ValueError("A prior render is required before replacing a section.")
        if request.infill_end_seconds <= request.infill_start_seconds:
            raise ValueError("infill_end_seconds must be greater than infill_start_seconds.")

        base_artifact = self._pick_artifact(project.latest_render, request.audio_id)
        revised_arrangement = self.llm_provider.generate_structured(
            system_prompt=REVISION_SYSTEM_PROMPT,
            user_prompt=(
                "Apply the user's feedback and return a revised arrangement plan only for a localized section edit.\n"
                f"{json.dumps({'feedback': request.feedback, 'current_arrangement': project.arrangement.model_dump(mode='json')}, ensure_ascii=False)}"
            ),
            schema=ArrangementPlan,
        )
        project.arrangement = revised_arrangement
        project.score = self.score_planner(
            original_idea=project.original_idea,
            mode=project.mode,
            spec=project.spec,
            lyrics=project.lyrics,
            arrangement=project.arrangement,
        )
        project.revision_history.append(f"[replace-section] {request.feedback}")
        project.latest_render = self.music_provider.replace_section(
            task_id=project.latest_render.task_id,
            audio_id=base_artifact.audio_id,
            arrangement=revised_arrangement,
            infill_start_seconds=request.infill_start_seconds,
            infill_end_seconds=request.infill_end_seconds,
            callback_url=self.settings.suno_callback_url,
        )
        project.touch()
        self.store.save_project(project)
        return CompositionResponse(project=project, message="Section replacement requested successfully.")

    def extend_track(self, project_id: str, request: ExtendTrackRequest) -> CompositionResponse:
        project = self.store.get_project(project_id)
        if not project:
            raise KeyError(project_id)
        if not project.latest_render or not project.latest_render.artifacts:
            raise ValueError("A prior render is required before extending a track.")

        base_artifact = self._pick_artifact(project.latest_render, request.audio_id)
        revised_arrangement = self.llm_provider.generate_structured(
            system_prompt=REVISION_SYSTEM_PROMPT,
            user_prompt=(
                "Apply the user's feedback and return a revised arrangement plan only for an extension.\n"
                f"{json.dumps({'feedback': request.feedback, 'current_arrangement': project.arrangement.model_dump(mode='json')}, ensure_ascii=False)}"
            ),
            schema=ArrangementPlan,
        )
        project.arrangement = revised_arrangement
        project.score = self.score_planner(
            original_idea=project.original_idea,
            mode=project.mode,
            spec=project.spec,
            lyrics=project.lyrics,
            arrangement=project.arrangement,
        )
        project.revision_history.append(f"[extend] {request.feedback}")
        project.latest_render = self.music_provider.extend_track(
            audio_id=base_artifact.audio_id,
            arrangement=revised_arrangement,
            continue_at_seconds=request.continue_at_seconds,
            callback_url=self.settings.suno_callback_url,
            wait_for_completion=request.wait_for_render,
        )
        project.touch()
        self.store.save_project(project)
        return CompositionResponse(project=project, message="Track extension requested successfully.")

    def intent_parser(self, request: CompositionRequest) -> SongSpec:
        return self.llm_provider.generate_structured(
            system_prompt=INTENT_SYSTEM_PROMPT,
            user_prompt=(
                "Convert the following song request into a structured spec.\n"
                f"Idea: {request.idea}\n"
                f"Language: {request.language}\n"
                f"References: {request.references}\n"
                f"Mode: {request.mode.value}\n"
                f"Force instrumental: {request.force_instrumental}"
            ),
            schema=SongSpec,
        )

    def lyric_writer(self, request: CompositionRequest, spec: SongSpec) -> LyricsDraft:
        return self.llm_provider.generate_structured(
            system_prompt=LYRICS_SYSTEM_PROMPT,
            user_prompt=(
                "Write at least two lyric candidates for the following song.\n"
                f"Idea: {request.idea}\n"
                f"Spec: {json.dumps(spec.model_dump(mode='json'), ensure_ascii=False)}"
            ),
            schema=LyricsDraft,
        )

    def arrangement_planner(self, request: CompositionRequest, spec: SongSpec, lyrics: LyricsDraft | None) -> ArrangementPlan:
        lyric_payload = lyrics.selected.model_dump(mode="json") if lyrics else None
        arrangement = self.llm_provider.generate_structured(
            system_prompt=ARRANGEMENT_SYSTEM_PROMPT,
            user_prompt=(
                "Create an arrangement plan for the following composition.\n"
                f"Request title override: {request.custom_title}\n"
                f"Spec: {json.dumps(spec.model_dump(mode='json'), ensure_ascii=False)}\n"
                f"Selected lyrics: {json.dumps(lyric_payload, ensure_ascii=False)}"
            ),
            schema=ArrangementPlan,
        )
        if request.custom_title:
            arrangement.title = request.custom_title
        return arrangement

    def score_planner(
        self,
        *,
        original_idea: str,
        mode: SongMode,
        spec: SongSpec,
        lyrics: LyricsDraft | None,
        arrangement: ArrangementPlan,
    ) -> ScoreDraft:
        lyric_payload = lyrics.selected.model_dump(mode="json") if lyrics else None
        score = self.llm_provider.generate_structured(
            system_prompt=SCORE_SYSTEM_PROMPT,
            user_prompt=(
                "Create a compact reference lead sheet for the following composition.\n"
                f"Original idea: {original_idea}\n"
                f"Mode: {mode.value}\n"
                f"Spec: {json.dumps(spec.model_dump(mode='json'), ensure_ascii=False)}\n"
                f"Selected lyrics: {json.dumps(lyric_payload, ensure_ascii=False)}\n"
                f"Arrangement: {json.dumps(arrangement.model_dump(mode='json'), ensure_ascii=False)}"
            ),
            schema=ScoreDraft,
        )
        score.title = arrangement.title or score.title
        if not score.key:
            score.key = spec.key
        if not score.tempo_bpm:
            score.tempo_bpm = spec.tempo_bpm
        return score

    def render_track(self, request: CompositionRequest, arrangement: ArrangementPlan, lyrics: LyricsDraft | None) -> RenderResult:
        render_mode = SongMode.instrumental if request.force_instrumental else request.mode
        return self.music_provider.render(
            arrangement=arrangement,
            lyrics_text=self._lyrics_text(lyrics),
            mode=render_mode,
            callback_url=self.settings.suno_callback_url,
            wait_for_completion=request.wait_for_render,
        )

    @staticmethod
    def _skip_lyrics(mode: SongMode, force_instrumental: bool) -> bool:
        return mode == SongMode.instrumental or force_instrumental

    @staticmethod
    def _pick_artifact(render_result: RenderResult, audio_id: str | None):
        if audio_id:
            for artifact in render_result.artifacts:
                if artifact.audio_id == audio_id:
                    return artifact
            raise ValueError(f"Audio artifact '{audio_id}' was not found in the latest render.")
        return render_result.artifacts[0]

    @staticmethod
    def _lyrics_text(lyrics: LyricsDraft | None) -> str | None:
        if not lyrics or not lyrics.candidates:
            return None
        selected = lyrics.selected
        chunks: list[str] = []
        for section in selected.sections:
            section_name = section.label.value.replace("_", "-").title()
            chunks.append(f"[{section_name}]\n{section.text}")
        return "\n\n".join(chunks)

    @staticmethod
    def _merge_render_result(previous: RenderResult | None, latest: RenderResult) -> RenderResult:
        recoverable_pending = (
            latest.status == RenderStatus.pending
            and not latest.artifacts
            and bool(latest.raw_response.get("_recoverable"))
        )
        if not previous or not recoverable_pending:
            return latest

        merged = previous.model_copy(deep=True)
        merged.status = latest.status
        merged.provider = latest.provider or merged.provider
        merged.raw_response = {**merged.raw_response, **latest.raw_response}
        return merged
