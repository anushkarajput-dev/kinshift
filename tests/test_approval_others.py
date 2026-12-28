"""Spec 014, checks 424 to 437: the others who say yes while a family is
asked, what else ends a wait, the search around a wait, and "booked while
kept". The test agency has ten spare caregivers, so "which one" can be got
wrong: three of them say yes where the line matters.
"""

from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import approvals, owner, shift_monitor
from kinshift.db import Database
from kinshift.interpreter import interpret
from kinshift.llm import RuleBasedReader
from kinshift.router import OpenItem, open_items
from tests.agency import BUT, CANCEL, COMING, YES, Agency
from tests.approval import (
    START,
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

HOUR = 3600


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await approval_agency(db, tenant)


def asked(name: str) -> str:
    return said("approval_ask", caregiver=name, client="Mr Sharma", when=WHEN)


async def in_line(agency: Agency, *who: int) -> list[UUID]:
    """These spares say yes during the wait, a minute apart, in this order."""
    people = [agency.spare[n] for n in who]
    for person in people:
        await agency.advance(60)
        await agency.says(person, YES)
    return people


async def status_of(agency: Agency, person: UUID, shift: UUID | None = None) -> str:
    return (await agency.offers(shift))[person][1]


async def items_of(agency: Agency, person: UUID) -> list[OpenItem]:
    async with agency.db.transaction(agency.tenant) as conn:
        return await open_items(conn, agency.tenant, person)


# --- check 424: in line ----------------------------------------------------------------


async def test_check_424_a_second_yes_during_a_wait_is_in_line_and_told_so_once(
        agency: Agency) -> None:
    await kept(agency)
    [second] = await in_line(agency, 1)

    assert await status_of(agency, second) == "in_line"
    to_her = await agency.sent_to(second)
    assert to_her[-1] == said("approval_in_line", name="Spare 1", when=WHEN)
    assert said("filled", when=WHEN) not in to_her
    [step] = await steps(agency, "offer.in_line")
    assert (step["caregiver_id"], step["shift_id"]) == (str(second), str(agency.shift))
    # Nothing about the visit or the wait moved.
    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("awaiting_family", None)
    assert [wait.state for wait in await waits(agency)] == ["asked"]
    assert len(await agency.sent_to(agency.family)) == 1, "the family is asked about one"

    # Asking again changes nothing and is answered once.
    await agency.says(second, COMING)
    assert (await agency.sent_to(second))[-1] == said("approval_still_waiting", when=WHEN)
    assert await status_of(agency, second) == "in_line"
    assert len(await agency.events("offer.in_line")) == 1


async def test_the_kept_caregiver_asking_again_is_told_she_is_still_waited_for(
        agency: Agency) -> None:
    first = await kept(agency)
    await agency.says(first, COMING)
    assert (await agency.sent_to(first))[-1] == said("approval_still_waiting", when=WHEN)
    assert await status_of(agency, first) == "kept"
    assert [wait.state for wait in await waits(agency)] == ["asked"]
    assert await agency.events("owner.notified") == []


async def test_what_a_caregiver_who_said_yes_has_open(agency: Agency) -> None:
    """Her yes is listed as hers, by type and time only, and is not a
    question waiting for her: a report answer stays the report's."""
    from kinshift import coordinator

    first = await kept(agency)
    [second] = await in_line(agency, 1)
    [hers] = await items_of(agency, first)
    [theirs] = await items_of(agency, second)
    assert (hers.kind, hers.shift_id) == ("own_shift", agency.shift)
    assert hers.label == "your yes (waiting for the family): night shift, 5 Jan, 8:30 pm"
    assert theirs.label == "your yes (in line behind someone else): night shift, 5 Jan, 8:30 pm"
    assert not coordinator.shift_question(hers) and not coordinator.shift_question(theirs)
    # Someone still thinking has her offer, as before.
    [offer] = await items_of(agency, agency.spare[2])
    assert offer.kind == "offer" and offer.label.startswith("offer: night shift")


@pytest.mark.parametrize("words,items,intent,item", [
    ("Haan", ["your yes (waiting for the family): night shift, 5 Jan, 8:30 pm"], "confirm", 1),
    ("Nahi", ["your yes (waiting for the family): night shift, 5 Jan, 8:30 pm"], "cancel", 1),
    ("Aaj nahi aa paungi", ["your yes (in line behind someone else): night shift, 5 Jan, "
                            "8:30 pm"], "cancel", 1),
    # A fresh offer for another visit is what a plain yes is about.
    ("Haan", ["offer: night shift, 6 Jan, 8:30 pm",
              "your yes (waiting for the family): night shift, 5 Jan, 8:30 pm"], "accept", 1),
])
async def test_the_keyword_reader_reads_a_reply_about_a_yes(
        words: str, items: list[str], intent: str, item: int) -> None:
    import json

    assert json.loads(await RuleBasedReader().read([words], items)) == {
        "intent": intent, "item": item}
    listed = [OpenItem("offer" if label.startswith("offer") else "own_shift", UUID(int=n),
                       None, label) for n, label in enumerate(items)]
    read = await interpret(RuleBasedReader(), [words], listed)
    assert (read.intent, read.item) == (intent, listed[item - 1])


# --- check 425: yes with others waiting ---------------------------------------------------


async def test_check_425_a_yes_tells_the_one_in_line_and_the_one_thinking_in_phone_order(
        agency: Agency) -> None:
    await kept(agency)
    [second] = await in_line(agency, 2)        # Spare 2 is in line; Spare 1 still thinking
    thinking = agency.spare[1]
    await agency.says(agency.family, "haan")

    filled = said("filled", when=WHEN)
    for person in (second, thinking):
        assert (await agency.sent_to(person))[-1] == filled
        assert await status_of(agency, person) == "withdrawn"
    rows = await agency.all(
        "SELECT c.person_id FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        "WHERE m.direction = 'out' AND m.body = :body ORDER BY m.id", body=filled)
    assert [row.person_id for row in rows] == [thinking, second], (
        "told in the order their phones give, not the order they answered")


# --- checks 426 and 427: no, with a line ---------------------------------------------------


async def test_check_426_a_no_with_two_in_line_keeps_the_first_and_leaves_the_second(
        agency: Agency) -> None:
    first = await kept(agency)
    second, third = await in_line(agency, 2, 1)     # Spare 2 said yes before Spare 1
    before = await agency.sent_to(third)
    await agency.says(agency.family, "nahi")

    assert await status_of(agency, first) == "refused"
    assert await status_of(agency, second) == "kept"
    assert await status_of(agency, third) == "in_line"
    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("awaiting_family", None)
    assert await booking(agency) == 0

    one, two = await waits(agency)
    assert (one.caregiver_id, one.state) == (first, "refused")
    assert (two.caregiver_id, two.state, two.minutes) == (second, "asked", 15)
    assert (await agency.sent_to(agency.family))[-2:] == [
        said("approval_arranging", when=WHEN), asked("Spare 2")]
    assert (await agency.sent_to(second))[-1] == said(
        "approval_wait", name="Spare 2", when=WHEN, minutes="15")
    assert await agency.sent_to(third) == before, "the one still in line is told nothing more"
    [_, timer] = await timers(agency, "approval_due")
    assert timer[1] == {"approval_id": str(two.id)} and round(timer[2]) == 15 * 60

    # And the family's yes is about her now.
    await agency.says(agency.family, "haan")
    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", second)
    assert (await agency.sent_to(third))[-1] == said("filled", when=WHEN)


async def test_check_427_the_first_in_line_has_taken_another_visit_since(
        agency: Agency) -> None:
    await kept(agency)
    second, third = await in_line(agency, 1, 2)
    await agency.add_shift(START + timedelta(hours=4), second)   # too close to this one
    await agency.says(agency.family, "nahi")

    assert await status_of(agency, second) == "withdrawn"
    assert (await agency.sent_to(second))[-1] == said("clashes_with_your_shift")
    assert await status_of(agency, third) == "kept"
    assert (await agency.sent_to(agency.family))[-1] == asked("Spare 2")
    assert [wait.state for wait in await waits(agency)] == ["refused", "asked"]


async def test_the_line_is_looked_at_when_the_owner_lets_her_go(agency: Agency) -> None:
    await kept(agency)
    [second] = await in_line(agency, 1)
    await later(agency, 15 * 60)
    [case] = await agency.cases(kind="approval")
    await agency.act(owner.let_go, case.id)
    await later(agency, 0)

    assert await status_of(agency, second) == "kept"
    assert (await agency.sent_to(agency.family))[-1] == asked("Spare 1")


async def test_a_yes_while_the_line_is_being_looked_at_goes_behind_it(agency: Agency) -> None:
    """The state between a wait's end and the job that looks at the line, put
    in place by hand: the visit is being searched for and one is in line."""
    first = await kept(agency)
    [second] = await in_line(agency, 1)
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE approvals SET state = 'refused', "
                                "ended_at = tenant_now(:t)"), {"t": agency.tenant})
        await conn.execute(text("UPDATE offers SET status = 'refused' WHERE caregiver_id = :p"),
                           {"p": first})
        await conn.execute(text("UPDATE shifts SET status = 'searching' WHERE id = :s"),
                           {"s": agency.shift})

    third = agency.spare[2]
    await agency.says(third, YES)
    assert await status_of(agency, third) == "in_line", "she does not jump the line"
    assert (await agency.shift_row()).status == "searching"

    # Nor does the search's deadline hand the visit over while one is in line.
    async with agency.db.transaction(agency.tenant) as conn:
        await shift_monitor.deadline_timer(conn, agency.tenant, agency.shift, 1)
    assert (await agency.shift_row()).status == "searching"

    async with agency.db.transaction(agency.tenant) as conn:
        await approvals.next_in_line(conn, agency.tenant, agency.shift)
    await agency.deliver()
    assert await status_of(agency, second) == "kept"
    assert await status_of(agency, third) == "in_line"


# --- check 428 ----------------------------------------------------------------------------


async def test_check_428_someone_in_line_who_says_no_is_out_of_it(agency: Agency) -> None:
    await kept(agency)
    second, third = await in_line(agency, 1, 2)
    await agency.says(second, CANCEL)

    assert await status_of(agency, second) == "declined"
    assert (await agency.sent_to(second))[-1] == said(
        "cancel_acknowledged", name="Spare 1", when=WHEN)
    assert [wait.state for wait in await waits(agency)] == ["asked"], "the wait is untouched"

    await agency.says(agency.family, "nahi")
    assert await status_of(agency, second) == "declined"
    assert await status_of(agency, third) == "kept"


async def test_check_428_a_yes_but_during_a_wait_cannot_be_accepted(agency: Agency) -> None:
    await kept(agency)
    other = agency.spare[1]
    await agency.says(other, f"{YES} {BUT}")

    assert await status_of(agency, other) == "conditional"
    [case] = await agency.cases(kind="condition")
    visit = await agency.shift_row()
    assert owner.allowed("condition", is_open=True, shift_status=visit.status, ended=False,
                         held=False) == ["turn-down"]
    with pytest.raises(owner.Refused, match="waiting for the family's answer"):
        await agency.act(owner.accept, case.id)
    assert (await agency.shift_row()).caregiver_id is None
    assert await status_of(agency, other) == "conditional"

    await agency.act(owner.turn_down, case.id)
    assert await agency.cases(kind="condition") == []
    assert [wait.state for wait in await waits(agency)] == ["asked"]


async def test_the_owner_cannot_give_a_waiting_visit_to_someone_else(agency: Agency) -> None:
    """By hand: an uncovered case left open on a visit that is kept."""
    await kept(agency)
    async with agency.db.transaction(agency.tenant) as conn:
        visit = await shift_monitor.lock_shift(conn, agency.shift)
        with pytest.raises(owner.Refused, match="waiting for the family's answer"):
            await shift_monitor.put_on_shift(conn, agency.tenant, visit, agency.spare[5])


# --- checks 429 to 431: what else ends a wait -----------------------------------------------


async def test_check_429_she_backs_out(agency: Agency) -> None:
    first = await kept(agency)
    await agency.says(first, CANCEL)

    [wait] = await waits(agency)
    assert wait.state == "withdrawn" and wait.ended_at is not None
    assert await status_of(agency, first) == "declined"
    assert (await agency.sent_to(first))[-1] == said(
        "cancel_acknowledged", name="Spare 0", when=WHEN)
    cannot = said("approval_cannot_come", caregiver="Spare 0", when=WHEN)
    assert await agency.sent_to(agency.family) == [asked("Spare 0"), cannot]
    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("searching", None)
    assert len(await agency.events("shift.search_started")) == 1, "the same search"
    [step] = await steps(agency, "approval.withdrawn")
    assert (step["caregiver_id"], step["approval_id"]) == (str(first), str(wait.id))

    # A yes from the family afterwards confirms nobody.
    await agency.says(agency.family, "haan")
    assert (await agency.shift_row()).caregiver_id is None
    assert await agency.events("shift.confirmed") == []
    assert (await agency.sent_to(agency.family)).count(cannot) == 1
    # She is not asked again for this visit.
    await later(agency, 600)
    assert await status_of(agency, first) == "declined"


async def test_a_family_that_was_never_asked_is_not_told_she_backed_out(
        agency: Agency) -> None:
    await agency.act(owner.take_over, agency.family)
    first = await kept(agency)
    await agency.says(first, CANCEL)

    assert [wait.state for wait in await waits(agency)] == ["withdrawn"]
    assert await agency.sent_to(agency.family) == []


@pytest.fixture
async def unconfirmed(db: Database, tenant: UUID) -> Agency:
    """Meena did not confirm, so an hour before the visit it is searched for."""
    agency = await approval_agency(db, tenant, timers=True)
    await later(agency, 2 * HOUR)
    visit = await agency.shift_row()
    assert (visit.status, visit.opened_because) == ("searching", "no_confirmation")
    return agency


async def test_check_430_the_booked_caregiver_turns_up_during_a_wait(
        unconfirmed: Agency) -> None:
    agency = unconfirmed
    first = agency.spare[0]
    await agency.says(first, YES)
    [second] = await in_line(agency, 1)
    assert (await agency.shift_row()).status == "awaiting_family"

    await agency.says(agency.meena, COMING)

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("scheduled", agency.meena)
    assert visit.confirmed_at is not None
    [wait] = await waits(agency)
    assert wait.state == "reclaimed" and wait.ended_at is not None
    gone = said("no_longer_needed", when=WHEN)
    for person in (first, second, agency.spare[2]):
        assert (await agency.sent_to(person))[-1] == gone
        assert await status_of(agency, person) == "withdrawn"
    assert await agency.sent_to(agency.family) == [
        asked("Spare 0"), said("approval_no_change", when=WHEN)]
    assert len(await agency.events("shift.reclaimed")) == 1
    assert await agency.events("shift.confirmed") == []
    # The wait's timer does nothing afterwards.
    await later(agency, 15 * 60)
    assert await agency.cases(kind="approval") == []


async def test_check_431_backing_out_closes_the_owners_case(agency: Agency) -> None:
    first = await kept(agency)
    await later(agency, 15 * 60)
    [case] = await agency.cases(kind="approval")
    await agency.says(first, CANCEL)

    assert await agency.cases(kind="approval") == []
    [closed] = await agency.cases(status="closed", kind="approval")
    assert closed.id == case.id and closed.outcome == "Spare 0 said they can no longer come"
    assert [wait.state for wait in await waits(agency)] == ["withdrawn"]


async def test_check_431_the_booked_caregiver_turning_up_closes_the_owners_case(
        unconfirmed: Agency) -> None:
    agency = unconfirmed
    await agency.says(agency.spare[0], YES)
    await later(agency, 15 * 60)
    [case] = await agency.cases(kind="approval")
    await agency.says(agency.meena, COMING)

    assert await agency.cases(kind="approval") == []
    [closed] = await agency.cases(status="closed", kind="approval")
    assert closed.id == case.id and closed.outcome == "The booked caregiver is coming after all"
    assert (await agency.shift_row()).caregiver_id == agency.meena


# --- checks 432 to 435: the search around a wait --------------------------------------------


async def test_check_432_a_wave_due_during_a_wait_is_sent_when_the_wait_ends(
        agency: Agency) -> None:
    await kept(agency)
    await later(agency, 600)                    # the second wave falls due
    assert sorted(wave for wave, _ in (await agency.offers()).values()) == [1, 1, 1], (
        "no offer is sent while the family is asked")
    assert await timers(agency, "next_wave") == []

    await agency.says(agency.family, "nahi")
    offers = await agency.offers()
    assert sorted(wave for wave, _ in offers.values()) == [1, 1, 1, 2, 2, 2, 2, 2]
    [(_, payload, due_in)] = await timers(agency, "next_wave")
    assert payload == {"shift_id": str(agency.shift), "round": 1}
    assert due_in == pytest.approx(600, abs=1), "the wait before the next wave starts now"
    assert await agency.events("shift.escalated") == []


async def test_check_432_a_wave_that_was_not_due_is_not_sent_early(agency: Agency) -> None:
    await kept(agency)
    await later(agency, 300)
    await agency.says(agency.family, "nahi")

    assert sorted(wave for wave, _ in (await agency.offers()).values()) == [1, 1, 1]
    [(_, _, due_in)] = await timers(agency, "next_wave")
    assert due_in < 300
    await later(agency, 300)
    assert len(await agency.offers()) == 8, "and it goes at its own time"


async def test_a_wave_remembered_in_one_search_is_not_sent_in_the_next(agency: Agency) -> None:
    first = await kept(agency)
    await later(agency, 600)                    # remembered
    await agency.says(agency.family, "haan")    # confirmed: the wave is never needed
    assert len(await agency.offers()) == 3

    await agency.says(first, CANCEL)            # a new search of the same visit
    await agency.says(agency.spare[3], YES)     # kept
    before = len(await agency.offers())
    await agency.says(agency.family, "nahi")
    assert len(await agency.offers()) == before, "no wave of the old search is sent now"


@pytest.fixture
async def an_hour(db: Database, tenant: UUID) -> Agency:
    """The family is given sixty minutes; a search has forty-five."""
    return await approval_agency(db, tenant, minutes=60)


async def test_check_433_the_deadline_passes_during_a_wait(an_hour: Agency) -> None:
    agency = an_hour
    await kept(agency)
    await later(agency, 46 * 60)

    visit = await agency.shift_row()
    assert visit.status == "awaiting_family"
    assert await agency.events("shift.escalated") == []
    assert await agency.cases() == []

    await agency.says(agency.family, "nahi")
    visit = await agency.shift_row()
    assert visit.status == "escalated"
    [case] = await agency.cases(kind="uncovered_shift")
    assert "deadline" in case.reason and "family" in case.reason
    assert sorted(wave for wave, _ in (await agency.offers()).values()) == [1, 1, 1], (
        "the wave that fell due is not sent after the deadline")
    assert (await agency.sent_to(agency.spare[1]))[-1] == said("no_longer_needed", when=WHEN)


async def test_check_434_after_the_deadline_the_one_in_line_is_looked_at_first(
        an_hour: Agency) -> None:
    agency = an_hour
    await kept(agency)
    [second] = await in_line(agency, 1)
    await later(agency, 46 * 60)
    await agency.says(agency.family, "nahi")

    assert await status_of(agency, second) == "kept"
    assert (await agency.shift_row()).status == "awaiting_family"
    assert await agency.events("shift.escalated") == []
    assert (await agency.sent_to(agency.family))[-1] == asked("Spare 1")


async def test_check_434_and_the_visit_goes_to_the_owner_only_if_she_cannot_take_it(
        an_hour: Agency) -> None:
    agency = an_hour
    await kept(agency)
    [second] = await in_line(agency, 1)
    await agency.add_shift(START + timedelta(hours=4), second)
    await later(agency, 46 * 60)
    await agency.says(agency.family, "nahi")

    assert await status_of(agency, second) == "withdrawn"
    assert (await agency.shift_row()).status == "escalated"
    [case] = await agency.cases(kind="uncovered_shift")
    assert "deadline" in case.reason and "family" in case.reason


async def test_check_435_a_no_with_nobody_left_goes_to_the_owner_as_today(
        db: Database, tenant: UUID) -> None:
    agency = await approval_agency(db, tenant, spares=1)
    await kept(agency)
    await agency.says(agency.family, "nahi")

    assert (await agency.shift_row()).status == "escalated"
    [case] = await agency.cases(kind="uncovered_shift")
    assert case.reason == "Everyone who was asked has declined"


async def test_after_the_visits_time_nobody_in_line_is_given_it(agency: Agency) -> None:
    await kept(agency)
    [second] = await in_line(agency, 1)
    await later(agency, 20 * HOUR)               # the wait went to the owner long ago
    [case] = await agency.cases(kind="approval")
    await agency.act(owner.let_go, case.id)
    await later(agency, 0)

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("escalated", None)
    assert await status_of(agency, second) == "expired"
    assert await agency.events("shift.confirmed") == []
    assert len(await waits(agency)) == 1, "the family is not asked about a visit that is over"


# --- checks 436 and 437: booked while kept ---------------------------------------------------


async def test_check_436_the_kept_caregiver_is_not_asked_for_a_visit_that_overlaps(
        agency: Agency) -> None:
    first = await kept(agency)
    client, _ = await another_family(agency)
    other = await open_search(agency, 4, client)

    asked_for_other = await agency.offers(other)
    assert first not in asked_for_other
    assert len(asked_for_other) == 3
    # The owner's list says she holds another visit, as for any booked caregiver.
    async with agency.db.transaction(agency.tenant) as conn:
        listed = {row["id"]: row for row in await shift_monitor.caregivers_for(
            conn, agency.tenant, await shift_monitor.look_at_shift(conn, other))}
    assert not listed[str(first)]["can_assign"]


async def test_check_436_her_yes_to_an_offer_for_such_a_visit_is_refused_in_its_own_sentence(
        agency: Agency) -> None:
    client, _ = await another_family(agency)
    first = agency.spare[0]
    await agency.says(agency.meena, CANCEL)
    other = await open_search(agency, 4, client)           # she is asked about both
    assert first in await agency.offers(other)
    await agency.says(first, YES)                          # the sooner one: kept
    assert await status_of(agency, first) == "kept"

    await agency.says(first, YES)                          # her other offer
    assert await status_of(agency, first, other) == "withdrawn"
    assert (await agency.sent_to(first))[-1] == said("clashes_with_kept_shift")
    assert (await agency.shift_row(other)).status == "searching"
    assert await status_of(agency, first) == "kept", "and the kept visit is still hers"


async def test_the_owner_can_still_confirm_her_for_the_visit_kept_for_her(
        agency: Agency) -> None:
    """A kept visit never clashes with itself."""
    first = await kept(agency)
    await later(agency, 15 * 60)
    [case] = await agency.cases(kind="approval")
    await agency.act(owner.confirm_kept, case.id)
    assert (await agency.shift_row()).caregiver_id == first


async def test_check_437_someone_only_in_line_is_still_asked_for_other_visits(
        agency: Agency) -> None:
    first = await kept(agency)
    [second] = await in_line(agency, 1)
    client, _ = await another_family(agency)
    other = await open_search(agency, 4, client)

    asked_for_other = await agency.offers(other)
    assert second in asked_for_other and first not in asked_for_other


async def test_a_change_of_the_rule_does_not_reach_a_wait_that_is_running(
        agency: Agency) -> None:
    await kept(agency)
    await change(agency, family_approval=60)
    await later(agency, 15 * 60)
    assert [wait.state for wait in await waits(agency)] == ["with_owner"], (
        "a family already asked keeps its fifteen minutes")
