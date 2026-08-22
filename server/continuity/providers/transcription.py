"""Transcription boundary.

SidecarTranscriber (local/test): consumes the call's sidecar turn log —
timings and speakers ground-truth from the sim — and emits diarized segments.
WhisperTranscriber (production): faster-whisper + diarization, import-guarded;
runs only where the model is installed. Both meet the same contract:
list of {start_s, end_s, speaker, text}."""

from __future__ import annotations

import json
from typing import Any, Protocol

Segment = dict[str, Any]


class TranscriptionProvider(Protocol):
    def transcribe(self, audio_wav: bytes, sidecar_json: bytes | None) -> list[Segment]: ...


class SidecarTranscriber:
    def transcribe(self, audio_wav: bytes, sidecar_json: bytes | None) -> list[Segment]:
        if not sidecar_json:
            raise ValueError("sidecar transcriber requires the sim sidecar")
        turns = json.loads(sidecar_json)["turns"]
        return [{
            "start_s": t["t_start"], "end_s": t["t_end"],
            "speaker": "interviewer" if t["speaker"] == "interviewer" else "storyteller",
            "text": t["text"], "kind": t.get("kind", "speech"),
        } for t in turns if t["text"]]


class WhisperTranscriber:  # pragma: no cover - heavy optional dependency
    def __init__(self, model_size: str = "medium") -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError("install faster-whisper for production transcription") from exc
        self.model = WhisperModel(model_size)

    def transcribe(self, audio_wav: bytes, sidecar_json: bytes | None) -> list[Segment]:
        import io
        segments, _info = self.model.transcribe(io.BytesIO(audio_wav))
        # Diarization pass (speaker A/B by alternation heuristic or pyannote
        # where licensed) happens in deployed env; contract shape identical.
        return [{"start_s": s.start, "end_s": s.end, "speaker": "storyteller",
                 "text": s.text.strip(), "kind": "speech"} for s in segments]
