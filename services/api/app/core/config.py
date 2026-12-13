from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    data_dir: str = "./.clipforge-data"
    storage_dir: str = "./.clipforge-data/media"
    database_url: str = "sqlite:///./.clipforge-data/clipforge.db"
    max_upload_mb: int = Field(default=2048, ge=1, le=2048)
    environment: Literal["development", "production"] = "development"
    web_origin: str = "http://localhost:3000"
    ffmpeg_path: str | None = None
    ffprobe_path: str | None = None

    @field_validator("host")
    @classmethod
    def localhost_only(cls, value: str) -> str:
        if value.casefold() not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("The API must bind to localhost")
        return value

    @field_validator("web_origin")
    @classmethod
    def local_web_origin_only(cls, value: str) -> str:
        parsed = urlparse(value)
        if (
            parsed.scheme not in {"http", "https"}
            or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
            or parsed.path not in {"", "/"}
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("The web origin must be a localhost origin")
        return value.rstrip("/")

    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="CLIPFORGE_", extra="ignore", case_sensitive=False
    )


settings = Settings()
