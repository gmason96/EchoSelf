"""Fail if the ORM metadata and the migrated database schema disagree.

Handwritten SQL migrations are the source of truth for the DB; the ORM must
mirror them exactly. Run against a freshly `alembic upgrade head` database.
"""

import sys

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from continuity.db import admin_engine
from continuity.models import Base


def main() -> int:
    with admin_engine().connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diffs = compare_metadata(ctx, Base.metadata)
    # alembic_version is alembic's own; ignore diffs that only concern it.
    real = [d for d in diffs if "alembic_version" not in repr(d)]
    if real:
        print("SCHEMA DRIFT between ORM and migrations:")
        for d in real:
            print("  -", repr(d)[:200])
        return 1
    print("schema parity: ORM == migrations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
