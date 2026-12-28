"""Spec 014, check 440: migration 0015 adds the `approvals` table, one more
state for a shift, three for an offer, one more kind of case and two columns,
and changes no row that was there.

A second database in the tests' own Postgres is taken to migration 0014,
given a demo agency, and then taken to 0015 and no further. The two rules the
database keeps itself are tried as the app's own role: one unsettled wait for
a visit, one open question for a family.
"""

import os
import subprocess
import sys
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from kinshift import seed, tenants
from kinshift.db import Database, set_tenant
from tests.test_migration_0012 import ROOT, _migrate, _tables

NAME = "kinshift_before_0015"
NEW_COLUMNS = {"shifts": "wave_due", "offers": "said_yes_at"}


async def _rows(db: Database, tenant_id: UUID, tables: list[str]) -> dict[str, tuple[int, str]]:
    """How many rows each table holds, and one hash of all of them, with the
    two new columns left out."""
    found = {}
    async with db.transaction(tenant_id) as conn:
        for table in tables:
            less = f" - '{NEW_COLUMNS[table]}'" if table in NEW_COLUMNS else ""
            row = (await conn.execute(text(
                f"SELECT count(*), md5(coalesce(string_agg(line, '|' ORDER BY line), '')) "
                f"FROM (SELECT (to_jsonb(t){less})::text AS line FROM {table} t) rows"
            ))).one()
            found[table] = (row[0], row[1])
    return found


async def _columns(db: Database, table: str) -> set[str]:
    async with db.transaction() as conn:
        return {row[0] for row in await conn.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name = :n"),
            {"n": table})}


def _migrate_down(url: str) -> None:
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "0014"], check=True,
                   capture_output=True, cwd=ROOT,
                   env={**os.environ, "KINSHIFT_MIGRATIONS_URL": url})


async def test_migration_0015_adds_the_wait_for_a_family_and_keeps_every_row(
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
    _migrate(owner_url, "0014")
    try:
        async with db.transaction() as conn:
            tenant_id = await tenants.create(conn, name="Before 0015", kind="test")
            await set_tenant(conn, tenant_id)
            await seed.seed_demo_agency(conn, tenant_id)
            shifts = [row.id for row in (await conn.execute(text(
                "SELECT s.id FROM shifts s WHERE s.status = 'scheduled' "
                "ORDER BY s.starts_at, s.id LIMIT 2"))).all()]
            asked = [row.id for row in (await conn.execute(text(
                "SELECT id FROM people WHERE role = 'caregiver' ORDER BY phone LIMIT 3"))).all()]
            families = [row.id for row in (await conn.execute(text(
                "SELECT id FROM people WHERE role = 'family' ORDER BY phone LIMIT 2"))).all()]
            offers = []
            for shift in shifts:
                for person in asked:
                    offers.append((shift, person, (await conn.execute(text(
                        "INSERT INTO offers (tenant_id, shift_id, caregiver_id, wave, round, "
                        "score, reason, created_at) VALUES (:t, :s, :p, 1, 1, 50, "
                        "'before 0015', now()) RETURNING id"),
                        {"t": tenant_id, "s": shift, "p": person})).scalar_one()))
        tables = await _tables(db)
        before = await _rows(db, tenant_id, tables)
        assert "approvals" not in tables and before["offers"][0] == 6
        assert "wave_due" not in await _columns(db, "shifts")

        # To 0015 and no further: a later migration has its own test.
        _migrate(owner_url, "0015")

        assert await _tables(db) == sorted([*tables, "approvals"])
        assert "wave_due" in await _columns(db, "shifts")
        assert "said_yes_at" in await _columns(db, "offers")
        assert await _rows(db, tenant_id, tables) == before, "every row as it was"
        async with db.transaction(tenant_id) as conn:
            assert (await conn.execute(text("SELECT count(*) FROM approvals"))).scalar_one() == 0
            assert (await conn.execute(text(
                "SELECT count(*) FROM shifts WHERE wave_due"))).scalar_one() == 0
            assert (await conn.execute(text(
                "SELECT count(*) FROM pg_policies WHERE tablename = 'approvals' "
                "AND policyname = 'tenant_isolation'"))).scalar_one() == 1
            assert (await conn.execute(text(
                "SELECT relrowsecurity AND relforcerowsecurity FROM pg_class "
                "WHERE relname = 'approvals'"))).scalar_one() is True

        async def wait(shift, offer, person, family, state, *, asked=True) -> None:
            """One row of `approvals`, saved by the app's own role."""
            async with as_the_app.transaction(tenant_id) as conn:
                message = None
                if asked:
                    chat = (await conn.execute(text(
                        "SELECT id FROM conversations ORDER BY id LIMIT 1"))).scalar_one()
                    message = (await conn.execute(text(
                        "INSERT INTO messages (tenant_id, conversation_id, direction, body, "
                        "status, occurred_at) VALUES (:t, :c, 'out', 'A question', 'queued', "
                        "now()) RETURNING id"), {"t": tenant_id, "c": chat})).scalar_one()
                await conn.execute(text(
                    "INSERT INTO approvals (tenant_id, shift_id, offer_id, caregiver_id, "
                    "family_id, state, question_message_id, minutes, began_at, due_at, "
                    "ended_at) VALUES (:t, :s, :o, :p, :f, :state, :m, 15, now(), "
                    "CASE WHEN :asked THEN now() + interval '15 minutes' END, "
                    "CASE WHEN :state IN ('asked', 'with_owner') THEN NULL ELSE now() END)"),
                    {"t": tenant_id, "s": shift, "o": offer, "p": person, "f": family,
                     "state": state, "m": message, "asked": asked})

        (first, one, offer_one), (_, two, offer_two) = offers[0], offers[1]
        (second, _, other_offer) = offers[3]
        # The app's own role can save a wait, and the new states.
        await wait(first, offer_one, one, families[0], "asked")
        async with as_the_app.transaction(tenant_id) as conn:
            await conn.execute(text("UPDATE shifts SET status = 'awaiting_family' WHERE id = :s"),
                               {"s": first})
            await conn.execute(text("UPDATE offers SET status = 'kept', said_yes_at = now() "
                                    "WHERE id = :o"), {"o": offer_one})
            await conn.execute(text("UPDATE offers SET status = 'in_line' WHERE id = :o"),
                               {"o": offer_two})
            await conn.execute(text("UPDATE offers SET status = 'refused' WHERE id = :o"),
                               {"o": offers[2][2]})
        # R92: a visit has one unsettled wait, asked or with the owner.
        for state in ("asked", "with_owner"):
            with pytest.raises(IntegrityError, match="approvals_one_open_per_shift"):
                await wait(first, offer_two, two, families[1], state, asked=state == "asked")
        # ... and is kept for one caregiver.
        with pytest.raises(IntegrityError, match="offers_one_kept"):
            async with as_the_app.transaction(tenant_id) as conn:
                await conn.execute(text("UPDATE offers SET status = 'kept' WHERE id = :o"),
                                   {"o": offer_two})
        # R96: a family has one question waiting for an answer. A second visit
        # of theirs can still be with the owner, asked nothing.
        with pytest.raises(IntegrityError, match="approvals_one_question_per_family"):
            await wait(second, other_offer, one, families[0], "asked")
        await wait(second, other_offer, one, families[0], "with_owner", asked=False)
        # A wait that has ended is no bar to the next one for the same visit.
        async with as_the_app.transaction(tenant_id) as conn:
            await conn.execute(text("UPDATE approvals SET state = 'refused', ended_at = now() "
                                    "WHERE shift_id = :s"), {"s": first})
        await wait(first, offer_two, two, families[0], "asked")
        # A wait that is asked says when its time is up.
        with pytest.raises(IntegrityError, match="approvals_check"):
            await wait(offers[3][0], offers[4][2], two, families[1], "asked", asked=False)
        # The owner's "let go" is an offer's state too.
        async with as_the_app.transaction(tenant_id) as conn:
            await conn.execute(text("UPDATE offers SET status = 'let_go' WHERE id = :o"),
                               {"o": offers[5][2]})
        # An approval case names its visit, its offer and its caregiver.
        async with as_the_app.transaction(tenant_id) as conn:
            await conn.execute(text(
                "INSERT INTO cases (tenant_id, kind, shift_id, offer_id, person_id, reason, "
                "notes, opened_at) VALUES (:t, 'approval', :s, :o, :p, 'No answer', '[]', "
                "now())"), {"t": tenant_id, "s": first, "o": offer_two, "p": two})
        with pytest.raises(IntegrityError, match="cases_check"):
            async with as_the_app.transaction(tenant_id) as conn:
                await conn.execute(text(
                    "INSERT INTO cases (tenant_id, kind, shift_id, reason, notes, opened_at) "
                    "VALUES (:t, 'approval', :s, 'No answer', '[]', now())"),
                    {"t": tenant_id, "s": first})
        # Another agency reads none of it (check 441).
        async with db.transaction() as conn:
            other = await tenants.create(conn, name="Another agency", kind="test")
        async with as_the_app.transaction(other) as conn:
            assert (await conn.execute(text("SELECT count(*) FROM approvals"))).scalar_one() == 0

        # And back: the new states become the nearest old ones.
        _migrate_down(owner_url)
        assert await _tables(db) == tables
        assert "wave_due" not in await _columns(db, "shifts")
        async with db.transaction(tenant_id) as conn:
            states = {row.status for row in await conn.execute(text(
                "SELECT status FROM offers"))}
            assert states == {"sent", "declined", "withdrawn"}
            assert (await conn.execute(text(
                "SELECT count(*) FROM shifts WHERE status = 'searching'"))).scalar_one() == 1
            assert (await conn.execute(text(
                "SELECT count(*) FROM cases WHERE kind = 'approval'"))).scalar_one() == 0
    finally:
        await db.dispose()
        await as_the_app.dispose()
