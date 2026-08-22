"""Deletion receipts must outlive the people they reference: requested_by
becomes nullable so the sweep can release the FK while keeping the receipt."""

from alembic import op

revision = "0008_sweep_receipts"
down_revision = "0007_rls"


def upgrade() -> None:
    op.execute("ALTER TABLE deletion_requests ALTER COLUMN requested_by DROP NOT NULL;")


def downgrade() -> None:
    op.execute("UPDATE deletion_requests SET requested_by = "
               "(SELECT id FROM people LIMIT 1) WHERE requested_by IS NULL;")
    op.execute("ALTER TABLE deletion_requests ALTER COLUMN requested_by SET NOT NULL;")
