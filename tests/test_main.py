from __future__ import annotations

from io import StringIO
from unittest.mock import patch

from music_agent.main import main
from music_agent.models import UserAccount


class FakeStore:
    def __init__(self) -> None:
        self.users: dict[str, UserAccount] = {}

    def save_user(self, user: UserAccount) -> UserAccount:
        self.users[user.username] = user
        return user

    def get_user_by_username(self, username: str):
        return self.users.get(username.strip().lower())

    def get_user_by_id(self, user_id: str):
        return next((user for user in self.users.values() if user.user_id == user_id), None)

    def save_project(self, project):
        return project

    def get_project(self, project_id: str):
        return None

    def list_projects_for_user(self, user_id: str):
        return []

    def save_session(self, session):
        return session

    def get_session(self, token_hash: str):
        return None

    def delete_session(self, token_hash: str) -> None:
        return None

    def ping(self) -> bool:
        return True


def test_main_create_user_command() -> None:
    store = FakeStore()
    stdout = StringIO()
    with patch("music_agent.main.build_project_store", return_value=store), patch("music_agent.main.bootstrap_users"), patch(
        "sys.stdout", stdout
    ):
        main(["create-user", "--username", "demo", "--password", "secret123", "--display-name", "Demo User"])

    assert "Created user 'demo'" in stdout.getvalue()
    assert "demo" in store.users


def test_main_rotate_password_command() -> None:
    store = FakeStore()
    store.save_user(
        UserAccount(
            username="demo",
            display_name="Demo User",
            password_hash="hash",
            password_salt="salt",
        )
    )
    stdout = StringIO()
    with patch("music_agent.main.build_project_store", return_value=store), patch("music_agent.main.bootstrap_users"), patch(
        "sys.stdout", stdout
    ):
        main(["rotate-password", "--username", "demo", "--password", "new-secret"])

    assert "Rotated password for 'demo'" in stdout.getvalue()
