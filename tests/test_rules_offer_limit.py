"""Spec 013, checks 377 to 382: the limit on offers to one caregiver.

The agency here asks one person a wave, so who is chosen is easy to read.
Each search is for another shift of the same client, far enough from the
others that nobody is busy. Meena has worked with the client, so she is the
first choice for every one of them; then the spare caregivers, best first.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import front_desk, gateway, owner, ranking, shift_monitor, tenants
from kinshift.db import Database, from_json
from tests.agency import YES, Agency, build_agency
from tests.care import settings
from tests.test_rules_in_force import change, later, open_search

START = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)  # 5:30 pm in India
DAY = 24 * 3600


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    await settings(db, tenant, **front_desk.DEMO_FACTS)
    agency = await build_agency(db, tenant, START, spares=4)
    await change(agency, wave_sizes=[1], offer_limit=2)
    return agency


def choices(agency: Agency) -> list[UUID]:
    """Who a search asks, in order, when nothing rules anyone out."""
    return [agency.meena, *agency.spare]


async def search(agency: Agency, hours_ahead: float) -> UUID:
    """A search for another shift, with its messages sent."""
    shift = await open_search(agency, hours_ahead)
    await agency.worker().run_until_idle()
    return shift


async def asked(agency: Agency, shift: UUID) -> list[UUID]:
    return list(await agency.offers(shift))


async def went(agency: Agency, shift: UUID) -> list[tuple[str, str]]:
    """Each offer of a shift: its own status, and its message's."""
    return [(row.status, row.message) for row in await agency.all(
        "SELECT o.status, m.status AS message FROM offers o "
        "LEFT JOIN messages m ON m.id = o.message_id WHERE o.shift_id = :s "
        "ORDER BY o.created_at, o.id", s=shift)]


# --- the pure rule -----------------------------------------------------------------------


def person(**more) -> ranking.Candidate:
    return ranking.Candidate(**{
        "id": UUID(int=1), "gender": "female", "shift_types": ("day", "night"),
        "reliability": 0.9, "pincode": None, "language": "hinglish", "urgent_offers": True,
        "worked_with_client": False, "busy": False, "already_involved": False, **more})


def need(**more) -> ranking.Need:
    return ranking.Need(**{
        "shift_type": "night", "caregiver_gender": "any", "pincode": None,
        "family_language": "hinglish", "quiet_hours": False, **more})


def test_someone_at_the_limit_is_not_asked_and_the_reason_has_the_number() -> None:
    assert ranking.excluded(need(offer_limit=2), person(offers_today=1)) is None
    assert ranking.excluded(need(offer_limit=2), person(offers_today=2)) == (
        "sent 2 offers in the last 24 hours, and the limit is 2")
    assert ranking.excluded(need(offer_limit=1), person(offers_today=1)) == (
        "sent 1 offer in the last 24 hours, and the limit is 1")
    assert ranking.excluded(need(offer_limit=1), person(offers_today=5)) == (
        "sent 5 offers in the last 24 hours, and the limit is 1")


def test_with_no_limit_any_number_of_offers_is_allowed() -> None:
    assert ranking.excluded(need(), person(offers_today=50)) is None
    assert ranking.excluded(need(offer_limit=None), person(offers_today=50)) is None


def test_the_limit_is_the_last_of_the_hard_rules() -> None:
    """Someone who is busy and at the limit is "busy": that is what stops the
    owner assigning them, and the limit never does."""
    limit = need(offer_limit=2)
    assert ranking.excluded(limit, person(offers_today=2, busy=True)) == (
        "working another shift then")
    assert ranking.excluded(limit, person(offers_today=2, chat_held=True)) == (
        "the owner is talking to them")
    assert ranking.excluded(need(offer_limit=2, quiet_hours=True),
                            person(offers_today=2, urgent_offers=False)) == (
        "has not agreed to night-time offers")
    assert ranking.rank(limit, [person(offers_today=2)]) == []
    assert len(ranking.rank(limit, [person(offers_today=1)])) == 1


# --- who a wave chooses (check 377) ------------------------------------------------------


async def test_check_377_at_the_limit_the_next_person_takes_the_place(agency: Agency) -> None:
    first_choice, second_choice = choices(agency)[:2]

    one = await search(agency, 30)
    await later(agency, 600)
    two = await search(agency, 60)
    three = await search(agency, 90)

    assert (await asked(agency, one), await asked(agency, two)) == ([first_choice], [first_choice])
    assert await asked(agency, three) == [second_choice]
    # All three went: one caregiver's count is not another's.
    assert await agency.events("offer.not_sent") == []
    assert [await went(agency, shift) for shift in (one, two, three)] == [
        [("sent", "sent")]] * 3


async def test_check_377_a_minute_after_the_first_is_a_day_old_they_are_chosen_again(
        agency: Agency) -> None:
    first_choice, second_choice = choices(agency)[:2]
    await search(agency, 60)             # the first, at the start
    await later(agency, 600)
    await search(agency, 90)             # the second, ten minutes on

    await later(agency, DAY - 600 - 60)  # a minute before the first is a day old
    before = await search(agency, 120)
    await later(agency, 120)             # a minute after
    after = await search(agency, 150)

    assert await asked(agency, before) == [second_choice]
    assert await asked(agency, after) == [first_choice]


# --- the owner's list (check 378) --------------------------------------------------------


async def test_check_378_the_owners_list_says_why_and_the_owner_can_still_assign(
        agency: Agency) -> None:
    first_choice, second_choice = choices(agency)[:2]
    await search(agency, 60)
    await search(agency, 90)
    third = await search(agency, 120)

    async with agency.db.transaction(agency.tenant) as conn:
        shift = await shift_monitor.lock_shift(conn, third)
        listed = {row["id"]: row for row in await shift_monitor.caregivers_for(
            conn, agency.tenant, shift)}

    assert (listed[str(first_choice)]["standing"], listed[str(first_choice)]["line"]) == (
        "The agent would not ask them",
        "Sent 2 offers in the last 24 hours, and the limit is 2")
    assert listed[str(first_choice)]["can_assign"] is True
    assert listed[str(choices(agency)[2])]["standing"] == "The agent would ask them"
    # The search runs out, and the owner gives the shift to Meena by hand.
    await later(agency, 46 * 60)
    case = next(c for c in await agency.cases() if c.shift_id == third)
    await agency.act(owner.assign, case.id, first_choice)
    assert (await agency.shift_row(third)).caregiver_id == first_choice
    # An assignment is not an offer: Meena has still been sent two.
    fourth = await search(agency, 150)
    async with agency.db.transaction(agency.tenant) as conn:
        shift = await shift_monitor.lock_shift(conn, fourth)
        line = next(row["line"] for row in await shift_monitor.caregivers_for(
            conn, agency.tenant, shift) if row["id"] == str(first_choice))
    assert line == "Sent 2 offers in the last 24 hours, and the limit is 2"
    assert await asked(agency, fourth) == [second_choice]


# --- what counts (check 379) --------------------------------------------------------------


async def test_check_379_an_offer_withdrawn_before_they_answered_counts(
        db: Database, tenant: UUID) -> None:
    await settings(db, tenant, **front_desk.DEMO_FACTS)
    agency = await build_agency(db, tenant, START, spares=4)
    await change(agency, wave_sizes=[2], offer_limit=1)
    first_choice, second_choice, third_choice, fourth_choice = choices(agency)[:4]

    first = await search(agency, 60)         # the first two choices are asked
    await agency.says(second_choice, YES)    # one takes it: the other's offer is withdrawn
    assert (await agency.offers(first))[first_choice] == (1, "withdrawn")
    second = await search(agency, 90)

    assert set(await asked(agency, second)) == {third_choice, fourth_choice}


async def test_check_379_an_offer_that_ran_out_counts(agency: Agency) -> None:
    await change(agency, offer_limit=1)
    first = await search(agency, 60)
    await later(agency, 46 * 60)             # nobody answered before the deadline
    assert (await agency.offers(first))[choices(agency)[0]] == (1, "expired")

    assert await asked(agency, await search(agency, 90)) == [choices(agency)[1]]


async def test_check_379_an_offer_that_never_went_does_not_count(agency: Agency) -> None:
    await change(agency, offer_limit=1)
    first_choice = choices(agency)[0]
    first = await open_search(agency, 60)    # chosen, and the message is waiting
    held = await agency.act(owner.take_over, first_choice)
    await agency.worker().run_until_idle()   # the send job finds the chat held
    assert await went(agency, first) == [("sent", "cancelled")]
    await agency.act(owner.done, held)                # the owner hands the chat back

    assert await asked(agency, await search(agency, 90)) == [first_choice]


async def test_check_379_an_offer_whose_message_is_still_waiting_counts_for_a_wave(
        agency: Agency) -> None:
    await change(agency, offer_limit=1)
    await open_search(agency, 60)            # not sent yet: no worker has run

    second = await open_search(agency, 90)

    assert await asked(agency, second) == [choices(agency)[1]]


# --- two searches at once (check 380) -------------------------------------------------------


async def at_once(agency: Agency, first: float, second: float) -> tuple[UUID, UUID]:
    """Two searches saved by two transactions that are open at the same time,
    so neither can see the other's offer. Nothing here depends on timing: the
    first is held open, by hand, until the second has been saved."""
    shifts = []
    for hours in (first, second):
        shift = await agency.add_shift(START + timedelta(hours=hours), None)
        shifts.append(shift)
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE shifts SET status = 'open' WHERE id = ANY(:s)"),
                           {"s": shifts})
        # Everyone has their chat already, as a seeded person has.
        for spare in choices(agency):
            await gateway.conversation_for(conn, agency.tenant, spare)
    async with agency.db.transaction(agency.tenant) as one:
        await shift_monitor.start_search(one, agency.tenant, shifts[0])
        async with agency.db.transaction(agency.tenant) as two:
            await asyncio.wait_for(
                shift_monitor.start_search(two, agency.tenant, shifts[1]), 5)
    return shifts[0], shifts[1]


async def test_check_380_of_two_offers_saved_at_once_one_goes_and_one_is_withdrawn_unsent(
        agency: Agency) -> None:
    await change(agency, wave_sizes=[1, 2], offer_limit=1)
    first_choice, second_choice, third_choice = choices(agency)[:3]
    first, second = await at_once(agency, 60, 90)
    assert await asked(agency, first) == await asked(agency, second) == [first_choice]

    await agency.worker().run_until_idle()

    assert await went(agency, first) == [("sent", "sent")]
    assert await went(agency, second) == [("withdrawn", "cancelled")]
    (step,) = await agency.events("offer.not_sent")
    assert step.reason == ("Not sent: they have been sent 1 offer in the last 24 hours, "
                           "and the limit is 1")
    data = from_json(step.data)
    assert (data["shift_id"], data["caregiver_id"], data["sent"], data["limit"]) == (
        str(second), str(first_choice), 1, 1)
    assert data["rules"] == 2
    (cancelled,) = await agency.events("message.cancelled")
    assert cancelled.reason == "They are at the agency's limit on offers to one caregiver"
    sent = await agency.all(
        "SELECT m.status FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        "WHERE c.person_id = :p AND m.direction = 'out' ORDER BY m.id", p=first_choice)
    assert [row.status for row in sent] == ["sent", "cancelled"]
    # Both searches go on to their next wave when its timer comes. The first
    # asks the next two; that is their one offer for the day, so the second
    # search asks the two after them. Nobody is asked twice about one shift.
    assert (await agency.shift_row(second)).status == "searching"
    await later(agency, 600)
    fourth_choice, fifth_choice = choices(agency)[3:5]
    assert set(await asked(agency, first)) == {first_choice, second_choice, third_choice}
    assert set(await asked(agency, second)) == {first_choice, fourth_choice, fifth_choice}
    assert len(await agency.events("offer.not_sent")) == 1


async def test_the_send_jobs_count_waits_for_the_shifts_lock(agency: Agency) -> None:
    """The offer is withdrawn and its search may be handed to the owner, so
    the send job takes the shift's lock before it counts. Held by someone
    else (a reply being read, say), the send waits and loses nothing."""
    await change(agency, offer_limit=1)
    first, second = await at_once(agency, 60, 90)
    send = agency.worker()
    async with agency.db.transaction(agency.tenant) as holding:
        await shift_monitor.lock_shift(holding, first)
        await shift_monitor.lock_shift(holding, second)
        sending = asyncio.create_task(send.run_until_idle())
        finished, _ = await asyncio.wait({sending}, timeout=1)
        assert not finished, "the send job waits for the shift's lock"
        # Neither has gone: the first to be sent is counted under its shift's
        # lock too. (Without the lock it goes at once, and it is the second
        # one's hand-over to the next wave that is left waiting.)
        assert await went(agency, first) == [("sent", "queued")]
        assert await went(agency, second) == [("sent", "queued")]

    await asyncio.wait_for(sending, 10)
    assert await went(agency, first) == [("sent", "sent")]
    assert await went(agency, second) == [("withdrawn", "cancelled")]


async def test_check_380_no_simulated_answer_comes_for_an_offer_that_never_went(
        agency: Agency) -> None:
    await change(agency, wave_sizes=[1, 2], offer_limit=1)
    first_choice = choices(agency)[0]
    first, second = await at_once(agency, 60, 90)
    # Both are "hard" shifts: the first person asked about each answers
    # "yes, but", whatever their habits. So an answer would come if it could.
    await settings(agency.db, agency.tenant, simulate_replies=True,
                   hard_shifts=[str(first), str(second)])
    async with agency.db.transaction(agency.tenant) as conn:
        for row in (await conn.execute(text(
                "SELECT id FROM offers WHERE caregiver_id = :p ORDER BY created_at, id"),
                {"p": first_choice})).all():
            await shift_monitor._offer_sent(conn, agency.tenant, row.id)

    await agency.worker().run_until_idle()
    await later(agency, 200)
    await later(agency, 10)                  # the pause before a message is read

    said = await agency.all(
        "SELECT m.body FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        "WHERE c.person_id = :p AND m.direction = 'in'", p=first_choice)
    assert len(said) == 1, "one answer, to the offer that reached them"
    assert (await agency.offers(first))[first_choice] == (1, "conditional")
    assert (await agency.offers(second))[first_choice] == (1, "withdrawn")


async def test_check_380_where_they_were_the_last_who_could_be_asked_the_owner_has_it(
        db: Database, tenant: UUID) -> None:
    await settings(db, tenant, **front_desk.DEMO_FACTS)
    agency = await build_agency(db, tenant, START, spares=1)
    await change(agency, wave_sizes=[1, 1], offer_limit=1)
    # Both shifts are too close to Meena's own for her to be asked.
    first, second = await at_once(agency, 17, 19)

    await agency.worker().run_until_idle()

    assert (await agency.shift_row(first)).status == "searching"
    shift = await agency.shift_row(second)
    assert (shift.status, shift.escalation_reason) == (
        "escalated", "The last person who could be asked is at the limit on offers")
    assert [c.shift_id for c in await agency.cases()] == [second]


# --- the limit lowered (check 381) ------------------------------------------------------------


async def test_check_381_lowered_below_what_was_sent_nothing_is_taken_back(
        agency: Agency) -> None:
    first_choice, second_choice = choices(agency)[:2]
    await change(agency, offer_limit=None)
    sent = [await search(agency, hours) for hours in (60, 90, 120)]
    assert [await asked(agency, shift) for shift in sent] == [[first_choice]] * 3

    await change(agency, offer_limit=1)
    await agency.worker().run_until_idle()

    assert [await went(agency, shift) for shift in sent] == [[("sent", "sent")]] * 3
    assert await agency.events("offer.not_sent") == []
    # Nothing more goes to them until they are under.
    assert await asked(agency, await search(agency, 150)) == [second_choice]
    await later(agency, DAY + 60)
    assert await asked(agency, await search(agency, 180)) == [first_choice]


# --- which agency, which caregiver (check 382) --------------------------------------------------


async def test_check_382_another_agencys_offers_and_another_caregivers_are_not_counted(
        db: Database, agency: Agency) -> None:
    async with db.transaction() as conn:
        other_id = await tenants.create(conn, name="Other agency", kind="test",
                                        clock_mode="manual", manual_now=START,
                                        settings={"debounce_seconds": 5,
                                                  **front_desk.DEMO_FACTS})
    try:
        other = await build_agency(db, other_id, START, spares=4)
        await change(other, wave_sizes=[1], offer_limit=1)
        await change(agency, offer_limit=1)
        # Three offers in the other agency, to its own best three.
        for hours in (60, 90, 120):
            await search(other, hours)
        # And three here, one each.
        first = await search(agency, 60)
        second = await search(agency, 90)
        third = await search(agency, 120)

        assert [await asked(agency, shift) for shift in (first, second, third)] == [
            [choices(agency)[0]], [choices(agency)[1]], [choices(agency)[2]]]
        assert [await went(agency, shift) for shift in (first, second, third)] == [
            [("sent", "sent")]] * 3
        assert await agency.events("offer.not_sent") == []
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, other_id)
