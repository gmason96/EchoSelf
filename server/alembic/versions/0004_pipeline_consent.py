"""pipeline + CONSENT AS ARCHITECTURE.

Two triggers carry the promise:
- consent_events is append-only (updates/deletes refused at the database,
  even for the owner role, except under an explicit deletion-sweep GUC used
  only by the full-family erasure path — the deletion promise outranks
  append-only, and the sweep report records what was erased).
- recordings INSERT is refused unless a 'granted' consent event exists for
  that call. Audio without consent is unrepresentable.
"""

from alembic import op

revision = "0004_pipeline_consent"
down_revision = "0003_scheduling"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE calls (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        interview_id uuid NOT NULL,
        provider varchar(20) NOT NULL,
        provider_call_id varchar(120),
        started_at timestamptz,
        ended_at timestamptz,
        disposition varchar(30),
        quality_flag varchar(30) DEFAULT 'ok' NOT NULL,
        robot_suspicion boolean DEFAULT false NOT NULL,
        created_at timestamptz DEFAULT now() NOT NULL,
        CONSTRAINT pk_calls PRIMARY KEY (id),
        CONSTRAINT fk_calls_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_calls_interview_id_interviews FOREIGN KEY (interview_id) REFERENCES interviews (id)
    );
    CREATE INDEX ix_calls_family_id ON calls (family_id);
    CREATE INDEX ix_calls_interview_id ON calls (interview_id);

    CREATE TABLE consent_events (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        call_id uuid NOT NULL,
        kind varchar(30) NOT NULL,
        at_seconds numeric(10,2),
        transcript_text text,
        created_at timestamptz DEFAULT now() NOT NULL,
        CONSTRAINT pk_consent_events PRIMARY KEY (id),
        CONSTRAINT fk_consent_events_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_consent_events_call_id_calls FOREIGN KEY (call_id) REFERENCES calls (id)
    );
    CREATE INDEX ix_consent_events_family_id ON consent_events (family_id);
    CREATE INDEX ix_consent_events_call_id ON consent_events (call_id);

    CREATE FUNCTION consent_events_append_only() RETURNS trigger AS $$
    BEGIN
        IF current_setting('app.deletion_sweep', true) = 'on' AND TG_OP = 'DELETE' THEN
            RETURN OLD;
        END IF;
        RAISE EXCEPTION 'consent_events is append-only (%)', TG_OP;
    END $$ LANGUAGE plpgsql;
    CREATE TRIGGER trg_consent_append_only
        BEFORE UPDATE OR DELETE ON consent_events
        FOR EACH ROW EXECUTE FUNCTION consent_events_append_only();

    CREATE TABLE recordings (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        call_id uuid NOT NULL,
        object_key varchar(300) NOT NULL,
        duration_seconds numeric(10,2),
        byte_size bigint,
        checksum varchar(80),
        encrypted boolean DEFAULT true NOT NULL,
        created_at timestamptz DEFAULT now() NOT NULL,
        CONSTRAINT pk_recordings PRIMARY KEY (id),
        CONSTRAINT uq_recordings_call_id UNIQUE (call_id),
        CONSTRAINT fk_recordings_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_recordings_call_id_calls FOREIGN KEY (call_id) REFERENCES calls (id)
    );
    CREATE INDEX ix_recordings_family_id ON recordings (family_id);

    CREATE FUNCTION enforce_recording_consent() RETURNS trigger AS $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM consent_events
            WHERE call_id = NEW.call_id AND kind = 'granted'
        ) THEN
            RAISE EXCEPTION 'recording refused: no granted consent for call %', NEW.call_id;
        END IF;
        RETURN NEW;
    END $$ LANGUAGE plpgsql;
    CREATE TRIGGER trg_recording_requires_consent
        BEFORE INSERT ON recordings
        FOR EACH ROW EXECUTE FUNCTION enforce_recording_consent();

    CREATE TABLE transcripts (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        recording_id uuid NOT NULL,
        status varchar(30) DEFAULT 'pending' NOT NULL,
        language varchar(10) DEFAULT 'en' NOT NULL,
        segments jsonb,
        full_text text,
        created_at timestamptz DEFAULT now() NOT NULL,
        approved_at timestamptz,
        approved_by uuid,
        CONSTRAINT pk_transcripts PRIMARY KEY (id),
        CONSTRAINT uq_transcripts_recording_id UNIQUE (recording_id),
        CONSTRAINT fk_transcripts_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_transcripts_recording_id_recordings FOREIGN KEY (recording_id) REFERENCES recordings (id),
        CONSTRAINT fk_transcripts_approved_by_staff FOREIGN KEY (approved_by) REFERENCES staff (id)
    );
    CREATE INDEX ix_transcripts_family_id ON transcripts (family_id);

    CREATE TABLE redactions (
        id uuid DEFAULT gen_random_uuid() NOT NULL,
        family_id uuid NOT NULL,
        transcript_id uuid NOT NULL,
        start_s numeric(10,2) NOT NULL,
        end_s numeric(10,2) NOT NULL,
        reason varchar(60) NOT NULL,
        applied_at timestamptz,
        created_at timestamptz DEFAULT now() NOT NULL,
        CONSTRAINT pk_redactions PRIMARY KEY (id),
        CONSTRAINT fk_redactions_family_id_families FOREIGN KEY (family_id) REFERENCES families (id),
        CONSTRAINT fk_redactions_transcript_id_transcripts FOREIGN KEY (transcript_id) REFERENCES transcripts (id)
    );
    CREATE INDEX ix_redactions_family_id ON redactions (family_id);
    CREATE INDEX ix_redactions_transcript_id ON redactions (transcript_id);
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE redactions; DROP TABLE transcripts;
    DROP TRIGGER trg_recording_requires_consent ON recordings;
    DROP FUNCTION enforce_recording_consent();
    DROP TABLE recordings;
    DROP TRIGGER trg_consent_append_only ON consent_events;
    DROP FUNCTION consent_events_append_only();
    DROP TABLE consent_events; DROP TABLE calls;
    """)
