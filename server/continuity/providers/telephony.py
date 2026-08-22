"""Telephony boundary.

SimTelephony conducts a full turn-based call between the InterviewerEngine
and a scripted persona, then synthesizes REAL audio bytes (ffmpeg) whose
duration matches the conversation clock — so everything downstream (storage,
encryption, transcription timing, redaction cuts) operates on genuine audio,
not empty placeholders.

TwilioTelephony is the production adapter skeleton: real calls are a HARD
STOP in this environment and the adapter refuses to construct without
credentials. The media-streams voice loop plugs the same Engine contract.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from ..config import settings
from ..services.interviewer import EngineOut, InterviewerEngine, ParentTurn


@dataclass
class TurnRecord:
    speaker: str  # interviewer | parent
    text: str
    kind: str
    t_start: float
    t_end: float


@dataclass
class CallResult:
    turns: list[TurnRecord]
    duration_s: float
    consent_granted: bool
    consent_reply: str
    consent_at_s: float
    revocations: list[dict[str, float | str]]
    hangup_mid: bool
    robot_suspicion: bool
    quality_flag: str  # ok | landline_degraded
    audio_wav: bytes

    def sidecar_json(self) -> bytes:
        return json.dumps({
            "turns": [t.__dict__ for t in self.turns],
            "duration_s": self.duration_s,
            "quality_flag": self.quality_flag,
        }).encode()


class Persona(Protocol):
    landline: bool

    def reply(self, engine_out: EngineOut, turn_index: int) -> ParentTurn: ...


class TelephonyProvider(Protocol):
    def conduct_call(self, engine: InterviewerEngine, persona: Persona) -> CallResult: ...


@dataclass
class SimTelephony:
    max_turns: int = 40
    generate_audio: bool = True
    _last: CallResult | None = field(default=None, repr=False)

    def conduct_call(self, engine: InterviewerEngine, persona: Persona) -> CallResult:
        turns: list[TurnRecord] = []
        robot = False
        hangup = False

        def rec(speaker: str, text: str, kind: str, start: float, end: float) -> None:
            turns.append(TurnRecord(speaker, text, kind, round(start, 2), round(end, 2)))

        t0 = 0.0
        out = engine.open()
        rec("interviewer", out.text, out.kind, t0, engine.clock_s)

        for i in range(self.max_turns):
            parent = persona.reply(out, i)
            p_start = engine.clock_s + parent.silence_s
            out = engine.step(parent)
            if parent.hangup:
                hangup = True
                break
            if parent.text or parent.silence_s:
                p_end = min(engine._last_parent_span[1], engine.clock_s)
                rec("parent", parent.text, "speech" if parent.text else "silence",
                    p_start, p_end)
            if out.kind == "honest_ai_answer":
                robot = True
            rec("interviewer", out.text, out.kind,
                engine.clock_s - _dur(out.text), engine.clock_s)
            if out.kind in ("close", "end_no_consent", "end_hangup"):
                break

        duration = round(engine.clock_s, 2)
        consent = engine.consent
        quality = "landline_degraded" if getattr(persona, "landline", False) else "ok"
        audio = (_synthesize_wav(duration, landline=quality != "ok")
                 if (self.generate_audio and consent and consent.granted and duration > 0)
                 else b"")
        result = CallResult(
            turns=turns, duration_s=duration,
            consent_granted=bool(consent and consent.granted),
            consent_reply=consent.reply_text if consent else "",
            consent_at_s=consent.at_s if consent else 0.0,
            revocations=[{"start_s": r.start_s, "end_s": r.end_s, "about": r.about}
                         for r in engine.revocations],
            hangup_mid=hangup, robot_suspicion=robot, quality_flag=quality,
            audio_wav=audio,
        )
        self._last = result
        return result


def _dur(text: str) -> float:
    return max(1.5, len(text.split()) / 2.5)


def _synthesize_wav(duration_s: float, *, landline: bool) -> bytes:
    """Real WAV bytes via ffmpeg. Landline calls get 8kHz narrowband — the
    pipeline's quality handling sees an actual artifact of the medium."""
    duration_s = min(max(duration_s, 1.0), 1800.0)
    rate = 8000 if landline else 22050
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "call.wav"
        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-f", "lavfi", "-i", f"anoisesrc=d={duration_s}:c=pink:a=0.3",
               "-ar", str(rate), "-ac", "1", str(out)]
        subprocess.run(cmd, check=True, capture_output=True)  # noqa: S603
        return out.read_bytes()


class TwilioTelephony:  # pragma: no cover - external service, hard-stopped
    def __init__(self) -> None:
        s = settings()
        if not (s.twilio_account_sid and s.twilio_auth_token and s.twilio_from_number):
            raise RuntimeError("real telephony requires Twilio credentials (hard stop)")

    def conduct_call(self, engine: InterviewerEngine, persona: Persona) -> CallResult:
        raise NotImplementedError(
            "production voice loop: Twilio media streams <-> STT/TTS driving the "
            "same InterviewerEngine contract; deployed-env work, not buildable "
            "under the no-real-calls hard stop")
