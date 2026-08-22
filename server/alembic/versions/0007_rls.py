"""Row-Level Security: family tenancy enforced by the database itself.

App connects as `continuity_app` (non-owner). Every tenant table gets a
policy requiring app.family_id to match, with staff bypass via app.is_staff.
Append-only tables (consent_events, audit_log, interview_transitions) get
SELECT+INSERT policies only — the app role cannot UPDATE/DELETE them at all.
"""

from alembic import op

TENANT_TABLES = [
    "people", "magic_links", "share_grants", "orders", "refunds",
    "custody_subscriptions", "interviews", "interview_transitions", "reminders",
    "calls", "consent_events", "recordings", "transcripts", "redactions",
    "stories", "artifacts", "memorial_records", "deletion_requests", "audit_log",
]
APPEND_ONLY = {"consent_events", "audit_log", "interview_transitions"}

revision = "0007_rls"
down_revision = "0006_memorial_deletion"

MATCH = ("(current_setting('app.is_staff', true) = 'on' OR "
         "(current_setting('app.family_id', true) <> '' AND "
         "family_id = current_setting('app.family_id', true)::uuid))")


def upgrade() -> None:
    # Role provisioning is cluster-level: infra/db_bootstrap.sql (superuser).
    # Fail loudly here if infra wasn't run — a half-provisioned RLS setup is
    # worse than a hard stop.
    op.execute("""
    DO $$ BEGIN
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'continuity_app') THEN
            RAISE EXCEPTION 'role continuity_app missing: run infra/db_bootstrap.sql first';
        END IF;
    END $$;
    """)
    op.execute("GRANT USAGE ON SCHEMA public TO continuity_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO continuity_app;")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO continuity_app;")
    # families table: app may read/update only its own family row
    op.execute("""
    ALTER TABLE families ENABLE ROW LEVEL SECURITY;
    CREATE POLICY family_self ON families
        USING (current_setting('app.is_staff', true) = 'on' OR
               (current_setting('app.family_id', true) <> '' AND
                id = current_setting('app.family_id', true)::uuid))
        WITH CHECK (current_setting('app.is_staff', true) = 'on' OR
               (current_setting('app.family_id', true) <> '' AND
                id = current_setting('app.family_id', true)::uuid));
    """)
    for t in TENANT_TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;")
        if t in APPEND_ONLY:
            op.execute(f"CREATE POLICY tenant_select ON {t} FOR SELECT USING ({MATCH});")
            op.execute(f"CREATE POLICY tenant_insert ON {t} FOR INSERT WITH CHECK ({MATCH});")
        else:
            op.execute(f"CREATE POLICY tenant_all ON {t} USING ({MATCH}) WITH CHECK ({MATCH});")


def downgrade() -> None:
    op.execute("DROP POLICY family_self ON families; "
               "ALTER TABLE families DISABLE ROW LEVEL SECURITY;")
    for t in TENANT_TABLES:
        if t in APPEND_ONLY:
            op.execute(f"DROP POLICY tenant_select ON {t}; DROP POLICY tenant_insert ON {t};")
        else:
            op.execute(f"DROP POLICY tenant_all ON {t};")
        op.execute(f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY;")
