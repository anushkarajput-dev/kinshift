"""Spec 012, section 3.1: the mark a running worker leaves. Checks 327 to 331.

The mark is one row for the whole database, so a test here sets it to what it
needs first and assumes nothing about what another test left.
"""

import asyncio
import inspect
import logging
from datetime import datetime
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from kinshift import heartbeat, jobs, tenants
from kinshift.db import Database
from kinshift.worker import Worker


async def _seen(db: Database) -> datetime:
    async with db.transaction() as conn:
        return (await conn.execute(text("SELECT seen_at FROM worker_heartbeat"))).scalar_one()


async def _database_time(db: Database) -> datetime:
    async with db.transaction() as conn:
        return (await conn.execute(text("SELECT clock_timestamp()"))).scalar_one()


async def _mark(db: Database, seconds_ago: float) -> datetime:
    async with db.transaction() as conn:
        return (await conn.execute(
            text("UPDATE worker_heartbeat SET seen_at = now() - make_interval(secs => :s) "
                 "RETURNING seen_at"), {"s": seconds_ago})).scalar_one()


async def _job(db: Database, tenant: UUID, kind: str) -> int:
    async with db.transaction(tenant) as conn:
        return await jobs.enqueue(conn, tenant, kind)


async def test_check_327_a_running_worker_renews_its_mark(db: Database, tenant: UUID) -> None:
    # Once a second, unless a test asks for faster.
    assert heartbeat.BEAT_SECONDS == 1.0
    assert inspect.signature(Worker.run_forever).parameters["beat_seconds"].default == 1.0
    await _mark(db, 0)
    stop = asyncio.Event()
    running = asyncio.create_task(
        Worker(db, {}, only_tenant=tenant).run_forever(stop, 0.02, beat_seconds=0.05))

    marks = set()
    for _ in range(20):
        await asyncio.sleep(0.03)
        marks.add(await _seen(db))
    stop.set()
    await running

    assert len(marks) >= 4, "the mark moved on again and again while the worker ran"


async def test_check_328_a_job_that_is_waiting_does_not_delay_the_mark(
        db: Database, tenant: UUID) -> None:
    await _mark(db, 0)
    started, let_go = asyncio.Event(), asyncio.Event()

    async def slow(conn, job) -> None:
        started.set()
        await let_go.wait()

    await _job(db, tenant, "slow")
    stop = asyncio.Event()
    running = asyncio.create_task(
        Worker(db, {"slow": slow}, only_tenant=tenant).run_forever(stop, 0.02, beat_seconds=0.05))
    await asyncio.wait_for(started.wait(), 5)

    first = await _seen(db)
    await asyncio.sleep(0.3)
    second = await _seen(db)
    let_go.set()
    stop.set()
    await running

    assert second > first, "renewed while the handler was still waiting"


async def test_check_329_a_worker_asked_to_stop_leaves_a_last_mark(
        db: Database, tenant: UUID) -> None:
    await _mark(db, 0)
    stop = asyncio.Event()
    # A minute between marks: the only ones in this test are the first and the last.
    running = asyncio.create_task(
        Worker(db, {}, only_tenant=tenant).run_forever(stop, 0.02, beat_seconds=60))
    await asyncio.sleep(0.2)
    asked = await _database_time(db)

    stop.set()
    await asyncio.wait_for(running, 5)

    assert await _seen(db) > asked


async def test_check_329_the_last_mark_comes_after_the_last_job(
        db: Database, tenant: UUID) -> None:
    """A job still running when the worker is asked to stop is finished first.
    The mark says "a worker was running then", so it is left after it."""
    await _mark(db, 0)
    started, let_go = asyncio.Event(), asyncio.Event()
    finished: list[datetime] = []

    async def slow(conn, job) -> None:
        started.set()
        await let_go.wait()
        finished.append((await conn.execute(text("SELECT clock_timestamp()"))).scalar_one())

    await _job(db, tenant, "slow")
    stop = asyncio.Event()
    running = asyncio.create_task(
        Worker(db, {"slow": slow}, only_tenant=tenant).run_forever(stop, 0.02, beat_seconds=60))
    await asyncio.wait_for(started.wait(), 5)
    stop.set()
    await asyncio.sleep(0.1)
    let_go.set()
    await asyncio.wait_for(running, 5)

    assert await _seen(db) > finished[0]


async def test_check_330_running_jobs_by_hand_leaves_no_mark_and_holds_no_clock(
        db: Database, tenant: UUID) -> None:
    """Rule R80: tests and the simulator run jobs with `run_once` and
    `run_until_idle`. Neither is a worker that was started, so neither says
    "I am here", and neither takes an old mark for a stop."""
    async with db.transaction() as conn:
        fast = await tenants.create(conn, name="A fast agency", kind="test",
                                    clock_mode="scaled", clock_scale=60.0)
    ran: list[int] = []

    async def note(conn, job) -> None:
        ran.append(job.id)

    try:
        old = await _mark(db, 3600)
        async with db.transaction() as conn:
            before = (await conn.execute(
                text("SELECT clock_epoch_real FROM tenants WHERE id = :t"), {"t": fast}
            )).scalar_one()
        first, second = await _job(db, tenant, "note"), await _job(db, tenant, "note")
        worker = Worker(db, {"note": note}, only_tenant=tenant)

        assert await worker.run_once() is True
        assert await worker.run_until_idle() == 1

        assert ran == [first, second]
        assert await _seen(db) == old
        async with db.transaction() as conn:
            after = (await conn.execute(
                text("SELECT clock_epoch_real FROM tenants WHERE id = :t"), {"t": fast}
            )).scalar_one()
        assert after == before
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, fast)


async def test_check_331_a_mark_that_cannot_be_written_is_logged_and_work_goes_on(
        db: Database, tenant: UUID, monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture) -> None:
    await _mark(db, 0)
    done = asyncio.Event()

    async def note(conn, job) -> None:
        done.set()

    async def broken(conn) -> None:
        raise RuntimeError("the mark could not be written")

    monkeypatch.setattr(heartbeat, "beat", broken)
    await _job(db, tenant, "note")
    stop = asyncio.Event()
    with caplog.at_level(logging.WARNING, logger="kinshift.worker"):
        running = asyncio.create_task(
            Worker(db, {"note": note}, only_tenant=tenant).run_forever(
                stop, 0.02, beat_seconds=0.05))
        await asyncio.wait_for(done.wait(), 5)
        stop.set()
        await asyncio.wait_for(running, 5)

    assert any("heartbeat" in record.getMessage() for record in caplog.records)
    async with db.transaction() as conn:
        status = (await conn.execute(
            text("SELECT status FROM jobs WHERE tenant_id = :t"), {"t": tenant})).scalar_one()
    assert status == "done"


async def test_a_worker_that_cannot_start_takes_no_job_until_it_has(
        db: Database, tenant: UUID, monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture) -> None:
    """Section 3.2 is done before the first job, so a start that fails is
    tried again. A worker that went on without it would run a stopped
    sandbox's deadlines before the answers that beat them."""
    await _mark(db, 0)
    order: list[str] = []
    done = asyncio.Event()
    resume = heartbeat.resume

    async def not_ready_at_first(conn) -> heartbeat.Resumed:
        if not order:
            order.append("could not start")
            raise RuntimeError("the database was not ready")
        resumed = await resume(conn)
        order.append("started")
        return resumed

    async def note(conn, job) -> None:
        order.append("job")
        done.set()

    monkeypatch.setattr(heartbeat, "resume", not_ready_at_first)
    await _job(db, tenant, "note")
    stop = asyncio.Event()
    with caplog.at_level(logging.ERROR, logger="kinshift.worker"):
        running = asyncio.create_task(
            Worker(db, {"note": note}, only_tenant=tenant).run_forever(
                stop, 0.02, beat_seconds=0.05))
        await asyncio.wait_for(done.wait(), 5)
        stop.set()
        await asyncio.wait_for(running, 5)

    assert order == ["could not start", "started", "job"]
    assert any("could not start" in record.getMessage() for record in caplog.records)


async def test_a_worker_asked_to_stop_while_it_cannot_start_stops(
        db: Database, tenant: UUID, monkeypatch: pytest.MonkeyPatch) -> None:
    ran: list[int] = []

    async def never(conn) -> heartbeat.Resumed:
        raise RuntimeError("the database is not there")

    async def note(conn, job) -> None:
        ran.append(job.id)

    monkeypatch.setattr(heartbeat, "resume", never)
    await _job(db, tenant, "note")
    stop = asyncio.Event()
    running = asyncio.create_task(
        Worker(db, {"note": note}, only_tenant=tenant).run_forever(stop, 0.02, beat_seconds=0.05))
    await asyncio.sleep(0.2)
    stop.set()
    await asyncio.wait_for(running, 5)

    assert ran == []


async def test_there_is_one_mark_and_the_database_refuses_a_second(db: Database) -> None:
    async with db.transaction() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM worker_heartbeat"))).scalar_one() == 1
    for second in ("INSERT INTO worker_heartbeat DEFAULT VALUES",
                   "INSERT INTO worker_heartbeat (only_row) VALUES (false)"):
        with pytest.raises(IntegrityError):
            async with db.transaction() as conn:
                await conn.execute(text(second))
