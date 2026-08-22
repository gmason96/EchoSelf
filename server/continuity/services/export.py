"""One-click full-fidelity export — the anti-lock-in moat as running code.

The bundle carries everything: audio (decrypted, ordinary WAV), transcripts
(markdown + JSON), stories, consent record, metadata. No paywall, no custody
check, no tier: there is deliberately NO code path that can refuse an
authorized family's export (domain/policies.py EXPORT_ALWAYS_ALLOWED)."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Call,
    ConsentEvent,
    Family,
    Interview,
    Person,
    Recording,
    Story,
    Transcript,
)
from ..providers.registry import objectstore
from . import audit


def build_export_bundle(db: Session, family_id, *, actor_id, ip: str | None) -> bytes:
    family = db.get(Family, family_id)
    assert family is not None
    store = objectstore()
    buf = io.BytesIO()
    manifest: dict = {"family": family.name, "exported_at": datetime.now(UTC).isoformat(),
                      "format": "continuity-export-v1", "contents": []}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        interviews = db.execute(select(Interview).order_by(Interview.n)).scalars().all()
        for iv in interviews:
            calls = db.execute(select(Call).where(
                Call.interview_id == iv.id)).scalars().all()
            for call in calls:
                rec = db.execute(select(Recording).where(
                    Recording.call_id == call.id)).scalar_one_or_none()
                if rec is None:
                    continue
                audio = store.get(rec.object_key)  # decrypted, ordinary WAV
                z.writestr(f"session-{iv.n}/recording.wav", audio)
                manifest["contents"].append(f"session-{iv.n}/recording.wav")
                t = db.execute(select(Transcript).where(
                    Transcript.recording_id == rec.id)).scalar_one_or_none()
                if t is not None:
                    z.writestr(f"session-{iv.n}/transcript.json",
                               json.dumps(t.segments or [], indent=2))
                    md = "\n\n".join(
                        f"**{s['speaker']}**: {s['text']}" for s in (t.segments or []))
                    z.writestr(f"session-{iv.n}/transcript.md",
                               f"# Session {iv.n}\n\n{md}\n")
                    manifest["contents"] += [f"session-{iv.n}/transcript.json",
                                             f"session-{iv.n}/transcript.md"]
                consents = db.execute(select(ConsentEvent).where(
                    ConsentEvent.call_id == call.id)).scalars().all()
                z.writestr(f"session-{iv.n}/consent.json", json.dumps([{
                    "kind": c.kind, "at_seconds": float(c.at_seconds or 0),
                    "words": c.transcript_text, "recorded_at": c.created_at.isoformat(),
                } for c in consents], indent=2))
                manifest["contents"].append(f"session-{iv.n}/consent.json")
        stories = db.execute(select(Story)).scalars().all()
        z.writestr("stories.json", json.dumps([{
            "title": s.title, "chapter": s.chapter, "summary": s.summary,
            "session": next((i.n for i in interviews if i.id == s.interview_id), None),
            "span": s.span, "status": s.status,
        } for s in stories], indent=2))
        manifest["contents"].append("stories.json")
        people = db.execute(select(Person)).scalars().all()
        z.writestr("family.json", json.dumps([{
            "name": p.display_name, "role": p.role} for p in people], indent=2))
        z.writestr("MANIFEST.json", json.dumps(manifest, indent=2))
        z.writestr("README.txt",
                   "This archive belongs to your family.\n"
                   "Everything is in ordinary formats: WAV audio, JSON, Markdown.\n"
                   "No Continuity software is needed to use any of it, ever.\n")
    audit.record(db, family_id=family_id, actor_type="person", actor_id=actor_id,
                 action="export.created", object_type="family",
                 object_id=str(family_id), ip=ip)
    db.flush()
    return buf.getvalue()
