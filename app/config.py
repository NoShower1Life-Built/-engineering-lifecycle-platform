from functools import lru_cache
from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    database_url: str
    nexus_internal_token: SecretStr
    tinyd_base_url: str
    tinyd_token: SecretStr
    webhook_secret: SecretStr
    database_pool_min_size: int = 1
    database_pool_max_size: int = 10
    tinyd_timeout_seconds: float = 10.0
    max_spec_bytes: int = 262_144

    @field_validator("database_url")
    @classmethod
    def require_postgres(cls, value: str) -> str:
        if not value.startswith(("postgresql://", "postgres://")):
            raise ValueError("DATABASE_URL must use PostgreSQL")
        return value

    @field_validator("tinyd_base_url")
    @classmethod
    def validate_tinyd_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("TINYD_BASE_URL must be an HTTP(S) URL")
        return value.rstrip("/")

@lru_cache
def get_settings() -> Settings:
    return Settings()
