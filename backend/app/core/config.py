from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="FORESTRY_", case_sensitive=False, extra="ignore"
    )

    app_name: str = "智林经纬"
    environment: str = "development"
    database_url: str
    secret_key: str
    access_token_minutes: int = 30
    refresh_token_days: int = 7
    cors_origins: str = "http://localhost:5173"
    upload_dir: Path = Path("./data/uploads")
    max_upload_mb: int = 10
    recognition_max_upload_mb: int = 20
    geo_max_upload_mb: int = 2048
    geo_preview_threshold_mb: int = 60
    ocr_service_url: str | None = None
    ocr_service_api_key: str = ""
    ocr_service_timeout_seconds: int = 60
    dbh_annual_growth_limit: float = 5.0
    height_annual_growth_limit: float = 3.0
    demo_password: str = "Forestry@2026"
    docs_enabled: bool | None = None

    @field_validator("secret_key")
    @classmethod
    def validate_secret(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("FORESTRY_SECRET_KEY 必须至少包含 32 个字符")
        return value

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def open_docs(self) -> bool:
        if self.docs_enabled is not None:
            return self.docs_enabled
        return self.environment != "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
