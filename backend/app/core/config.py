from __future__ import annotations

from functools import lru_cache

from cryptography.fernet import Fernet
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "WB Ad Intelligence"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./wb_ad_intelligence.db"
    app_secret_key: str = "local-dev-admin-token-change-me"
    token_encryption_key: str = ""
    admin_username: str = "admin"
    admin_password: str = "demo-admin"
    wb_api_token: str = ""
    wb_promotion_api_token: str = ""
    wb_analytics_api_token: str = ""
    wb_api_read_only: bool = True
    enable_wb_write_actions: bool = False
    default_timezone: str = "Europe/Moscow"
    default_currency: str = "RUB"
    public_collection_enabled: bool = False
    public_collection_min_interval_seconds: float = 10.0
    public_collection_cache_seconds: int = 3600
    public_collection_artifact_dir: str = "runtime/competitor-evidence"
    playwright_headless: bool = True
    competitor_collection_max_concurrency: int = Field(default=1, ge=1, le=1)
    competitor_collection_timeout_seconds: float = 45.0
    competitor_max_search_pages: int = 3
    competitor_evidence_retention_days: int = 14
    competitor_failure_pause_threshold: int = 5
    competitor_evidence_dir: str = "runtime/competitor-evidence"
    demo_mode: bool = True
    scheduler_enabled: bool = True
    log_level: str = "INFO"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    request_timeout_seconds: float = 20.0
    external_response_max_bytes: int = 10_000_000
    session_ttl_seconds: int = 28_800
    login_rate_limit_attempts: int = 5
    login_rate_limit_window_seconds: int = 300
    database_pool_size: int = 5
    database_max_overflow: int = 10
    default_page_size: int = 25
    max_page_size: int = 100

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    def validate_write_guard(self) -> None:
        if self.enable_wb_write_actions and self.wb_api_read_only:
            raise ValueError("WB write actions cannot be enabled while WB_API_READ_ONLY=true")

    def validate_runtime_security(self) -> None:
        self.validate_write_guard()
        if any(origin == "*" for origin in self.cors_origins):
            raise ValueError("CORS_ORIGINS must list explicit origins; wildcard is not allowed")
        if self.token_encryption_key:
            try:
                Fernet(self.token_encryption_key.encode())
            except ValueError as exc:
                raise ValueError("TOKEN_ENCRYPTION_KEY must be a valid Fernet key") from exc
        if self.demo_mode:
            return
        problems: list[str] = []
        if not self.admin_password or self.admin_password == "demo-admin":
            problems.append("ADMIN_PASSWORD must be configured and cannot use the Demo password")
        if (
            not self.app_secret_key
            or self.app_secret_key == "local-dev-admin-token-change-me"
            or len(self.app_secret_key) < 32
        ):
            problems.append("APP_SECRET_KEY must be a non-default value of at least 32 characters")
        if not self.token_encryption_key:
            problems.append("TOKEN_ENCRYPTION_KEY is required outside Demo mode")
        if "postgresql" in self.database_url and any(
            marker in self.database_url for marker in ("//wb:wb@", "//wb:change-me-local@")
        ):
            problems.append("DATABASE_URL cannot use the Demo PostgreSQL password")
        if problems:
            raise ValueError("Unsafe non-Demo configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_runtime_security()
    return settings
