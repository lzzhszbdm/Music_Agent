from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Music Agent MVP"
    use_mocks: bool = Field(default=True, alias="MUSIC_AGENT_USE_MOCKS")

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

    @property
    def has_openai(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def has_suno(self) -> bool:
        return bool(self.suno_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
