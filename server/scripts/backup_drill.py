"""Backup/restore FOR REAL (DoD `backup-drill`): seed real data through the
product, pg_dump it, restore into a fresh database, verify row counts AND
content checksums match table by table."""

from __future__ import annotations

import subprocess
import sys

sys.path.insert(0, ".")
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

import tests.conftest as ct
from continuity.api.app import app
from continuity.providers import registry

PG = {"PGPASSWORD": "continuity"}
TABLES = ["families", "people", "orders", "interviews", "consent_events",
          "recordings", "transcripts", "stories", "audit_log", "webhook_events"]


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True,
                   env={**__import__("os").environ, **PG})


def checksums(url: str) -> dict[str, tuple[int, str]]:
    eng = create_engine(url)
    out = {}
    with eng.connect() as conn:
        for t in TABLES:
            n = conn.execute(text(f"SELECT count(*) FROM {t}")).scalar()
            md5 = conn.execute(text(
                f"SELECT coalesce(md5(string_agg(x, '' ORDER BY x)), 'empty') "
                f"FROM (SELECT md5(t.*::text) AS x FROM {t} t) s")).scalar()
            out[t] = (n or 0, md5 or "")
    eng.dispose()
    return out


def main() -> None:
    registry.reset()
    client = TestClient(app)
    ct.buy_and_intake(client, registry.payments(), email="backup@example.com",
                      name="Backup Family", parent_name="Backup Parent")

    before = checksums("postgresql+psycopg://continuity:continuity@127.0.0.1:5432/continuity_test")
    assert before["people"][0] >= 2, "seed failed"

    run(["pg_dump", "-h", "127.0.0.1", "-U", "continuity", "-Fc",
         "-f", "/tmp/continuity_backup.dump", "continuity_test"])
    run(["dropdb", "-h", "127.0.0.1", "-U", "continuity", "--if-exists",
         "continuity_restore"])
    run(["createdb", "-h", "127.0.0.1", "-U", "continuity", "continuity_restore"])
    run(["pg_restore", "-h", "127.0.0.1", "-U", "continuity",
         "-d", "continuity_restore", "--no-owner", "/tmp/continuity_backup.dump"])

    after = checksums("postgresql+psycopg://continuity:continuity@127.0.0.1:5432/continuity_restore")
    for t in TABLES:
        assert before[t] == after[t], f"{t}: {before[t]} != {after[t]}"
    print(f"BACKUP DRILL PASS: {len(TABLES)} tables restored with identical "
          f"row counts and content checksums "
          f"({sum(n for n, _ in before.values())} rows)")


if __name__ == "__main__":
    main()
