"""Typed environment configuration.

Every tunable lives here; nothing elsewhere reads os.environ directly.
Secrets are never logged (see observability.redact).
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from functools import lru_cache


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    return int(raw) if raw not in (None, "") else default


def _str(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    # Runtime
    env: str = field(default_factory=lambda: _str("ECHOSELF_ENV", "local"))  # local | production
    database_url: str = field(default_factory=lambda: _str("DATABASE_URL", "sqlite:///var/echoself.db"))
    secret_key: str = field(default_factory=lambda: _str("SECRET_KEY", ""))
    public_base_url: str = field(default_factory=lambda: _str("PUBLIC_BASE_URL", "http://localhost:8000"))
    media_dir: str = field(default_factory=lambda: _str("MEDIA_DIR", "var/media"))
    log_level: str = field(default_factory=lambda: _str("LOG_LEVEL", "INFO"))

    # Providers: each is swappable; "sim"/"local" needs no credentials.
    telephony_provider: str = field(default_factory=lambda: _str("TELEPHONY_PROVIDER", "sim"))
    voice_provider: str = field(default_factory=lambda: _str("VOICE_PROVIDER", "sim"))
    speech_provider: str = field(default_factory=lambda: _str("SPEECH_PROVIDER", "sim"))
    llm_provider: str = field(default_factory=lambda: _str("LLM_PROVIDER", "local"))

    twilio_account_sid: str = field(default_factory=lambda: _str("TWILIO_ACCOUNT_SID", ""))
    twilio_auth_token: str = field(default_factory=lambda: _str("TWILIO_AUTH_TOKEN", ""))
    twilio_from_number: str = field(default_factory=lambda: _str("TWILIO_FROM_NUMBER", ""))
    twilio_verify_service_sid: str = field(default_factory=lambda: _str("TWILIO_VERIFY_SERVICE_SID", ""))

    elevenlabs_api_key: str = field(default_factory=lambda: _str("ELEVENLABS_API_KEY", ""))
    deepgram_api_key: str = field(default_factory=lambda: _str("DEEPGRAM_API_KEY", ""))
    openai_api_key: str = field(default_factory=lambda: _str("OPENAI_API_KEY", ""))
    openai_model: str = field(default_factory=lambda: _str("OPENAI_MODEL", "gpt-4o-mini"))

    # Cost & safety controls
    kill_switch: bool = field(default_factory=lambda: _bool("ECHOSELF_KILL_SWITCH", False))
    max_calls_per_user_per_day: int = field(default_factory=lambda: _int("MAX_CALLS_PER_USER_PER_DAY", 20))
    max_call_seconds: int = field(default_factory=lambda: _int("MAX_CALL_SECONDS", 300))
    max_calls_per_occurrence: int = field(default_factory=lambda: _int("MAX_CALLS_PER_OCCURRENCE", 3))
    min_minutes_between_calls: int = field(default_factory=lambda: _int("MIN_MINUTES_BETWEEN_CALLS", 5))
    ring_timeout_seconds: int = field(default_factory=lambda: _int("RING_TIMEOUT_SECONDS", 45))
    dispatch_max_attempts: int = field(default_factory=lambda: _int("DISPATCH_MAX_ATTEMPTS", 3))
    lease_seconds: int = field(default_factory=lambda: _int("LEASE_SECONDS", 120))
    estimated_cost_cents_per_call_minute: int = field(
        default_factory=lambda: _int("EST_COST_CENTS_PER_CALL_MINUTE", 9)
    )

    # Uploads
    max_voice_sample_bytes: int = field(default_factory=lambda: _int("MAX_VOICE_SAMPLE_BYTES", 10_000_000))
    min_voice_samples: int = field(default_factory=lambda: _int("MIN_VOICE_SAMPLES", 3))

    # Worker
    scheduler_tick_seconds: float = field(
        default_factory=lambda: float(_str("SCHEDULER_TICK_SECONDS", "1.0"))
    )

    @property
    def is_local(self) -> bool:
        return self.env != "production"

    def resolved_secret_key(self) -> str:
        if self.secret_key:
            return self.secret_key
        if self.env == "production":
            raise RuntimeError("SECRET_KEY is required in production")
        # Local dev: stable per-process ephemeral key.
        return _EPHEMERAL_KEY


_EPHEMERAL_KEY = secrets.token_hex(32)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """Used by tests to re-read environment variables."""
    get_settings.cache_clear()
