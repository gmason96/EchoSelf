"""Provider interfaces.

Domain logic depends only on these Protocols; concrete adapters (Twilio,
ElevenLabs, Deepgram, OpenAI) and local simulators are interchangeable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class DialResult:
    provider_call_id: str
    accepted: bool
    failure_code: str | None = None
    failure_message: str | None = None


@dataclass
class VerificationStart:
    verification_id: str
    # Local simulator surfaces the code so the dev can complete the flow
    # without SMS. Real providers never return it.
    debug_code: str | None = None


@dataclass
class SynthesisResult:
    audio_path: str | None  # stored media path, None when browser-side TTS is used
    mime_type: str
    voice_id: str
    characters: int


@dataclass
class AgentTurn:
    """One assistant step: things to say + tools it wants to run."""

    say: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)  # {name, args}
    should_end_call: bool = False


class TelephonyProvider(Protocol):
    name: str

    def start_verification(self, e164: str) -> VerificationStart: ...
    def check_verification(self, verification_id: str, code: str) -> bool: ...
    def dial(self, *, to_e164: str, call_run_id: str, callback_base_url: str) -> DialResult: ...
    def hangup(self, provider_call_id: str) -> None: ...


class VoiceProvider(Protocol):
    name: str

    def create_voice(self, *, user_id: str, sample_paths: list[str]) -> str:
        """Returns provider voice id."""
        ...

    def synthesize(self, *, voice_id: str | None, text: str) -> SynthesisResult: ...
    def delete_voice(self, voice_id: str) -> None: ...


class SpeechProvider(Protocol):
    name: str

    def transcribe(self, *, audio_path: str, mime_type: str) -> str: ...


class LLMProvider(Protocol):
    name: str

    def interpret_reminder(self, *, text: str, timezone: str, now_utc: Any,
                           default_offset_minutes: int, default_style: str) -> Any:
        """Returns domain.interpret.InterpretedReminder."""
        ...

    def conversation_turn(self, *, context: dict[str, Any],
                          transcript: list[dict[str, str]], user_text: str | None) -> AgentTurn:
        """Decide what the assistant says/does next. user_text None => opening turn."""
        ...

    def summarize_call(self, *, transcript: list[dict[str, str]], outcome: str) -> str: ...
