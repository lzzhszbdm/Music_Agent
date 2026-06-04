from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from music_agent.auth import generate_salt, hash_password
from music_agent.config import Settings
from music_agent.models import LoginRequest, UserAccount
from music_agent.services import AuthService, AuthenticationError, UserAdminService
from music_agent.store import InMemoryProjectStore


def build_store_with_user() -> tuple[InMemoryProjectStore, UserAccount]:
    store = InMemoryProjectStore()
    salt = generate_salt()
    user = store.save_user(
        UserAccount(
            username="demo",
            display_name="Demo User",
            password_salt=salt,
            password_hash=hash_password("secret123", salt),
        )
    )
    return store, user


def test_login_writes_session_expiry() -> None:
    store, user = build_store_with_user()
    service = AuthService(store, Settings(MUSIC_AGENT_SESSION_TTL_HOURS=168))

    response = service.login(LoginRequest(username=user.username, password="secret123"))

    assert response.token
    session = next(iter(store._sessions_by_hash.values()))
    assert session.expires_at is not None
    assert session.expires_at > datetime.now(timezone.utc)


def test_expired_session_is_rejected() -> None:
    store, user = build_store_with_user()
    service = AuthService(store, Settings(MUSIC_AGENT_SESSION_TTL_HOURS=168))

    response = service.login(LoginRequest(username=user.username, password="secret123"))
    token_hash = next(iter(store._sessions_by_hash.keys()))
    session = store._sessions_by_hash[token_hash]
    session.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    store._sessions_by_hash[token_hash] = session

    with pytest.raises(AuthenticationError, match="expired"):
        service.get_user_from_token(response.token)


def test_user_admin_service_create_and_rotate_password() -> None:
    store = InMemoryProjectStore()
    admin = UserAdminService(store)

    user = admin.create_user(username="demo", password="secret123", display_name="Demo User")
    assert user.username == "demo"

    auth_service = AuthService(store, Settings())
    login = auth_service.login(LoginRequest(username="demo", password="secret123"))
    assert login.token

    admin.rotate_password(username="demo", password="new-secret")

    with pytest.raises(AuthenticationError):
        auth_service.login(LoginRequest(username="demo", password="secret123"))

    rotated = auth_service.login(LoginRequest(username="demo", password="new-secret"))
    assert rotated.token
