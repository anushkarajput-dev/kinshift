"""The mark a running worker leaves, and what a worker does when it starts and
finds the mark old (spec 012).

A sandbox's clock runs sixty times faster than real time, and it used to keep
running while the app was stopped: a ninety-second deploy was ninety sandbox
minutes in which nothing was read and no timer ran. The worker then came back
to find deadlines and the answers that beat them overdue together.

So a running worker says "I am here" once a second, in one row. A worker that
starts and finds the row more than five seconds old knows nothing was running
for that long, and holds every fast clock back by exactly that long. For the
sandbox the stop did not happen.

Every time here is the database's own clock. The app and the database are two
machines on the live site, and their clocks need not agree.
"""

from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from kinshift import events, owners
from kinshift.db import set_tenant

# How often a running worker renews its mark.
BEAT_SECONDS = 1.0
# A mark older than this means nothing was running. A deploy stops the app for
# ten seconds or more; anything shorter is five sandbox minutes at most, which
# a sandbox already sees whenever its worker is busy.
STOP_SECONDS = 5.0
# The mark is renewed once a second, so it is only that exact. A clock that
# would be held for less than this is left alone and gets no step.
LEAST_HOLD_SECONDS = 1.0


@dataclass(frozen=True)
class Resumed:
    """What a worker found when it started."""

    # Real seconds since a worker was last seen.
    silence: float
    stopped: bool
    # Each fast clock that was held, and for how many real seconds.
    held: dict[UUID, float] = field(default_factory=dict)
    # Sandboxes whose real time was already over.
    deleted: int = 0
    # Jobs the stopped worker left marked as running.
    released: int = 0


# Plainly "now", whatever the row said: a mark in the future (the database's
# own clock was set back) would otherwise hide every stop until time caught up.
_RENEW = text("UPDATE worker_heartbeat SET seen_at = now()")


async def beat(conn: AsyncConnection) -> None:
    """Say "a worker is running now"."""
    await conn.execute(_RENEW)


# How long one fast clock is held: the silence, but never back past its own
# newest step (a step saved after the last mark must not end up in the clock's
# future), and never back past its own start. The newest step's time is turned
# into real time as the clock itself counts it. A microsecond is taken off
# that, because the division rounds and the clock must never read less than
# the step.
_HOLD = text(
    """
    UPDATE tenants SET clock_epoch_real = clock_epoch_real + hold.held
    FROM (
        SELECT LEAST(
            CAST(:silence AS interval),
            now() - t.clock_epoch_real,
            now() - (t.clock_epoch_real
                     + (CAST(:newest AS timestamptz) - t.clock_epoch_virtual) / t.clock_scale)
                  - interval '1 microsecond'
        ) AS held
        FROM tenants t WHERE t.id = :t
    ) hold
    WHERE id = :t AND hold.held >= make_interval(secs => :least)
    RETURNING extract(epoch FROM hold.held)
    """
)


async def resume(conn: AsyncConnection) -> Resumed:
    """What a worker does before it takes its first job (section 3.2).

    `conn` is a transaction with no agency set. The row's lock is taken first
    and kept to the end, so of two workers starting together the second waits,
    and then finds the first one's fresh mark and no silence.
    """
    await conn.execute(text("SELECT 1 FROM worker_heartbeat FOR UPDATE"))
    # Owners' dead sessions and old links go at every start (spec 017).
    await owners.tidy(conn)
    # Read after the lock, in a statement of its own: it sees what a worker
    # that held the lock a moment ago has just written.
    silence = (
        await conn.execute(text("SELECT now() - seen_at FROM worker_heartbeat"))
    ).scalar_one()
    seconds = silence.total_seconds()
    if seconds <= STOP_SECONDS:
        await conn.execute(_RENEW)
        return Resumed(silence=seconds, stopped=False)

    # A sandbox whose two real hours are over is deleted, as its own timer
    # would have done. Otherwise each would be played to the end of a held
    # clock, with nobody able to open it.
    deleted = (
        await conn.execute(
            text("DELETE FROM tenants WHERE kind = 'sandbox' AND expires_at IS NOT NULL "
                 "AND expires_at <= now()")
        )
    ).rowcount

    # Every other fast clock is held. An agency's steps are fenced by
    # row-level security, so each is looked at with that agency set.
    fast = (
        await conn.execute(
            text("SELECT id FROM tenants WHERE clock_mode = 'scaled' ORDER BY created_at, id")
        )
    ).scalars().all()
    held: dict[UUID, float] = {}
    for tenant_id in fast:
        await set_tenant(conn, tenant_id)
        newest = (
            await conn.execute(
                text("SELECT max(occurred_at) FROM events WHERE tenant_id = :t"), {"t": tenant_id}
            )
        ).scalar_one()
        for_seconds = (
            await conn.execute(
                _HOLD, {"t": tenant_id, "silence": silence, "newest": newest,
                        "least": LEAST_HOLD_SECONDS}
            )
        ).scalar_one_or_none()
        if for_seconds is None:
            continue
        held[tenant_id] = float(for_seconds)
        # Its timeline says so, at the moment the clock stopped at.
        await events.record(
            conn, tenant_id, "sandbox.resumed",
            reason=f"Nothing ran for {round(seconds)} seconds, and this clock waited meanwhile",
            data={"stopped_seconds": round(seconds), "held_seconds": round(float(for_seconds), 3)},
        )
    await conn.execute(text("SELECT set_config('app.tenant_id', '', true)"))

    # A job the stopped worker left marked as running can be taken again at
    # once. It would otherwise wait out the rest of a real minute, which is up
    # to an hour of a sandbox's time with that person's chat unread.
    released = (
        await conn.execute(
            text("UPDATE jobs SET locked_until = now() - interval '1 microsecond' "
                 "WHERE status = 'running' AND locked_until >= now()")
        )
    ).rowcount

    await conn.execute(_RENEW)
    return Resumed(silence=seconds, stopped=True, held=held, deleted=deleted, released=released)
