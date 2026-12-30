"""Spec 016, section 3.2: what a late reply does, and why a visit that
someone would have said yes to ended without a caregiver.

Checks 501 to 504. The simulator makes one reply in ten arrive six times
later than that person's usual. After a run each such reply is counted once,
by what it said and what had become of its offer; and each missed visit goes
in exactly one row. Both read what the run left and change nothing.

The by-hand agencies here are the refill tests' one. A simulated caregiver's
reply is a message that carries what it means and is named after its offer,
so these tests send exactly that.
"""

from uuid import UUID

import pytest

from kinshift import gateway, sim, simulator
from kinshift.db import Database
from kinshift.simulator import run_scenario
from tests.agency import CANCEL, Agency, build_agency
from tests.test_invariants import pooled  # noqa: F401
from tests.test_reply_times import START


async def _offer(agency: Agency, person: UUID) -> UUID:
    return (await agency.one(
        "SELECT id FROM offers WHERE caregiver_id = :p ORDER BY created_at DESC LIMIT 1",
        p=person)).id


async def _replies(agency: Agency, person: UUID, intent: str) -> None:
    """What `sim.sim_reply` sends for this person's newest offer."""
    offer = await _offer(agency, person)
    async with agency.db.transaction(agency.tenant) as conn:
        await gateway.receive(conn, gateway.Inbound(
            tenant_id=agency.tenant, person_id=person, channel="sim",
            external_conversation_id=str(person), external_message_id=f"sim-offer-{offer}-0",
            body=sim.SAY[intent]["hinglish"],
            sim={"intent": intent, "shift_id": str(agency.shift)}))
    await agency.deliver()


async def _counted(agency: Agency, late: set[UUID]) -> simulator.Replies:
    async with agency.db.transaction(agency.tenant) as conn:
        return await simulator.offer_replies(conn, lambda person, _shift: UUID(person) in late)


async def searching(db: Database, tenant: UUID) -> Agency:
    agency = await build_agency(db, tenant, START)
    await agency.says(agency.meena, CANCEL)
    return agency


# --- one late reply, one count (check 501) -----------------------------------


def test_a_late_reply_is_exactly_one_of_five_things() -> None:
    assert simulator.late_outcome("decline", "declined") == "no"
    assert simulator.late_outcome("decline", "withdrawn") == "no"
    assert simulator.late_outcome("conditional", "conditional") == "yes_but"
    assert simulator.late_outcome("accept", "accepted") == "confirmed"
    assert simulator.late_outcome("accept", "withdrawn") == "withdrawn"
    assert simulator.late_outcome("accept", "expired") == "ended"
    assert simulator.late_outcome("accept", "kept") == "other"
    # Found by the 2,000 agencies (30 Dec 2026): twelve late yeses were
    # "anything else". Each had confirmed its caregiver, who then lost the
    # visit (did not confirm, or did not arrive), which cancels the offer.
    assert simulator.late_outcome("accept", "cancelled") == "confirmed"
    assert set(simulator.LATE) == {"confirmed", "withdrawn", "ended", "no", "yes_but", "other"}


async def test_a_late_yes_while_the_offer_is_open_confirms_her(
        db: Database, tenant: UUID) -> None:
    agency = await searching(db, tenant)
    await _replies(agency, agency.spare[1], "accept")
    found = await _counted(agency, {agency.spare[1]})
    assert found.late == {"confirmed": 1}
    assert (await agency.shift_row()).caregiver_id == agency.spare[1]


async def test_a_late_yes_for_a_visit_that_went_to_someone_else_confirms_nobody(
        db: Database, tenant: UUID) -> None:
    """Check 502."""
    agency = await searching(db, tenant)
    await _replies(agency, agency.spare[0], "accept")
    told_before = await agency.sent_to(agency.spare[1])
    await agency.advance(20 * 60)
    await _replies(agency, agency.spare[1], "accept")

    found = await _counted(agency, {agency.spare[1]})
    assert found.late == {"withdrawn": 1}
    assert found.answered == 2
    assert (await agency.shift_row()).caregiver_id == agency.spare[0]
    accepted = await agency.one("SELECT count(*) AS n FROM offers WHERE status = 'accepted'")
    assert accepted.n == 1
    told = (await agency.sent_to(agency.spare[1]))[len(told_before):]
    assert len(told) == 1, "her late yes is answered, once"


async def test_a_late_yes_after_the_search_ended_is_counted_as_that(
        db: Database, tenant: UUID) -> None:
    agency = await searching(db, tenant)
    await agency.advance(4 * 3600)
    await agency.worker().run_until_idle()
    assert (await agency.shift_row()).status == "escalated"
    await _replies(agency, agency.spare[0], "accept")
    found = await _counted(agency, {agency.spare[0]})
    assert found.late == {"ended": 1}
    assert (await agency.shift_row()).caregiver_id is None


@pytest.mark.parametrize("intent, counted", [("decline", "no"), ("conditional", "yes_but")])
async def test_a_late_no_and_a_late_yes_but(db: Database, tenant: UUID, intent: str,
                                            counted: str) -> None:
    agency = await searching(db, tenant)
    await _replies(agency, agency.spare[0], intent)
    found = await _counted(agency, {agency.spare[0]})
    assert found.late == {counted: 1}


async def test_a_reply_that_was_not_late_is_answered_and_not_counted_late(
        db: Database, tenant: UUID) -> None:
    agency = await searching(db, tenant)
    await _replies(agency, agency.spare[0], "decline")
    await _replies(agency, agency.spare[1], "accept")
    found = await _counted(agency, {agency.spare[0]})
    assert (found.answered, found.late) == (2, {"no": 1})


async def test_silence_is_no_reply(db: Database, tenant: UUID) -> None:
    agency = await searching(db, tenant)
    found = await _counted(agency, set(agency.spare))
    assert (found.answered, found.late) == (0, {})


async def test_counting_changes_nothing(db: Database, tenant: UUID) -> None:
    """Check 503: it reads what the run left."""
    agency = await searching(db, tenant)
    await _replies(agency, agency.spare[0], "accept")
    before = await agency.one(
        "SELECT (SELECT count(*) FROM events) AS events, (SELECT count(*) FROM messages) AS "
        "messages, (SELECT count(*) FROM jobs WHERE tenant_id = :t) AS jobs", t=agency.tenant)
    first = await _counted(agency, {agency.spare[0]})
    again = await _counted(agency, {agency.spare[0]})
    after = await agency.one(
        "SELECT (SELECT count(*) FROM events) AS events, (SELECT count(*) FROM messages) AS "
        "messages, (SELECT count(*) FROM jobs WHERE tenant_id = :t) AS jobs", t=agency.tenant)
    assert first == again and tuple(before) == tuple(after)


def test_the_simulators_late_dice_are_the_ones_the_run_rolled() -> None:
    """One function says who answers late, for the run and for the count."""
    settings = {"sim_seed": 7}
    late = [sim.replies_late(settings, f"+91 00000 {n:05d}", "client|2026-01-05T20:00")
            for n in range(400)]
    assert 20 <= sum(late) <= 60, "about one in ten"
    assert late == [sim.roll(7, "client|2026-01-05T20:00", f"+91 00000 {n:05d}", "late") < 0.1
                    for n in range(400)]


# --- why a visit was missed (check 504) --------------------------------------


def test_a_miss_goes_in_exactly_one_row() -> None:
    why = simulator.why_missed
    assert why(["late_on_purpose"]) == "late_on_purpose"
    assert why(["late_on_purpose", "late_on_purpose"]) == "late_on_purpose"
    # One willing caregiver whose yes was slow by their own habit: the
    # simulator's late replies are not the whole story.
    assert why(["late_on_purpose", "too_slow"]) == "too_slow"
    assert why(["too_slow"]) == "too_slow"
    assert why(["never_asked"]) == "never_asked"
    assert why(["late_on_purpose", "never_asked"]) == "never_asked"
    assert why(["too_slow", "never_asked"]) == "too_slow"
    assert why(["no_answer"]) == "other"
    assert why(["late_on_purpose", "no_answer"]) == "other"
    assert why([]) == "other"
    assert set(simulator.MISSES) == {"late_on_purpose", "too_slow", "never_asked", "other"}


def test_what_became_of_one_willing_caregiver() -> None:
    fate = simulator.fate
    assert fate(None, late=False) == "never_asked"
    assert fate(("withdrawn", None), late=False) == "no_answer"
    assert fate(("expired", "accept"), late=True) == "late_on_purpose"
    assert fate(("expired", "accept"), late=False) == "too_slow"
    assert fate(("withdrawn", "accept"), late=False) == "too_slow"
    assert fate(("accepted", "accept"), late=False) == "accepted"
    assert fate(("cancelled", "accept"), late=True) == "accepted", "confirmed, then lost"


async def test_a_run_counts_its_late_replies_and_explains_its_misses(
        pooled: Database) -> None:  # noqa: F811
    outcome = await run_scenario(pooled, seed=3)
    assert outcome.violations == []
    assert outcome.offers_answered > 0
    assert sum(outcome.late.values()) > 0, "this seed has late replies"
    assert set(outcome.late) <= set(simulator.LATE)
    assert outcome.late.get("other", 0) == 0
    missed = outcome.fillable - outcome.covered_when_fillable
    assert sum(outcome.misses.values()) == missed == len(outcome.missed)
    assert set(outcome.misses) <= set(simulator.MISSES)


async def test_the_counts_are_the_same_for_the_same_seed(
        pooled: Database) -> None:  # noqa: F811
    first, again = await run_scenario(pooled, seed=5), await run_scenario(pooled, seed=5)
    assert (first.late, first.misses, first.offers_answered) == (
        again.late, again.misses, again.offers_answered)
    assert first.summary() == again.summary()


# --- what a reading model would have been asked (spec 016, check 519) --------


async def test_readings_for_a_search_that_found_nobody_are_still_counted(
        db: Database, tenant: UUID) -> None:
    agency = await searching(db, tenant)
    await _replies(agency, agency.spare[0], "decline")
    async with agency.db.transaction(agency.tenant) as conn:
        assert await simulator.offer_readings(conn) == 1
    assert (await agency.shift_row()).caregiver_id is None, "in the bill, not in the shifts"
    await _replies(agency, agency.spare[1], "accept")
    await agency.says(agency.spare[2], "kal milte hain")  # no reply to an offer: not counted
    async with agency.db.transaction(agency.tenant) as conn:
        assert await simulator.offer_readings(conn) == 2


async def test_a_run_counts_its_readings(pooled: Database) -> None:  # noqa: F811
    outcome = await run_scenario(pooled, seed=3)
    assert 0 < outcome.readings <= outcome.offers_answered
