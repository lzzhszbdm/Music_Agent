from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
import re

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from music_agent.agent import MusicCreationAgent
from music_agent.bootstrap import bootstrap_users
from music_agent.config import Settings, get_settings
from music_agent.models import (
    AuthResponse,
    CompositionRequest,
    CompositionResponse,
    ExtendTrackRequest,
    LoginRequest,
    MessageResponse,
    PlanningRequest,
    PlanningResponse,
    ProjectListResponse,
    ProjectRenderRequest,
    PublicUser,
    RenderResult,
    RevisionRequest,
    SectionReplaceRequest,
    UserResponse,
)
from music_agent.providers import build_providers
from music_agent.score_export import render_musicxml
from music_agent.store import ProjectStore, build_project_store
from music_agent.services import (
    AuthService,
    AuthenticationError,
    AuthorizationError,
    ProjectAccessService,
    bearer_token_from_header,
)


@lru_cache
def get_store() -> ProjectStore:
    settings = get_settings()
    store = build_project_store(settings)
    bootstrap_users(settings, store)
    return store


@lru_cache
def get_agent() -> MusicCreationAgent:
    settings = get_settings()
    llm_provider, music_provider = build_providers(settings)
    return MusicCreationAgent(settings=settings, llm_provider=llm_provider, music_provider=music_provider, store=get_store())


@lru_cache
def get_auth_service() -> AuthService:
    return AuthService(get_store())


@lru_cache
def get_project_access_service() -> ProjectAccessService:
    return ProjectAccessService(get_store())


def require_current_user(
    authorization: str | None = Header(default=None),
    auth_service: AuthService = Depends(get_auth_service),
) -> PublicUser:
    try:
        return auth_service.get_user_from_token(bearer_token_from_header(authorization))
    except AuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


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
            "mysql_configured": config.mysql_configured,
        }

    @app.post("/v1/auth/login", response_model=AuthResponse)
    async def login(
        request: Request,
        auth_service: AuthService = Depends(get_auth_service),
    ) -> AuthResponse:
        try:
            payload = await request.json()
            if isinstance(payload, str):
                payload = json.loads(payload)
            login_request = LoginRequest.model_validate(payload)
            return auth_service.login(login_request)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=422, detail="Request body must be valid JSON.") from exc
        except ValueError as exc:
            if "validation error" in str(exc).lower():
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        except AuthenticationError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @app.post("/v1/auth/logout", response_model=MessageResponse)
    def logout(
        authorization: str | None = Header(default=None),
        auth_service: AuthService = Depends(get_auth_service),
    ) -> MessageResponse:
        return auth_service.logout(bearer_token_from_header(authorization))

    @app.get("/v1/auth/me", response_model=UserResponse)
    def me(current_user: PublicUser = Depends(require_current_user)) -> UserResponse:
        return UserResponse(user=current_user, message="Current user loaded successfully.")

    @app.get("/v1/projects", response_model=ProjectListResponse)
    def list_projects(
        current_user: PublicUser = Depends(require_current_user),
        access_service: ProjectAccessService = Depends(get_project_access_service),
    ) -> ProjectListResponse:
        return access_service.list_projects_for_user(current_user.user_id)

    @app.post("/v1/compose", response_model=CompositionResponse)
    def compose(
        request: CompositionRequest,
        agent: MusicCreationAgent = Depends(get_agent),
        current_user: PublicUser = Depends(require_current_user),
    ) -> CompositionResponse:
        try:
            return agent.compose(current_user.user_id, request)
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
        current_user: PublicUser = Depends(require_current_user),
        access_service: ProjectAccessService = Depends(get_project_access_service),
    ) -> CompositionResponse:
        try:
            project = access_service.ensure_project_for_user(current_user.user_id, project_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Project not found.")
        except AuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return CompositionResponse(project=project, message="Project loaded successfully.")

    @app.post("/v1/projects/{project_id}/render", response_model=CompositionResponse)
    def render_project(
        project_id: str,
        request: ProjectRenderRequest,
        agent: MusicCreationAgent = Depends(get_agent),
        current_user: PublicUser = Depends(require_current_user),
        access_service: ProjectAccessService = Depends(get_project_access_service),
    ) -> CompositionResponse:
        try:
            access_service.ensure_project_for_user(current_user.user_id, project_id)
            return agent.render_project(project_id, request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        except AuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/v1/projects/{project_id}/lyrics.txt", include_in_schema=False)
    def download_lyrics(
        project_id: str,
        agent: MusicCreationAgent = Depends(get_agent),
        current_user: PublicUser = Depends(require_current_user),
        access_service: ProjectAccessService = Depends(get_project_access_service),
    ) -> Response:
        try:
            project = access_service.ensure_project_for_user(current_user.user_id, project_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Project not found.")
        except AuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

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
        current_user: PublicUser = Depends(require_current_user),
        access_service: ProjectAccessService = Depends(get_project_access_service),
    ) -> Response:
        try:
            access_service.ensure_project_for_user(current_user.user_id, project_id)
            project = agent.ensure_project_score(project_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        except AuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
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
        current_user: PublicUser = Depends(require_current_user),
        access_service: ProjectAccessService = Depends(get_project_access_service),
    ) -> CompositionResponse:
        try:
            access_service.ensure_project_for_user(current_user.user_id, project_id)
            return agent.revise(project_id, request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        except AuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/v1/projects/{project_id}/replace-section", response_model=CompositionResponse)
    def replace_section(
        project_id: str,
        request: SectionReplaceRequest,
        agent: MusicCreationAgent = Depends(get_agent),
        current_user: PublicUser = Depends(require_current_user),
        access_service: ProjectAccessService = Depends(get_project_access_service),
    ) -> CompositionResponse:
        try:
            access_service.ensure_project_for_user(current_user.user_id, project_id)
            return agent.replace_section(project_id, request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        except AuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/v1/projects/{project_id}/extend", response_model=CompositionResponse)
    def extend_track(
        project_id: str,
        request: ExtendTrackRequest,
        agent: MusicCreationAgent = Depends(get_agent),
        current_user: PublicUser = Depends(require_current_user),
        access_service: ProjectAccessService = Depends(get_project_access_service),
    ) -> CompositionResponse:
        try:
            access_service.ensure_project_for_user(current_user.user_id, project_id)
            return agent.extend_track(project_id, request)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        except AuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/v1/renders/{task_id}", response_model=RenderResult)
    def get_render_status(
        task_id: str,
        agent: MusicCreationAgent = Depends(get_agent),
        current_user: PublicUser = Depends(require_current_user),
        access_service: ProjectAccessService = Depends(get_project_access_service),
    ) -> RenderResult:
        try:
            _ensure_render_belongs_to_user(task_id, current_user.user_id, access_service)
            return agent.get_render_status(task_id)
        except AuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"Unable to reach Suno upstream: {exc}") from exc

    @app.get("/v1/renders/{task_id}/artifacts/{audio_id}/download", include_in_schema=False)
    def download_audio(
        task_id: str,
        audio_id: str,
        agent: MusicCreationAgent = Depends(get_agent),
        current_user: PublicUser = Depends(require_current_user),
        access_service: ProjectAccessService = Depends(get_project_access_service),
    ) -> Response:
        try:
            _ensure_render_belongs_to_user(task_id, current_user.user_id, access_service)
            render = agent.get_render_status(task_id)
        except AuthorizationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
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


def _ensure_render_belongs_to_user(task_id: str, user_id: str, access_service: ProjectAccessService) -> None:
    for project_summary in access_service.list_projects_for_user(user_id).projects:
        project = access_service.ensure_project_for_user(user_id, project_summary.project_id)
        if project.latest_render and project.latest_render.task_id == task_id:
            return
    raise AuthorizationError("You do not have access to this render task.")
