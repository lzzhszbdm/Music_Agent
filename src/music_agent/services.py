from __future__ import annotations

from datetime import datetime, timezone

from music_agent.auth import generate_token, hash_token, normalize_username, verify_password
from music_agent.models import (
    AuthResponse,
    CompositionProject,
    LoginRequest,
    MessageResponse,
    ProjectListResponse,
    PublicUser,
    UserResponse,
    UserSession,
)
from music_agent.store import ProjectStore


class AuthenticationError(ValueError):
    pass


class AuthorizationError(PermissionError):
    pass


class AuthService:
    def __init__(self, store: ProjectStore) -> None:
        self.store = store

    def login(self, request: LoginRequest) -> AuthResponse:
        username = normalize_username(request.username)
        user = self.store.get_user_by_username(username)
        if not user or not verify_password(request.password, user.password_salt, user.password_hash):
            raise AuthenticationError("Invalid username or password.")

        raw_token = generate_token()
        session = UserSession(
            user_id=user.user_id,
            token_hash=hash_token(raw_token),
        )
        self.store.save_session(session)
        return AuthResponse(
            user=user.to_public(),
            token=raw_token,
            message="Logged in successfully.",
        )

    def get_user_from_token(self, token: str | None) -> PublicUser:
        if not token:
            raise AuthenticationError("Authentication required.")
        session = self.store.get_session(hash_token(token))
        if not session:
            raise AuthenticationError("Session is invalid or has expired.")
        if session.expires_at and session.expires_at <= datetime.now(timezone.utc):
            self.store.delete_session(session.token_hash)
            raise AuthenticationError("Session has expired.")

        user = self.store.get_user_by_id(session.user_id)
        if not user:
            raise AuthenticationError("User account no longer exists.")
        return user.to_public()

    def logout(self, token: str | None) -> MessageResponse:
        if token:
            self.store.delete_session(hash_token(token))
        return MessageResponse(message="Logged out successfully.")


class ProjectAccessService:
    def __init__(self, store: ProjectStore) -> None:
        self.store = store

    def get_project_for_user(self, user_id: str, project_id: str) -> CompositionProject | None:
        project = self.store.get_project(project_id)
        if not project:
            return None
        if project.owner_user_id != user_id:
            raise AuthorizationError("You do not have access to this project.")
        return project

    def ensure_project_for_user(self, user_id: str, project_id: str) -> CompositionProject:
        project = self.get_project_for_user(user_id, project_id)
        if not project:
            raise KeyError(project_id)
        return project

    def list_projects_for_user(self, user_id: str) -> ProjectListResponse:
        return ProjectListResponse(
            projects=self.store.list_projects_for_user(user_id),
            message="Projects loaded successfully.",
        )


def bearer_token_from_header(authorization: str | None) -> str | None:
    if not authorization:
        return None
    prefix = "Bearer "
    if not authorization.startswith(prefix):
        return None
    return authorization[len(prefix):].strip() or None
