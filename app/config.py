from functools import lru_cache

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    nexus_internal_token: SecretStr
    tinyd_base_url: str
    tinyd_nexus_service_secret: SecretStr
    tinyd_delegated_subject: str = "engineering-lifecycle-platform"
    tinyd_timeout_seconds: float = 10.0
    max_request_bytes: int = 262_144

    @field_validator("nexus_internal_token")
    @classmethod
    def validate_nexus_token(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if len(raw.encode("utf-8")) < 32 or raw.lower().startswith(("replace-with-", "change-me", "changeme")):
            raise ValueError("NEXUS_INTERNAL_TOKEN must be a non-placeholder secret of at least 32 bytes")
        return value

    @field_validator("tinyd_nexus_service_secret")
    @classmethod
    def validate_tinyd_secret(cls, value: SecretStr) -> SecretStr:
        raw = value.get_secret_value()
        if len(raw.encode("utf-8")) < 32 or raw.lower().startswith(("replace-with-", "change-me", "changeme")):
            raise ValueError("TINYD_NEXUS_SERVICE_SECRET must be a non-placeholder secret of at least 32 bytes")
        return value

    @field_validator("tinyd_base_url")
    @classmethod
    def validate_tinyd_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("TINYD_BASE_URL must be an HTTP(S) URL")
        return value.rstrip("/")

    @model_validator(mode="after")
    def require_distinct_service_credential(self) -> "Settings":
        if self.nexus_internal_token.get_secret_value() == self.tinyd_nexus_service_secret.get_secret_value():
            raise ValueError("NEXUS_INTERNAL_TOKEN and TINYD_NEXUS_SERVICE_SECRET must be distinct")
        return self

    @field_validator("tinyd_delegated_subject")
    @classmethod
    def validate_delegated_subject(cls, value: str) -> str:
        if not value.strip() or value != value.strip() or len(value) > 256:
            raise ValueError("TINYD_DELEGATED_SUBJECT must contain 1..256 characters without surrounding whitespace")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
