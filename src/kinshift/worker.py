"""The background worker: claims jobs and runs their handlers.

A handler runs inside one transaction, scoped to the job's tenant, and the job
is marked done in that same transaction. So a handler's database changes happen
exactly once: if the worker dies before the commit, nothing was saved and the
job is simply run again.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from kinshift import events, heartbeat, jobs
from kinshift.db import Database
from kinshift.jobs import Job

log = logging.getLogger("kinshift.worker")

Handler = Callable[[AsyncConnection, Job], Awaitable[None]]

# A staged handler does its slow work first, with no transaction open (this is
# where a model is called), and returns the step that saves the result.
Apply = Callable[[AsyncConnection], Awaitable[None]]
StagedHandler = Callable[[Database, Job], Awaitable[Apply | None]]


class Worker:
    def __init__(
        self,
        db: Database,
        handlers: dict[str, Handler],
        *,
        staged: dict[str, StagedHandler] | None = None,
        on_failure: dict[str, Handler] | None = None,
        visibility_seconds: float = 60.0,
        only_tenant: UUID | None = None,
    ) -> None:
        self.db = db
        self.handlers = handlers
        self.staged = staged or {}
        self.on_failure = on_failure or {}
        self.visibility_seconds = visibility_seconds
        self.only_tenant = only_tenant
        # When this worker last looked for work, for the health check.
        self.last_looked = time.monotonic()

    async def claim(self) -> Job | None:
        async with self.db.transaction() as conn:
            return await jobs.claim(
                conn, visibility_seconds=self.visibility_seconds, only_tenant=self.only_tenant
            )

    async def run_once(self) -> bool:
        """Run one job if any is ready. Returns False when there was nothing to do."""
        self.last_looked = time.monotonic()
        job = await self.claim()
        if job is None:
            return False

        if job.attempts > job.max_attempts:
            # Its worker kept dying mid-run. Stop handing it out.
            async with self.db.transaction() as conn:
                await jobs.mark_failed(conn, job.id, "worker died on every attempt")
            await self._gave_up(job, "worker died on every attempt")
            return True

        try:
            if job.kind in self.staged:
                apply = await self.staged[job.kind](self.db, job)
                async with self.db.transaction(job.tenant_id) as conn:
                    if apply is not None:
                        await apply(conn)
                    await jobs.mark_done(conn, job.id)
            else:
                handler = self.handlers.get(job.kind)
                if handler is None:
                    raise LookupError(f"no handler for job kind {job.kind!r}")
                async with self.db.transaction(job.tenant_id) as conn:
                    await handler(conn, job)
                    await jobs.mark_done(conn, job.id)
        except Exception as exc:  # the handler's transaction has been rolled back
            backoff = min(2.0**job.attempts, 60.0)
            async with self.db.transaction() as conn:
                status = await jobs.mark_retry(conn, job.id, repr(exc), backoff)
            log.warning("job %s (%s) failed, now %s: %r", job.id, job.kind, status, exc)
            if status == "failed":
                await self._gave_up(job, repr(exc))
        return True

    async def _gave_up(self, job: Job, error: str) -> None:
        """A job has run out of attempts. Never let that pass in silence: put it
        on the timeline and run the clean-up for that kind of job, if there is one."""
        try:
            async with self.db.transaction(job.tenant_id) as conn:
                await events.record(
                    conn, job.tenant_id, "job.failed", subject_type="job",
                    subject_id=str(job.id),
                    reason=f"A background job gave up after {job.attempts} attempts",
                    data={"kind": job.kind, "error": error[:500]},
                )
                if job.kind in self.on_failure:
                    await self.on_failure[job.kind](conn, job)
        except Exception:
            log.exception("could not clean up after failed job %s (%s)", job.id, job.kind)

    async def run_until_idle(self, *, advance_clock: bool = False, max_jobs: int = 10_000) -> int:
        """Run jobs until none is ready. Returns how many ran.

        With `advance_clock`, a tenant on a manual clock is jumped forward to its
        next timer whenever the queue goes quiet. Tests and the simulator use this
        so that a ten-minute wait costs nothing.
        """
        ran = 0
        while ran < max_jobs:
            if await self.run_once():
                ran += 1
            elif not (advance_clock and await self._jump_to_next_timer()):
                break
        return ran

    async def run_forever(self, stop: asyncio.Event, poll_seconds: float = 0.5, *,
                          beat_seconds: float = heartbeat.BEAT_SECONDS) -> None:
        """Take jobs until asked to stop. This is the app's worker, and the only
        way of running jobs that leaves a mark (spec 012): `run_once` and
        `run_until_idle` are for tests and the simulator and leave none.

        Before the first job, an old mark is taken for what it is: nothing
        was running, so every sandbox's clock is held back by that long.
        """
        while not stop.is_set():
            try:
                await self.start()
                break
            except Exception:
                # No job is taken until this has been done: a worker that
                # went on without it would run a stopped sandbox's deadlines
                # before the answers that beat them.
                log.exception("could not start after a silence; trying again")
                await _wait(stop, poll_seconds)
        finished = asyncio.Event()
        beating = asyncio.create_task(self._beat(finished, beat_seconds))
        try:
            while not stop.is_set():
                try:
                    worked = await self.run_once()
                except Exception:
                    log.exception("worker loop error")
                    worked = False
                if not worked:
                    await _wait(stop, poll_seconds)
        finally:
            # The last mark is left after the last job, not when stop was asked.
            finished.set()
            await beating

    async def start(self) -> heartbeat.Resumed:
        """What a worker does before its first job (`heartbeat.resume`), in
        one transaction, and a line in the log if there had been a stop."""
        async with self.db.transaction() as conn:
            resumed = await heartbeat.resume(conn)
        if resumed.stopped:
            log.warning(
                "nothing ran for %.0f seconds: %d fast clocks held, %d expired sandboxes "
                "deleted, %d jobs left running made ready",
                resumed.silence, len(resumed.held), resumed.deleted, resumed.released,
            )
        return resumed

    async def _beat(self, finished: asyncio.Event, seconds: float) -> None:
        """Renew the mark until the worker has finished, and once more then.
        It has a task of its own, so a job that takes eight seconds does not
        delay it. A mark that cannot be written is never a reason to stop."""
        while True:
            last = finished.is_set()
            try:
                async with self.db.transaction() as conn:
                    await heartbeat.beat(conn)
            except Exception as exc:
                log.warning("could not renew the worker's heartbeat: %r", exc)
            if last:
                return
            await _wait(finished, seconds)

    async def _jump_to_next_timer(self) -> bool:
        if self.only_tenant is None:
            return False
        async with self.db.transaction() as conn:
            row = (
                await conn.execute(
                    text(
                        """
                        UPDATE tenants t
                        SET clock_manual_now = upcoming.run_at
                        FROM (
                            SELECT min(run_at) AS run_at FROM jobs
                            WHERE tenant_id = :t AND status = 'queued' AND run_at IS NOT NULL
                        ) upcoming
                        WHERE t.id = :t AND t.clock_mode = 'manual'
                          AND upcoming.run_at > t.clock_manual_now
                        RETURNING t.id
                        """
                    ),
                    {"t": self.only_tenant},
                )
            ).first()
        return row is not None


async def _wait(event: asyncio.Event, seconds: float) -> None:
    """Until the event is set, or for this long."""
    try:
        await asyncio.wait_for(event.wait(), timeout=seconds)
    except TimeoutError:
        pass
