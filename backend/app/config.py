"""Settings, read from environment variables or the `.env` file in the repository root."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    city_url: str
    city_key: SecretStr
    database_url: SecretStr

    city_requests_per_second: int = 8
    city_timeout_seconds: float = 15.0

    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model_fast: str = ""
    llm_model_strong: str = ""
    llm_model_judge: str = ""

    session_secret: SecretStr = SecretStr("")
    admin_email: str = ""
    admin_password: SecretStr = SecretStr("")

    @property
    def async_database_url(self) -> str:
        """Hosts give a plain `postgres://` address. SQLAlchemy needs the driver's name in it."""
        _, _, address = self.database_url.get_secret_value().partition("://")
        return f"postgresql+asyncpg://{address}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
