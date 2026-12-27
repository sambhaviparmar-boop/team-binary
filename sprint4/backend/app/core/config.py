from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

from pydantic_settings import BaseSettings, SettingsConfigDict

SPRINT4_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"

# Load the shared Sprint 4 settings for legacy Sprint 1 data loaders that read
# DATABASE_URL directly from the process environment. Existing runtime values
# take precedence, and BaseSettings also reads this file explicitly below.
load_dotenv(SPRINT4_ENV_FILE, override=False, interpolate=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FREIGHTIQ_",
        env_file=SPRINT4_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "FreightIQ Sprint 4 API"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    forecast_history_database_url: str | None = None
    forecast_history_schema: str = "sprint4"

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
