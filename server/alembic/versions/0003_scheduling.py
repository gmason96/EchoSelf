"""scheduling: interviews, transition audit, reminders (flag-gated)"""

from alembic import op

revision = "0003_scheduling"
down_revision = "0002_commerce"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE interviews (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        storyteller_id uuid NOT NULL,
        order_id uuid NOT NULL,
        n integer NOT NULL,
        state varchar(30) DEFAULT 'created' NOT NULL,
        scheduled_for timestamptz,
        timezone varchar(64),
        completed_at timestamptz,
        minutes integer,
        notes text,
        created_at timestamptz DEFAULT now() NOT NULL,
        CONSTRAINT pk_interviews PRIMARY KEY (id),
        CONSTRAINT uq_interviews_family_id UNIQUE (family_id, storyteller_id, n),
        CONSTRAINT fk_interviews_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_interviews_storyteller_id_people FOREIGN KEY (storyteller_id) REFERENCES people (id),
        CONSTRAINT fk_interviews_order_id_orders FOREIGN KEY (order_id) REFERENCES orders (id)
    );
    CREATE INDEX ix_interviews_family_id ON interviews (family_id);
    CREATE INDEX ix_interviews_state ON interviews (state);
    CREATE TABLE interview_transitions (
        id bigserial NOT NULL,
        family_id uuid NOT NULL,
        interview_id uuid NOT NULL,
        from_state varchar(30) NOT NULL,
        to_state varchar(30) NOT NULL,
        actor_type varchar(20) NOT NULL,
        actor_id uuid,
        reason text,
        at timestamptz DEFAULT now() NOT NULL,
        CONSTRAINT pk_interview_transitions PRIMARY KEY (id),
        CONSTRAINT fk_interview_transitions_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_interview_transitions_interview_id_interviews FOREIGN KEY (interview_id) REFERENCES interviews (id),
        CONSTRAINT fk_interview_transitions_actor_id_people FOREIGN KEY (actor_id) REFERENCES people (id)
    );
    CREATE INDEX ix_interview_transitions_family_id ON interview_transitions (family_id);
    CREATE INDEX ix_interview_transitions_interview_id ON interview_transitions (interview_id);
    CREATE TABLE reminders (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        interview_id uuid NOT NULL,
        channel varchar(20) NOT NULL,
        template varchar(60) NOT NULL,
        due_at timestamptz NOT NULL,
        state varchar(30) DEFAULT 'queued' NOT NULL,
        created_at timestamptz DEFAULT now() NOT NULL,
        sent_at timestamptz,
        CONSTRAINT pk_reminders PRIMARY KEY (id),
        CONSTRAINT fk_reminders_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_reminders_interview_id_interviews FOREIGN KEY (interview_id) REFERENCES interviews (id)
    );
    CREATE INDEX ix_reminders_family_id ON reminders (family_id);
    CREATE INDEX ix_reminders_interview_id ON reminders (interview_id);
    CREATE INDEX ix_reminders_due_at ON reminders (due_at);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE reminders; DROP TABLE interview_transitions; DROP TABLE interviews;")
