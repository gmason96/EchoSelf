"""ElevenLabs voice-cloning / TTS adapter (REST via httpx).

Activated with VOICE_PROVIDER=elevenlabs plus ELEVENLABS_API_KEY.

Endpoints used (verified against ElevenLabs' public API reference):
  - POST /v1/voices/add                (instant voice clone from samples)
  - POST /v1/text-to-speech/{voice_id} (synthesis, mp3)
  - DELETE /v1/voices/{voice_id}       (permanent deletion)
"""

from __future__ import annotations

import logging
import os
import uuid

import httpx

from ..config import get_settings
from ..observability import log
from .base import SynthesisResult

logger = logging.getLogger("echoself.providers.elevenlabs")

_BASE = "https://api.elevenlabs.io"


class ElevenLabsConfigError(RuntimeError):
    pass


class ElevenLabsVoiceProvider:
    name = "elevenlabs"

    def __init__(self) -> None:
        s = get_settings()
        if not s.elevenlabs_api_key:
            raise ElevenLabsConfigError("ELEVENLABS_API_KEY is required for VOICE_PROVIDER=elevenlabs")
        self._headers = {"xi-api-key": s.elevenlabs_api_key}
        self._client = httpx.Client(timeout=60.0)
        self._media_dir = s.media_dir

    def create_voice(self, *, user_id: str, sample_paths: list[str]) -> str:
        files = [
            ("files", (os.path.basename(p), open(p, "rb"), "audio/mpeg")) for p in sample_paths
        ]
        try:
            resp = self._client.post(
                f"{_BASE}/v1/voices/add",
                headers=self._headers,
                data={"name": f"echoself-{user_id[:8]}"},
                files=files,
            )
        finally:
            for _, (_, fh, _) in files:
                fh.close()
        log(logger, logging.INFO, "elevenlabs voice create", status_code=resp.status_code)
        resp.raise_for_status()
        return resp.json()["voice_id"]

    def synthesize(self, *, voice_id: str | None, text: str) -> SynthesisResult:
        if not voice_id:
            raise ElevenLabsConfigError("voice_id required; fallback voice is handled by caller")
        resp = self._client.post(
            f"{_BASE}/v1/text-to-speech/{voice_id}",
            headers=self._headers,
            json={"text": text, "model_id": "eleven_turbo_v2_5"},
        )
        log(logger, logging.INFO, "elevenlabs tts",
            status_code=resp.status_code, characters=len(text))
        resp.raise_for_status()
        os.makedirs(self._media_dir, exist_ok=True)
        rel = f"tts/{uuid.uuid4().hex}.mp3"
        path = os.path.join(self._media_dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(resp.content)
        return SynthesisResult(audio_path=rel, mime_type="audio/mpeg",
                               voice_id=voice_id, characters=len(text))

    def delete_voice(self, voice_id: str) -> None:
        resp = self._client.delete(f"{_BASE}/v1/voices/{voice_id}", headers=self._headers)
        log(logger, logging.INFO, "elevenlabs voice delete",
            voice_id=voice_id, status_code=resp.status_code)
        resp.raise_for_status()
