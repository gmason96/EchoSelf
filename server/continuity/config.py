"""Central configuration. Every externally-influential switch lives here."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CONTINUITY_", env_file=".env", extra="ignore")

    env: str = "dev"  # dev | test | prod
    base_url: str = "http://localhost:8000"
    web_url: str = "http://localhost:5173"

    database_url: str = "postgresql+psycopg://continuity_app:app@127.0.0.1:5432/continuity"
    admin_database_url: str = "postgresql+psycopg://continuity:continuity@127.0.0.1:5432/continuity"

    # Cookies / tokens
    secret_key: str = "dev-only-secret-rotate-me"  # noqa: S105 — dev default; prod env overrides
    session_ttl_seconds: int = 60 * 60 * 24 * 14
    magic_link_ttl_seconds: int = 60 * 30

    # Stripe — TEST MODE until the operator flips the key (hard stop).
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""

    # Twilio — real transport is a hard stop; empty creds force the fake.
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""

    # Object storage: "local" (FS, encrypted) or "s3".
    object_store: str = "local"
    object_store_dir: str = "data/objects"
    s3_bucket: str = ""
    recording_key_b64: str = ""  # Fernet key; generated for dev/test if empty

    # Feature flags
    reminders_enabled: bool = False  # DEFAULT OFF — M4 requirement
    providers: str = "fake"  # fake | real  (real requires creds; hard-stopped)

    # Ops
    rate_limit_per_minute: int = 120
    auth_rate_limit_per_minute: int = 10
    otel_enabled: bool = False


@lru_cache
def settings() -> Settings:
    return Settings()
