"""Spec 012, section 3.5: migration 0013 makes one table with one row, and
touches nothing else.

A second database in the tests' own Postgres is taken to migration 0012,
given a demo agency, and then taken to 0013. Every row that was there before
is the same afterwards. The new table is a system table like `jobs`: no
agency owns the worker's mark, so it has no fence, and the app's role can
write it.
"""

import os
import subprocess
import sys

from sqlalchemy import text
from sqlalchemy.engine import make_url

from kinshift import seed, shift_monitor, tenants
from kinshift.db import Database, set_tenant
from tests.test_migration_0012 import ROOT, _migrate, _rows, _tables

NAME = "kinshift_before_0013"


async def test_migration_0013_adds_the_mark_and_keeps_every_row(
        database_urls: dict[str, str]) -> None:
    app = make_url(database_urls["app"])
    subprocess.run(
        ["psql", "-h", "localhost", "-p", str(app.port), "-U", "postgres", "-d", "postgres",
         "-q", "-v", "ON_ERROR_STOP=1", "-c", f"DROP DATABASE IF EXISTS {NAME}",
         "-c", f"CREATE DATABASE {NAME} OWNER kinshift_owner"],
        check=True, capture_output=True)
    owner_url = make_url(database_urls["owner"]).set(database=NAME)
    app_url = app.set(database=NAME)
    _migrate(owner_url.render_as_string(hide_password=False), "0012")
    db = Database(owner_url.render_as_string(hide_password=False), pooled=False)
    as_the_app = Database(app_url.render_as_string(hide_password=False), pooled=False)
    try:
        async with db.transaction() as conn:
            tenant_id = await tenants.create(conn, name="Before 0013", kind="test")
            await set_tenant(conn, tenant_id)
            await seed.seed_demo_agency(conn, tenant_id)
            await shift_monitor.schedule_shift_timers(conn, tenant_id)
        before_tables = await _tables(db)
        before = await _rows(db, tenant_id, before_tables)
        assert "worker_heartbeat" not in before_tables
        assert before["people"][0] > 50 and before["jobs"][0] > 100

        _migrate(owner_url.render_as_string(hide_password=False), "0013")

        assert set(await _tables(db)) == set(before_tables) | {"worker_heartbeat"}
        assert await _rows(db, tenant_id, before_tables) == before, "every row as it was"
        async with db.transaction() as conn:
            marks = (await conn.execute(text(
                "SELECT extract(epoch FROM now() - seen_at) AS age FROM worker_heartbeat"))).all()
            fenced = (await conn.execute(text(
                "SELECT relrowsecurity OR relforcerowsecurity FROM pg_class "
                "WHERE relname = 'worker_heartbeat'"))).scalar_one()
            policies = (await conn.execute(text(
                "SELECT count(*) FROM pg_policies WHERE tablename = 'worker_heartbeat'"
            ))).scalar_one()
        # One row, saying the time of the migration.
        assert len(marks) == 1 and 0 <= marks[0].age < 60
        assert fenced is False and policies == 0
        # The app's own role, which owns no table, can lock it and write it.
        async with as_the_app.transaction() as conn:
            await conn.execute(text("SELECT 1 FROM worker_heartbeat FOR UPDATE"))
            written = (await conn.execute(text(
                "UPDATE worker_heartbeat SET seen_at = now()"))).rowcount
        assert written == 1

        _migrate_down(owner_url.render_as_string(hide_password=False))
        assert set(await _tables(db)) == set(before_tables)
        assert await _rows(db, tenant_id, before_tables) == before
    finally:
        await db.dispose()
        await as_the_app.dispose()


def _migrate_down(url: str) -> None:
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "0012"], check=True,
                   capture_output=True, cwd=ROOT,
                   env={**os.environ, "KINSHIFT_MIGRATIONS_URL": url})
