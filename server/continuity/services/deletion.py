"""'Delete everything, any time. Gone means gone, within seven days.'

Mechanics: a request opens a 7-day undo window; execution is a verified sweep
run with the OWNER engine under the deletion GUC (append-only triggers permit
exactly this path). What survives: the family tombstone row (status=deleted,
name scrubbed) and the deletion receipt with its per-table sweep report —
the proof the promise was kept. In memorial, only the custodian may request."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import admin_engine
from ..domain.policies import DELETION_UNDO_DAYS
from ..models import SWEEP_ORDER, TENANT_TABLES, DeletionRequest, Family, Person
from ..providers.registry import objectstore
from . import audit, bereavement


class DeletionError(Exception):
    pass


def request_deletion(db: Session, *, family_id, requested_by: Person) -> DeletionRequest:
    family = db.get(Family, family_id)
    if family is None or family.status == "deleted":
        raise DeletionError("nothing to delete")
    if family.status == "memorial":
        cust = bereavement.custodian_id_for(db, family_id)
        if cust != requested_by.id:
            raise DeletionError(
                "this archive is in memorial; only its custodian may delete it")
    elif requested_by.role != "buyer":
        raise DeletionError("only the buyer may request deletion")
    existing = db.query(DeletionRequest).filter_by(
        family_id=family_id, executed_at=None, canceled_at=None).first()
    if existing is not None:
        raise DeletionError("a deletion request is already pending")
    req = DeletionRequest(
        family_id=family_id, requested_by=requested_by.id,
        execute_after=datetime.now(UTC) + timedelta(days=DELETION_UNDO_DAYS))
    db.add(req)
    family.status = "pending_deletion"
    audit.record(db, family_id=family_id, actor_type="person",
                 actor_id=requested_by.id, action="deletion.requested",
                 object_type="family", object_id=str(family_id))
    db.flush()
    return req


def cancel_deletion(db: Session, *, family_id, by: Person) -> None:
    req = db.query(DeletionRequest).filter_by(
        family_id=family_id, executed_at=None, canceled_at=None).first()
    if req is None:
        raise DeletionError("no pending deletion")
    req.canceled_at = datetime.now(UTC)
    family = db.get(Family, family_id)
    if family is not None:
        was_memorial = bereavement.custodian_id_for(db, family_id) is not None
        family.status = "memorial" if was_memorial else "active"
    audit.record(db, family_id=family_id, actor_type="person", actor_id=by.id,
                 action="deletion.canceled", object_type="family",
                 object_id=str(family_id))
    db.flush()


def execute_deletion(request_id: uuid.UUID, *, now: datetime | None = None) -> dict:
    """Runs OUTSIDE tenant sessions, as the owner, sweep-scoped. Verifies
    zero remaining rows per table and an empty object prefix, then writes the
    receipt. Idempotence: a second call finds nothing pending."""
    now = now or datetime.now(UTC)
    report: dict[str, int] = {}
    with admin_engine().connect() as conn:
        conn.execute(text("SELECT set_config('app.deletion_sweep', 'on', false)"))
        row = conn.execute(text(
            "SELECT family_id, execute_after FROM deletion_requests "
            "WHERE id = :rid AND executed_at IS NULL AND canceled_at IS NULL"),
            {"rid": str(request_id)}).fetchone()
        if row is None:
            raise DeletionError("no pending request with that id")
        family_id, execute_after = row
        if execute_after > now:
            raise DeletionError(
                f"undo window open until {execute_after.isoformat()}")

        objects_removed = objectstore().delete_prefix(f"families/{family_id}")

        # Receipts survive but must not pin people rows via their FK.
        conn.execute(text(
            "UPDATE deletion_requests SET requested_by = NULL "
            "WHERE family_id = :fid"), {"fid": str(family_id)})
        for table in SWEEP_ORDER:  # child-first: FK-safe
            if table == "deletion_requests":
                continue  # receipts survive; scrubbed of nothing sensitive
            n = conn.execute(text(
                f"DELETE FROM {table} WHERE family_id = :fid"),  # noqa: S608
                {"fid": str(family_id)}).rowcount
            report[table] = n
        # Verify the sweep: any survivor is a broken promise, so fail loudly.
        for table in TENANT_TABLES:
            if table == "deletion_requests":
                continue
            left = conn.execute(text(
                f"SELECT count(*) FROM {table} WHERE family_id = :fid"),  # noqa: S608
                {"fid": str(family_id)}).scalar()
            if left:
                raise DeletionError(f"sweep verification FAILED: {table} kept {left}")
        remaining_objects = objectstore().list_prefix(f"families/{family_id}")
        if remaining_objects:
            raise DeletionError("sweep verification FAILED: object store not empty")

        report["_objects_removed"] = objects_removed
        conn.execute(text(
            "UPDATE families SET status='deleted', name='deleted family', "
            "deleted_at=:now WHERE id=:fid"),
            {"now": now, "fid": str(family_id)})
        conn.execute(text(
            "UPDATE deletion_requests SET executed_at=:now, sweep_report=:rep "
            "WHERE id=:rid"),
            {"now": now, "rep": __import__("json").dumps(report),
             "rid": str(request_id)})
        conn.commit()
    return report
