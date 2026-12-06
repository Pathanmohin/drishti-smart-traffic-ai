"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Resolve repository root: backend/app/core/config.py -> parents[3]
PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE_PATH = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """Centralized application settings backed by environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    APP_NAME: str = "Smart Traffic AI"
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    CITY_DEFAULT: str = "Jaipur"
    STATE_DEFAULT: str = "Rajasthan"
    TIMEZONE: str = "Asia/Kolkata"

    # Server
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    CORS_ORIGINS: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://localhost:8080",
            "http://127.0.0.1:8080",
        ]
    )

    # Security & JWT
    JWT_SECRET_KEY: str = "CHANGE_ME_GENERATE_RANDOM_48_CHAR_SECRET"
    JWT_REFRESH_SECRET_KEY: str = "CHANGE_ME_GENERATE_DIFFERENT_48_CHAR_SECRET"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    FIELD_ENCRYPTION_KEY: str = ""

    # PostgreSQL
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "smart_traffic_ai"
    POSTGRES_USER: str = "traffic_admin"
    POSTGRES_PASSWORD: str = ""
    DATABASE_URL: str = (
        "postgresql+asyncpg://traffic_admin:password@localhost:5432/smart_traffic_ai"
    )
    DATABASE_URL_SYNC: str = (
        "postgresql+psycopg://traffic_admin:password@localhost:5432/smart_traffic_ai"
    )

    # Evidence Storage
    EVIDENCE_BASE_PATH: str = "./storage/evidence"
    EVIDENCE_RETENTION_DAYS: int = 30
    MAX_EVIDENCE_STORAGE_GB: int = 20

    # Government Integration Flags (disabled in local development)
    ENABLE_REAL_VAHAN_API: bool = False
    ENABLE_REAL_ECHALLAN_API: bool = False
    SIMULATE_CHALLAN_IN_DEV: bool = True

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> List[str]:
        """Support comma-separated CORS origins in .env as well as JSON lists."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        return []

    @property
    def resolved_evidence_path(self) -> Path:
        """Return an absolute Path for evidence storage."""
        path = Path(self.EVIDENCE_BASE_PATH)
        if not path.is_absolute():
            path = (PROJECT_ROOT / path).resolve()
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
