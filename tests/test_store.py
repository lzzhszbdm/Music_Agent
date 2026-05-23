from datetime import timezone
from unittest.mock import patch

import pytest

from music_agent.config import Settings
from music_agent.models import (
    ArrangementPlan,
    CompositionProject,
    SongMode,
    SongSpec,
    UserAccount,
    UserSession,
)
from music_agent.store import InMemoryProjectStore, MySQLProjectStore, build_project_store


def sample_project(owner_user_id: str = "user-1") -> CompositionProject:
    return CompositionProject(
        owner_user_id=owner_user_id,
        original_idea="Write a hopeful city-pop song.",
        mode=SongMode.full_song,
        spec=SongSpec(
            genre="city pop",
            mood=["hopeful", "night drive"],
            instruments=["synth bass", "electric piano"],
        ),
        arrangement=ArrangementPlan(
            title="Neon Morning",
            style="city pop",
            prompt="Bright city-pop with warm electric piano and a lift in the chorus.",
        ),
    )


def test_in_memory_store_round_trips_user_session_and_project() -> None:
    store = InMemoryProjectStore()
    user = store.save_user(
        UserAccount(
            username="demo",
            display_name="Demo User",
            password_hash="hash",
            password_salt="salt",
        )
    )
    session = store.save_session(UserSession(user_id=user.user_id, token_hash="token-hash"))
    project = store.save_project(sample_project(owner_user_id=user.user_id))

    assert store.get_user_by_username("demo") is not None
    assert store.get_user_by_id(user.user_id) is not None
    assert store.get_session(session.token_hash) is not None
    assert store.get_project(project.project_id) is not None
    assert len(store.list_projects_for_user(user.user_id)) == 1


def test_build_project_store_defaults_to_memory_when_forced() -> None:
    store = build_project_store(Settings(MUSIC_AGENT_STORE_BACKEND="memory"))

    assert isinstance(store, InMemoryProjectStore)


def test_build_project_store_requires_mysql_configuration_when_forced() -> None:
    settings = Settings(
        MUSIC_AGENT_STORE_BACKEND="mysql",
        MYSQL_HOST="",
        MYSQL_USER="",
        MYSQL_DATABASE="",
    )

    with pytest.raises(ValueError, match="MySQL persistence is enabled"):
        build_project_store(settings)


def test_mysql_project_store_validates_identifiers() -> None:
    with patch("music_agent.store.importlib.import_module") as import_module:
        import_module.return_value = type("FakePyMySQL", (), {"connect": staticmethod(lambda **kwargs: None)})()
        with pytest.raises(ValueError, match="MYSQL_DATABASE"):
            MySQLProjectStore(
                host="127.0.0.1",
                port=3306,
                user="root",
                password="secret",
                database="bad-name",
            )


def test_mysql_project_store_round_trips_project_with_fake_backend() -> None:
    users = {}
    sessions = {}
    projects = {}

    class FakeCursor:
        def __init__(self) -> None:
            self.last_sql = ""
            self.last_params = None
            self._results = []

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

        def execute(self, sql, params=None) -> None:
            self.last_sql = " ".join(sql.split()).upper()
            self.last_params = params
            if "INSERT INTO `USERS`".upper() in self.last_sql and params:
                users[params[0]] = params
            elif "INSERT INTO `USER_SESSIONS`".upper() in self.last_sql and params:
                sessions[params[2]] = params
            elif "INSERT INTO `COMPOSITION_PROJECTS`".upper() in self.last_sql and params:
                projects[params[0]] = params
            elif "WHERE USERNAME = %S" in self.last_sql and params:
                target = next((row for row in users.values() if row[1] == params[0]), None)
                self._results = [target] if target else []
            elif "WHERE USER_ID = %S" in self.last_sql and params and "FROM `USERS`" in self.last_sql:
                target = users.get(params[0])
                self._results = [target] if target else []
            elif "WHERE TOKEN_HASH = %S" in self.last_sql and params:
                target = sessions.get(params[0])
                self._results = [target] if target else []
            elif "WHERE PROJECT_ID = %S" in self.last_sql and params:
                target = projects.get(params[0])
                self._results = [(target[4],)] if target else []
            elif "WHERE OWNER_USER_ID = %S" in self.last_sql and params:
                self._results = [(row[4],) for row in projects.values() if row[1] == params[0]]
            elif "INFORMATION_SCHEMA.COLUMNS" in self.last_sql:
                self._results = [(1,)]
            else:
                self._results = []

        def fetchone(self):
            return self._results[0] if self._results else None

        def fetchall(self):
            return list(self._results)

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

        def cursor(self):
            return FakeCursor()

        def commit(self) -> None:
            return None

    def fake_connect(**kwargs):
        return FakeConnection()

    with patch("music_agent.store.importlib.import_module") as import_module:
        import_module.return_value = type("FakePyMySQL", (), {"connect": staticmethod(fake_connect)})()
        store = MySQLProjectStore(
            host="127.0.0.1",
            port=3306,
            user="root",
            password="secret",
            database="music_agent",
        )

        user = store.save_user(
            UserAccount(
                username="demo",
                display_name="Demo User",
                password_hash="hash",
                password_salt="salt",
            )
        )
        store.save_session(UserSession(user_id=user.user_id, token_hash="token-hash"))
        project = sample_project(owner_user_id=user.user_id)
        saved = store.save_project(project)
        loaded = store.get_project(project.project_id)
        projects_for_user = store.list_projects_for_user(user.user_id)

    assert saved.project_id == project.project_id
    assert loaded is not None
    assert loaded.project_id == project.project_id
    assert loaded.arrangement.title == "Neon Morning"
    assert loaded.created_at.tzinfo == timezone.utc
    assert store.get_user_by_username("demo") is not None
    assert store.get_session("token-hash") is not None
    assert len(projects_for_user) == 1
