"""Spec 014, checks 408 and 418 to 423: a family that does not answer, and
the owner's two actions on a wait that is theirs. The agent never confirms
anyone over a family's silence.
"""

from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import approvals, owner, shift_monitor
from kinshift.db import Database
from tests.agency import CANCEL, Agency
from tests.approval import (
    WHEN,
    approval_agency,
    booking,
    kept,
    later,
    said,
    steps,
    timers,
    waits,
)

ASKED = "approval_ask"


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await approval_agency(db, tenant)


async def lapsed(agency: Agency, who: int = 0) -> tuple[UUID, UUID]:
    """A visit kept, and the family's fifteen minutes over. Returns the
    caregiver and the owner's case."""
    first = await kept(agency, who)
    await later(agency, 15 * 60)
    [case] = await agency.cases(kind="approval")
    return first, case.id


async def everything(agency: Agency, caregiver: UUID) -> tuple:
    """What an action that is refused must leave as it was."""
    visit = await agency.shift_row()
    return ((visit.status, visit.caregiver_id), await booking(agency), await agency.offers(),
            await waits(agency), await agency.sent_to(caregiver),
            await agency.sent_to(agency.family), len(await agency.events()),
            len(await agency.cases()))


def allowed(visit, *, is_open: bool = True, ended: bool = False) -> list[str]:
    return owner.allowed("approval", is_open=is_open, shift_status=visit.status, ended=ended,
                         held=False)


# --- check 418: silence -----------------------------------------------------------------


async def test_check_418_at_the_minute_the_time_is_up_the_wait_is_the_owners(
        agency: Agency) -> None:
    first = await kept(agency)
    to_family = await agency.sent_to(agency.family)

    await later(agency, 15 * 60 - 60)        # a minute before: nothing yet
    assert [wait.state for wait in await waits(agency)] == ["asked"]
    assert await agency.cases() == []

    await later(agency, 60)
    [wait] = await waits(agency)
    assert (wait.state, wait.why, wait.ended_at) == ("with_owner", "lapsed", None)
    [case] = await agency.cases()
    assert (case.kind, case.shift_id, case.person_id) == ("approval", agency.shift, first)
    assert case.reason == approvals.TO_OWNER["lapsed"] and wait.case_id == case.id
    assert (await agency.sent_to(first))[-1] == said(
        "approval_lapsed", name="Spare 0", when=WHEN)
    assert await agency.sent_to(agency.family) == to_family, "the family is sent nothing more"
    [step] = await steps(agency, "approval.lapsed")
    assert (step["why"], step["approval_id"], step["case_id"]) == (
        "lapsed", str(wait.id), str(case.id))
    assert await agency.events("approval.to_owner") == [], "one step, and it is the lapse"

    # Nobody is confirmed, then or ever, by the agent.
    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("awaiting_family", None)
    await later(agency, 3 * 3600)             # past the visit's start
    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("awaiting_family", None)
    assert await agency.events("shift.confirmed") == []
    assert await booking(agency) == 0
    assert allowed(visit) == ["confirm", "let-go"]


# --- check 419: the timer of a wait that ended ------------------------------------------


async def test_check_419_the_timer_of_an_answered_wait_does_nothing(agency: Agency) -> None:
    first = await kept(agency)
    await agency.says(agency.family, "haan")
    assert [kind for kind, _, _ in await timers(agency, "approval_due")] == ["approval_due"], (
        "the answered wait's timer is still in the queue")
    to_her = await agency.sent_to(first)

    await later(agency, 15 * 60)
    assert [wait.state for wait in await waits(agency)] == ["approved"]
    assert await agency.events("approval.lapsed") == []
    assert await agency.cases() == []
    assert await agency.sent_to(first) == to_her


async def test_check_419_put_in_place_by_hand_for_a_wait_the_owner_already_has(
        agency: Agency) -> None:
    """The wait went to the owner for the family's other words; its timer is
    still due. It opens no second case and tells her nothing twice."""
    first = await kept(agency)
    await agency.says(agency.family, "haan par subah thoda jaldi bhej dijiye")
    to_her = await agency.sent_to(first)

    await later(agency, 15 * 60)
    assert await agency.events("approval.lapsed") == []
    assert len(await agency.cases()) == 1
    assert await agency.sent_to(first) == to_her


# --- check 420: the owner's two actions -------------------------------------------------


async def test_check_420_the_owner_confirms_her(agency: Agency) -> None:
    first, case = await lapsed(agency)
    await agency.act(owner.confirm_kept, case)
    await agency.deliver()

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", first)
    assert visit.confirmed_at is not None, "she said yes: she is not asked to confirm again"
    assert await booking(agency) == 1
    booked = {"shift_id": str(agency.shift), "caregiver_id": str(first), "booking": 1}
    assert [(kind, payload) for kind, payload, _ in await timers(
        agency, "shift_reminder", "shift_confirm_deadline", "shift_no_show", "shift_end")] == [
        ("shift_no_show", booked), ("shift_end", booked)]
    offers = await agency.offers()
    assert offers[first] == (1, "accepted")
    assert [offers[other] for other in agency.spare[1:3]] == [(1, "withdrawn")] * 2

    assert (await agency.sent_to(first))[-1] == said(
        "confirmed", name="Spare 0", when=WHEN, client="Mr Sharma", area="Sector 21")
    assert (await agency.sent_to(agency.family))[-1] == said(
        "family_replacement", caregiver="Spare 0", when=WHEN)
    [wait] = await waits(agency)
    assert wait.state == "confirmed" and wait.ended_at is not None
    assert await agency.cases() == []
    [closed] = await agency.cases(status="closed", kind="approval")
    assert closed.outcome == "The owner confirmed Spare 0"
    [step] = await steps(agency, "owner.confirmed_kept")
    assert (step["caregiver_id"], step["approval_id"]) == (str(first), str(wait.id))
    [confirmed] = await steps(agency, "shift.confirmed")
    assert (confirmed["by"], confirmed["caregiver_id"]) == ("owner", str(first))


async def test_check_420_the_owner_lets_her_go(agency: Agency) -> None:
    first, case = await lapsed(agency)
    to_family = await agency.sent_to(agency.family)
    await agency.act(owner.let_go, case)
    await agency.deliver()

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("searching", None)
    assert await booking(agency) == 0
    offers = await agency.offers()
    assert offers[first] == (1, "let_go")
    # The search carries on: the others asked are still asked, in the same search.
    assert sum(1 for _, status in offers.values() if status == "sent") >= 2
    assert len(await agency.events("shift.search_started")) == 1

    assert (await agency.sent_to(first))[-1] == said(
        "approval_let_go", name="Spare 0", when=WHEN)
    assert await agency.sent_to(agency.family) == to_family, "the family is sent nothing"
    [wait] = await waits(agency)
    assert wait.state == "let_go" and wait.ended_at is not None
    assert await agency.cases(kind="approval") == []
    [closed] = await agency.cases(status="closed", kind="approval")
    assert closed.outcome == "The owner let Spare 0 go"
    [step] = await steps(agency, "owner.let_go")
    assert (step["caregiver_id"], step["approval_id"]) == (str(first), str(wait.id))
    assert await agency.events("shift.confirmed") == []

    # In the owner's list she stands with her own reason, and may be assigned.
    async with agency.db.transaction(agency.tenant) as conn:
        listed = {row["id"]: row for row in await shift_monitor.caregivers_for(
            conn, agency.tenant, await shift_monitor.look_at_shift(conn, agency.shift))}
    assert listed[str(first)]["line"] == "You let them go for this visit"


# --- check 408 ---------------------------------------------------------------------------


async def test_check_408_a_yes_after_the_owner_let_her_go_confirms_nobody(
        agency: Agency) -> None:
    """The question is still the last thing the family was sent."""
    first, case = await lapsed(agency)
    await agency.act(owner.let_go, case)
    await agency.deliver()
    before = await agency.shift_row()

    await agency.says(agency.family, "haan")
    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == (before.status, None)
    assert await agency.events("shift.confirmed") == []
    assert await booking(agency) == 0
    assert [wait.state for wait in await waits(agency)] == ["let_go"]
    assert (await agency.offers())[first] == (1, "let_go")
    # Their word still reaches a person, as any stray "haan" does.
    [chat] = await agency.cases(kind="chat")
    assert chat.notes[-1]["messages"] == ["haan"]


# --- check 421: a screen that is out of date -----------------------------------------------


@pytest.mark.parametrize("action", [owner.confirm_kept, owner.let_go])
async def test_check_421_an_action_on_a_wait_that_ended_is_refused_and_changes_nothing(
        agency: Agency, action) -> None:
    first, case = await lapsed(agency)
    await agency.says(agency.family, "haan")          # the family answered meanwhile
    before = await everything(agency, first)

    with pytest.raises(owner.Refused, match="already closed"):
        await agency.act(action, case)
    await agency.deliver()
    assert await everything(agency, first) == before


@pytest.mark.parametrize("action", [owner.confirm_kept, owner.let_go])
async def test_check_421_put_in_place_by_hand_the_case_is_open_and_the_wait_is_not(
        agency: Agency, action) -> None:
    """The guard under the locks is the wait's own state, not only the case's.
    The state a race would leave: the case still open, the wait ended."""
    first, case = await lapsed(agency)
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE approvals SET state = 'withdrawn', "
                                "ended_at = tenant_now(:t)"), {"t": agency.tenant})
    before = await everything(agency, first)

    with pytest.raises(owner.Refused, match="no longer waiting"):
        await agency.act(action, case)
    await agency.deliver()
    assert await everything(agency, first) == before


async def test_the_two_actions_are_for_an_approval_case_only(agency: Agency) -> None:
    await agency.says(agency.meena, CANCEL)
    async with agency.db.transaction(agency.tenant) as conn:
        await shift_monitor.escalate(conn, agency.tenant, agency.shift, "By hand")
    [case] = await agency.cases(kind="uncovered_shift")
    for action in (owner.confirm_kept, owner.let_go):
        with pytest.raises(owner.Refused, match="kind of case"):
            await agency.act(action, case.id)


# --- check 422: after the visit's time is over ------------------------------------------


async def test_check_422_after_the_visits_time_the_case_offers_let_go_only(
        agency: Agency) -> None:
    first, case = await lapsed(agency)
    visit = await agency.shift_row()
    assert allowed(visit) == ["confirm", "let-go"]
    assert allowed(visit, ended=True) == ["let-go"]
    assert allowed(visit, is_open=False) == []

    await later(agency, 20 * 3600)             # the visit's time is over
    assert (await agency.one("SELECT ends_at <= tenant_now(:t) AS over FROM shifts WHERE id = :s",
                             t=agency.tenant, s=agency.shift)).over
    with pytest.raises(owner.Refused, match="already ended"):
        await agency.act(owner.confirm_kept, case)
    assert (await agency.shift_row()).caregiver_id is None

    await agency.act(owner.let_go, case)
    await agency.deliver()
    assert [wait.state for wait in await waits(agency)] == ["let_go"]
    assert (await agency.offers())[first] == (1, "let_go")
    assert await agency.cases(kind="approval") == []


# --- check 423: a late yes ---------------------------------------------------------------


async def test_check_423_a_late_yes_confirms_her_and_closes_the_case(agency: Agency) -> None:
    first, case = await lapsed(agency)
    await agency.says(agency.family, "haan")

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", first)
    [wait] = await waits(agency)
    assert wait.state == "approved"
    assert await agency.cases() == []
    [closed] = await agency.cases(status="closed", kind="approval")
    assert closed.id == case and closed.outcome == "The family said yes"
    assert (await agency.sent_to(agency.family))[-1] == said(
        "approval_thanks", caregiver="Spare 0", when=WHEN)


async def test_check_423_a_late_no_lets_her_go_and_closes_the_case(agency: Agency) -> None:
    first, case = await lapsed(agency)
    await agency.says(agency.family, "nahi")

    assert (await agency.shift_row()).status == "searching"
    assert (await agency.offers())[first] == (1, "refused")
    assert [wait.state for wait in await waits(agency)] == ["refused"]
    [closed] = await agency.cases(status="closed", kind="approval")
    assert closed.id == case and closed.outcome == "The family said no"


# --- taking the family's chat over while they are being asked ---------------------------------


async def test_taking_over_the_familys_chat_sends_the_wait_to_the_owner(agency: Agency) -> None:
    first = await kept(agency)
    await agency.act(owner.take_over, agency.family)
    await agency.deliver()

    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("with_owner", "took_over")
    [case] = await agency.cases(kind="approval")
    assert case.reason == approvals.TO_OWNER["took_over"] and case.person_id == first
    assert (await agency.sent_to(first))[-1] == said(
        "approval_lapsed", name="Spare 0", when=WHEN)
    # The agent stays out of the family's chat: what they write is the owner's.
    await agency.says(agency.family, "haan")
    assert (await agency.shift_row()).caregiver_id is None
    await later(agency, 15 * 60)
    assert await agency.events("approval.lapsed") == []


async def test_taking_over_a_caregivers_chat_touches_no_wait(agency: Agency) -> None:
    await kept(agency)
    await agency.act(owner.take_over, agency.spare[1])
    assert [wait.state for wait in await waits(agency)] == ["asked"]
