"""Spec 012, section 3.2: starting after a silence. Checks 332 to 340 and 343.

A stop is put in place by hand: the mark made that old, and a fast clock moved
that much further on, which is where a stop leaves both. The mark is one row
for the whole database, so every test sets it first.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import events, gateway, heartbeat, jobs, sandbox, tenants
from kinshift.config import Settings
from kinshift.db import Database
from kinshift.worker import Worker
from tests.agency import Agency
from tests.care import care_agency, settings, visit

ROOT = Path(__file__).resolve().parents[1]
Make = Callable[..., "asyncio.Future[UUID]"]


@pytest.fixture
async def make(db: Database) -> AsyncIterator[Make]:
    """Makes an agency on a fast clock, sixty to one unless told otherwise,
    and takes it away afterwards."""
    made: list[UUID] = []

    async def one(**kwargs) -> UUID:
        values = {"name": "A fast agency", "kind": "test", "clock_mode": "scaled",
                  "clock_scale": 60.0, **kwargs}
        async with db.transaction() as conn:
            made.append(await tenants.create(conn, **values))
        return made[-1]

    yield one
    async with db.transaction() as conn:
        for tenant_id in made:
            await tenants.delete(conn, tenant_id)


async def _mark(db: Database, seconds_old: float) -> None:
    async with db.transaction() as conn:
        await conn.execute(
            text("UPDATE worker_heartbeat SET seen_at = now() - make_interval(secs => :s)"),
            {"s": seconds_old})


async def _clock_on(db: Database, seconds: float, *tenant_ids: UUID) -> None:
    """Real seconds pass for these clocks with nothing running."""
    async with db.transaction() as conn:
        await conn.execute(
            text("UPDATE tenants SET clock_epoch_real = clock_epoch_real "
                 "- make_interval(secs => :s) WHERE id = ANY(CAST(:ids AS uuid[]))"),
            {"s": seconds, "ids": [str(t) for t in tenant_ids]})


async def _stop(db: Database, seconds: float, *tenant_ids: UUID) -> None:
    await _clock_on(db, seconds, *tenant_ids)
    await _mark(db, seconds)


async def _start(db: Database) -> heartbeat.Resumed:
    async with db.transaction() as conn:
        return await heartbeat.resume(conn)


async def _clock(db: Database, tenant_id: UUID):
    """The clock's row, and what it read when the mark was last renewed."""
    async with db.transaction() as conn:
        return (await conn.execute(
            text("SELECT t.clock_epoch_real AS real, t.clock_epoch_virtual AS virtual, "
                 "t.clock_epoch_virtual + (h.seen_at - t.clock_epoch_real) * t.clock_scale "
                 "AS at_mark, to_jsonb(t)::text AS row, tenant_now(t.id) AS now "
                 "FROM tenants t, worker_heartbeat h WHERE t.id = :t"), {"t": tenant_id})).one()


async def _mark_age(db: Database) -> float:
    async with db.transaction() as conn:
        return float((await conn.execute(text(
            "SELECT extract(epoch FROM clock_timestamp() - seen_at) FROM worker_heartbeat"
        ))).scalar_one())


async def _steps(db: Database, tenant_id: UUID) -> list:
    async with db.transaction(tenant_id) as conn:
        return (await conn.execute(text(
            "SELECT type, reason, data, occurred_at FROM events ORDER BY id"))).all()


async def _exists(db: Database, tenant_id: UUID) -> bool:
    async with db.transaction() as conn:
        return (await conn.execute(
            text("SELECT count(*) FROM tenants WHERE id = :t"), {"t": tenant_id})).scalar_one() == 1


def _moved(before, after) -> float:
    return (after.real - before.real).total_seconds()


# --- the clocks -------------------------------------------------------------------


async def test_check_332_after_a_stop_every_fast_clock_reads_what_it_read_at_the_last_mark(
        db: Database, make: Make) -> None:
    first, second = await make(), await make(clock_scale=30.0)
    await _stop(db, 90, first, second)
    before = {t: await _clock(db, t) for t in (first, second)}

    resumed = await _start(db)

    assert resumed.stopped and 90 <= resumed.silence < 95
    for tenant_id in (first, second):
        after = await _clock(db, tenant_id)
        assert _moved(before[tenant_id], after) == pytest.approx(resumed.silence, abs=1e-5)
        assert resumed.held[tenant_id] == pytest.approx(resumed.silence, abs=1e-5)
        assert after.virtual == before[tenant_id].virtual
        # What it read at the old mark is what it reads now, at the new one.
        assert after.at_mark == before[tenant_id].at_mark
    assert await _mark_age(db) < 5, "the mark is renewed"


async def test_check_333_four_seconds_are_not_a_stop(db: Database, make: Make) -> None:
    assert heartbeat.STOP_SECONDS == 5.0
    tenant_id = await make()
    await _stop(db, 4, tenant_id)
    before = await _clock(db, tenant_id)

    resumed = await _start(db)

    assert not resumed.stopped and resumed.held == {}
    assert (await _clock(db, tenant_id)).real == before.real
    assert await _steps(db, tenant_id) == []
    assert await _mark_age(db) < 4, "the mark is renewed all the same"


async def test_check_334_a_real_clock_and_a_clock_set_by_hand_are_never_held(
        db: Database, make: Make, tenant: UUID) -> None:
    real = await make(clock_mode="real", clock_scale=1.0)
    # A real agency that somebody once gave a scale: it is the mode that counts.
    real_with_a_scale = await make(clock_mode="real", clock_scale=60.0)
    # All three were there for the whole hour. Made a moment ago they would be
    # left alone for another reason (no clock is held back past its own
    # start), and holding a real clock went unnoticed by this test.
    await _stop(db, 3600, real, real_with_a_scale, tenant)
    before = {t: (await _clock(db, t)).row for t in (real, real_with_a_scale, tenant)}

    resumed = await _start(db)

    assert resumed.stopped
    for tenant_id in (real, real_with_a_scale, tenant):
        assert (await _clock(db, tenant_id)).row == before[tenant_id]
        assert tenant_id not in resumed.held
        assert await _steps(db, tenant_id) == []


async def test_check_335_a_clock_is_held_only_back_to_its_newest_step(
        db: Database, make: Make) -> None:
    """The mark can be a second older than the stop. A step saved in that
    second must not end up in the clock's future (rule R76)."""
    tenant_id = await make()
    await _clock_on(db, 30, tenant_id)
    async with db.transaction(tenant_id) as conn:
        await events.record(conn, tenant_id, "shift.confirmed", reason="Saved after the mark")
    (step,) = await _steps(db, tenant_id)
    await _clock_on(db, 60, tenant_id)
    await _mark(db, 90)
    before = await _clock(db, tenant_id)

    resumed = await _start(db)

    after = await _clock(db, tenant_id)
    assert resumed.stopped and resumed.silence >= 90
    assert 60 <= _moved(before, after) < 65, "sixty seconds, not ninety"
    assert resumed.held[tenant_id] == pytest.approx(_moved(before, after), abs=1e-5)
    # At the new mark it reads the time of that step, and never less.
    assert timedelta(0) <= after.at_mark - step.occurred_at < timedelta(milliseconds=1)
    # Its step says both numbers: how long nothing ran, and how long it waited.
    said = (await _steps(db, tenant_id))[-1]
    assert said.type == "sandbox.resumed" and said.data["stopped_seconds"] == 90
    assert 60 <= said.data["held_seconds"] < 65


async def test_check_335_rounding_never_leaves_a_clock_a_moment_before_its_newest_step(
        db: Database, make: Make) -> None:
    """A step's time is turned into real time by dividing by sixty, which
    rounds. This step is ten real seconds and 29 millionths of a clock second
    after the start: rounded down, the clock would read 29 millionths less
    than a step it has already recorded."""
    tenant_id = await make()
    async with db.transaction(tenant_id) as conn:
        step = (await conn.execute(
            text("INSERT INTO events (tenant_id, type, reason, data, occurred_at) "
                 "SELECT id, 'shift.confirmed', 'Saved after the mark', '{}', "
                 "clock_epoch_virtual + interval '600 seconds 29 microseconds' "
                 "FROM tenants WHERE id = :t RETURNING occurred_at"), {"t": tenant_id}
        )).scalar_one()
    await _stop(db, 90, tenant_id)

    await _start(db)

    after = await _clock(db, tenant_id)
    assert timedelta(0) <= after.at_mark - step < timedelta(milliseconds=1)


async def test_check_335_a_clock_is_never_put_before_its_own_start(
        db: Database, make: Make) -> None:
    await _mark(db, 90)
    # Made three seconds ago, long after the last mark, with no step yet.
    tenant_id = await make()
    await _clock_on(db, 3, tenant_id)
    before = await _clock(db, tenant_id)

    resumed = await _start(db)

    after = await _clock(db, tenant_id)
    assert 3 <= _moved(before, after) < 8, "three seconds, not ninety"
    assert resumed.held[tenant_id] == pytest.approx(_moved(before, after), abs=1e-5)
    assert after.at_mark == after.virtual, "it reads the moment it was started at"
    assert after.now >= after.virtual


async def test_a_clock_that_would_be_held_for_under_a_second_is_left_alone(
        db: Database, make: Make) -> None:
    """The mark is renewed once a second, so it is only that exact. A sandbox
    made a moment before the start has nothing to wait for and gets no step."""
    await _mark(db, 90)
    tenant_id = await make()
    before = await _clock(db, tenant_id)

    resumed = await _start(db)

    assert resumed.stopped and tenant_id not in resumed.held
    assert (await _clock(db, tenant_id)).real == before.real
    assert await _steps(db, tenant_id) == []


async def test_holding_a_clock_never_moves_it_forward(db: Database, make: Make) -> None:
    """Rule R76. A mark that is in the future, as after the database's own
    clock was set back, is no silence at all."""
    tenant_id = await make()
    await _mark(db, -3600)
    before = await _clock(db, tenant_id)

    resumed = await _start(db)

    assert not resumed.stopped and resumed.held == {}
    assert (await _clock(db, tenant_id)).real == before.real
    assert 0 <= await _mark_age(db) < 5, "and the mark says now again"


async def test_a_start_leaves_the_callers_transaction_with_no_agency_set(
        db: Database, make: Make) -> None:
    """Each fast clock's steps are read with that agency set. Whoever called
    must not be left looking at the last one's rows."""
    tenant_id = await make()
    await _stop(db, 90, tenant_id)

    async with db.transaction() as conn:
        resumed = await heartbeat.resume(conn)
        left = (await conn.execute(
            text("SELECT current_setting('app.tenant_id', true)"))).scalar_one()
        seen = (await conn.execute(text("SELECT count(*) FROM events"))).scalar_one()

    assert tenant_id in resumed.held
    assert left == "" and seen == 0


# --- two workers ------------------------------------------------------------------


async def test_check_336_two_workers_starting_together_hold_the_clocks_once(
        db: Database, make: Make) -> None:
    tenant_id = await make()
    await _stop(db, 90, tenant_id)
    before = await _clock(db, tenant_id)

    async with db.transaction() as first:
        one = await heartbeat.resume(first)
        # The first has held the clocks and not yet finished. The second
        # must wait for it, not measure the same silence again.
        second = asyncio.create_task(_start(db))
        await asyncio.sleep(0.3)
        assert not second.done(), "the second waits for the first one's lock on the row"
    two = await asyncio.wait_for(second, 5)

    assert one.stopped and one.held[tenant_id] == pytest.approx(one.silence, abs=1e-5)
    assert not two.stopped and two.held == {} and two.released == 0 and two.deleted == 0
    assert _moved(before, await _clock(db, tenant_id)) == pytest.approx(one.silence, abs=1e-5)
    assert [s.type for s in await _steps(db, tenant_id)] == ["sandbox.resumed"]


# --- what the stopped worker left half done ----------------------------------------


async def test_check_337_a_job_left_running_is_taken_at_once_after_a_stop_only(
        db: Database, make: Make) -> None:
    tenant_id = await make()
    ran: list[int] = []

    async def note(conn, job) -> None:
        ran.append(job.id)

    async with db.transaction(tenant_id) as conn:
        job_id = await jobs.enqueue(conn, tenant_id, "note")
    async with db.transaction() as conn:
        # A worker took it and was gone before it finished.
        assert (await jobs.claim(conn, visibility_seconds=60, only_tenant=tenant_id)).id == job_id
    worker = Worker(db, {"note": note}, only_tenant=tenant_id)

    await _mark(db, 0)
    quiet = await _start(db)
    assert not quiet.stopped and quiet.released == 0
    assert await worker.run_once() is False, "with a worker alive it is left to its minute"

    await _stop(db, 90, tenant_id)
    stopped = await _start(db)
    assert stopped.released >= 1
    assert await worker.run_once() is True
    assert ran == [job_id]


async def test_check_337_a_job_that_is_only_waiting_is_not_touched(
        db: Database, make: Make) -> None:
    tenant_id = await make()
    async with db.transaction(tenant_id) as conn:
        await jobs.enqueue(conn, tenant_id, "later", delay_seconds=3600)
        await jobs.enqueue(conn, tenant_id, "now")
    async with db.transaction() as conn:
        before = (await conn.execute(text(
            "SELECT to_jsonb(j)::text FROM jobs j WHERE tenant_id = :t ORDER BY id"),
            {"t": tenant_id})).all()
    await _stop(db, 90, tenant_id)

    await _start(db)

    async with db.transaction() as conn:
        after = (await conn.execute(text(
            "SELECT to_jsonb(j)::text FROM jobs j WHERE tenant_id = :t ORDER BY id"),
            {"t": tenant_id})).all()
    assert after == before, "a timer keeps its time on the agency's clock"


# --- sandboxes whose time is up ----------------------------------------------------


async def test_check_338_a_sandbox_whose_real_time_is_up_is_gone_before_any_job_is_taken(
        db: Database, make: Make) -> None:
    over = datetime.now(UTC) - timedelta(seconds=1)
    gone = await make(kind="sandbox", expires_at=over)
    kept = await make(kind="sandbox", expires_at=datetime.now(UTC) + timedelta(hours=1))
    # Only a sandbox has two hours to live. Anything else with a date is left.
    not_a_sandbox = await make(kind="test", expires_at=over)
    ran: list[int] = []

    async def note(conn, job) -> None:
        ran.append(job.id)

    async with db.transaction(gone) as conn:
        await jobs.enqueue(conn, gone, "note")

    # With a worker alive there was no stop: the sandbox is left to its own timer.
    await _mark(db, 0)
    quiet = await _start(db)
    assert quiet.deleted == 0 and await _exists(db, gone)

    await _stop(db, 90, gone, kept)
    stop = asyncio.Event()
    running = asyncio.create_task(
        Worker(db, {"note": note}, only_tenant=gone).run_forever(stop, 0.02, beat_seconds=0.05))
    for _ in range(100):
        await asyncio.sleep(0.02)
        if not await _exists(db, gone):
            break
    await asyncio.sleep(0.1)
    stop.set()
    await asyncio.wait_for(running, 5)

    assert not await _exists(db, gone)
    assert ran == [], "none of its jobs was run first"
    assert await _exists(db, kept) and await _exists(db, not_a_sandbox)


# --- what the timeline says ---------------------------------------------------------


async def test_check_339_a_held_sandbox_gets_one_step_saying_so(
        db: Database, make: Make, tenant: UUID) -> None:
    held = await make()
    real = await make(clock_mode="real", clock_scale=1.0)
    await _stop(db, 90, held)
    before = await _clock(db, held)
    fresh = await make()

    resumed = await _start(db)

    (step,) = await _steps(db, held)
    assert step.type == "sandbox.resumed"
    assert step.data == {"stopped_seconds": round(resumed.silence),
                         "held_seconds": round(resumed.held[held], 3)}
    assert step.data["stopped_seconds"] == 90 and "90 seconds" in step.reason
    # The step is at the moment the clock stopped at, not ninety minutes on.
    assert step.occurred_at == before.at_mark
    for tenant_id in (fresh, real, tenant):
        assert await _steps(db, tenant_id) == []
    # A second start straight after finds a worker alive and adds nothing.
    await _start(db)
    assert len(await _steps(db, held)) == 1
    words = (ROOT / "web" / "src" / "lib" / "timeline.ts").read_text()
    assert '"sandbox.resumed"' in words, "the step has its words for the screen"


# --- nothing else -------------------------------------------------------------------


async def _rows(db: Database, tenant_id: UUID) -> dict[str, list[str]]:
    """Every row this agency has in every table, as text. The two columns a
    start may change are left out here and looked at on their own."""
    found: dict[str, list[str]] = {}
    async with db.transaction(tenant_id) as conn:
        tables = (await conn.execute(text(
            "SELECT t.table_name, EXISTS (SELECT 1 FROM information_schema.columns c "
            "WHERE c.table_schema = 'public' AND c.table_name = t.table_name "
            "AND c.column_name = 'tenant_id') AS fenced "
            "FROM information_schema.tables t WHERE t.table_schema = 'public' "
            "AND t.table_type = 'BASE TABLE' "
            # reply_times has no agency in it at all (spec 016), and an owner's
            # three tables are not an agency's rows (spec 017): nothing to read.
            "AND t.table_name NOT IN ('alembic_version', 'worker_heartbeat', "
            "'reply_times', 'owners', 'signin_links', 'owner_sessions') "
            "ORDER BY 1"))).all()
        for table, fenced in tables:
            where = "r.tenant_id = :t" if fenced else "r.id = :t"
            assert fenced or table == "tenants", f"a table this check cannot read: {table}"
            rows = await conn.execute(text(
                f"SELECT (to_jsonb(r) - 'clock_epoch_real' - 'locked_until')::text "
                f"FROM {table} r WHERE {where} ORDER BY 1"), {"t": tenant_id})
            found[table] = [row[0] for row in rows]
    return found


async def test_check_340_a_start_changes_nothing_else_in_an_agency_it_keeps(
        db: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    """Rule R77, on a sandbox as the app makes one: people, clients, a week of
    visits, their timers, a message waiting to go, and one job left running."""
    tenant_id, _ = await sandbox.create(db, Settings(_env_file=None, debounce_seconds=0.05))
    try:
        async with db.transaction(tenant_id) as conn:
            person = (await conn.execute(text(
                "SELECT id FROM people WHERE role = 'caregiver' ORDER BY phone LIMIT 1"
            ))).scalar_one()
            await gateway.notify(conn, tenant_id, person, "Namaste", reason="A test's message")
        async with db.transaction() as conn:
            left_running = await jobs.claim(conn, visibility_seconds=60, only_tenant=tenant_id)
        assert left_running is not None and left_running.kind == "send_message"
        await _stop(db, 90, tenant_id)
        before = await _rows(db, tenant_id)
        assert all(before[t] for t in ("people", "clients", "shifts", "jobs", "messages",
                                       "conversations", "events")), "something to compare"

        resumed = await _start(db)

        after = await _rows(db, tenant_id)
        assert resumed.stopped and tenant_id in resumed.held
        new_steps = [row for row in after["events"] if row not in before["events"]]
        assert len(new_steps) == 1 and '"sandbox.resumed"' in new_steps[0]
        assert len(after["events"]) == len(before["events"]) + 1
        for table in before:
            if table != "events":
                assert after[table] == before[table], table
        assert set(after) == set(before)
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, tenant_id)


# --- week 8's timers ---------------------------------------------------------------


async def _on_a_fast_clock(db: Database, agency: Agency, kind: str, due_in: float) -> None:
    """Put a test agency on a sandbox's clock, with its one timer of this
    kind due in so many of its seconds."""
    async with db.transaction() as conn:
        await conn.execute(
            text("UPDATE tenants SET clock_mode = 'scaled', clock_scale = 60, "
                 "clock_epoch_real = now(), clock_epoch_virtual = "
                 "(SELECT run_at FROM jobs WHERE tenant_id = :t AND kind = :kind "
                 " AND status = 'queued') - make_interval(secs => :due) WHERE id = :t"),
            {"t": agency.tenant, "kind": kind, "due": due_in})


async def _waiting(db: Database, agency: Agency, kind: str):
    async with db.transaction() as conn:
        return (await conn.execute(
            text("SELECT status, extract(epoch FROM run_at - tenant_now(tenant_id)) AS due_in "
                 "FROM jobs WHERE tenant_id = :t AND kind = :kind ORDER BY id DESC LIMIT 1"),
            {"t": agency.tenant, "kind": kind})).one()


async def _pass(db: Database, agency: Agency, seconds: float) -> None:
    """So many of the agency's seconds pass with the worker running."""
    async with db.transaction() as conn:
        await conn.execute(
            text("UPDATE tenants SET clock_epoch_virtual = clock_epoch_virtual "
                 "+ make_interval(secs => :s) WHERE id = :t"), {"s": seconds, "t": agency.tenant})
    await agency.worker().run_until_idle()


@pytest.mark.parametrize("kind", ["visit_note", "care_family_line"])
async def test_check_343_a_timer_due_two_minutes_after_the_stop_began_waits_two_minutes_more(
        db: Database, tenant: UUID, kind: str) -> None:
    agency = await care_agency(db, tenant)
    await settings(db, tenant, care_notes=True)
    await visit(agency)
    if kind == "care_family_line":
        # A problem: the family's line waits an hour for the owner. (With no
        # answer at all, the note waits half an hour for the report.)
        await agency.says(agency.meena, "Nahi")
    assert (await _waiting(db, agency, kind)).status == "queued"
    sent_before = len(await agency.sent_to(agency.family))
    await _on_a_fast_clock(db, agency, kind, due_in=120)

    await _stop(db, 90, tenant)
    resumed = await _start(db)
    await agency.worker().run_until_idle()

    assert tenant in resumed.held
    timer = await _waiting(db, agency, kind)
    assert timer.status == "queued", "it did not run at once"
    assert 60 < timer.due_in <= 120, "it is still two minutes away on the agency's clock"
    assert len(await agency.sent_to(agency.family)) == sent_before

    await _pass(db, agency, 121)

    assert (await _waiting(db, agency, kind)).status == "done"
    assert len(await agency.sent_to(agency.family)) == sent_before + 1
