from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re

import httpx
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from music_agent.agent import MusicCreationAgent
from music_agent.config import Settings, get_settings
from music_agent.models import (
    CompositionRequest,
    CompositionResponse,
    ExtendTrackRequest,
    PlanningRequest,
    PlanningResponse,
    ProjectRenderRequest,
    RenderResult,
    RevisionRequest,
    SectionReplaceRequest,
)
from music_agent.providers import build_providers
from music_agent.score_export import render_musicxml


@lru_cache
def get_agent() -> MusicCreationAgent:
    settings = get_settings()
    llm_provider, music_provider = build_providers(settings)
    return MusicCreationAgent(settings=settings, llm_provider=llm_provider, music_provider=music_provider)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0")
    web_dir = Path(__file__).resolve().parent / "web"

    if web_dir.exists():
        app.mount("/static", StaticFiles(directory=web_dir), name="static")

    @app.get("/", include_in_schema=False)
    def frontend() -> FileResponse:
        return FileResponse(web_dir / "index.html")

    @app.get("/health")
    def health(config: Settings = Depends(get_settings)) -> dict[str, str | bool]:
        return {
            "status": "ok",
            "use_mocks": config.use_mocks,
            "openai_configured": config.has_openai,
            "suno_configured": config.has_suno,
        }

    @app.post("/v1/compose", response_model=CompositionResponse)
    def compose(
        request: CompositionRequest,
        agent: MusicCreationAgent = Depends(get_agent),
    ) -> CompositionResponse:
        try:
            return agent.compose(request)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/v1/plan", response_model=PlanningResponse)
    def plan_composition(
        request: PlanningRequest,
        agent: MusicCreationAgent = Depends(get_agent),
    ) -> PlanningResponse:
        try:
            return agent.plan(request)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/v1/projects/{project_id}", response_model=CompositionResponse)
    def get_project(
        project_id: str,
        agent: MusicCreationAgent = Depends(get_agent),
    ) -> CompositionResponse:
        project = agent.get_project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")
        return CompositionResponse(project=project, message="Project loaded successfully.")

    @app.post("/v1/projects/{project_id}/render", response_model=CompositionResponse)
    def render_project(
        project_id: str,
        request: ProjectRenderRequest,
        agent: MusicCreationAgent = Depends(get_agent),
    ) -> CompositionResponse:
        try:
            return agent.render_project(project_id, request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/v1/projects/{project_id}/lyrics.txt", include_in_schema=False)
    def download_lyrics(
        project_id: str,
        agent: MusicCreationAgent = Depends(get_agent),
    ) -> Response:
        project = agent.get_project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found.")

        lyrics_text = _project_lyrics_text(project)
        if not lyrics_text:
            raise HTTPException(status_code=400, detail="This project does not have exportable lyrics.")

        filename = _safe_filename(project.arrangement.title or project.project_id, fallback=project.project_id, extension="txt")
        return Response(
            content=lyrics_text,
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/v1/projects/{project_id}/score.musicxml", include_in_schema=False)
    def download_score(
        project_id: str,
        agent: MusicCreationAgent = Depends(get_agent),
    ) -> Response:
        try:
            project = agent.ensure_project_score(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if not project.score or not project.score.measures:
            raise HTTPException(status_code=400, detail="This project does not have exportable score data.")

        filename = _safe_filename(project.arrangement.title or project.project_id, fallback=project.project_id, extension="musicxml")
        return Response(
            content=render_musicxml(project.score),
            media_type="application/vnd.recordare.musicxml+xml; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/v1/projects/{project_id}/revise", response_model=CompositionResponse)
    def revise_project(
        project_id: str,
        request: RevisionRequest,
        agent: MusicCreationAgent = Depends(get_agent),
    ) -> CompositionResponse:
        try:
            return agent.revise(project_id, request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/v1/projects/{project_id}/replace-section", response_model=CompositionResponse)
    def replace_section(
        project_id: str,
        request: SectionReplaceRequest,
        agent: MusicCreationAgent = Depends(get_agent),
    ) -> CompositionResponse:
        try:
            return agent.replace_section(project_id, request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/v1/projects/{project_id}/extend", response_model=CompositionResponse)
    def extend_track(
        project_id: str,
        request: ExtendTrackRequest,
        agent: MusicCreationAgent = Depends(get_agent),
    ) -> CompositionResponse:
        try:
            return agent.extend_track(project_id, request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/v1/renders/{task_id}", response_model=RenderResult)
    def get_render_status(
        task_id: str,
        agent: MusicCreationAgent = Depends(get_agent),
    ) -> RenderResult:
        try:
            return agent.get_render_status(task_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"Unable to reach Suno upstream: {exc}") from exc

    @app.get("/v1/renders/{task_id}/artifacts/{audio_id}/download", include_in_schema=False)
    def download_audio(
        task_id: str,
        audio_id: str,
        agent: MusicCreationAgent = Depends(get_agent),
    ) -> Response:
        try:
            render = agent.get_render_status(task_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        artifact = next((item for item in render.artifacts if item.audio_id == audio_id), None)
        if not artifact:
            raise HTTPException(status_code=404, detail="Audio artifact not found.")
        if not artifact.audio_url:
            raise HTTPException(status_code=400, detail="Audio file is not ready yet. Refresh the render status and try again.")

        try:
            with httpx.Client(follow_redirects=True, timeout=120.0) as client:
                audio_response = client.get(artifact.audio_url)
                audio_response.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"Unable to fetch audio from upstream: {exc}") from exc

        filename = _safe_filename(artifact.title or artifact.audio_id, fallback=artifact.audio_id, extension="mp3")
        media_type = audio_response.headers.get("content-type", "audio/mpeg")
        return Response(
            content=audio_response.content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return app


def _project_lyrics_text(project) -> str | None:
    lyrics = project.lyrics
    if not lyrics or not lyrics.candidates:
        return None

    selected = lyrics.selected
    lines = [project.arrangement.title or "Untitled", ""]
    if selected.hook:
        lines.extend([f"Hook: {selected.hook}", ""])
    for section in selected.sections:
        label = section.label.value.replace("_", " ").title()
        lines.extend([f"[{label}]", section.text, ""])
    return "\n".join(lines).strip() + "\n"


def _safe_filename(name: str, *, fallback: str, extension: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    if not base:
        base = fallback
    return f"{base}.{extension}"


app = create_app()
