from __future__ import annotations

from datetime import datetime, timezone
import importlib
from threading import Lock
from typing import Protocol
import re

from .config import Settings
from .models import CompositionProject, ProjectSummary, UserAccount, UserSession


class ProjectStore(Protocol):
    def save_project(self, project: CompositionProject) -> CompositionProject:
        ...

    def get_project(self, project_id: str) -> CompositionProject | None:
        ...

    def list_projects_for_user(self, user_id: str) -> list[ProjectSummary]:
        ...

    def save_user(self, user: UserAccount) -> UserAccount:
        ...

    def get_user_by_username(self, username: str) -> UserAccount | None:
        ...

    def get_user_by_id(self, user_id: str) -> UserAccount | None:
        ...

    def save_session(self, session: UserSession) -> UserSession:
        ...

    def get_session(self, token_hash: str) -> UserSession | None:
        ...

    def delete_session(self, token_hash: str) -> None:
        ...

    def ping(self) -> bool:
        ...


class InMemoryProjectStore:
    def __init__(self) -> None:
        self._projects: dict[str, CompositionProject] = {}
        self._users_by_id: dict[str, UserAccount] = {}
        self._users_by_username: dict[str, str] = {}
        self._sessions_by_hash: dict[str, UserSession] = {}
        self._lock = Lock()

    def save_project(self, project: CompositionProject) -> CompositionProject:
        with self._lock:
            self._projects[project.project_id] = project.model_copy(deep=True)
        return project.model_copy(deep=True)

    def get_project(self, project_id: str) -> CompositionProject | None:
        with self._lock:
            item = self._projects.get(project_id)
            return item.model_copy(deep=True) if item else None

    def list_projects_for_user(self, user_id: str) -> list[ProjectSummary]:
        with self._lock:
            projects = [
                project.model_copy(deep=True)
                for project in self._projects.values()
                if project.owner_user_id == user_id
            ]
        projects.sort(key=lambda item: item.updated_at, reverse=True)
        return [_project_summary(project) for project in projects]

    def save_user(self, user: UserAccount) -> UserAccount:
        normalized_username = user.username.strip().lower()
        stored_user = user.model_copy(deep=True)
        stored_user.username = normalized_username
        with self._lock:
            self._users_by_id[stored_user.user_id] = stored_user
            self._users_by_username[normalized_username] = stored_user.user_id
        return stored_user.model_copy(deep=True)

    def get_user_by_username(self, username: str) -> UserAccount | None:
        normalized_username = username.strip().lower()
        with self._lock:
            user_id = self._users_by_username.get(normalized_username)
            item = self._users_by_id.get(user_id) if user_id else None
            return item.model_copy(deep=True) if item else None

    def get_user_by_id(self, user_id: str) -> UserAccount | None:
        with self._lock:
            item = self._users_by_id.get(user_id)
            return item.model_copy(deep=True) if item else None

    def save_session(self, session: UserSession) -> UserSession:
        stored_session = session.model_copy(deep=True)
        with self._lock:
            self._sessions_by_hash[stored_session.token_hash] = stored_session
        return stored_session.model_copy(deep=True)

    def get_session(self, token_hash: str) -> UserSession | None:
        with self._lock:
            item = self._sessions_by_hash.get(token_hash)
            return item.model_copy(deep=True) if item else None

    def delete_session(self, token_hash: str) -> None:
        with self._lock:
            self._sessions_by_hash.pop(token_hash, None)

    def ping(self) -> bool:
        return True


class MySQLProjectStore:
    _VALID_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

    def __init__(
        self,
        *,
        host: str,
        port: int,
        user: str,
        password: str | None,
        database: str,
        table_name: str = "composition_projects",
        connect_timeout_seconds: int = 5,
    ) -> None:
        self._pymysql = _load_pymysql()
        self.host = host
        self.port = port
        self.user = user
        self.password = password or ""
        self.database = database
        self.project_table_name = table_name
        self.user_table_name = "users"
        self.session_table_name = "user_sessions"
        self.connect_timeout_seconds = connect_timeout_seconds
        self._validate_identifiers()
        self._ensure_database_and_tables()

    def save_project(self, project: CompositionProject) -> CompositionProject:
        stored_project = project.model_copy(deep=True)
        payload = stored_project.model_dump_json()
        created_at = _utc_to_naive(stored_project.created_at)
        updated_at = _utc_to_naive(stored_project.updated_at)
        sql = (
            f"INSERT INTO `{self.project_table_name}` "
            "(project_id, owner_user_id, created_at, updated_at, project_json) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE "
            "owner_user_id = VALUES(owner_user_id), "
            "created_at = VALUES(created_at), "
            "updated_at = VALUES(updated_at), "
            "project_json = VALUES(project_json)"
        )
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    sql,
                    (
                        stored_project.project_id,
                        stored_project.owner_user_id,
                        created_at,
                        updated_at,
                        payload,
                    ),
                )
            connection.commit()
        return stored_project.model_copy(deep=True)

    def get_project(self, project_id: str) -> CompositionProject | None:
        sql = f"SELECT project_json FROM `{self.project_table_name}` WHERE project_id = %s"
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, (project_id,))
                row = cursor.fetchone()
        if not row:
            return None
        return CompositionProject.model_validate_json(_decode_payload(row[0]))

    def list_projects_for_user(self, user_id: str) -> list[ProjectSummary]:
        sql = (
            f"SELECT project_json FROM `{self.project_table_name}` "
            "WHERE owner_user_id = %s ORDER BY updated_at DESC"
        )
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, (user_id,))
                rows = cursor.fetchall()
        return [
            _project_summary(CompositionProject.model_validate_json(_decode_payload(row[0])))
            for row in rows
        ]

    def save_user(self, user: UserAccount) -> UserAccount:
        stored_user = user.model_copy(deep=True)
        stored_user.username = stored_user.username.strip().lower()
        sql = (
            f"INSERT INTO `{self.user_table_name}` "
            "(user_id, username, display_name, password_hash, password_salt, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE "
            "username = VALUES(username), "
            "display_name = VALUES(display_name), "
            "password_hash = VALUES(password_hash), "
            "password_salt = VALUES(password_salt), "
            "updated_at = VALUES(updated_at)"
        )
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    sql,
                    (
                        stored_user.user_id,
                        stored_user.username,
                        stored_user.display_name,
                        stored_user.password_hash,
                        stored_user.password_salt,
                        _utc_to_naive(stored_user.created_at),
                        _utc_to_naive(stored_user.updated_at),
                    ),
                )
            connection.commit()
        return stored_user.model_copy(deep=True)

    def get_user_by_username(self, username: str) -> UserAccount | None:
        sql = (
            f"SELECT user_id, username, display_name, password_hash, password_salt, created_at, updated_at "
            f"FROM `{self.user_table_name}` WHERE username = %s"
        )
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, (username.strip().lower(),))
                row = cursor.fetchone()
        return _user_from_row(row)

    def get_user_by_id(self, user_id: str) -> UserAccount | None:
        sql = (
            f"SELECT user_id, username, display_name, password_hash, password_salt, created_at, updated_at "
            f"FROM `{self.user_table_name}` WHERE user_id = %s"
        )
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, (user_id,))
                row = cursor.fetchone()
        return _user_from_row(row)

    def save_session(self, session: UserSession) -> UserSession:
        stored_session = session.model_copy(deep=True)
        sql = (
            f"INSERT INTO `{self.session_table_name}` "
            "(session_id, user_id, token_hash, created_at, expires_at) "
            "VALUES (%s, %s, %s, %s, %s) "
            "ON DUPLICATE KEY UPDATE "
            "user_id = VALUES(user_id), "
            "created_at = VALUES(created_at), "
            "expires_at = VALUES(expires_at)"
        )
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    sql,
                    (
                        stored_session.session_id,
                        stored_session.user_id,
                        stored_session.token_hash,
                        _utc_to_naive(stored_session.created_at),
                        _utc_to_naive(stored_session.expires_at) if stored_session.expires_at else None,
                    ),
                )
            connection.commit()
        return stored_session.model_copy(deep=True)

    def get_session(self, token_hash: str) -> UserSession | None:
        sql = (
            f"SELECT session_id, user_id, token_hash, created_at, expires_at "
            f"FROM `{self.session_table_name}` WHERE token_hash = %s"
        )
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, (token_hash,))
                row = cursor.fetchone()
        if not row:
            return None
        return UserSession(
            session_id=row[0],
            user_id=row[1],
            token_hash=row[2],
            created_at=_naive_to_utc(row[3]),
            expires_at=_naive_to_utc(row[4]) if row[4] else None,
        )

    def delete_session(self, token_hash: str) -> None:
        sql = f"DELETE FROM `{self.session_table_name}` WHERE token_hash = %s"
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, (token_hash,))
            connection.commit()

    def ping(self) -> bool:
        try:
            with self._connect(include_database=True) as connection:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1")
                    row = cursor.fetchone()
            return bool(row)
        except Exception:
            return False

    def _connect(self, *, include_database: bool):
        kwargs = {
            "host": self.host,
            "port": self.port,
            "user": self.user,
            "password": self.password,
            "charset": "utf8mb4",
            "autocommit": False,
            "connect_timeout": self.connect_timeout_seconds,
        }
        if include_database:
            kwargs["database"] = self.database
        return self._pymysql.connect(**kwargs)

    def _ensure_database_and_tables(self) -> None:
        create_database_sql = (
            f"CREATE DATABASE IF NOT EXISTS `{self.database}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        try:
            with self._connect(include_database=False) as connection:
                with connection.cursor() as cursor:
                    cursor.execute(create_database_sql)
                connection.commit()
        except Exception:
            pass
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(self._create_users_table_sql())
                cursor.execute(self._create_sessions_table_sql())
                cursor.execute(self._create_projects_table_sql())
            connection.commit()
        self._migrate_projects_table()

    def _migrate_projects_table(self) -> None:
        sql = (
            "SELECT COUNT(*) FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND COLUMN_NAME = 'owner_user_id'"
        )
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, (self.database, self.project_table_name))
                row = cursor.fetchone()
            connection.commit()
        if row and row[0]:
            return
        with self._connect(include_database=True) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"ALTER TABLE `{self.project_table_name}` "
                    "ADD COLUMN owner_user_id VARCHAR(64) NULL AFTER project_id"
                )
                cursor.execute(
                    f"CREATE INDEX idx_projects_owner_updated ON `{self.project_table_name}` (owner_user_id, updated_at)"
                )
            connection.commit()

    def _validate_identifiers(self) -> None:
        for identifier_name, value in (
            ("MYSQL_DATABASE", self.database),
            ("MYSQL_TABLE", self.project_table_name),
            ("USERS_TABLE", self.user_table_name),
            ("SESSIONS_TABLE", self.session_table_name),
        ):
            if not self._VALID_IDENTIFIER.match(value):
                raise ValueError(
                    f"{identifier_name} must contain only letters, numbers, and underscores, and cannot start with a number."
                )

    def _create_users_table_sql(self) -> str:
        return (
            f"CREATE TABLE IF NOT EXISTS `{self.user_table_name}` ("
            "user_id VARCHAR(64) NOT NULL PRIMARY KEY,"
            "username VARCHAR(128) NOT NULL UNIQUE,"
            "display_name VARCHAR(255) NOT NULL,"
            "password_hash VARCHAR(255) NOT NULL,"
            "password_salt VARCHAR(255) NOT NULL,"
            "created_at DATETIME(6) NOT NULL,"
            "updated_at DATETIME(6) NOT NULL"
            ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"
        )

    def _create_sessions_table_sql(self) -> str:
        return (
            f"CREATE TABLE IF NOT EXISTS `{self.session_table_name}` ("
            "session_id VARCHAR(64) NOT NULL PRIMARY KEY,"
            "user_id VARCHAR(64) NOT NULL,"
            "token_hash VARCHAR(128) NOT NULL UNIQUE,"
            "created_at DATETIME(6) NOT NULL,"
            "expires_at DATETIME(6) NULL,"
            "INDEX idx_sessions_user_id (user_id)"
            ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"
        )

    def _create_projects_table_sql(self) -> str:
        return (
            f"CREATE TABLE IF NOT EXISTS `{self.project_table_name}` ("
            "project_id VARCHAR(64) NOT NULL PRIMARY KEY,"
            "owner_user_id VARCHAR(64) NOT NULL,"
            "created_at DATETIME(6) NOT NULL,"
            "updated_at DATETIME(6) NOT NULL,"
            "project_json JSON NOT NULL,"
            "INDEX idx_projects_owner_updated (owner_user_id, updated_at)"
            ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"
        )


def build_project_store(settings: Settings) -> ProjectStore:
    backend = settings.project_store_backend
    if backend == "memory":
        return InMemoryProjectStore()
    if backend == "mysql" or (backend == "auto" and settings.mysql_configured):
        if not settings.mysql_configured:
            raise ValueError("MySQL persistence is enabled, but MYSQL_HOST, MYSQL_USER, or MYSQL_DATABASE is missing.")
        return MySQLProjectStore(
            host=settings.mysql_host or "",
            port=settings.mysql_port,
            user=settings.mysql_user or "",
            password=settings.mysql_password,
            database=settings.mysql_database or "",
            table_name=settings.mysql_table,
            connect_timeout_seconds=settings.mysql_connect_timeout_seconds,
        )
    return InMemoryProjectStore()


def _load_pymysql():
    try:
        return importlib.import_module("pymysql")
    except ImportError as exc:
        raise RuntimeError("PyMySQL is not installed. Run `python -m pip install -e .[dev]` to enable MySQL persistence.") from exc


def _decode_payload(value: str | bytes | bytearray) -> str:
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8")
    return value


def _utc_to_naive(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _naive_to_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc)
    return value.replace(tzinfo=timezone.utc)


def _project_summary(project: CompositionProject) -> ProjectSummary:
    return ProjectSummary(
        project_id=project.project_id,
        title=project.arrangement.title or project.project_id,
        mode=project.mode,
        created_at=project.created_at,
        updated_at=project.updated_at,
        genre=project.spec.genre,
        render_status=project.latest_render.status if project.latest_render else None,
        has_lyrics=bool(project.lyrics and project.lyrics.candidates),
    )


def _user_from_row(row) -> UserAccount | None:
    if not row:
        return None
    return UserAccount(
        user_id=row[0],
        username=row[1],
        display_name=row[2],
        password_hash=row[3],
        password_salt=row[4],
        created_at=_naive_to_utc(row[5]),
        updated_at=_naive_to_utc(row[6]),
    )
