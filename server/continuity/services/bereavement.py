"""The bereavement path — this company's most sacred surface.

When the storyteller dies: nothing expires, nothing is upsold, nothing asks
for money in the family's line of sight. The archive shifts to memorial —
preserved, deletion-guarded, custody explicitly held."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Family, MemorialRecord, Person
from . import audit


class BereavementError(Exception):
    pass


def declare_memorial(db: Session, *, family_id, declared_by: Person,
                     custodian_id: uuid.UUID | None = None,
                     notes: str | None = None) -> MemorialRecord:
    family = db.get(Family, family_id)
    if family is None:
        raise BereavementError("family not found")
    if family.status == "memorial":
        raise BereavementError("already in memorial")
    if family.status != "active":
        raise BereavementError(f"cannot memorialize from status {family.status}")
    custodian = declared_by
    if custodian_id is not None:
        found = db.get(Person, custodian_id)
        if found is None or found.role == "storyteller":
            raise BereavementError("custodian must be a living family member")
        custodian = found
    family.status = "memorial"
    family.memorialized_at = datetime.now(UTC)
    record = MemorialRecord(family_id=family_id, declared_by=declared_by.id,
                            custodian_id=custodian.id, notes=notes)
    db.add(record)
    audit.record(db, family_id=family_id, actor_type="person",
                 actor_id=declared_by.id, action="memorial.declared",
                 object_type="family", object_id=str(family_id))
    db.flush()
    return record


def transfer_custody(db: Session, *, family_id, by: Person,
                     new_custodian_id: uuid.UUID) -> MemorialRecord:
    record = db.execute(select(MemorialRecord).where(
        MemorialRecord.family_id == family_id)).scalar_one_or_none()
    if record is None:
        raise BereavementError("family is not in memorial")
    if record.custodian_id != by.id:
        raise BereavementError("only the current custodian can transfer custody")
    new_c = db.get(Person, new_custodian_id)
    if new_c is None or new_c.role == "storyteller":
        raise BereavementError("custodian must be a living family member")
    record.custodian_id = new_custodian_id
    audit.record(db, family_id=family_id, actor_type="person", actor_id=by.id,
                 action="memorial.custody_transferred", object_type="person",
                 object_id=str(new_custodian_id))
    db.flush()
    return record


def custodian_id_for(db: Session, family_id) -> uuid.UUID | None:
    record = db.execute(select(MemorialRecord).where(
        MemorialRecord.family_id == family_id)).scalar_one_or_none()
    return record.custodian_id if record else None
