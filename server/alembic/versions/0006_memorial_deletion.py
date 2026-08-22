"""bereavement path + deletion machinery"""

from alembic import op

revision = "0006_memorial_deletion"
down_revision = "0005_archive_trust"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE memorial_records (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        declared_by uuid NOT NULL,
        declared_at timestamptz DEFAULT now() NOT NULL,
        custodian_id uuid,
        notes text,
        CONSTRAINT pk_memorial_records PRIMARY KEY (id),
        CONSTRAINT uq_memorial_records_family_id UNIQUE (family_id),
        CONSTRAINT fk_memorial_records_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_memorial_records_declared_by_people FOREIGN KEY (declared_by) REFERENCES people (id),
        CONSTRAINT fk_memorial_records_custodian_id_people FOREIGN KEY (custodian_id) REFERENCES people (id)
    );
    CREATE TABLE deletion_requests (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        requested_by uuid NOT NULL,
        requested_at timestamptz DEFAULT now() NOT NULL,
        execute_after timestamptz NOT NULL,
        executed_at timestamptz,
        canceled_at timestamptz,
        sweep_report jsonb,
        CONSTRAINT pk_deletion_requests PRIMARY KEY (id),
        CONSTRAINT fk_deletion_requests_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_deletion_requests_requested_by_people FOREIGN KEY (requested_by) REFERENCES people (id)
    );
    CREATE INDEX ix_deletion_requests_family_id ON deletion_requests (family_id);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE deletion_requests; DROP TABLE memorial_records;")
