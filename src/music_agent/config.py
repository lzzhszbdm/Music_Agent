from functools import lru_cache
from typing import Literal, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Music Agent MVP"
    environment: str = Field(default="development", alias="MUSIC_AGENT_ENVIRONMENT")
    use_mocks: bool = Field(default=True, alias="MUSIC_AGENT_USE_MOCKS")
    project_store_backend: Literal["auto", "memory", "mysql"] = Field(default="auto", alias="MUSIC_AGENT_STORE_BACKEND")
    session_ttl_hours: int = Field(default=168, alias="MUSIC_AGENT_SESSION_TTL_HOURS")
    login_rate_limit_per_minute: int = Field(default=10, alias="MUSIC_AGENT_LOGIN_RATE_LIMIT_PER_MINUTE")
    mutation_rate_limit_per_minute: int = Field(default=20, alias="MUSIC_AGENT_MUTATION_RATE_LIMIT_PER_MINUTE")
    sentry_dsn: Optional[str] = Field(default=None, alias="SENTRY_DSN")

    openai_api_key: Optional[str] = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-5.1", alias="OPENAI_MODEL")
    openai_base_url: str = Field(default="https://api.openai.com/v1", alias="OPENAI_BASE_URL")
    openai_api_style: str = Field(default="auto", alias="OPENAI_API_STYLE")

    suno_api_key: Optional[str] = Field(default=None, alias="SUNO_API_KEY")
    suno_base_url: str = Field(default="https://www.suno-api.io", alias="SUNO_BASE_URL")
    suno_model: str = Field(default="suno-v5-5", alias="SUNO_MODEL")
    suno_callback_url: Optional[str] = Field(default=None, alias="SUNO_CALLBACK_URL")
    suno_poll_interval_seconds: int = Field(default=5, alias="SUNO_POLL_INTERVAL_SECONDS")
    suno_max_wait_seconds: int = Field(default=180, alias="SUNO_MAX_WAIT_SECONDS")

    mysql_host: Optional[str] = Field(default=None, alias="MYSQL_HOST")
    mysql_port: int = Field(default=3306, alias="MYSQL_PORT")
    mysql_user: Optional[str] = Field(default=None, alias="MYSQL_USER")
    mysql_password: Optional[str] = Field(default=None, alias="MYSQL_PASSWORD")
    mysql_database: Optional[str] = Field(default=None, alias="MYSQL_DATABASE")
    mysql_table: str = Field(default="composition_projects", alias="MYSQL_TABLE")
    mysql_connect_timeout_seconds: int = Field(default=5, alias="MYSQL_CONNECT_TIMEOUT_SECONDS")
    bootstrap_users: str = Field(default="", alias="MUSIC_AGENT_BOOTSTRAP_USERS")

    @property
    def has_openai(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def has_suno(self) -> bool:
        return bool(self.suno_api_key)

    @property
    def mysql_configured(self) -> bool:
        return bool(self.mysql_host and self.mysql_user and self.mysql_database)

    @property
    def sessions_enabled(self) -> bool:
        return self.session_ttl_hours > 0


@lru_cache
def get_settings() -> Settings:
    return Settings()
