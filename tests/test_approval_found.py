"""Spec 014: what the simulator found, and what the deliberate breaks found.

Each test here was written after something got past the tests that were
there, and was seen failing before the fix or against its break.
"""

from uuid import UUID

import pytest

from kinshift import owner, shift_monitor, simulator
from kinshift.db import Database
from tests.agency import BUT, YES, Agency
from tests.approval import approval_agency, kept, waits


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await approval_agency(db, tenant)


async def broken(agency: Agency, rules: tuple[str, ...]) -> list[str]:
    async with agency.db.transaction(agency.tenant) as conn:
        return [found for found in await simulator.check(conn, agency.tenant)
                if found.startswith(rules)]


async def test_found_by_the_simulator_a_yes_but_during_a_wait_breaks_no_rule(
        agency: Agency) -> None:
    """28 Dec 2026, 11 of 300 agencies with the rule on. Someone says "yes,
    but" while the family is asked about someone else. Their case is open
    and the visit is waiting for a family: that is what the spec asks for
    (section 3.6), and the visit does still need someone. Rule I9, from week
    5, knew only "searching" and "escalated" and called it a case about
    something already settled."""
    await kept(agency)
    await agency.says(agency.spare[1], f"{YES} {BUT}")
    [case] = await agency.cases(kind="condition")
    assert (await agency.shift_row()).status == "awaiting_family"

    assert await broken(agency, ("I9",)) == []

    # ... and the rule still speaks once the visit is somebody's: the family
    # says yes, and by hand the case is left open.
    await agency.says(agency.family, "haan")
    assert await agency.cases(kind="condition") == [], "the yes settled it"
    await agency.all("UPDATE cases SET status = 'open', closed_at = NULL, outcome = NULL "
                     "WHERE id = :c RETURNING id", c=case.id)
    [found] = await broken(agency, ("I9",))
    assert "condition case" in found


async def test_a_yes_but_left_from_before_the_wait_can_be_turned_down_during_it(
        agency: Agency) -> None:
    """The other order: the "yes, but" first, then a plain yes that keeps
    the visit. The case stays, and turning it down touches no wait."""
    from tests.agency import CANCEL

    await agency.says(agency.meena, CANCEL)
    await agency.says(agency.spare[1], f"{YES} {BUT}")
    await agency.says(agency.spare[0], YES)
    [wait] = await waits(agency)
    [case] = await agency.cases(kind="condition")
    assert wait.state == "asked" and await broken(agency, ("I9", "I39", "I40")) == []

    await agency.act(owner.turn_down, case.id)
    assert [w.state for w in await waits(agency)] == ["asked"]
    assert await broken(agency, ("I9", "I39", "I40")) == []


# --- a simulated caregiver who backs out ------------------------------------------------
#
# The first 300 agencies with the rule on ended no wait as "withdrawn": no
# simulated caregiver ever said "I cannot come after all" about a visit kept
# for them, so that ending was never raced against a family's answer or the
# owner's hand. A count that has only ever been nought has not been tested.


async def backing_out(agency: Agency, does: bool, *, simulated: bool = True) -> None:
    """Turn the simulated habits on with a seed by which this caregiver does
    (or does not) back out of this visit, and its family never answers. With
    `simulated` False the seed is the same and the habits are left off."""
    from kinshift import sim, sim_approvals
    from tests.care import settings

    async with agency.db.transaction(agency.tenant) as conn:
        who = await sim.person_key(conn, agency.spare[0])
        family = await sim.person_key(conn, agency.family)
        which = await sim.shift_key(conn, agency.shift)
    seed = next(n for n in range(2000)
                if (sim_approvals.backs_out({"sim_seed": n}, who, which) is not None) == does
                and sim_approvals.habit({"sim_seed": n}, family, which, 1) is None)
    await settings(agency.db, agency.tenant, sim_seed=seed, sim_approval_families=simulated)


async def test_a_simulated_caregiver_sometimes_backs_out_of_a_kept_visit(
        agency: Agency) -> None:
    from kinshift import sim_approvals
    from tests.approval import later, timers

    await backing_out(agency, True)
    await kept(agency)
    [(_, payload, due_in)] = await timers(agency, "sim_backs_out")
    assert payload["person_id"] == str(agency.spare[0])
    assert due_in % 60 < 1 and 60 <= round(due_in) <= 12 * 60, "inside the family's minutes"

    await later(agency, 12 * 60)
    await later(agency, 10)
    [wait] = await waits(agency)
    assert wait.state == "withdrawn"
    [message] = await agency.all(
        "SELECT m.sim FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        "WHERE c.person_id = :p AND m.direction = 'in' AND m.sim IS NOT NULL",
        p=agency.spare[0])
    assert message.sim == {"intent": "cancel", "shift_id": str(agency.shift)}
    assert await broken(agency, ("I37", "I38", "I39", "I40")) == []
    # About one in twelve do.
    share = sum(sim_approvals.backs_out({"sim_seed": 3}, f"+9190000{n:05d}", "v") is not None
                for n in range(2000)) / 2000
    assert 0.05 < share < 0.12


async def test_a_simulated_caregiver_whose_dice_say_no_never_backs_out(
        agency: Agency) -> None:
    from tests.approval import timers

    await backing_out(agency, False)
    await kept(agency)
    assert await timers(agency, "sim_backs_out") == []


async def test_with_no_simulated_families_nobody_backs_out_by_dice(agency: Agency) -> None:
    """A real agency's caregiver, and a sandbox's, where a visitor plays
    them. The seed is one by which the dice would back this caregiver out:
    with any other seed this test passed with the guard taken away (break
    t2), because eleven caregivers in twelve never back out anyway."""
    from tests.approval import timers

    await backing_out(agency, True, simulated=False)
    await kept(agency)
    assert await timers(agency, "sim_backs_out") == []


async def test_a_simulated_caregiver_whose_wait_has_ended_says_nothing(agency: Agency) -> None:
    """They back out of a visit kept for them, not of one the family has
    since said yes or no about: by then it is another conversation."""
    from tests.approval import later

    await backing_out(agency, True)
    first = await kept(agency)
    await agency.says(agency.family, "nahi")
    await later(agency, 13 * 60)

    assert [wait.state for wait in await waits(agency)][0] == "refused"
    assert await agency.all(
        "SELECT 1 FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        "WHERE c.person_id = :p AND m.direction = 'in' AND m.sim IS NOT NULL", p=first) == []


# --- found by the deliberate breaks -------------------------------------------------------


async def test_a_family_whose_first_question_went_to_the_owner_is_asked_about_the_next(
        db: Database, tenant: UUID) -> None:
    """Break b4: "the family is already being asked" was made to count a
    wait that had gone to the owner, and nothing noticed. Check 401 has the
    first question still open; this is the other side. Once the family's
    time is up the first wait is the owner's, and a second visit's question
    goes: it is then the last thing we said to them, so their yes is about
    the second visit and the first stays with the owner."""
    from tests.agency import NO
    from tests.approval import change, later, open_search

    agency = await approval_agency(db, tenant, minutes=15)
    await change(agency, wave_sizes=[1, 1, 1])
    first = await kept(agency)
    await later(agency, 15 * 60)                    # no answer: the owner's
    second = await open_search(agency, 27)
    await agency.says(first, NO)
    await later(agency, 600)
    await agency.says(agency.spare[1], YES)

    [one, two] = await waits(agency)
    assert (one.shift_id, one.state, one.why) == (agency.shift, "with_owner", "lapsed")
    assert (two.shift_id, two.state, two.why) == (second, "asked", None)
    assert two.question_message_id is not None and two.due_at is not None
    assert len([body for body in await agency.sent_to(agency.family)
                if "Spare" in body]) == 2, "a question about each"

    await agency.says(agency.family, "haan")
    [one, two] = await waits(agency)
    assert (one.state, two.state) == ("with_owner", "approved")
    assert (await agency.shift_row(second)).caregiver_id == agency.spare[1]
    assert (await agency.shift_row()).status == "awaiting_family"
    assert await broken(agency, ("I37", "I38", "I39", "I40")) == []


async def test_the_question_is_part_of_its_visits_story(agency: Agency) -> None:
    """Break c9: the question went with no visit named on its step. A page
    that shows one visit's story would show the wait and never the question
    that began it."""
    from kinshift.db import from_json

    await kept(agency)
    [question] = [from_json(step.data) for step in await agency.events("message.queued")
                  if step.reason == "Asking the family about the replacement"]
    assert question["shift_id"] == str(agency.shift)


async def test_two_questions_at_the_same_moment_the_second_goes_to_the_owner_and_says_why(
        db: Database, tenant: UUID) -> None:
    """Break c12. "One question at a time for a family" is decided twice:
    by what code reads at the yes (check 401), and by the database when two
    visits of one family are kept in the same moment and neither can see the
    other. Only the first way had a test. The state the race leaves is put
    in place by hand: the second visit's yes is told "ask", as it would be
    had it read before the first was saved."""
    from sqlalchemy import text

    from kinshift import approvals, gateway, shift_monitor
    from kinshift.locks import lock_person
    from kinshift.templates import render
    from tests.agency import NO
    from tests.approval import change, later, open_search, steps

    agency = await approval_agency(db, tenant, minutes=30)
    await change(agency, wave_sizes=[1, 1, 1])
    first = await kept(agency)
    second = await open_search(agency, 27)
    await agency.says(first, NO)
    await later(agency, 600)
    other = agency.spare[1]
    [offer] = await agency.all("SELECT id FROM offers WHERE shift_id = :s "
                               "AND caregiver_id = :p AND status = 'sent'", s=second, p=other)
    questions = len(await agency.sent_to(agency.family))

    async with agency.db.transaction(agency.tenant) as conn:
        await lock_person(conn, other)
        visit = await shift_monitor.lock_shift(conn, second)

        async def tell(sentence: str, reason: str, **blanks: str) -> None:
            await gateway.notify(conn, agency.tenant, other,
                                 render(sentence, "hinglish", **blanks), reason=reason)

        await approvals.keep(conn, agency.tenant, visit, offer.id, other,
                             approvals.Step("ask", None), tell)
        asked = (await conn.execute(text(
            "SELECT count(*) FROM approvals WHERE family_id = :f AND state = 'asked'"),
            {"f": agency.family})).scalar_one()

    assert asked == 1, "the database kept it to one"
    [one, two] = await waits(agency)
    assert (one.state, two.state, two.why) == ("asked", "with_owner", "already_asked")
    assert two.question_message_id is None
    assert len(await agency.sent_to(agency.family)) == questions, "no second question"
    [case] = await agency.cases(kind="approval")
    assert case.reason == approvals.TO_OWNER["already_asked"]
    [step] = await steps(agency, "approval.to_owner")
    assert step["why"] == "already_asked"
    assert (await agency.sent_to(other))[-1] == render(
        "approval_with_coordinator", "hinglish", name="Spare 1", when="6 Jan, 8:30 pm")
    assert await broken(agency, ("I37", "I38", "I39", "I40")) == []


# --- found by the second run of the breaks ------------------------------------------------
#
# The first run of the 163 breaks called 44 of them noticed by one test that
# was failing for a reason of its own (the habit above had changed its
# seed's day). Run again with that test mended, 28 were noticed by nothing.
# Most are a second look under a lock, or a guard against a state only a
# race leaves: each is put in place by hand here, or met through a held lock.


class Said:
    """A `reply` that only remembers which sentences it was asked for."""

    def __init__(self) -> None:
        self.sentences: list[str] = []

    async def __call__(self, sentence: str, reason: str, **blanks: str) -> None:
        self.sentences.append(sentence)


async def offer_of(agency: Agency, person: UUID, shift: UUID | None = None):
    return await agency.one(
        "SELECT id, status, said_yes_at FROM offers WHERE shift_id = :s AND caregiver_id = :p",
        s=shift or agency.shift, p=person)


async def a_yes_in_line(agency: Agency) -> tuple[UUID, UUID]:
    """Spare 0 kept and the family asked; Spare 1 in line behind them."""
    from tests.agency import YES as yes

    first = await kept(agency)
    await agency.advance(60)
    await agency.says(agency.spare[1], yes)
    assert (await offer_of(agency, agency.spare[1])).status == "in_line"
    return first, agency.spare[1]


async def searching_with_a_line(agency: Agency) -> tuple[UUID, UUID]:
    """By hand, the moment between a family's no and the job that looks at
    the line: the visit is being searched for again and a yes is in line."""
    first, second = await a_yes_in_line(agency)
    await agency.all(
        "UPDATE approvals SET state = 'refused', ended_at = tenant_now(tenant_id) "
        "WHERE shift_id = :s RETURNING id", s=agency.shift)
    await agency.all(
        "UPDATE offers SET status = 'refused', closed_at = tenant_now(tenant_id) "
        "WHERE shift_id = :s AND caregiver_id = :p RETURNING id", s=agency.shift, p=first)
    await agency.all("UPDATE shifts SET status = 'searching' WHERE id = :s RETURNING id",
                     s=agency.shift)
    return first, second


async def test_a_line_that_never_went_is_not_the_last_thing_we_said(agency: Agency) -> None:
    """Break d5. A message of ours that was cancelled was never said, so the
    question is still the last thing the family heard and their yes is its
    answer."""
    from sqlalchemy import text

    from kinshift import gateway

    first = await kept(agency)
    async with agency.db.transaction(agency.tenant) as conn:
        chat = await gateway.conversation_for(conn, agency.tenant, agency.family)
        await conn.execute(text(
            "INSERT INTO messages (tenant_id, conversation_id, direction, body, status, "
            "occurred_at) VALUES (:t, :c, 'out', 'A line that never went', 'cancelled', "
            "tenant_now(:t))"), {"t": agency.tenant, "c": chat})

    await agency.says(agency.family, "haan")
    assert [wait.state for wait in await waits(agency)] == ["approved"]
    assert (await agency.shift_row()).caregiver_id == first


async def test_two_who_said_yes_at_one_moment_are_taken_in_the_order_of_their_phones(
        agency: Agency) -> None:
    """Break k4. An id is random; a phone is what a seed fixes. The two are
    given the same moment and phones in the other order than their offers'
    ids, so "by id" and "by phone" pick different people."""
    await kept(agency)
    for n in (1, 2):
        await agency.advance(60)
        await agency.says(agency.spare[n], "Haan")
    by_id = [row.caregiver_id for row in await agency.all(
        "SELECT caregiver_id FROM offers WHERE shift_id = :s AND status = 'in_line' "
        "ORDER BY id", s=agency.shift)]
    assert len(by_id) == 2
    await agency.all(
        "UPDATE offers SET said_yes_at = (SELECT min(said_yes_at) FROM offers "
        "WHERE shift_id = :s AND status = 'in_line') WHERE shift_id = :s "
        "AND status = 'in_line' RETURNING id", s=agency.shift)
    await agency.all("UPDATE people SET phone = '+919999999902' WHERE id = :p RETURNING id",
                     p=by_id[0])
    await agency.all("UPDATE people SET phone = '+919999999901' WHERE id = :p RETURNING id",
                     p=by_id[1])

    await agency.says(agency.family, "nahi")
    assert (await offer_of(agency, by_id[1])).status == "kept"
    assert (await offer_of(agency, by_id[0])).status == "in_line"


async def test_a_look_at_the_line_while_the_visit_is_kept_does_nothing(agency: Agency) -> None:
    """Break k6. Two jobs can be told to look at one line. The second finds
    the visit kept for the first in line already, and must leave the next
    one where they are: the database would refuse a second kept offer, and
    the job would fail for ever."""
    from kinshift import approvals

    first, second = await a_yes_in_line(agency)
    async with agency.db.transaction(agency.tenant) as conn:
        await approvals.next_in_line(conn, agency.tenant, agency.shift)

    assert (await offer_of(agency, first)).status == "kept"
    assert (await offer_of(agency, second)).status == "in_line"
    assert [wait.state for wait in await waits(agency)] == ["asked"]
    assert await broken(agency, ("I37", "I38", "I39", "I40")) == []


async def test_a_message_about_a_yes_already_settled_is_not_answered_as_waiting(
        agency: Agency) -> None:
    """Break k12. Their messages were read while they were waiting, and the
    family said yes before the reply was saved. "We are still waiting" would
    be said to someone who has just been confirmed."""
    from types import SimpleNamespace

    from kinshift import approvals
    from kinshift.locks import lock_person

    first = await kept(agency)
    offer = await offer_of(agency, first)
    await agency.says(agency.family, "haan")
    reply = Said()
    async with agency.db.transaction(agency.tenant) as conn:
        await lock_person(conn, first)
        item = SimpleNamespace(kind="own_shift", shift_id=agency.shift, offer_id=offer.id)
        mine = await approvals.about_a_yes(conn, agency.tenant, item, first, "confirm", reply)

    assert mine is False and reply.sentences == []


async def test_a_search_with_a_yes_in_line_is_not_given_up(agency: Agency) -> None:
    """Break k13. Everyone asked has said no and nobody is left to ask, but
    a yes is in line and has not been looked at yet. The search is not over.
    And it is over once that person leaves the line, which is what shows
    the first half was the line's doing."""

    _, second = await searching_with_a_line(agency)
    await agency.all(
        "UPDATE offers SET status = 'declined', closed_at = tenant_now(tenant_id) "
        "WHERE shift_id = :s AND status = 'sent' RETURNING id", s=agency.shift)
    await agency.all("UPDATE shifts SET search_wave = 99 WHERE id = :s RETURNING id",
                     s=agency.shift)

    async with agency.db.transaction(agency.tenant) as conn:
        await shift_monitor._escalate_if_exhausted(conn, agency.tenant, agency.shift)
    assert (await agency.shift_row()).status == "searching"

    await agency.all(
        "UPDATE offers SET status = 'declined', closed_at = tenant_now(tenant_id) "
        "WHERE shift_id = :s AND caregiver_id = :p RETURNING id", s=agency.shift, p=second)
    async with agency.db.transaction(agency.tenant) as conn:
        await shift_monitor._escalate_if_exhausted(conn, agency.tenant, agency.shift)
    assert (await agency.shift_row()).status == "escalated"


async def test_no_wave_goes_while_a_yes_is_in_line(agency: Agency) -> None:
    """Break k17. The wait has ended and the line has not been looked at
    yet: a wave that falls due in that moment is remembered, not sent."""

    await searching_with_a_line(agency)
    before = len(await agency.offers())

    async with agency.db.transaction(agency.tenant) as conn:
        await shift_monitor.send_wave(conn, agency.tenant, agency.shift)

    assert len(await agency.offers()) == before, "nobody new was asked"
    assert (await agency.one("SELECT wave_due FROM shifts WHERE id = :s",
                             s=agency.shift)).wave_due is True


async def test_a_wave_that_fell_due_is_sent_once_and_then_forgotten(agency: Agency) -> None:
    """Break k20. The wave remembered during a wait goes when the family
    says no. Left remembered, the next wait to end would send another."""
    from tests.approval import later

    await kept(agency)
    before = len(await agency.offers())
    await later(agency, 10 * 60)                     # the next wave falls due
    assert (await agency.one("SELECT wave_due FROM shifts WHERE id = :s",
                             s=agency.shift)).wave_due is True
    assert len(await agency.offers()) == before

    await agency.says(agency.family, "nahi")
    assert len(await agency.offers()) > before, "the wave went"
    assert (await agency.one("SELECT wave_due FROM shifts WHERE id = :s",
                             s=agency.shift)).wave_due is False


async def test_a_second_yes_from_someone_already_kept_or_in_line_changes_nothing(
        agency: Agency) -> None:
    """Break k27. Two of one caregiver's messages read at the same moment:
    the first kept the visit for them (or put them in line), and the second
    is still on its way to `accept_offer`. It is answered and moves nobody."""

    first, second = await a_yes_in_line(agency)
    for person, status in ((first, "kept"), (second, "in_line")):
        offer, reply = await offer_of(agency, person), Said()
        async with agency.db.transaction(agency.tenant) as conn:
            await shift_monitor.accept_offer(conn, agency.tenant, offer.id, person, reply)
        after = await offer_of(agency, person)
        assert (after.status, after.said_yes_at) == (status, offer.said_yes_at)
        assert reply.sentences == ["approval_still_waiting"]
    assert [wait.state for wait in await waits(agency)] == ["asked"]
    assert len(await agency.events("offer.in_line")) == 1


async def test_only_the_caregiver_a_visit_is_kept_for_can_back_out_of_it(
        agency: Agency) -> None:
    """Break l4. "I cannot come" from someone else must never end the wait
    of the caregiver the family is being asked about."""
    from kinshift import approvals
    from kinshift.locks import lock_person

    first, second = await a_yes_in_line(agency)
    reply = Said()
    async with agency.db.transaction(agency.tenant) as conn:
        await lock_person(conn, second)
        visit = await shift_monitor.lock_shift(conn, agency.shift)
        await approvals.backs_out(conn, agency.tenant, visit, second, reply)

    assert [wait.state for wait in await waits(agency)] == ["asked"]
    assert (await offer_of(agency, first)).status == "kept"
    assert reply.sentences == []


async def test_the_booked_caregiver_who_says_no_during_a_wait_gives_the_visit_up(
        db: Database, tenant: UUID) -> None:
    """Break m5. Meena never confirmed, so her visit is being covered, and
    it is kept for someone while the family is asked. Now Meena says she
    cannot come. As during a search: she is thanked, she can no longer have
    the visit back, nothing goes to the owner, and the wait is untouched."""
    from tests.agency import CANCEL, YES
    from tests.approval import WHEN, later, said

    agency = await approval_agency(db, tenant, timers=True)
    await later(agency, 2 * 3600)                    # Meena did not confirm
    await agency.says(agency.spare[0], YES)
    before = await agency.one("SELECT gave_up_ids, cancelled_by, status FROM shifts "
                              "WHERE id = :s", s=agency.shift)
    assert (before.cancelled_by, before.status) == (agency.meena, "awaiting_family"), (
        "it is still hers to take back")

    await agency.says(agency.meena, CANCEL)

    visit = await agency.one("SELECT gave_up_ids, cancelled_by, status FROM shifts "
                             "WHERE id = :s", s=agency.shift)
    assert (visit.cancelled_by, visit.status) == (None, "awaiting_family")
    assert agency.meena in visit.gave_up_ids
    assert (await agency.sent_to(agency.meena))[-1] == said(
        "cancel_acknowledged", name="Meena", when=WHEN)
    assert await agency.cases(kind="chat") == [], "nothing for the owner to read"
    assert [wait.state for wait in await waits(agency)] == ["asked"]


async def test_the_step_that_gives_a_visit_back_names_the_wait_it_ended(
        db: Database, tenant: UUID) -> None:
    """Break m6. Rule I39 reads how each wait ended from the steps; a
    "reclaimed" that names no wait is an ending nothing can be held to."""
    from tests.agency import COMING, YES
    from tests.approval import later, steps

    agency = await approval_agency(db, tenant, timers=True)
    await later(agency, 2 * 3600)                    # Meena did not confirm
    await agency.says(agency.spare[0], YES)
    [wait] = await waits(agency)
    await agency.says(agency.meena, COMING)

    [step] = await steps(agency, "shift.reclaimed")
    assert step["approval_id"] == str(wait.id)
    assert [w.state for w in await waits(agency)] == ["reclaimed"]


async def test_a_visit_kept_for_someone_gives_them_their_rest_hours_too(
        agency: Agency) -> None:
    """Break n5. Kept counts as booked, and a booking is the visit and the
    eight hours of rest around it. The kept visit ends fifteen hours from
    now: one that starts seven hours after that is not offered to them, and
    one that starts nine hours after it is."""
    from tests.approval import open_search

    first = await kept(agency)
    too_close = await open_search(agency, 15 + 7)
    far_enough = await open_search(agency, 15 + 9)

    assert await agency.offers(too_close), "somebody was asked"
    assert first not in await agency.offers(too_close)
    assert first in await agency.offers(far_enough)


def test_a_no_that_is_also_a_complaint_is_a_complaint() -> None:
    """Break o2. "No, she comes late" is a short plain no and a complaint.
    What must reach a person is caught first, question or no question
    (R94): the owner reads it, and nobody is let go by a sentence that says
    more than no."""
    from uuid import UUID as Id

    from kinshift import approvals, care_family, coordinator

    asking = approvals.Asking(Id(int=1), Id(int=2), "asked", answerable=True)
    words = ["Nahi, late aati hai"]
    assert care_family.answer_to(words, asking) == "no", "it would have been an answer"
    assert coordinator.sounds_like_complaint(words)
    move = care_family.family_move(words, clients=1, visit=None, approval=asking)
    assert (move.kind, move.reason) == ("problem", "A client's family complained")


async def test_a_yes_after_the_visits_time_confirms_nobody(agency: Agency) -> None:
    """Break o4. The question is still the last thing we said, and the
    visit ended an hour ago. Nobody is confirmed for a visit that is over."""
    await kept(agency)
    await agency.all(
        "UPDATE shifts SET starts_at = tenant_now(tenant_id) - interval '13 hours', "
        "ends_at = tenant_now(tenant_id) - interval '1 hour' WHERE id = :s RETURNING id",
        s=agency.shift)

    await agency.says(agency.family, "haan")
    visit = await agency.shift_row()
    assert visit.caregiver_id is None and visit.status != "confirmed"
    assert [wait.state for wait in await waits(agency)] != ["approved"]
    assert await agency.events("shift.confirmed") == []


async def test_still_waiting_is_said_once_a_minute(agency: Agency) -> None:
    """Break p5. Two messages a few seconds apart, read as two batches, get
    one "we are still waiting", like every other line that names no new
    fact."""
    from tests.agency import COMING
    from tests.approval import WHEN, said

    first = await kept(agency)
    await agency.says(first, COMING)
    await agency.says(first, COMING)

    waiting = said("approval_still_waiting", when=WHEN)
    assert (await agency.sent_to(first)).count(waiting) == 1


async def test_the_owners_case_shows_only_what_the_family_wrote_after_the_question(
        agency: Agency) -> None:
    """Break r1. "What they have written since" on the owner's case. Words
    from before the question are not an answer to it, and shown there they
    would be read as one."""
    from kinshift import console
    from tests.approval import later

    await agency.says(agency.family, "Dhanyavaad")           # before anything was asked
    await kept(agency)
    await later(agency, 15 * 60)                             # no answer: the owner's
    [case] = await agency.cases(kind="approval")
    async with agency.db.transaction(agency.tenant) as conn:
        shown = await console.one_case(conn, agency.tenant, case.id)
    assert shown["approval"]["since"] == []

    await agency.says(agency.family, "Kaun hain yeh, pehle kabhi aayi hain?")
    async with agency.db.transaction(agency.tenant) as conn:
        shown = await console.one_case(conn, agency.tenant, case.id)
    assert [line["body"] for line in shown["approval"]["since"]] == [
        "Kaun hain yeh, pehle kabhi aayi hain?"]


FOUR = ("I37", "I38", "I39", "I40")


async def test_i37_judges_night_by_when_the_clock_was_read(agency: Agency) -> None:
    """Break s12. A step that depends on the time of day says when it read
    the clock (`decided_at`), because with several workers a hand-set clock
    can move before the step is written. By hand: the step of a night-time
    confirmation is moved to eleven in the morning. Its own reading still
    says night, and the rule goes by that."""
    from tests.agency import CANCEL, YES
    from tests.approval import change, steps

    await change(agency, quiet_hours={"from": 19})
    await agency.advance(105 * 60)                           # 7:15 pm
    await agency.says(agency.meena, CANCEL)
    await agency.says(agency.spare[0], YES)
    [step] = await steps(agency, "shift.confirmed")
    assert step["not_asked"] == "quiet_hours"
    assert await broken(agency, FOUR) == []

    await agency.all("UPDATE events SET occurred_at = occurred_at + interval '16 hours' "
                     "WHERE type = 'shift.confirmed' RETURNING id")
    assert await broken(agency, FOUR) == []


async def test_i39_a_wait_saved_as_one_ending_whose_step_says_another(agency: Agency) -> None:
    """Break s16. The family said no. By hand the wait and its offer are
    saved as "let go by the owner": one ending on the row, another in the
    steps. "It has some ending" is not "it ended the way it is saved"."""
    first = await kept(agency)
    await agency.says(agency.family, "nahi")
    assert await broken(agency, FOUR) == []

    await agency.all("UPDATE approvals SET state = 'let_go' WHERE shift_id = :s RETURNING id",
                     s=agency.shift)
    await agency.all("UPDATE offers SET status = 'let_go' WHERE shift_id = :s "
                     "AND caregiver_id = :p RETURNING id", s=agency.shift, p=first)
    found = await broken(agency, ("I39",))
    assert len(found) == 1 and "did not end in exactly one way" in found[0]


async def test_i5_a_family_told_something_else_was_not_told_who_is_coming(
        agency: Agency) -> None:
    """Break s22. The family said yes and was thanked, which says who is
    coming. By hand that step becomes one about something else: any message
    about the visit is not the message that tells them."""
    from kinshift import approvals

    await kept(agency)
    await agency.says(agency.family, "haan")
    assert await broken(agency, ("I5",)) == []

    changed = await agency.all(
        "UPDATE events SET reason = 'Answering from the roster' WHERE type = 'message.queued' "
        "AND reason = :r RETURNING id", r=approvals.THANKED)
    assert len(changed) == 1
    [found] = await broken(agency, ("I5",))
    assert "without a message to the family" in found


async def test_i40_told_about_another_visit_is_not_told_about_this_one(agency: Agency) -> None:
    """Break s24. The sentence that tells a caregiver how it ended names the
    visit's time. By hand it names another evening: the right sentence about
    the wrong visit."""
    from tests.approval import WHEN, said

    first = await kept(agency)
    await agency.says(agency.family, "nahi")
    assert await broken(agency, FOUR) == []
    told = said("approval_not_this_time", name="Spare 0", when=WHEN)
    other = said("approval_not_this_time", name="Spare 0", when="9 Jan, 8:30 pm")
    assert told in await agency.sent_to(first) and other != told
    await agency.all("UPDATE messages SET body = :other WHERE body = :b RETURNING id",
                     b=told, other=other)

    found = await broken(agency, FOUR)
    assert len(found) == 1 and found[0].startswith("I40") and "was not told" in found[0]


# --- a second look under a lock, met through the lock itself -------------------------------


async def let_go_by_hand(holder, agency: Agency, caregiver: UUID) -> None:
    """Inside the transaction that holds the lock: the wait ends as if the
    owner had let the caregiver go, which is what the one who waits finds."""
    from sqlalchemy import text

    for sql in (
            "UPDATE approvals SET state = 'let_go', ended_at = tenant_now(tenant_id) "
            "WHERE shift_id = :s",
            "UPDATE offers SET status = 'let_go', closed_at = tenant_now(tenant_id) "
            "WHERE shift_id = :s AND caregiver_id = :p",
            "UPDATE shifts SET status = 'searching' WHERE id = :s"):
        await holder.execute(text(sql.replace(":p", "CAST(:p AS uuid)") if ":p" in sql else sql),
                             {"s": agency.shift, "p": caregiver} if ":p" in sql
                             else {"s": agency.shift})


async def behind_the_visits_lock(agency: Agency, caregiver: UUID, action) -> None:
    """Hold the visit's lock, start the action, wait until it waits, end the
    wait by hand, let go, and let the action finish."""
    import asyncio

    from tests.test_approval_locks import queued, start

    async with agency.db.transaction(agency.tenant) as holder:
        await shift_monitor.lock_shift(holder, agency.shift)
        doing = start(action)
        await queued(agency, 1, doing, behind=holder)
        assert [wait.state for wait in await waits(agency)] == ["asked"], "not ended yet"
        await let_go_by_hand(holder, agency, caregiver)
    await asyncio.wait_for(doing, timeout=10)


async def test_taking_a_chat_over_looks_again_once_it_has_the_visit(agency: Agency) -> None:
    """Break i2. The owner takes the family's chat over while they are
    being asked; before that reaches the visit, the wait ends another way.
    A wait that has ended is nobody's to hand to the owner."""
    from tests.approval import steps

    first = await kept(agency)
    await behind_the_visits_lock(agency, first,
                                 lambda: agency.act(owner.take_over, agency.family))

    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("let_go", None)
    assert await agency.cases(kind="approval") == []
    assert await steps(agency, "approval.to_owner") == []
    assert await agency.held(agency.family), "the chat is the owner's all the same"


async def test_words_for_the_owner_look_again_once_they_have_the_visit(agency: Agency) -> None:
    """Break o10. The family writes something a person must read while the
    wait is ending another way. Their words still reach the owner, as a
    chat like any other; the wait that has ended is left as it ended."""
    from tests.approval import steps

    first = await kept(agency)
    words = "Hum soch kar batate hain, ghar par sabse pooch lete hain pehle"
    await behind_the_visits_lock(agency, first, lambda: agency.says(agency.family, words))

    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("let_go", None)
    assert await agency.cases(kind="approval") == []
    assert await steps(agency, "approval.to_owner") == []
    [chat] = await agency.cases(kind="chat")
    assert chat.person_id == agency.family


async def test_the_first_in_line_who_left_it_meanwhile_is_passed_over(agency: Agency) -> None:
    """Break k7. The line is read, then the first caregiver's lock is
    waited for, and by the time it is had they have said they cannot come.
    They are not given the visit: the line is looked at again."""
    import asyncio

    from sqlalchemy import text

    from kinshift import approvals
    from kinshift.locks import lock_person
    from tests.approval import timers
    from tests.test_approval_locks import queued, start

    _, second = await searching_with_a_line(agency)

    async def look() -> None:
        async with agency.db.transaction(agency.tenant) as conn:
            await approvals.next_in_line(conn, agency.tenant, agency.shift)

    async with agency.db.transaction(agency.tenant) as holder:
        await lock_person(holder, second)
        doing = start(look)
        await queued(agency, 1, doing, behind=holder)
        assert (await offer_of(agency, second)).status == "in_line"
        await holder.execute(text(
            "UPDATE offers SET status = 'declined', closed_at = tenant_now(tenant_id) "
            "WHERE shift_id = :s AND caregiver_id = :p"), {"s": agency.shift, "p": second})
    await asyncio.wait_for(doing, timeout=10)

    assert (await offer_of(agency, second)).status == "declined"
    assert (await agency.shift_row()).status == "searching"
    assert [wait.state for wait in await waits(agency)] == ["refused"], "no new wait"
    assert [kind for kind, _, _ in await timers(agency, "approval_line")] == ["approval_line"]


async def test_letting_her_go_waits_on_the_caregivers_lock_first(agency: Agency) -> None:
    """Break j3. The one order: the person, then the visit. With the
    caregiver's lock held by something else, the owner's "let go" has not
    touched their offer and has not taken the visit."""
    from sqlalchemy import text

    from tests.approval import later
    from tests.test_approval_locks import held_back

    first = await kept(agency)
    await later(agency, 15 * 60)
    [case] = await agency.cases(kind="approval")

    async def not_yet() -> None:
        assert (await offer_of(agency, first)).status == "kept"
        async with agency.db.transaction(agency.tenant) as conn:
            await conn.execute(text("SET LOCAL lock_timeout = '2s'"))
            await shift_monitor.lock_shift(conn, agency.shift)

    await held_back(agency, lambda: agency.act(owner.let_go, case.id), not_yet, person=first)
    assert (await offer_of(agency, first)).status == "let_go"
    assert [wait.state for wait in await waits(agency)] == ["let_go"]


# --- which one: a second visit, a second question -------------------------------------------


async def test_a_family_never_asked_about_a_visit_is_not_told_it_is_off(
        db: Database, tenant: UUID) -> None:
    """Break m3. Two visits of one client. The family is being asked about
    the first, so the second, kept for someone, went to the owner with no
    question. Its booked caregiver then comes after all. "No change, your
    usual caregiver is coming" would be about a question nobody put."""
    from datetime import timedelta

    from tests.agency import COMING, NO, YES
    from tests.approval import START, WHEN, change, later, said

    agency = await approval_agency(db, tenant, minutes=60)
    await change(agency, wave_sizes=[1, 1, 1])
    usual = agency.spare[9]
    first = await kept(agency)                               # the first visit: asked
    asked = await agency.sent_to(agency.family)
    assert len(asked) == 1

    # The same client's next evening, booked for their usual caregiver, who
    # goes quiet: the product's own code opens it, so it is still theirs to
    # take back. (Added after the first yes: someone who already visits a
    # client is asked first about that client's other visits.)
    second = await agency.add_shift(START + timedelta(hours=27), usual)
    async with agency.db.transaction(agency.tenant) as conn:
        quiet = await shift_monitor.lock_shift(conn, second)
        await shift_monitor._open_unattended(conn, agency.tenant, quiet, "no_confirmation")
    await agency.worker().run_until_idle()
    await agency.says(first, NO)
    await later(agency, 600)
    await agency.says(agency.spare[1], YES)
    [one, two] = await waits(agency)
    assert (two.shift_id, two.state, two.why) == (second, "with_owner", "already_asked")
    assert two.question_message_id is None

    await agency.says(usual, COMING)

    visit = await agency.shift_row(second)
    assert (visit.status, visit.caregiver_id) == ("scheduled", usual)
    [one, two] = await waits(agency)
    assert (one.state, two.state) == ("asked", "reclaimed")
    assert await agency.sent_to(agency.family) == asked, "nothing more to the family"
    assert said("approval_no_change", when=WHEN) not in asked
    assert (await agency.sent_to(agency.spare[1]))[-1] == said(
        "no_longer_needed", when="6 Jan, 8:30 pm")


async def test_the_weeks_answer_in_their_own_words_takes_the_wait_to_the_owner_too(
        agency: Agency) -> None:
    """Break o6. The weekly question is the newer one, and the family
    answers it in a sentence of their own. That goes to the owner as the
    week's answer, and the owner now knows the family is writing: the wait
    is theirs too, with the same words, so nobody is left waiting on a
    family who has moved on to something else."""
    from tests.test_approval_answer import weekly_question, weekly_state

    await kept(agency)
    question = await weekly_question(agency)
    words = "Is hafte Sunita ji ne khana bhi banaya aur papa ko roz ghumane le gayi"
    await agency.says(agency.family, words)

    assert await weekly_state(agency, question) == "words"
    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("with_owner", "other_words")
    [case] = await agency.cases(kind="approval")
    assert words in str(case.notes)
