"""Spec 013, section 7: migration 0014 adds one column to `offers`, the
message that carried the offer, and touches nothing else.

A second database in the tests' own Postgres is taken to migration 0013,
given a demo agency with a search under way, and then taken to 0014. Every
row that was there before is the same afterwards, and an offer made before
the migration names no message.
"""

import os
import subprocess
import sys
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import make_url

from kinshift import seed, tenants
from kinshift.db import Database, set_tenant
from tests.test_migration_0012 import ROOT, _migrate, _tables

NAME = "kinshift_before_0014"


async def _rows(db: Database, tenant_id: UUID, tables: list[str]) -> dict[str, tuple[int, str]]:
    """How many rows each table holds, and one hash of all of them, with the
    new column left out."""
    found = {}
    async with db.transaction(tenant_id) as conn:
        for table in tables:
            row = (await conn.execute(text(
                f"SELECT count(*), md5(coalesce(string_agg(line, '|' ORDER BY line), '')) "
                f"FROM (SELECT (to_jsonb(t) - 'message_id')::text AS line FROM {table} t) rows"
            ))).one()
            found[table] = (row[0], row[1])
    return found


async def _columns(db: Database) -> set[str]:
    async with db.transaction() as conn:
        return {row[0] for row in await conn.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'offers'"))}


async def test_migration_0014_adds_the_offers_message_and_keeps_every_row(
        database_urls: dict[str, str]) -> None:
    app = make_url(database_urls["app"])
    subprocess.run(
        ["psql", "-h", "localhost", "-p", str(app.port), "-U", "postgres", "-d", "postgres",
         "-q", "-v", "ON_ERROR_STOP=1", "-c", f"DROP DATABASE IF EXISTS {NAME}",
         "-c", f"CREATE DATABASE {NAME} OWNER kinshift_owner"],
        check=True, capture_output=True)
    owner_url = make_url(database_urls["owner"]).set(database=NAME)
    app_url = app.set(database=NAME)
    _migrate(owner_url.render_as_string(hide_password=False), "0013")
    db = Database(owner_url.render_as_string(hide_password=False), pooled=False)
    as_the_app = Database(app_url.render_as_string(hide_password=False), pooled=False)
    try:
        async with db.transaction() as conn:
            tenant_id = await tenants.create(conn, name="Before 0014", kind="test")
            await set_tenant(conn, tenant_id)
            await seed.seed_demo_agency(conn, tenant_id)
            # Three offers and their messages, saved as they were before the
            # column existed.
            shift = (await conn.execute(text(
                "SELECT id FROM shifts WHERE status = 'scheduled' ORDER BY starts_at "
                "LIMIT 1"))).scalar_one()
            asked = (await conn.execute(text(
                "SELECT id FROM people WHERE role = 'caregiver' ORDER BY phone LIMIT 3"))).all()
            for person in asked:
                await conn.execute(text(
                    "INSERT INTO offers (tenant_id, shift_id, caregiver_id, wave, round, score, "
                    "reason, created_at) VALUES (:t, :s, :p, 1, 1, 50, 'before 0014', now())"),
                    {"t": tenant_id, "s": shift, "p": person.id})
        tables = await _tables(db)
        before = await _rows(db, tenant_id, tables)
        assert "message_id" not in await _columns(db)
        assert before["offers"][0] == 3 and before["people"][0] > 50

        _migrate(owner_url.render_as_string(hide_password=False), "0014")

        assert await _tables(db) == tables, "no table is added or taken away"
        assert "message_id" in await _columns(db)
        assert await _rows(db, tenant_id, tables) == before, "every row as it was"
        async with db.transaction(tenant_id) as conn:
            assert (await conn.execute(text(
                "SELECT count(*) FROM offers WHERE message_id IS NOT NULL"))).scalar_one() == 0
        # The app's own role can name an offer's message, and a message that
        # is deleted leaves the offer, with nothing named.
        async with as_the_app.transaction(tenant_id) as conn:
            chat = (await conn.execute(text(
                "SELECT id FROM conversations ORDER BY id LIMIT 1"))).scalar_one()
            message = (await conn.execute(text(
                "INSERT INTO messages (tenant_id, conversation_id, direction, body, status, "
                "occurred_at) VALUES (:t, :c, 'out', 'An offer', 'queued', now()) "
                "RETURNING id"),
                {"t": tenant_id, "c": chat})).scalar_one()
            named = (await conn.execute(text(
                "UPDATE offers SET message_id = :m WHERE id = (SELECT id FROM offers LIMIT 1) "
                "RETURNING id"), {"m": message})).scalar_one()
        async with db.transaction(tenant_id) as conn:
            await conn.execute(text("DELETE FROM messages WHERE id = :m"), {"m": message})
            left = (await conn.execute(text(
                "SELECT message_id FROM offers WHERE id = :o"), {"o": named})).one()
        assert left.message_id is None

        _migrate_down(owner_url.render_as_string(hide_password=False))
        assert "message_id" not in await _columns(db)
        assert await _tables(db) == tables
        assert await _rows(db, tenant_id, tables) == before
    finally:
        await db.dispose()
        await as_the_app.dispose()


def _migrate_down(url: str) -> None:
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "0013"], check=True,
                   capture_output=True, cwd=ROOT,
                   env={**os.environ, "KINSHIFT_MIGRATIONS_URL": url})
