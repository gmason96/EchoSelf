"""archive & trust: stories, artifacts, share_grants, immutable audit_log"""

from alembic import op

revision = "0005_archive_trust"
down_revision = "0004_pipeline_consent"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE stories (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        interview_id uuid NOT NULL,
        title varchar(200) NOT NULL,
        chapter varchar(40) NOT NULL,
        summary text,
        span jsonb,
        status varchar(30) DEFAULT 'draft' NOT NULL,
        created_at timestamptz DEFAULT now() NOT NULL,
        published_at timestamptz,
        CONSTRAINT pk_stories PRIMARY KEY (id),
        CONSTRAINT fk_stories_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_stories_interview_id_interviews FOREIGN KEY (interview_id) REFERENCES interviews (id)
    );
    CREATE INDEX ix_stories_family_id ON stories (family_id);
    CREATE INDEX ix_stories_interview_id ON stories (interview_id);

    CREATE TABLE artifacts (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        interview_id uuid,
        kind varchar(40) NOT NULL,
        object_key varchar(300) NOT NULL,
        status varchar(30) DEFAULT 'qa_pending' NOT NULL,
        qa_by uuid,
        created_at timestamptz DEFAULT now() NOT NULL,
        delivered_at timestamptz,
        CONSTRAINT pk_artifacts PRIMARY KEY (id),
        CONSTRAINT fk_artifacts_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_artifacts_interview_id_interviews FOREIGN KEY (interview_id) REFERENCES interviews (id),
        CONSTRAINT fk_artifacts_qa_by_staff FOREIGN KEY (qa_by) REFERENCES staff (id)
    );
    CREATE INDEX ix_artifacts_family_id ON artifacts (family_id);

    CREATE TABLE share_grants (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        person_id uuid NOT NULL,
        granted_by uuid NOT NULL,
        scope varchar(20) NOT NULL,
        created_at timestamptz DEFAULT now() NOT NULL,
        revoked_at timestamptz,
        CONSTRAINT pk_share_grants PRIMARY KEY (id),
        CONSTRAINT fk_share_grants_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_share_grants_person_id_people FOREIGN KEY (person_id) REFERENCES people (id),
        CONSTRAINT fk_share_grants_granted_by_people FOREIGN KEY (granted_by) REFERENCES people (id)
    );
    CREATE INDEX ix_share_grants_family_id ON share_grants (family_id);

    CREATE TABLE audit_log (
        id bigserial NOT NULL,
        family_id uuid,
        actor_type varchar(20) NOT NULL,
        actor_id uuid,
        action varchar(60) NOT NULL,
        object_type varchar(40),
        object_id varchar(64),
        ip varchar(64),
        at timestamptz DEFAULT now() NOT NULL,
        CONSTRAINT pk_audit_log PRIMARY KEY (id)
    );
    CREATE INDEX ix_audit_log_family_id ON audit_log (family_id);
    CREATE INDEX ix_audit_log_action ON audit_log (action);

    CREATE FUNCTION audit_log_immutable() RETURNS trigger AS $$
    BEGIN
        IF current_setting('app.deletion_sweep', true) = 'on' AND TG_OP = 'DELETE' THEN
            RETURN OLD;
        END IF;
        RAISE EXCEPTION 'audit_log is immutable (%)', TG_OP;
    END $$ LANGUAGE plpgsql;
    CREATE TRIGGER trg_audit_immutable
        BEFORE UPDATE OR DELETE ON audit_log
        FOR EACH ROW EXECUTE FUNCTION audit_log_immutable();
    """)


def downgrade() -> None:
    op.execute("""
    DROP TRIGGER trg_audit_immutable ON audit_log;
    DROP FUNCTION audit_log_immutable();
    DROP TABLE audit_log; DROP TABLE share_grants; DROP TABLE artifacts; DROP TABLE stories;
    """)
