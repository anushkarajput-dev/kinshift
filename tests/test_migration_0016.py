"""Spec 016, check 512: migration 0016 adds two columns to a message and the
table of reply times, and changes no row that was there.

A second database in the tests' own Postgres is taken to migration 0015,
given a demo agency with a message in it, and then taken to 0016 and no
further. What the database does by itself is tried as the app's own role:
a message queued while an answer is being saved names what it answers.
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

NAME = "kinshift_before_0016"
NEW = ("answers", "went_at")


async def _rows(db: Database, tenant_id: UUID, tables: list[str]) -> dict[str, tuple[int, str]]:
    """How many rows each table holds, and one hash of all of them, with the
    two new columns left out."""
    found = {}
    async with db.transaction(tenant_id) as conn:
        for table in tables:
            less = "".join(f" - '{name}'" for name in NEW) if table == "messages" else ""
            row = (await conn.execute(text(
                f"SELECT count(*), md5(coalesce(string_agg(line, '|' ORDER BY line), '')) "
                f"FROM (SELECT (to_jsonb(t){less})::text AS line FROM {table} t) rows"
            ))).one()
            found[table] = (row[0], row[1])
    return found


async def _queue(conn, tenant_id: UUID, chat: UUID, direction: str = "out") -> int:
    return (await conn.execute(text(
        "INSERT INTO messages (tenant_id, conversation_id, direction, body, status, "
        "occurred_at) VALUES (:t, :c, :d, 'Words', 'queued', now()) RETURNING id"),
        {"t": tenant_id, "c": chat, "d": direction})).scalar_one()


async def test_migration_0016_adds_what_times_a_reply_and_keeps_every_row(
        database_urls: dict[str, str]) -> None:
    app = make_url(database_urls["app"])
    subprocess.run(
        ["psql", "-h", "localhost", "-p", str(app.port), "-U", "postgres", "-d", "postgres",
         "-q", "-v", "ON_ERROR_STOP=1", "-c", f"DROP DATABASE IF EXISTS {NAME}",
         "-c", f"CREATE DATABASE {NAME} OWNER kinshift_owner"],
        check=True, capture_output=True)
    owner_url = make_url(database_urls["owner"]).set(database=NAME).render_as_string(
        hide_password=False)
    db = Database(owner_url, pooled=False)
    as_the_app = Database(app.set(database=NAME).render_as_string(hide_password=False),
                          pooled=False)
    _migrate(owner_url, "0015")
    try:
        async with db.transaction() as conn:
            tenant_id = await tenants.create(conn, name="Before 0016", kind="test")
            await set_tenant(conn, tenant_id)
            await seed.seed_demo_agency(conn, tenant_id)
            chat = (await conn.execute(text(
                "SELECT id FROM conversations ORDER BY id LIMIT 1"))).scalar_one()
            old = await _queue(conn, tenant_id, chat, "in")
        tables = await _tables(db)
        before = await _rows(db, tenant_id, tables)
        assert "reply_times" not in tables and before["messages"][0] == 1

        # To 0016 and no further: a later migration has its own test.
        _migrate(owner_url, "0016")

        assert await _tables(db) == sorted([*tables, "reply_times"])
        assert await _rows(db, tenant_id, tables) == before, "every row as it was"
        async with db.transaction(tenant_id) as conn:
            row = (await conn.execute(text(
                "SELECT answers, went_at FROM messages WHERE id = :m"), {"m": old})).one()
            assert (row.answers, row.went_at) == (None, None)
            assert (await conn.execute(text("SELECT count(*) FROM reply_times"))).scalar_one() == 0
            assert (await conn.execute(text(
                "SELECT count(*) FROM pg_policies WHERE tablename = 'reply_times'"
            ))).scalar_one() == 0, "a system table: no agency, no policy"

        # As the app: a message names what it answers only inside a
        # transaction that said so, and the saying ends with the transaction.
        async with as_the_app.transaction(tenant_id) as conn:
            plain = await _queue(conn, tenant_id, chat)
            await conn.execute(text("SELECT set_config('app.answering', :m, true)"),
                               {"m": str(old)})
            caused = await _queue(conn, tenant_id, chat)
        async with as_the_app.transaction(tenant_id) as conn:
            after = await _queue(conn, tenant_id, chat)
            named = dict((await conn.execute(text(
                "SELECT id, answers FROM messages WHERE id IN (:a, :b, :c)"),
                {"a": plain, "b": caused, "c": after})).all())
            assert named == {plain: None, caused: old, after: None}
            await conn.execute(text(
                "INSERT INTO reply_times (who, channel, worded, model, milliseconds) "
                "VALUES ('caregiver', 'web', false, false, 1200)"))
        # The table keeps out what it should never hold.
        for bad in ("('owner', 'web', false, false, 1)", "('family', 'post', false, false, 1)",
                    "('family', 'web', false, false, -1)"):
            try:
                async with as_the_app.transaction() as conn:
                    await conn.execute(text(
                        "INSERT INTO reply_times (who, channel, worded, model, milliseconds) "
                        f"VALUES {bad}"))
            except Exception as refused:  # noqa: BLE001
                assert "check constraint" in str(refused)
            else:
                raise AssertionError(f"saved {bad}")
        # Deleting the agency leaves the row: it names nobody.
        async with db.transaction() as conn:
            await tenants.delete(conn, tenant_id)
            assert (await conn.execute(text("SELECT count(*) FROM reply_times"))).scalar_one() == 1

        subprocess.run([sys.executable, "-m", "alembic", "downgrade", "0015"], check=True,
                       capture_output=True, cwd=ROOT,
                       env={**os.environ, "KINSHIFT_MIGRATIONS_URL": owner_url})
        assert await _tables(db) == tables
    finally:
        await db.dispose()
        await as_the_app.dispose()
