-- Run once per cluster as a superuser (infra provisioning, not Alembic —
-- roles are cluster-level objects and migrations must stay database-level).
--   sudo -u postgres psql -f infra/db_bootstrap.sql
DO $$ BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'continuity') THEN
        CREATE ROLE continuity LOGIN PASSWORD 'continuity' CREATEDB;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'continuity_app') THEN
        CREATE ROLE continuity_app LOGIN PASSWORD 'app';
    END IF;
END $$;
