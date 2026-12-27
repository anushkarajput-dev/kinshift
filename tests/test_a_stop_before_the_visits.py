"""Spec 012, checks 341, 342 and 344: what was seen on 26 Dec 2026.

A sandbox as the app makes one, at five to six in the morning: eight day
visits start at eight, so their reminders go at six. The app then stops for
ninety seconds, which is ninety of the sandbox's minutes. Before this spec the
worker came back at half past seven to find every caregiver's "coming" and
every confirmation deadline overdue together, ran the deadlines first, and
opened all eight visits for no confirmation.

The stop is put in place by hand (the mark made ninety seconds old, the clock
moved ninety seconds further on) and then a worker is started as the app
starts one. After that the day is played by moving the clock to each next
timer, which is what a worker that is never late would see.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import handlers, jobs, sandbox, simulator, tenants
from kinshift.config import Settings
from kinshift.db import Database
from kinshift.llm import RuleBasedReader
from kinshift.worker import Worker

# Five to six in the morning in India, and the day's visits.
MORNING = datetime(2026, 1, 5, 0, 25, tzinfo=UTC)
SIX = datetime(2026, 1, 5, 0, 30, tzinfo=UTC)
EIGHT = datetime(2026, 1, 5, 2, 30, tzinfo=UTC)
EVENING = datetime(2026, 1, 5, 15, 0, tzinfo=UTC)   # half past eight at night


async def _sandbox(db: Database, monkeypatch: pytest.MonkeyPatch, **settings) -> UUID:
    """A sandbox whose clock says five to six in the morning when it is seeded."""
    create = tenants.create

    async def at_five_to_six(conn, **kwargs) -> UUID:
        tenant_id = await create(conn, **kwargs)
        await conn.execute(
            text("UPDATE tenants SET clock_epoch_virtual = :at WHERE id = :t"),
            {"at": MORNING, "t": tenant_id})
        return tenant_id

    monkeypatch.setattr(tenants, "create", at_five_to_six)
    tenant_id, _ = await sandbox.create(db, Settings(_env_file=None, **settings))
    monkeypatch.setattr(tenants, "create", create)
    return tenant_id


def _worker(db: Database, tenant_id: UUID) -> Worker:
    plain, staged, on_failure = handlers.build(RuleBasedReader())
    return Worker(db, plain, staged=staged, on_failure=on_failure, only_tenant=tenant_id)


async def _play(db: Database, tenant_id: UUID, until: datetime) -> None:
    """Let the sandbox's time go by to `until`, one timer at a time, running
    everything that falls due on the way."""
    worker = _worker(db, tenant_id)
    for _ in range(5000):
        await worker.run_until_idle()
        async with db.transaction() as conn:
            now, upcoming = (await conn.execute(
                text("SELECT tenant_now(:t), (SELECT min(run_at) FROM jobs "
                     "WHERE tenant_id = :t AND status = 'queued' AND run_at IS NOT NULL)"),
                {"t": tenant_id})).one()
            if now >= until:
                return
            await conn.execute(
                text("UPDATE tenants SET clock_epoch_virtual = clock_epoch_virtual "
                     "+ GREATEST(:to - tenant_now(id), interval '0') WHERE id = :t"),
                {"to": min(upcoming or until, until), "t": tenant_id})
    raise AssertionError("the day never ended")


async def _stop_for_ninety_seconds(db: Database, tenant_id: UUID) -> None:
    async with db.transaction() as conn:
        await conn.execute(
            text("UPDATE tenants SET clock_epoch_real = clock_epoch_real "
                 "- interval '90 seconds' WHERE id = :t"), {"t": tenant_id})
        await conn.execute(
            text("UPDATE worker_heartbeat SET seen_at = now() - interval '90 seconds'"))


async def _the_worker_starts(db: Database, tenant_id: UUID) -> None:
    """As the app starts one. It is given until its mark is fresh, or two
    seconds, and then asked to stop; the day is played by hand from there."""
    stop = asyncio.Event()
    running = asyncio.create_task(_worker(db, tenant_id).run_forever(stop, 0.02))
    for _ in range(100):
        await asyncio.sleep(0.02)
        async with db.transaction() as conn:
            fresh = (await conn.execute(text(
                "SELECT seen_at > now() - interval '5 seconds' FROM worker_heartbeat"
            ))).scalar_one()
        if fresh:
            break
    stop.set()
    await asyncio.wait_for(running, 30)


async def _visits(db: Database, tenant_id: UUID) -> list:
    async with db.transaction(tenant_id) as conn:
        return (await conn.execute(
            text("SELECT s.id, s.status, s.reminded_at, s.confirmed_at, s.checked_in_at, "
                 "s.checked_out_at, s.caregiver_id, "
                 "(SELECT count(*) FROM shift_reports r WHERE r.shift_id = s.id) AS reports, "
                 "(SELECT count(*) FROM events e WHERE e.type = 'shift.opened' "
                 " AND e.subject_id = s.id::text) AS opened "
                 "FROM shifts s WHERE s.starts_at = :eight ORDER BY s.id"),
            {"eight": EIGHT})).all()


async def _reminded(db: Database, monkeypatch: pytest.MonkeyPatch, **settings) -> UUID:
    tenant_id = await _sandbox(db, monkeypatch, **settings)
    await _play(db, tenant_id, SIX + timedelta(minutes=1))
    visits = await _visits(db, tenant_id)
    assert len(visits) == 8 and all(v.reminded_at is not None for v in visits)
    assert not any(v.confirmed_at for v in visits), "nobody has answered yet"
    return tenant_id


async def test_check_341_a_stop_of_ninety_seconds_opens_no_visit(
        db: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    tenant_id = await _reminded(db, monkeypatch, debounce_seconds=0.05)
    try:
        await _stop_for_ninety_seconds(db, tenant_id)
        await _the_worker_starts(db, tenant_id)
        await _play(db, tenant_id, EVENING)

        visits = await _visits(db, tenant_id)
        opened = sum(v.opened for v in visits)
        assert opened == 0, f"{opened} of 8 visits were opened and searched for"
        deadline = EIGHT - timedelta(hours=1)
        assert all(v.confirmed_at is not None and v.confirmed_at < deadline for v in visits), \
            'every "coming" was read before its deadline'
        assert all(v.checked_in_at is not None and v.checked_in_at <= EIGHT for v in visits)
        assert [v.status for v in visits] == ["completed"] * 8
        assert [v.reports for v in visits] == [1] * 8, "each visit has its report"

        # Check 344: the simulator's rules hold on this agency after the stop.
        # Rule I6 is for a run that is over: here the rest of the sandbox's
        # week is still to come, so its timers wait. What I6 is for is looked
        # at directly: no job failed, is stuck, or is overdue.
        async with db.transaction(tenant_id) as conn:
            broken = await simulator.check(conn, tenant_id)
            steps = (await conn.execute(text(
                "SELECT count(*) FROM events WHERE type = 'sandbox.resumed'"))).scalar_one()
        async with db.transaction() as conn:
            unfinished = (await conn.execute(text(
                "SELECT count(*) FROM jobs WHERE tenant_id = :t AND (status IN ('failed', "
                "'running') OR (status = 'queued' AND (run_at IS NULL "
                "OR run_at <= tenant_now(tenant_id))))"), {"t": tenant_id})).scalar_one()
        assert [rule for rule in broken if not rule.startswith("I6 ")] == []
        assert unfinished == 0
        assert steps == 1
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, tenant_id)


async def test_check_342_a_message_caught_mid_read_by_the_stop_is_read_once_after_it(
        db: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    # The app's own pause before a chat is read: five real seconds, which is
    # five of the sandbox's minutes.
    tenant_id = await _reminded(db, monkeypatch, debounce_seconds=5)
    try:
        # Ten past six: every "coming" has arrived and waits out its pause.
        await _play(db, tenant_id, SIX + timedelta(minutes=14))
        async with db.transaction() as conn:
            await conn.execute(
                text("UPDATE tenants SET clock_epoch_virtual = clock_epoch_virtual + "
                     "((SELECT min(run_at) FROM jobs WHERE tenant_id = :t AND status = 'queued' "
                     "  AND kind = 'read_conversation') - tenant_now(id)) WHERE id = :t"),
                {"t": tenant_id})
        async with db.transaction() as conn:
            # A worker took the first chat to read, and the app stopped under it.
            caught = await jobs.claim(conn, visibility_seconds=60, only_tenant=tenant_id)
        assert caught is not None and caught.kind == "read_conversation"

        await _stop_for_ninety_seconds(db, tenant_id)
        await _the_worker_starts(db, tenant_id)
        await _play(db, tenant_id, EIGHT - timedelta(minutes=50))

        visits = await _visits(db, tenant_id)
        assert all(v.confirmed_at is not None for v in visits), "nothing was lost"
        assert sum(v.opened for v in visits) == 0
        async with db.transaction(tenant_id) as conn:
            job = (await conn.execute(
                text("SELECT status, attempts FROM jobs WHERE id = :id"), {"id": caught.id})).one()
            said = (await conn.execute(text(
                "SELECT c.person_id, count(*) AS messages, count(DISTINCT m.body) AS different "
                "FROM messages m JOIN conversations c ON c.id = m.conversation_id "
                "WHERE m.direction = 'out' AND c.person_id = ANY(CAST(:who AS uuid[])) "
                "GROUP BY c.person_id"), {"who": [str(v.caregiver_id) for v in visits]})).all()
            read = (await conn.execute(text(
                "SELECT count(*) FROM events WHERE type = 'shift.attendance_confirmed'"
            ))).scalar_one()
        assert (job.status, job.attempts) == ("done", 2), "taken once more, and finished"
        assert read == 8, "each one read once"
        assert len(said) == 8 and len({row.messages for row in said}) == 1, \
            "the one caught in flight was told no more and no less than the others"
        assert all(row.messages == row.different for row in said), "nothing was said twice"
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, tenant_id)
