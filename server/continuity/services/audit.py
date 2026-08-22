from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..models import AuditLog


def record(db: Session, *, family_id: uuid.UUID | None, actor_type: str,
           actor_id: uuid.UUID | None, action: str, object_type: str | None = None,
           object_id: str | None = None, ip: str | None = None) -> None:
    db.add(AuditLog(family_id=family_id, actor_type=actor_type, actor_id=actor_id,
                    action=action, object_type=object_type,
                    object_id=str(object_id) if object_id else None, ip=ip))
    db.flush()
