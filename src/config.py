from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Gemini
    gemini_api_key: str
    gemini_model: str = "gemini-2.0-flash"
    gemini_max_output_tokens: int = 8192
    gemini_temperature: float = Field(0.2, ge=0.0, le=2.0)

    # Service auth
    service_api_key: str

    # Network / TLS
    service_port: int = 8443
    ssl_cert_path: str = "/app/certs/server.crt"
    ssl_key_path: str = "/app/certs/server.key"

    # Logging
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["console", "json"] = "console"

    # External data sources
    ncbi_api_key: str = ""
    ncbi_email: str = "ardent-bioclaw@example.com"
    omim_api_key: str = ""

    # Proxies
    http_proxy: str = ""
    https_proxy: str = ""

    # Skill registry
    disabled_skills: str = ""
    max_concurrent_skills: int = 4
    skill_timeout_seconds: int = 30

    @field_validator("gemini_api_key", "service_api_key", mode="before")
    @classmethod
    def _require_non_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("must be set in .env")
        return v.strip()

    @property
    def disabled_skill_set(self) -> set[str]:
        return {s.strip() for s in self.disabled_skills.split(",") if s.strip()}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
