"""Spec 014, checks 438 and 439: every lock this spec's code takes has a test
that waits on it. Each holds the lock in one transaction, starts the action,
says what has NOT happened yet (the state the lock protects, never just "it
has not finished"), lets go, and sees it happen.

One lock order: the person, then the visit, then the case.
"""

import asyncio
import contextvars
from collections.abc import Awaitable, Callable
from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import approvals, owner, shift_monitor
from kinshift.cases import Refused
from kinshift.db import Database
from kinshift.locks import lock_person
from tests.agency import CANCEL, YES, Agency
from tests.approval import WHEN, approval_agency, kept, later, said, timers, waits

CONFIRMED = "confirmed"


def start(action: Callable[[], Awaitable]) -> asyncio.Task:
    """Start it as the worker would: in a context of its own. A task made
    inside the holder's transaction would otherwise inherit "a transaction is
    open", and a reader rightly refuses to be called then."""
    return asyncio.create_task(action(), context=contextvars.Context())


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await approval_agency(db, tenant)


async def status(agency: Agency, caregiver: UUID) -> str:
    return (await agency.one("SELECT status FROM offers WHERE shift_id = :s "
                             "AND caregiver_id = :p", s=agency.shift, p=caregiver)).status


async def queued(agency: Agency, how_many: int, *doing: asyncio.Task,
                 behind=None) -> None:
    """Wait until the database shows this many sessions waiting for a lock.
    Never a sleep of a guessed length: on a busy machine an action can take
    a second to reach the lock, and a test that had only slept would then
    see "not finished" for the wrong reason, or two actions in the other
    order (found on 28 Dec 2026, with the machine busy: the control run of
    the deliberate breaks failed on unbroken code). Each test run has a
    Postgres of its own, so every waiting session is this test's. With
    `behind`, a connection that holds a lock, only a session waiting for
    that very transaction counts: after one lock is let go, the session that
    waited for it can still be seen waiting for a moment."""
    whose = ""
    if behind is not None:
        xid = (await behind.execute(text("SELECT txid_current()"))).scalar_one()
        whose = f" AND locktype = 'transactionid' AND transactionid = '{int(xid)}'::xid"
    for _ in range(400):
        waiting = (await agency.one(
            f"SELECT count(*) AS n FROM pg_locks WHERE NOT granted{whose}")).n
        if waiting >= how_many:
            return
        assert not any(task.done() for task in doing), "it finished without waiting"
        await asyncio.sleep(0.05)
    raise AssertionError(f"{how_many} sessions never waited for a lock")


async def held_back(agency: Agency, action: Callable[[], Awaitable],
                    not_yet: Callable[[], Awaitable[None]], *,
                    person: UUID | None = None) -> None:
    """Hold the visit's lock (or a person's), start the action, see that what
    the lock protects has not happened, let go, and let the action finish."""
    async with agency.db.transaction(agency.tenant) as holder:
        if person is not None:
            await lock_person(holder, person)
        else:
            await shift_monitor.lock_shift(holder, agency.shift)
        doing = start(action)
        await queued(agency, 1, doing)
        assert not doing.done(), "it waits for the lock"
        await not_yet()
    await asyncio.wait_for(doing, timeout=10)


# --- check 438 ---------------------------------------------------------------------------


async def test_check_438_the_familys_yes_waits_on_the_visits_lock(agency: Agency) -> None:
    first = await kept(agency)
    confirmed = said(CONFIRMED, name="Spare 0", when=WHEN, client="Mr Sharma",
                     area="Sector 21")

    async def not_yet() -> None:
        visit = await agency.shift_row()
        assert (visit.status, visit.caregiver_id) == ("awaiting_family", None)
        assert confirmed not in await agency.sent_to(first), '"confirmed" is not queued'
        assert [wait.state for wait in await waits(agency)] == ["asked"]

    await held_back(agency, lambda: agency.says(agency.family, "haan"), not_yet)

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", first)
    assert confirmed in await agency.sent_to(first)
    assert [wait.state for wait in await waits(agency)] == ["approved"]


async def test_the_familys_no_waits_on_the_visits_lock(agency: Agency) -> None:
    first = await kept(agency)

    async def not_yet() -> None:
        assert await status(agency, first) == "kept"
        assert [wait.state for wait in await waits(agency)] == ["asked"]
        assert (await agency.shift_row()).status == "awaiting_family"

    await held_back(agency, lambda: agency.says(agency.family, "nahi"), not_yet)

    assert await status(agency, first) == "refused"
    assert [wait.state for wait in await waits(agency)] == ["refused"]
    assert (await agency.shift_row()).status == "searching"


# --- check 439 ---------------------------------------------------------------------------


async def both_at_once(agency: Agency, first_is: str) -> tuple[str | None, UUID]:
    """The owner's confirm and the family's late no, both waiting on the
    visit's lock, `first_is` in front. Returns the owner's refusal, if any,
    and the caregiver."""
    first = await kept(agency)
    await later(agency, 15 * 60)                  # the family's time is up: the owner's
    [case] = await agency.cases(kind="approval")
    refusal: list[str] = []

    async def confirm() -> None:
        try:
            await agency.act(owner.confirm_kept, case.id)
        except Refused as said_no:
            refusal.append(str(said_no))

    async def no() -> None:
        await agency.says(agency.family, "nahi")

    one, two = (confirm, no) if first_is == "owner" else (no, confirm)
    async with agency.db.transaction(agency.tenant) as holder:
        await shift_monitor.lock_shift(holder, agency.shift)
        ahead = start(one)
        await queued(agency, 1, ahead)            # in the queue for the lock, in this order
        behind = start(two)
        await queued(agency, 2, ahead, behind)
        assert not ahead.done() and not behind.done()
        assert [wait.state for wait in await waits(agency)] == ["with_owner"]
    await asyncio.wait_for(asyncio.gather(ahead, behind), timeout=10)
    return (refusal[0] if refusal else None), first


async def test_check_439_the_owners_confirm_first_then_the_familys_no(agency: Agency) -> None:
    refusal, first = await both_at_once(agency, "owner")

    assert refusal is None
    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", first)
    assert [wait.state for wait in await waits(agency)] == ["confirmed"]
    assert await status(agency, first) == "accepted"
    # The no came to a wait that had ended: nobody is let go, nothing is searched.
    assert await agency.events("approval.answered") == []
    assert said("approval_not_this_time", name="Spare 0", when=WHEN) not in (
        await agency.sent_to(first))
    assert said("approval_arranging", when=WHEN) not in await agency.sent_to(agency.family)


async def test_check_439_the_familys_no_first_then_the_owners_confirm(agency: Agency) -> None:
    refusal, first = await both_at_once(agency, "family")

    assert refusal is not None and "already closed" in refusal
    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("searching", None)
    assert [wait.state for wait in await waits(agency)] == ["refused"]
    assert await status(agency, first) == "refused"
    assert await agency.events("owner.confirmed_kept") == []
    assert await agency.events("shift.confirmed") == []


# --- the other locks ---------------------------------------------------------------------


async def test_the_timer_waits_on_the_visits_lock(agency: Agency) -> None:
    await kept(agency)
    await agency.advance(15 * 60)

    async def not_yet() -> None:
        assert [wait.state for wait in await waits(agency)] == ["asked"]
        assert await agency.cases(kind="approval") == []

    await held_back(agency, lambda: agency.worker().run_until_idle(), not_yet)

    assert [wait.state for wait in await waits(agency)] == ["with_owner"]
    assert len(await agency.cases(kind="approval")) == 1


@pytest.mark.parametrize("action,ends", [(owner.confirm_kept, "confirmed"),
                                         (owner.let_go, "let_go")])
async def test_the_owners_two_actions_wait_on_the_visits_lock(agency: Agency, action,
                                                              ends: str) -> None:
    first = await kept(agency)
    await later(agency, 15 * 60)
    [case] = await agency.cases(kind="approval")

    async def not_yet() -> None:
        assert await status(agency, first) == "kept"
        assert [wait.state for wait in await waits(agency)] == ["with_owner"]
        assert [found.status for found in await agency.cases(kind="approval")] == ["open"]

    await held_back(agency, lambda: agency.act(action, case.id), not_yet)

    assert [wait.state for wait in await waits(agency)] == [ends]


async def test_the_owners_actions_wait_on_the_caregivers_lock_first(agency: Agency) -> None:
    """The one order: the person, then the visit. With her lock held by
    something else the owner's action has not reached the visit."""
    first = await kept(agency)
    await later(agency, 15 * 60)
    [case] = await agency.cases(kind="approval")

    async def not_yet() -> None:
        assert await status(agency, first) == "kept"
        # The visit is free: whatever else wants it does not wait behind the owner.
        async with agency.db.transaction(agency.tenant) as conn:
            await conn.execute(text("SET LOCAL lock_timeout = '2s'"))
            await shift_monitor.lock_shift(conn, agency.shift)

    await held_back(agency, lambda: agency.act(owner.confirm_kept, case.id), not_yet,
                    person=first)
    assert (await agency.shift_row()).caregiver_id == first


async def test_taking_the_familys_chat_over_waits_on_the_visits_lock(agency: Agency) -> None:
    await kept(agency)

    async def not_yet() -> None:
        assert [wait.state for wait in await waits(agency)] == ["asked"]
        assert not await agency.held(agency.family)

    await held_back(agency, lambda: agency.act(owner.take_over, agency.family), not_yet)

    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("with_owner", "took_over")


async def test_words_for_a_person_during_a_wait_wait_on_the_visits_lock(agency: Agency) -> None:
    """Without a wait a hand-over needs no visit (`test_care_family`). With
    one, the wait becomes the owner's, and that is changed under the visit's
    lock like everything else about it."""
    await kept(agency)

    async def not_yet() -> None:
        assert [wait.state for wait in await waits(agency)] == ["asked"]
        assert await agency.cases(kind="approval") == []

    await held_back(agency, lambda: agency.says(agency.family, "Bill kitna hua?"), not_yet)

    assert [wait.state for wait in await waits(agency)] == ["with_owner"]
    assert len(await agency.cases(kind="approval")) == 1


async def test_backing_out_waits_on_the_visits_lock(agency: Agency) -> None:
    first = await kept(agency)

    async def not_yet() -> None:
        assert await status(agency, first) == "kept"
        assert [wait.state for wait in await waits(agency)] == ["asked"]

    await held_back(agency, lambda: agency.says(first, CANCEL), not_yet)

    assert await status(agency, first) == "declined"
    assert [wait.state for wait in await waits(agency)] == ["withdrawn"]


async def test_a_yes_during_a_wait_waits_on_the_visits_lock(agency: Agency) -> None:
    await kept(agency)
    second = agency.spare[1]

    async def not_yet() -> None:
        assert await status(agency, second) == "sent"
        assert await agency.events("offer.in_line") == []

    await held_back(agency, lambda: agency.says(second, YES), not_yet)
    assert await status(agency, second) == "in_line"


async def test_the_line_is_looked_at_under_the_persons_lock_and_then_the_visits(
        agency: Agency) -> None:
    """After a no, the first in line is looked at in a job of their own. It
    takes their lock, then the visit's: held back at each, they are still
    only in line and the family has been asked nothing new."""
    await kept(agency)
    second = agency.spare[1]
    await agency.says(second, YES)
    questions = len(await agency.sent_to(agency.family))

    async def still_in_line() -> None:
        assert await status(agency, second) == "in_line"
        assert [wait.state for wait in await waits(agency)] == ["refused"]

    async with agency.db.transaction(agency.tenant) as her:
        await lock_person(her, second)
        saying_no = start(lambda: agency.says(agency.family, "nahi"))
        await queued(agency, 1, saying_no, behind=her)
        assert not saying_no.done(), "the job waits for her lock"
        await still_in_line()
        # The no itself is done: it needed the family and the visit, not her.
        assert (await agency.shift_row()).status == "searching"
        visit = agency.db.transaction(agency.tenant)
        holder = await visit.__aenter__()
        await shift_monitor.lock_shift(holder, agency.shift)
    try:
        await queued(agency, 1, saying_no, behind=holder)
        assert not saying_no.done(), "with her lock free it waits for the visit's"
        await still_in_line()
        assert len(await agency.sent_to(agency.family)) == questions + 1  # "arranging" only
    finally:
        await visit.__aexit__(None, None, None)
    await asyncio.wait_for(saying_no, timeout=10)

    assert await status(agency, second) == "kept"
    assert [wait.state for wait in await waits(agency)] == ["refused", "asked"]


async def test_an_empty_line_gives_the_search_back_under_the_visits_lock(agency: Agency) -> None:
    """By hand: the line's job finds nobody in it, and a wave is due. The
    wave is sent under the visit's lock, not before."""
    await agency.says(agency.meena, CANCEL)
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE shifts SET wave_due = true WHERE id = :s"),
                           {"s": agency.shift})

    async def look() -> None:
        async with agency.db.transaction(agency.tenant) as conn:
            await approvals.next_in_line(conn, agency.tenant, agency.shift)

    async def not_yet() -> None:
        assert len(await agency.offers()) == 3
        assert len(await timers(agency, "next_wave")) == 1

    await held_back(agency, look, not_yet)
    assert len(await agency.offers()) == 8, "the second wave"
