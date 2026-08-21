from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


@dataclass(frozen=True)
class Settings:
    app_env: str
    database_url: str
    redis_url: str
    archive_root: Path
    obsidian_root: Path
    sources_file: Path
    app_secret: str
    web_host: str
    web_port: int
    fetch_user_agent: str
    fetch_timeout_seconds: int
    fetch_article_body: bool
    translation_enabled: bool
    translation_provider: str
    translation_timeout_seconds: int
    max_article_bytes: int
    enable_ai: bool
    ai_base_url: str
    ai_api_key: str
    ai_model: str


def get_settings() -> Settings:
    return Settings(
        app_env=os.getenv("APP_ENV", "local"),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./data/globalnews.db"),
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        archive_root=_path(os.getenv("ARCHIVE_ROOT", "./archive")),
        obsidian_root=_path(os.getenv("OBSIDIAN_ROOT", "./obsidian")),
        sources_file=_path(os.getenv("SOURCES_FILE", "./sources/sources.yaml")),
        app_secret=os.getenv("APP_SECRET", "change-me"),
        web_host=os.getenv("WEB_HOST", "0.0.0.0"),
        web_port=int(os.getenv("WEB_PORT", "8787")),
        fetch_user_agent=os.getenv("FETCH_USER_AGENT", "GlobalNewsBot/0.1"),
        fetch_timeout_seconds=int(os.getenv("FETCH_TIMEOUT_SECONDS", "25")),
        fetch_article_body=os.getenv("FETCH_ARTICLE_BODY", "true").lower() == "true",
        translation_enabled=os.getenv("TRANSLATION_ENABLED", "true").lower() == "true",
        translation_provider=os.getenv("TRANSLATION_PROVIDER", "google").lower(),
        translation_timeout_seconds=int(os.getenv("TRANSLATION_TIMEOUT_SECONDS", "12")),
        max_article_bytes=int(os.getenv("MAX_ARTICLE_BYTES", "5000000")),
        enable_ai=os.getenv("ENABLE_AI", "false").lower() == "true",
        ai_base_url=os.getenv("AI_BASE_URL", ""),
        ai_api_key=os.getenv("AI_API_KEY", ""),
        ai_model=os.getenv("AI_MODEL", ""),
    )
