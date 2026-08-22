"""Recording → transcript → redactions honored → structured stories.

Everything a family later touches passes through here; redactions are applied
to BOTH text and audio before any human ever reviews, and staff QA gates
publication (M6/M7)."""

from __future__ import annotations

import subprocess
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Call, ConsentEvent, Recording, Redaction, Story, Transcript
from ..obs import PIPELINE
from ..providers.objectstore import checksum as sha256
from ..providers.registry import objectstore
from ..providers.transcription import SidecarTranscriber, TranscriptionProvider


class PipelineError(Exception):
    pass


REDACTION_TEXT = "[removed at the storyteller's request]"


def process_recording(db: Session, recording_id: uuid.UUID,
                      transcriber: TranscriptionProvider | None = None) -> Transcript:
    rec = db.get(Recording, recording_id)
    if rec is None:
        raise PipelineError("no such recording")
    call = db.get(Call, rec.call_id)
    assert call is not None
    store = objectstore()
    audio = store.get(rec.object_key)
    sidecar_key = rec.object_key.replace(".wav", ".sidecar.json")
    sidecar = store.get(sidecar_key) if store.list_prefix(sidecar_key) else None

    transcriber = transcriber or SidecarTranscriber()
    segments = transcriber.transcribe(audio, sidecar)
    PIPELINE.labels("transcribe", "ok").inc()

    transcript = Transcript(
        family_id=rec.family_id, recording_id=rec.id, status="qa_pending",
        segments=segments, full_text="\n".join(s["text"] for s in segments))
    db.add(transcript)
    db.flush()

    # Honor every revoke_segment BEFORE anything else sees the material —
    # both the revoked content AND the revocation request itself (which
    # usually names the secret it's protecting).
    revocations = db.execute(select(ConsentEvent).where(
        ConsentEvent.call_id == call.id,
        ConsentEvent.kind == "revoke_segment")).scalars().all()
    spans: list[tuple[float, float]] = []
    for rv in revocations:
        span = _redact_transcript(transcript, float(rv.at_seconds or 0))
        if span is not None:
            spans.append(span)
            red = Redaction(family_id=rec.family_id, transcript_id=transcript.id,
                            start_s=span[0], end_s=span[1], reason="consent_revoked",
                            applied_at=datetime.now(UTC))
            db.add(red)
    spans.extend(_scrub_revoke_requests(transcript))
    if spans:
        redacted = redact_audio(audio, spans)
        new_key = rec.object_key.replace(".wav", ".redacted.wav")
        store.put(new_key, redacted)
        store.delete(rec.object_key)  # the unredacted original must not survive
        rec.object_key = new_key
        rec.byte_size = len(redacted)
        rec.checksum = sha256(redacted)
        cut = sum(e - s for s, e in spans)
        rec.duration_seconds = max(0.0, float(rec.duration_seconds or 0) - cut)
        PIPELINE.labels("redact", "ok").inc()

    _segment_stories(db, transcript, call)
    db.flush()
    return transcript


def _redact_transcript(transcript: Transcript, revoke_at_s: float,
                       ) -> tuple[float, float] | None:
    """Remove the storyteller segment the revocation points at (the span the
    engine recorded when the parent said 'take that out')."""
    segs = list(transcript.segments or [])
    target = None
    for s in segs:
        if (s["speaker"] == "storyteller"
                and s["start_s"] <= revoke_at_s <= s["end_s"] + 0.5):
            target = s
            break
    if target is None:  # fall back: latest storyteller segment before the mark
        before = [s for s in segs if s["speaker"] == "storyteller"
                  and s["end_s"] <= revoke_at_s + 0.5]
        target = before[-1] if before else None
    if target is None:
        return None
    span = (float(target["start_s"]), float(target["end_s"]))
    target_idx = segs.index(target)
    segs[target_idx] = {**target, "text": REDACTION_TEXT, "redacted": True}
    transcript.segments = segs
    transcript.full_text = "\n".join(s["text"] for s in segs)
    return span


def _scrub_revoke_requests(transcript: Transcript) -> list[tuple[float, float]]:
    """The request ('take that out about…') is itself sensitive — scrub it
    from text and cut it from audio too."""
    from .interviewer import REVOKE_MARKERS
    segs = list(transcript.segments or [])
    spans: list[tuple[float, float]] = []
    changed = False
    for idx, s in enumerate(segs):
        if (s["speaker"] == "storyteller" and not s.get("redacted")
                and any(m in s["text"].lower() for m in REVOKE_MARKERS)):
            spans.append((float(s["start_s"]), float(s["end_s"])))
            segs[idx] = {**s, "text": REDACTION_TEXT, "redacted": True}
            changed = True
    if changed:
        transcript.segments = segs
        transcript.full_text = "\n".join(s["text"] for s in segs)
    return spans


def redact_audio(audio_wav: bytes, spans: list[tuple[float, float]]) -> bytes:
    """Cut [start,end] spans out of the audio with ffmpeg — real bytes out."""
    if not spans:
        return audio_wav
    sel = "+".join(f"between(t,{s:.2f},{e:.2f})" for s, e in spans)
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "in.wav"
        dst = Path(td) / "out.wav"
        src.write_bytes(audio_wav)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
               "-af", f"aselect='not({sel})',asetpts=N/SR/TB", str(dst)]
        subprocess.run(cmd, check=True, capture_output=True)  # noqa: S603
        return dst.read_bytes()


def _segment_stories(db: Session, transcript: Transcript, call: Call) -> None:
    """Rule-based story segmentation: each interviewer QUESTION opens a story;
    the storyteller speech until the next question belongs to it. Deterministic
    and testable; an LLM summarizer can enrich titles later behind QA."""
    segs = transcript.segments or []
    interview_id = call.interview_id
    current: dict | None = None
    stories: list[dict] = []
    for s in segs:
        if s["speaker"] == "interviewer" and s.get("kind") == "question":
            if current and current["texts"]:
                stories.append(current)
            current = {"question": s["text"], "start_s": s["end_s"],
                       "end_s": s["end_s"], "texts": []}
        elif s["speaker"] == "storyteller" and current is not None:
            if not s.get("redacted"):
                current["texts"].append(s["text"])
            current["end_s"] = s["end_s"]
    if current and current["texts"]:
        stories.append(current)

    from ..services.interviewer import ARCS
    chapter = ARCS.get(_session_n(db, interview_id), ("life_map", []))[0]
    for st in stories:
        first_sentence = (st["texts"][0].split(". ")[0][:180] + ".") if st["texts"] else ""
        title = _titleize(st["question"])
        db.add(Story(family_id=transcript.family_id, interview_id=interview_id,
                     title=title, chapter=chapter, summary=first_sentence,
                     span={"start_s": st["start_s"], "end_s": st["end_s"]},
                     status="qa_pending"))
    PIPELINE.labels("stories", "ok").inc()


def _session_n(db: Session, interview_id) -> int:
    from ..models import Interview
    iv = db.get(Interview, interview_id)
    return iv.n if iv else 1


def _titleize(question: str) -> str:
    q = question.split("So — ")[-1].split("secret: ")[-1]
    q = q.strip().rstrip("?").rstrip(".")
    words = q.split()
    return (" ".join(words[:9]) + ("…" if len(words) > 9 else "")).capitalize()[:200]
