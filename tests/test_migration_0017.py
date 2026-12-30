"""Spec 017, check 549: migration 0017 adds three system tables with no
policy, and changes no row that was there. To 0017 and no further."""

import os
import subprocess
import sys

from sqlalchemy import text
from sqlalchemy.engine import make_url

from kinshift import seed, tenants
from kinshift.db import Database, set_tenant
from tests.test_migration_0012 import ROOT, _migrate, _tables
from tests.test_migration_0016 import _rows

NAME = "kinshift_before_0017"
NEW = ["owner_sessions", "owners", "signin_links"]


async def test_migration_0017_adds_three_system_tables_and_keeps_every_row(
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
    _migrate(owner_url, "0016")
    try:
        async with db.transaction() as conn:
            tenant_id = await tenants.create(conn, name="Before 0017", kind="test")
            await set_tenant(conn, tenant_id)
            await seed.seed_demo_agency(conn, tenant_id)
        tables = await _tables(db)
        before = await _rows(db, tenant_id, tables)
        assert not set(NEW) & set(tables)

        _migrate(owner_url, "0017")

        assert await _tables(db) == sorted([*tables, *NEW])
        assert await _rows(db, tenant_id, tables) == before, "every row as it was"
        # As the app, with no agency set: the tables are read before one is known.
        async with as_the_app.transaction() as conn:
            assert (await conn.execute(text(
                "SELECT count(*) FROM pg_policies WHERE tablename = ANY(:names)"),
                {"names": NEW})).scalar_one() == 0
            owner = (await conn.execute(text(
                "INSERT INTO owners (email, tenant_id) VALUES ('a@example.com', :t) "
                "RETURNING id"), {"t": tenant_id})).scalar_one()
            await conn.execute(text(
                "INSERT INTO signin_links (owner_id, token_hash, expires_at) "
                "VALUES (:o, 'h1', now())"), {"o": owner})
            await conn.execute(text(
                "INSERT INTO owner_sessions (owner_id, token_hash) VALUES (:o, 'h2')"),
                {"o": owner})
        for bad in ("' A@example.com'", "'A@Example.com'", "''", "'a@example.com'"):
            try:
                async with as_the_app.transaction() as conn:
                    await conn.execute(text(f"INSERT INTO owners (email) VALUES ({bad})"))
            except Exception as refused:  # noqa: BLE001
                assert "constraint" in str(refused)
            else:
                raise AssertionError(f"saved {bad}")
        # The agency goes and the owner stays, with no agency; the owner goes
        # and their links and sessions go with them.
        async with db.transaction() as conn:
            await tenants.delete(conn, tenant_id)
            assert (await conn.execute(text(
                "SELECT tenant_id FROM owners"))).scalar_one() is None
            await conn.execute(text("DELETE FROM owners"))
            for table in ("signin_links", "owner_sessions"):
                assert (await conn.execute(text(
                    f"SELECT count(*) FROM {table}"))).scalar_one() == 0

        subprocess.run([sys.executable, "-m", "alembic", "downgrade", "0016"], check=True,
                       capture_output=True, cwd=ROOT,
                       env={**os.environ, "KINSHIFT_MIGRATIONS_URL": owner_url})
        assert await _tables(db) == tables
    finally:
        await db.dispose()
        await as_the_app.dispose()
