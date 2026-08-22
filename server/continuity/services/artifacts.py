"""24-hour artifacts: highlight clips and excerpt pages, behind a staff QA
gate. NOTHING reaches a family unreviewed — the artifact is the completion
hook, and a botched clip of a dead-serious moment would be unforgivable."""

from __future__ import annotations

import subprocess
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Artifact, Call, Interview, Person, Recording, Story, Transcript
from ..providers.notify import OutboundMessage
from ..providers.registry import notify, objectstore
from . import audit


class ArtifactError(Exception):
    pass


MAX_CLIP_S = 120.0


def generate_session_artifacts(db: Session, interview: Interview) -> list[Artifact]:
    """Pick the strongest story span, cut the clip, draft the excerpt page.
    Both land as qa_pending — staff approval is the only path to delivery."""
    stories = db.execute(select(Story).where(
        Story.interview_id == interview.id)).scalars().all()
    if not stories:
        raise ArtifactError("no stories segmented yet — run the pipeline first")
    call = db.execute(select(Call).where(
        Call.interview_id == interview.id,
        Call.disposition.in_(["completed", "hangup_mid"]))).scalars().first()
    rec = db.execute(select(Recording).where(
        Recording.call_id == call.id)).scalar_one() if call else None
    if rec is None:
        raise ArtifactError("no recording")

    # Deterministic pick: the story with the longest storyteller span —
    # a proxy for "she really talked here". Staff QA overrides taste.
    best = max(stories, key=lambda s: (s.span or {}).get("end_s", 0)
               - (s.span or {}).get("start_s", 0))
    span = best.span or {}
    start = float(span.get("start_s", 0.0))
    end = min(float(span.get("end_s", start)), start + MAX_CLIP_S)

    store = objectstore()
    audio = store.get(rec.object_key)
    clip = cut_clip(audio, start, max(end - start, 1.0))
    base = f"families/{interview.family_id}/artifacts/s{interview.n}"
    store.put(f"{base}_highlight.wav", clip)
    highlight = Artifact(family_id=interview.family_id, interview_id=interview.id,
                         kind="highlight_clip", object_key=f"{base}_highlight.wav",
                         status="qa_pending")
    db.add(highlight)

    transcript = db.execute(select(Transcript).where(
        Transcript.recording_id == rec.id)).scalar_one_or_none()
    excerpt_md = _excerpt_page(db, interview, best, transcript)
    store.put(f"{base}_excerpt.md", excerpt_md.encode())
    excerpt = Artifact(family_id=interview.family_id, interview_id=interview.id,
                       kind="excerpt_page", object_key=f"{base}_excerpt.md",
                       status="qa_pending")
    db.add(excerpt)
    db.flush()
    return [highlight, excerpt]


def qa_approve(db: Session, artifact_id: uuid.UUID, *, staff_id: uuid.UUID,
               approve: bool) -> Artifact:
    art = db.get(Artifact, artifact_id)
    if art is None or art.status != "qa_pending":
        raise ArtifactError("artifact not awaiting QA")
    art.status = "approved" if approve else "rejected"
    art.qa_by = staff_id
    audit.record(db, family_id=art.family_id, actor_type="staff", actor_id=staff_id,
                 action=f"artifact.{'approved' if approve else 'rejected'}",
                 object_type="artifact", object_id=str(art.id))
    db.flush()
    return art


def deliver(db: Session, artifact_id: uuid.UUID) -> Artifact:
    """Delivery email asks for NOTHING (kit doctrine: delight does the
    retention work; scheduling was already handled on the call)."""
    art = db.get(Artifact, artifact_id)
    if art is None or art.status != "approved":
        raise ArtifactError("only approved artifacts can be delivered")
    buyer = db.execute(select(Person).where(
        Person.family_id == art.family_id, Person.role == "buyer")).scalar_one()
    storyteller = db.execute(select(Person).where(
        Person.family_id == art.family_id,
        Person.role == "storyteller")).scalar_one_or_none()
    name = (storyteller.preferred_name or storyteller.display_name.split()[0]
            ) if storyteller else "your parent"
    if buyer.email:
        notify().send(OutboundMessage(
            channel="email", to=buyer.email, template="artifact_delivery",
            subject=f"{name} — a minute you're going to keep forever",
            body=(f"The session is done, and there's a moment in it your whole "
                  f"family will want to hear. It's waiting in your archive.\n\n"
                  f"Play it for someone this week — it gets better shared.")))
    art.status = "delivered"
    art.delivered_at = datetime.now(UTC)
    db.flush()
    return art


def cut_clip(audio_wav: bytes, start_s: float, duration_s: float) -> bytes:
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td) / "in.wav", Path(td) / "clip.wav"
        src.write_bytes(audio_wav)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
               "-ss", f"{start_s:.2f}", "-t", f"{duration_s:.2f}",
               "-af", f"afade=t=out:st={max(duration_s - 3, 0):.2f}:d=3", str(dst)]
        subprocess.run(cmd, check=True, capture_output=True)  # noqa: S603
        return dst.read_bytes()


def _excerpt_page(db: Session, interview: Interview, story: Story,
                  transcript: Transcript | None) -> str:
    storyteller = db.get(Person, interview.storyteller_id)
    name = storyteller.display_name if storyteller else "Storyteller"
    body = ""
    if transcript is not None:
        span = story.span or {}
        picks = [s["text"] for s in (transcript.segments or [])
                 if s["speaker"] == "storyteller" and not s.get("redacted")
                 and s["start_s"] >= float(span.get("start_s", 0)) - 0.5
                 and s["end_s"] <= float(span.get("end_s", 1e9)) + 0.5]
        body = "\n\n".join(picks)[:1800]
    return (f"# {story.title}\n\n*{name} · Session {interview.n} · "
            f"{datetime.now(UTC).strftime('%B %-d, %Y')}*\n\n{body}\n")
