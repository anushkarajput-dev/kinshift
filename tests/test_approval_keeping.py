"""Spec 014, checks 397 to 402: with the owner's rule on, a caregiver's yes
keeps the visit for her and the family is asked; when no family is asked she
is confirmed as before, and the step says why.
"""

from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import approvals, owner, shift_monitor
from kinshift.db import Database, from_json
from tests.agency import BUT, CANCEL, NO, YES, Agency
from tests.approval import (
    WHEN,
    another_family,
    approval_agency,
    booking,
    change,
    kept,
    later,
    open_search,
    said,
    steps,
    timers,
    waits,
)


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await approval_agency(db, tenant)


# --- check 397 -----------------------------------------------------------------------


async def test_check_397_a_yes_keeps_the_visit_for_her_and_asks_the_family(
        agency: Agency) -> None:
    first = await kept(agency)

    visit = await agency.shift_row()
    assert visit.status == "awaiting_family"
    assert visit.caregiver_id is None and visit.confirmed_at is None
    assert await booking(agency) == 0, "a visit that waits has not been given to anyone"
    offers = await agency.offers()
    assert offers[first] == (1, "kept")
    assert [status for who, (_, status) in offers.items() if who != first] == ["sent", "sent"], (
        "every other offer stays open")

    # She is told to wait, and for how long.
    assert (await agency.sent_to(first))[-1] == said(
        "approval_wait", name="Spare 0", when=WHEN, minutes="15")
    # The family is asked one question that names her, the client and the time.
    assert await agency.sent_to(agency.family) == [said(
        "approval_ask", caregiver="Spare 0", client="Mr Sharma", when=WHEN)]

    [wait] = await waits(agency)
    assert (wait.shift_id, wait.caregiver_id, wait.family_id) == (
        agency.shift, first, agency.family)
    assert (wait.state, wait.minutes, wait.why, wait.case_id) == ("asked", 15, None, None)
    assert (wait.due_at - wait.began_at).total_seconds() == 15 * 60
    question = await agency.one(
        "SELECT m.id FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        "WHERE c.person_id = :p AND m.direction = 'out'", p=agency.family)
    assert wait.question_message_id == question.id, "the wait names its question by its id"

    # One timer, for when the family's time is up, and it carries the wait's id.
    [(kind, payload, due_in)] = await timers(agency, "approval_due")
    assert payload == {"approval_id": str(wait.id)} and round(due_in) == 15 * 60
    # None of the timers of a confirmed visit.
    assert await timers(agency, "shift_no_show", "shift_end", "shift_reminder") == []

    [step] = await steps(agency, "shift.awaiting_family")
    assert step["caregiver_id"] == str(first) and step["approval_id"] == str(wait.id)
    assert step["family_id"] == str(agency.family) and step["minutes"] == 15
    assert step["due_at"] == wait.due_at.isoformat()
    assert step["rules"] == 1 and "decided_at" in step, "it says which rules it read, and when"
    assert await agency.events("shift.confirmed") == []
    assert await agency.cases() == []


# --- check 398 -----------------------------------------------------------------------


async def test_check_398_with_the_rule_off_a_yes_confirms_as_it_always_did(
        db: Database, tenant: UUID) -> None:
    agency = await approval_agency(db, tenant, minutes=None)
    first = await kept(agency)

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", first)
    assert await booking(agency) == 1
    assert await waits(agency) == []
    assert await agency.sent_to(agency.family) == [
        said("family_replacement", caregiver="Spare 0", when=WHEN)]
    assert (await agency.sent_to(first))[-1] == said(
        "confirmed", name="Spare 0", when=WHEN, client="Mr Sharma", area="Sector 21")
    [step] = await steps(agency, "shift.confirmed")
    assert set(step) == {"reason", "caregiver_id", "offer_id"}, "no new key in the step"
    assert step["reason"].startswith("First to say yes. Asked because: ")
    for step in await agency.events():
        data = from_json(step.data or "{}")
        assert "rules" not in data and "not_asked" not in data, step.type


async def test_check_398_the_rule_turned_on_and_off_again_asks_nobody(agency: Agency) -> None:
    await change(agency, family_approval=None)
    first = await kept(agency)

    assert (await agency.shift_row()).caregiver_id == first
    assert await waits(agency) == []
    [step] = await steps(agency, "shift.confirmed")
    assert "not_asked" not in step, "with the rule off the step gives no reason: none is needed"


# --- check 399: each of the four reasons, alone ---------------------------------------


async def confirmed_without_asking(agency: Agency, who: UUID, why: str) -> None:
    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", who)
    assert await waits(agency) == [], "nothing was kept and nobody was asked"
    assert await timers(agency, "approval_due") == []
    [step] = await steps(agency, "shift.confirmed")
    assert step["not_asked"] == why
    assert approvals.NOT_ASKED[why] in step["reason"]
    assert step["rules"] == 1 and "decided_at" in step
    asked = said("approval_ask", caregiver="Spare 0", client="Mr Sharma", when=WHEN)
    assert asked not in await agency.sent_to(agency.family)


async def test_check_399_no_family_on_record(agency: Agency) -> None:
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE clients SET family_id = NULL WHERE id = :c"),
                           {"c": agency.client})
    await confirmed_without_asking(agency, await kept(agency), "no_family")


async def test_check_399_a_search_after_a_no_show(agency: Agency) -> None:
    # Put in place by the product's own code: the booked caregiver did not arrive.
    async with agency.db.transaction(agency.tenant) as conn:
        visit = await shift_monitor.lock_shift(conn, agency.shift)
        await shift_monitor._open_unattended(conn, agency.tenant, visit, "no_show")
    await agency.says(agency.spare[0], YES)
    await confirmed_without_asking(agency, agency.spare[0], "no_show")
    # The family heard that nobody had arrived, and then who is coming.
    assert await agency.sent_to(agency.family) == [
        said("family_no_show", when=WHEN),
        said("family_replacement", caregiver="Spare 0", when=WHEN)]


async def test_check_399_quiet_hours(agency: Agency) -> None:
    # Quiet from seven: at 7:15 pm the visit is still 75 minutes away, so the
    # family's fifteen minutes would fit. Only the hour stands in the way.
    await change(agency, quiet_hours={"from": 19})
    await agency.advance(105 * 60)
    await agency.says(agency.meena, CANCEL)
    await agency.says(agency.spare[0], YES)

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", agency.spare[0])
    assert await waits(agency) == []
    [step] = await steps(agency, "shift.confirmed")
    assert step["not_asked"] == "quiet_hours" and step["rules"] == 2


async def test_check_399_a_visit_that_starts_too_soon(agency: Agency) -> None:
    # Sixty minutes for the family, and the visit starts in forty: 7:50 pm,
    # which is not quiet hours.
    await change(agency, family_approval=60)
    await agency.advance(140 * 60)
    await agency.says(agency.meena, CANCEL)
    await agency.says(agency.spare[0], YES)

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", agency.spare[0])
    assert await waits(agency) == []
    [step] = await steps(agency, "shift.confirmed")
    assert step["not_asked"] == "too_soon" and step["rules"] == 2


async def test_check_399_sixty_minutes_that_just_fit_are_asked_for(agency: Agency) -> None:
    """The other side of "too soon": the visit starts in a little over the
    family's hour, and the family is asked."""
    await change(agency, family_approval=60)
    await agency.advance(115 * 60)   # 7:25 pm: 65 minutes to go
    await kept(agency)

    assert (await agency.shift_row()).status == "awaiting_family"
    [wait] = await waits(agency)
    assert (wait.state, wait.minutes) == ("asked", 60)


# --- check 400: the owner's own decisions ask no family --------------------------------


async def test_check_400_the_owner_assigning_by_hand_asks_no_family(agency: Agency) -> None:
    await agency.says(agency.meena, CANCEL)
    async with agency.db.transaction(agency.tenant) as conn:
        await shift_monitor.escalate(conn, agency.tenant, agency.shift, "Handed over by hand")
    [case] = await agency.cases(kind="uncovered_shift")

    await agency.act(owner.assign, case.id, agency.spare[5])

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", agency.spare[5])
    assert await waits(agency) == []
    assert await agency.sent_to(agency.family) == [
        said("family_replacement", caregiver="Spare 5", when=WHEN)]


async def test_check_400_the_owner_accepting_a_yes_but_asks_no_family(agency: Agency) -> None:
    await agency.says(agency.meena, CANCEL)
    await agency.says(agency.spare[0], f"{YES} {BUT}")
    [case] = await agency.cases(kind="condition")

    await agency.act(owner.accept, case.id)

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", agency.spare[0])
    assert await waits(agency) == []
    assert await agency.sent_to(agency.family) == [
        said("family_replacement_details", caregiver="Spare 0", when=WHEN)]


# --- check 401: one question at a time for a family -----------------------------------


async def test_check_401_a_second_visit_of_the_same_family_goes_to_the_owner_unasked(
        db: Database, tenant: UUID) -> None:
    """Two visits of Mr Sharma's, and one of another client with a family of
    its own: "which family" cannot be got wrong by having only one."""
    agency = await approval_agency(db, tenant, minutes=30)
    await change(agency, wave_sizes=[1, 1, 1])
    first = await kept(agency)                      # the first visit: kept, family asked
    asked = said("approval_ask", caregiver="Spare 0", client="Mr Sharma", when=WHEN)
    assert await agency.sent_to(agency.family) == [asked]

    # The same client's next evening. Spare 0 is asked first and says no; ten
    # minutes on, Spare 1 is asked and says yes.
    second = await open_search(agency, 27)
    await agency.says(first, NO)
    await later(agency, 600)
    await agency.says(agency.spare[1], YES)

    visit = await agency.shift_row(second)
    assert visit.status == "awaiting_family" and visit.caregiver_id is None
    assert (await agency.offers(second))[agency.spare[1]] == (2, "kept")
    [one, two] = await waits(agency)
    assert (one.shift_id, one.state) == (agency.shift, "asked")
    assert (two.shift_id, two.state, two.why) == (second, "with_owner", "already_asked")
    assert two.question_message_id is None and two.due_at is None
    assert await agency.sent_to(agency.family) == [asked], "no second question"
    assert await timers(agency, "approval_due") == [
        ("approval_due", {"approval_id": str(one.id)}, pytest.approx(30 * 60 - 610))], (
        "one timer: the first visit's, set thirty minutes from its yes")
    # The owner has it, with the reason, and she is told who will confirm.
    [case] = await agency.cases(kind="approval")
    assert (case.shift_id, case.person_id) == (second, agency.spare[1])
    assert case.reason == approvals.TO_OWNER["already_asked"] and two.case_id == case.id
    assert (await agency.sent_to(agency.spare[1]))[-1] == said(
        "approval_with_coordinator", name="Spare 1", when="6 Jan, 8:30 pm")
    [step] = await steps(agency, "approval.to_owner")
    assert step["why"] == "already_asked" and step["shift_id"] == str(second)

    # Another client's family is asked about its own visit: nothing of Mr
    # Sharma's stands in its way.
    client, family = await another_family(agency)
    third = await open_search(agency, 51, client)
    await agency.says(first, YES)                   # her only open offer is the third visit
    [_, _, three] = await waits(agency)
    assert (three.shift_id, three.family_id, three.state) == (third, family, "asked")
    assert await agency.sent_to(family) == [said(
        "approval_ask", caregiver="Spare 0", client="Mrs Kapoor", when="7 Jan, 8:30 pm")]
    assert await agency.sent_to(agency.family) == [asked]


# --- check 402: the family's chat is with the owner -----------------------------------


async def test_check_402_with_the_familys_chat_taken_over_the_owner_decides(
        agency: Agency) -> None:
    await agency.act(owner.take_over, agency.family)
    first = await kept(agency)

    visit = await agency.shift_row()
    assert visit.status == "awaiting_family" and visit.caregiver_id is None
    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("with_owner", "chat_with_owner")
    assert wait.question_message_id is None
    assert await agency.sent_to(agency.family) == [], "the family is sent nothing"
    assert await timers(agency, "approval_due") == []
    [case] = await agency.cases(kind="approval")
    assert (case.shift_id, case.person_id) == (agency.shift, first)
    assert case.reason == approvals.TO_OWNER["chat_with_owner"]
    assert (await agency.sent_to(first))[-1] == said(
        "approval_with_coordinator", name="Spare 0", when=WHEN)
    assert await agency.events("shift.confirmed") == []
