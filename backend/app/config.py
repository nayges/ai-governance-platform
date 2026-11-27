"""Application configuration loaded from environment variables (never from source code)."""
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Governance Platform"
    # demo: no login; the UI picks one of the seeded FICTIONAL personas (X-Demo-User). Bind to localhost only.
    # production: every /api route except health/meta needs a personal API key or an OIDC bearer token.
    app_mode: Literal["demo", "production"] = "demo"
    database_url: str = "postgresql+psycopg://governance:governance_local_dev@localhost:5432/governance"
    sample_data_dir: str = "../sample-data"

    # Personal API keys for production: "user_id:key,user_id:key". The role comes from the users table.
    user_api_keys: SecretStr | None = None

    # Optional OIDC adapter (bearer JWT, RS256/ES256 via JWKS). Disabled unless issuer + audience + JWKS URL are set.
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    oidc_jwks_url: str | None = None
    oidc_email_claim: str = "email"
    oidc_timeout_s: float = Field(default=5.0, gt=0, le=30)
    oidc_jwks_cache_s: int = Field(default=600, ge=0)

    # Optional HMAC key used to sign audit exports (the hash chain is always included).
    audit_export_signing_key: SecretStr | None = None

    # Review cadence (days) by internal risk tier; reminder look-ahead window.
    review_cadence_days_low: int = Field(default=365, ge=1)
    review_cadence_days_medium: int = Field(default=180, ge=1)
    review_cadence_days_high: int = Field(default=90, ge=1)
    review_cadence_days_unacceptable: int = Field(default=30, ge=1)
    reminder_window_days: int = Field(default=30, ge=0, le=365)

    cors_origins: str = "http://localhost:5330,http://127.0.0.1:5330,http://localhost:8080"
    rate_limit_per_minute: int = Field(default=600, ge=1)
    max_request_bytes: int = Field(default=1_000_000, ge=1024)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def oidc_enabled(self) -> bool:
        return bool(self.oidc_issuer and self.oidc_audience and self.oidc_jwks_url)

    def cadence_days(self, tier: str | None) -> int:
        return {"low": self.review_cadence_days_low, "medium": self.review_cadence_days_medium,
                "high": self.review_cadence_days_high, "unacceptable": self.review_cadence_days_unacceptable
                }.get(tier or "", self.review_cadence_days_high)


@lru_cache
def get_settings() -> Settings:
    return Settings()
