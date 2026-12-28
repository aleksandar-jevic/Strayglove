"""Application settings loaded from environment / .env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = Field(default="Strayglove", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    host: str = Field(default="127.0.0.1", alias="HOST")
    port: int = Field(default=8000, alias="PORT")
    cors_origins: str = Field(default="*", alias="CORS_ORIGINS")
    data_dir: Path = Field(default=Path("data"), alias="DATA_DIR")

    assistant: Literal["auto", "openai", "offline"] = Field(default="auto", alias="ASSISTANT")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")
    openai_base_url: str | None = Field(default=None, alias="OPENAI_BASE_URL")
    openai_reasoning_effort: str | None = Field(default=None, alias="OPENAI_REASONING_EFFORT")
    openai_timeout: float = Field(default=60, alias="OPENAI_TIMEOUT")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def has_api_key(self) -> bool:
        key = self.openai_api_key.strip()
        return bool(key) and not key.startswith("sk-your-key")

    @property
    def uses_model(self) -> bool:
        """auto: use the model when a key is set, otherwise the offline keyword reader."""
        return self.assistant == "openai" or (self.assistant == "auto" and self.has_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
