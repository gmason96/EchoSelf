"""Provider registry: resolves configured providers, caching one instance each."""

from __future__ import annotations

from functools import lru_cache

from ..config import get_settings
from .base import LLMProvider, SpeechProvider, TelephonyProvider, VoiceProvider
from .sim import LocalLLMProvider, SimSpeechProvider, SimTelephonyProvider, SimVoiceProvider


@lru_cache(maxsize=1)
def get_telephony_provider() -> TelephonyProvider:
    if get_settings().telephony_provider == "twilio":
        from .twilio import TwilioTelephonyProvider

        return TwilioTelephonyProvider()
    return SimTelephonyProvider()


@lru_cache(maxsize=1)
def get_voice_provider() -> VoiceProvider:
    if get_settings().voice_provider == "elevenlabs":
        from .elevenlabs import ElevenLabsVoiceProvider

        return ElevenLabsVoiceProvider()
    return SimVoiceProvider()


@lru_cache(maxsize=1)
def get_speech_provider() -> SpeechProvider:
    # Deepgram/AssemblyAI streaming adapters slot in here; the MVP conversation
    # path is text-turn based (browser STT locally, provider STT when wired).
    return SimSpeechProvider()


@lru_cache(maxsize=1)
def get_llm_provider() -> LLMProvider:
    if get_settings().llm_provider == "openai":
        from .openai_llm import OpenAILLMProvider

        return OpenAILLMProvider()
    return LocalLLMProvider()


def reset_provider_cache() -> None:
    get_telephony_provider.cache_clear()
    get_voice_provider.cache_clear()
    get_speech_provider.cache_clear()
    get_llm_provider.cache_clear()
