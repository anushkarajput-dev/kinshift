"""Spec 014, section 3.11 and checks 445 to 447: the simulated family and
owner, and the four rules checked after every run.

Each of I37 to I40 is given a case in which it is the only one of the four
that speaks, and where "which one" could go wrong a second visit, caregiver
or wait that is in order. Where it can be, the broken state is made by the
product's own code with one guard taken away, so the names a rule reads are
the ones the product writes.
"""

from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import (
    approvals,
    care_family,
    events,
    owner,
    shift_monitor,
    sim,
    sim_approvals,
    simulator,
)
from kinshift.db import Database
from kinshift.llm import ScriptedCareReader
from kinshift.locks import lock_person
from kinshift.simulator import run_scenario
from kinshift.templates import render
from tests.agency import CANCEL, YES, Agency
from tests.approval import (
    WHEN,
    approval_agency,
    change,
    kept,
    later,
    open_search,
    said,
    timers,
    waits,
)
from tests.care import settings

FOUR = ("I37", "I38", "I39", "I40")
MINUTE = 60


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await approval_agency(db, tenant)


@pytest.fixture
async def pooled(database_urls):
    database = Database(database_urls["app"])
    yield database
    await database.dispose()


async def broken(agency: Agency, rules: tuple[str, ...] = FOUR) -> list[str]:
    async with agency.db.transaction(agency.tenant) as conn:
        return [found for found in await simulator.check(conn, agency.tenant)
                if found.startswith(rules)]


async def keys(agency: Agency) -> tuple[str, str]:
    """The family's phone and the visit's key: what the dice are keyed on."""
    async with agency.db.transaction(agency.tenant) as conn:
        return (await sim.person_key(conn, agency.family),
                await sim.shift_key(conn, agency.shift))


async def simulated(agency: Agency, habit: str | None, **more) -> int:
    """Turn the simulated family on, with a seed that gives this family this
    habit for this visit's first question. Returns the seed."""
    who, which = await keys(agency)
    # ... and by which no caregiver here backs out of the visit while it is
    # kept, or a test of the family's habit would end as their withdrawal
    # (it did, the day that habit was added: `tests/test_approval_found.py`).
    async with agency.db.transaction(agency.tenant) as conn:
        spares = [await sim.person_key(conn, person) for person in agency.spare]
    seed = next(n for n in range(2000)
                if sim_approvals.habit({"sim_seed": n}, who, which, 1) == habit
                and not any(sim_approvals.backs_out({"sim_seed": n}, spare, which)
                            for spare in spares))
    await settings(agency.db, agency.tenant, sim_seed=seed, sim_approval_families=True, **more)
    return seed


# --- check 446: the habit -------------------------------------------------------------------


def test_check_446_the_same_seed_gives_the_same_family_the_same_habit() -> None:
    phones = [f"+91900000{n:04d}" for n in range(400)]
    first = [sim_approvals.habit({"sim_seed": 7}, phone, "Mr Rao@20260105-1430", 1)
             for phone in phones]
    again = [sim_approvals.habit({"sim_seed": 7}, phone, "Mr Rao@20260105-1430", 1)
             for phone in phones]
    other = [sim_approvals.habit({"sim_seed": 8}, phone, "Mr Rao@20260105-1430", 1)
             for phone in phones]

    assert first == again and first != other
    # Most say yes, some say no, some never answer, a few write something else.
    count = {habit: first.count(habit) for habit in ("yes", "no", "words", None)}
    assert count["yes"] > count[None] > count["words"] > 0
    assert count["yes"] > count["no"] > count["words"]
    # A second question about the same visit has dice of its own.
    assert first != [sim_approvals.habit({"sim_seed": 7}, phone, "Mr Rao@20260105-1430", 2)
                     for phone in phones]


async def test_check_446_the_habit_is_keyed_on_the_phone_and_the_visit_never_an_id(
        agency: Agency) -> None:
    seed = await simulated(agency, "no")
    who, which = await keys(agency)
    await kept(agency)

    [(_, payload, due_in)] = await timers(agency, "sim_approval")
    assert payload == {"person_id": str(agency.family), "shift_id": str(agency.shift),
                       "says": "no", "nth": 1}
    # What it says and when come from the seed, the phone and the visit's
    # client and start. No id is in any of the three.
    assert str(agency.family) not in who + which and str(agency.shift) not in who + which
    assert sim_approvals.habit({"sim_seed": seed}, who, which, 1) == "no"
    wait = sim_approvals.delay({"sim_seed": seed}, who, which, 1)
    assert due_in == pytest.approx(wait, abs=1), "counted from the question"
    assert wait % MINUTE == 0 and MINUTE <= wait <= 20 * MINUTE, (
        "whole minutes, so that answers and timers land at the same moment")


@pytest.mark.parametrize("language", ["hinglish", "english", "hindi"])
def test_what_a_simulated_family_says_is_read_as_it_is_meant(language: str) -> None:
    """Their words are read by the same code as anyone's. A sentence here
    that read as something else would make every count a lie."""
    asking = approvals.Asking(UUID(int=1), UUID(int=2), "asked", answerable=True)
    for meant, answer in (("yes", "yes"), ("no", "no"), ("words", None)):
        body = sim_approvals.SAYS[meant][language]
        assert care_family.answer_to([body], asking) == answer, body
    words = care_family.family_move([sim_approvals.SAYS["words"][language]], clients=1,
                                    visit=None, approval=asking)
    assert words.kind == "hand_over", "words for a person: no list catches them"


@pytest.mark.parametrize("habit,ends,why", [
    ("yes", "approved", None), ("no", "refused", None), ("words", "with_owner", "other_words"),
    (None, "with_owner", "lapsed")])
async def test_a_simulated_family_answers_as_its_habit_says(agency: Agency, habit, ends,
                                                            why) -> None:
    # Fifteen minutes would cut a late answer off; give this one the hour.
    await change(agency, family_approval=60)
    await simulated(agency, habit)
    await kept(agency)
    assert len(await timers(agency, "sim_approval")) == (habit is not None)

    await later(agency, 20 * MINUTE)
    await later(agency, 10)                       # the pause for follow-ups, then it is read
    if habit is None:
        assert [wait.state for wait in await waits(agency)] == ["asked"]
        await later(agency, 40 * MINUTE)

    [wait] = await waits(agency)
    assert (wait.state, wait.why) == (ends, why)
    if habit is not None:
        [message] = await agency.all(
            "SELECT m.body, m.sim FROM messages m JOIN conversations c "
            "ON c.id = m.conversation_id WHERE c.person_id = :p AND m.direction = 'in'",
            p=agency.family)
        assert message.body == sim_approvals.SAYS[habit]["hinglish"]
        assert message.sim == {"kind": "approval", "says": habit,
                               "shift_id": str(agency.shift)}


async def test_with_no_simulated_family_nobody_answers(agency: Agency) -> None:
    """A sandbox's visitor plays the family, and a real agency has real ones."""
    await settings(agency.db, agency.tenant, sim_seed=3, simulate_replies=True)
    await kept(agency)
    assert await timers(agency, "sim_approval") == []


# --- check 447 -------------------------------------------------------------------------


@pytest.mark.parametrize("habit", ["yes", "words"])
async def test_check_447_a_simulated_familys_answer_costs_no_model_call(agency: Agency,
                                                                         habit: str) -> None:
    """Key or no key: with a care model set that would read a typed message,
    what a simulated family sends is read by code alone."""
    agency.care = ScriptedCareReader(family='{"about": "other"}')
    await change(agency, family_approval=60)
    await simulated(agency, habit)
    await kept(agency)

    async def counted() -> tuple[int, int]:
        # The test agency's reader of caregivers counts as a model, so the
        # two caregivers' typed messages have been counted already.
        return ((await agency.one("SELECT model_calls FROM tenants WHERE id = :t",
                                  t=agency.tenant)).model_calls,
                len(await agency.all("SELECT 1 FROM model_calls")))

    before = await counted()
    await later(agency, 20 * MINUTE)
    await later(agency, 10)

    [wait] = await waits(agency)
    assert (wait.state, wait.why) == (("approved", None) if habit == "yes"
                                      else ("with_owner", "other_words"))
    assert agency.care.calls == []
    assert await counted() == before


# --- the simulated owner ------------------------------------------------------------------


@pytest.mark.parametrize("does,ends", [("confirm", "confirmed"), ("let-go", "let_go"),
                                       (None, "with_owner")])
async def test_the_simulated_owner_acts_on_an_approval_case(agency: Agency, does,
                                                            ends: str) -> None:
    async with agency.db.transaction(agency.tenant) as conn:
        key = ":".join(("approval", await sim.shift_key(conn, agency.shift),
                        await sim.person_key(conn, agency.spare[0]), "1"))

    def first_press(seed: int) -> str | None:
        pick = sim.roll(seed, key, "owner")
        return "confirm" if pick < 0.40 else "let-go" if pick < 0.70 else None

    seed = next(n for n in range(500) if first_press(n) == does)
    await settings(agency.db, agency.tenant, sim_seed=seed, sim_owner=True)
    await kept(agency)
    await later(agency, 15 * MINUTE)                     # the family's time is up
    presses = [payload["do"] for _, payload, _ in await timers(agency, "sim_owner")]
    assert (presses[0] if presses else None) == does
    assert set(presses) <= {"confirm", "let-go"}, "an approval case is not a chat"

    await later(agency, 31 * MINUTE)
    [wait] = await waits(agency)
    assert wait.state == ends
    assert await broken(agency) == []


# --- check 445: a clean day, then each rule alone ---------------------------------------------


async def a_day(agency: Agency) -> UUID:
    """Two visits, in order: the first kept, asked and approved; the second
    kept, refused, and then taken by the next in line."""
    await kept(agency)
    await agency.says(agency.family, "haan")
    second = await open_search(agency, 30)
    return second


async def test_check_445_every_way_a_wait_ends_breaks_no_rule(agency: Agency) -> None:
    first = await kept(agency)
    await agency.says(agency.spare[1], YES)                # in line
    await agency.says(agency.family, "nahi")               # refused; the line is looked at
    assert [wait.state for wait in await waits(agency)] == ["refused", "asked"]
    await later(agency, 15 * MINUTE)                       # lapses
    [case] = await agency.cases(kind="approval")
    await agency.act(owner.let_go, case.id)                # let go
    assert await broken(agency) == []

    await agency.says(agency.spare[2], YES)                # a third, kept
    await agency.says(agency.spare[2], CANCEL)             # ... who backs out
    assert [wait.state for wait in await waits(agency)] == [
        "refused", "let_go", "withdrawn"]
    assert first is not None and await broken(agency) == []


async def test_check_445_i37_a_yes_written_before_the_question_confirms_nobody(
        agency: Agency) -> None:
    """The guard taken away: "words written before a question never answer
    it". The family's old "haan" is handed to the code that confirms."""
    await agency.says(agency.family, "haan")               # about nothing: no question yet
    [old] = await agency.all(
        "SELECT m.id FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        "WHERE c.person_id = :p AND m.direction = 'in'", p=agency.family)
    await kept(agency)
    assert await broken(agency) == []
    [wait] = await waits(agency)

    async with agency.db.transaction(agency.tenant) as conn:
        await lock_person(conn, agency.family)
        shift = await shift_monitor.lock_shift(conn, agency.shift)

        async def say(sentence: str, reason: str, **blanks) -> None:
            await approvals.gateway.notify(conn, agency.tenant, agency.family,
                                           render(sentence, "hinglish", **{
                                               k: v for k, v in blanks.items()
                                               if k != "shift_id"}),
                                           reason=reason, shift_id=agency.shift)

        await approvals.approved(conn, agency.tenant, shift,
                                 approvals.Asking(wait.id, agency.shift, "asked", True),
                                 [old.id], say)

    found = await broken(agency)
    assert len(found) == 1 and found[0].startswith("I37") and "after the question" in found[0]


@pytest.mark.parametrize("why,says", [
    (None, "neither asked nor"), ("quiet_hours", "was not night"),
    ("too_soon", "was time"), ("no_family", "has a family"), ("no_show", "nobody had failed"),
    ("a_feeling", "no reason the product has")])
async def test_check_445_i37_a_confirmation_at_a_yes_under_rules_that_ask(
        agency: Agency, why: str | None, says: str) -> None:
    """The guard taken away: `approvals.at_a_yes`. With the rule on, a yes is
    confirmed at once, with no reason or with one that is not true."""
    await agency.says(agency.meena, CANCEL)
    [offer] = await agency.all("SELECT id, reason FROM offers WHERE shift_id = :s "
                               "AND caregiver_id = :p", s=agency.shift, p=agency.spare[0])
    # A second visit, kept and approved as it should be, is not what is found.
    other = await open_search(agency, 30)
    assert other is not None

    async with agency.db.transaction(agency.tenant) as conn:
        await lock_person(conn, agency.spare[0])
        shift = await shift_monitor.lock_shift(conn, agency.shift)

        async def tell(sentence: str, reason: str, **blanks: str) -> None:
            await approvals.gateway.notify(conn, agency.tenant, agency.spare[0],
                                           render(sentence, "hinglish", **blanks), reason=reason)

        step = approvals.Step("confirm", why)
        if why == "a_feeling":
            approvals.NOT_ASKED["a_feeling"] = "By hand"
        try:
            await shift_monitor.confirm_yes(conn, agency.tenant, shift, offer.id,
                                            agency.spare[0], offer.reason, step, tell)
        finally:
            approvals.NOT_ASKED.pop("a_feeling", None)

    found = await broken(agency)
    assert len(found) == 1 and found[0].startswith("I37") and says in found[0], found


async def test_i37_goes_by_the_rules_each_confirmation_names(agency: Agency) -> None:
    """Off, then on, then off again: a yes confirmed at once under the first
    and the third is in order whatever the rule is now."""
    await change(agency, family_approval=None)
    await agency.says(agency.meena, CANCEL)
    await agency.says(agency.spare[0], YES)
    assert (await agency.shift_row()).status == "confirmed"
    await change(agency, family_approval=30)
    assert await broken(agency) == []


async def test_check_445_i38_someone_the_family_said_no_to_is_asked_again(
        agency: Agency) -> None:
    first = await kept(agency)
    await agency.says(agency.family, "nahi")
    assert await broken(agency) == []

    # By hand: the step a wave writes for an offer, for her and this visit.
    async with agency.db.transaction(agency.tenant) as conn:
        await events.record(
            conn, agency.tenant, "offer.sent", subject_type="offer",
            subject_id=str(UUID(int=5)), reason="Wave 2: by hand",
            data={"shift_id": str(agency.shift), "caregiver_id": str(first), "wave": 2})

    found = await broken(agency)
    assert len(found) == 1 and found[0].startswith("I38") and "asked" in found[0]


async def test_check_445_i38_someone_the_family_said_no_to_is_confirmed_by_the_agent(
        agency: Agency) -> None:
    """The guard taken away: who a search will not ask. With the rule off
    again she is offered the visit by hand and her yes confirms her."""
    first = await kept(agency)
    await agency.says(agency.family, "nahi")
    await change(agency, family_approval=None)
    async with agency.db.transaction(agency.tenant) as conn:
        # A search asks nobody twice, so by hand it is a search of its own.
        await conn.execute(text("UPDATE shifts SET search_round = search_round + 1 "
                                "WHERE id = :s"), {"s": agency.shift})
        offer = (await conn.execute(text(
            "INSERT INTO offers (tenant_id, shift_id, caregiver_id, wave, round, score, "
            "reason, created_at) SELECT :t, id, :p, 9, search_round, 0, 'by hand', "
            "tenant_now(:t) FROM shifts WHERE id = :s RETURNING id"),
            {"t": agency.tenant, "s": agency.shift, "p": first})).scalar_one()
        await lock_person(conn, first)
        shift = await shift_monitor.lock_shift(conn, agency.shift)

        async def tell(sentence: str, reason: str, **blanks: str) -> None:
            await approvals.gateway.notify(conn, agency.tenant, first,
                                           render(sentence, "hinglish", **blanks), reason=reason)

        await shift_monitor.confirm_yes(conn, agency.tenant, shift, offer, first, "by hand",
                                        approvals.Step("confirm", None), tell)

    found = await broken(agency)
    assert len(found) == 1 and found[0].startswith("I38") and "confirmed" in found[0], found


async def test_i38_the_owner_may_still_choose_her(agency: Agency) -> None:
    """A no is the family's word to the agent. The owner overrules it by
    hand, and that is not the agent confirming her."""
    first = await kept(agency)
    await agency.says(agency.family, "nahi")
    for _ in range(6):                                   # every wave, then the deadline
        await later(agency, 600)
    [case] = await agency.cases(kind="uncovered_shift")
    await agency.act(owner.assign, case.id, first)

    assert (await agency.shift_row()).caregiver_id == first
    assert await broken(agency) == []


async def test_check_445_i39_a_wait_that_ended_twice(agency: Agency) -> None:
    """The guard taken away: "the wait still stands". The owner lets her go,
    and the family's no is acted on all the same."""
    await kept(agency)
    await later(agency, 15 * MINUTE)
    [case] = await agency.cases(kind="approval")
    await agency.act(owner.let_go, case.id)
    [wait] = await waits(agency)
    assert await broken(agency) == []

    async with agency.db.transaction(agency.tenant) as conn:
        await lock_person(conn, agency.family)
        shift = await shift_monitor.lock_shift(conn, agency.shift)

        async def say(sentence: str, reason: str, **blanks) -> None:
            return None

        await approvals.refused(conn, agency.tenant, shift,
                                approvals.Asking(wait.id, agency.shift, "with_owner", True),
                                [], say)

    found = await broken(agency)
    assert found and all(rule.startswith("I39") for rule in found), found
    assert any("ended" in rule for rule in found)


async def test_check_445_i39_a_visit_kept_again_while_it_is_kept(agency: Agency) -> None:
    """The database refuses a second unsettled wait, so this state is only
    ever a step: by hand, the step that keeping a visit writes."""
    await kept(agency)
    assert await broken(agency) == []
    async with agency.db.transaction(agency.tenant) as conn:
        await events.record(
            conn, agency.tenant, "shift.awaiting_family", subject_type="shift",
            subject_id=str(agency.shift), reason="By hand",
            data={"caregiver_id": str(agency.spare[1]), "offer_id": str(UUID(int=6)),
                  "approval_id": str(UUID(int=7)), "asked": True})

    found = await broken(agency)
    assert found and all(rule.startswith("I39") for rule in found), found
    assert any("two at once" in rule for rule in found)


async def test_check_445_i39_an_unsettled_wait_whose_visit_is_not_waiting(
        agency: Agency) -> None:
    await kept(agency)
    other = await open_search(agency, 30)                # a second visit, searching, in order
    await agency.all("UPDATE shifts SET status = 'searching' WHERE id = :s RETURNING id",
                     s=agency.shift)

    found = await broken(agency)
    assert len(found) == 1 and found[0].startswith("I39") and "not waiting" in found[0]
    assert str(other) not in found[0]


async def test_check_445_i40_a_wait_whose_time_ran_out_with_no_case(agency: Agency) -> None:
    """The guard taken away: the timer. It is deleted, and time passes."""
    await kept(agency)
    await agency.all("DELETE FROM jobs WHERE tenant_id = :t AND kind = 'approval_due' "
                     "RETURNING id", t=agency.tenant)
    await later(agency, 14 * MINUTE)
    assert await broken(agency) == [], "inside its time a wait needs no case"

    await later(agency, 2 * MINUTE)
    found = await broken(agency)
    assert len(found) == 1 and found[0].startswith("I40") and "ran out" in found[0]


async def test_check_445_i40_a_wait_that_is_the_owners_with_no_open_case(
        agency: Agency) -> None:
    await kept(agency)
    await later(agency, 15 * MINUTE)
    assert await broken(agency) == []
    await agency.all("UPDATE cases SET status = 'closed', closed_at = now(), outcome = 'By hand' "
                     "WHERE kind = 'approval' RETURNING id")

    found = await broken(agency)
    assert len(found) == 1 and found[0].startswith("I40") and "no open case" in found[0]


async def test_check_445_i40_the_caregiver_was_not_told_how_it_ended(agency: Agency) -> None:
    first = await kept(agency)
    await agency.says(agency.family, "nahi")
    assert await broken(agency) == []
    told = said("approval_not_this_time", name="Spare 0", when=WHEN)
    assert told in await agency.sent_to(first)
    # By hand: the sentence that told her becomes some other sentence.
    await agency.all("UPDATE messages SET body = 'Namaste' WHERE body = :b RETURNING id", b=told)

    found = await broken(agency)
    assert len(found) == 1 and found[0].startswith("I40") and "was not told" in found[0]


async def test_check_445_i40_someone_in_line_was_not_told_how_it_ended(agency: Agency) -> None:
    await kept(agency)
    second = agency.spare[1]
    await agency.says(second, YES)                       # in line
    await agency.says(agency.family, "haan")             # filled by the first
    assert await broken(agency) == []
    filled = said("filled", when=WHEN)
    assert filled in await agency.sent_to(second)
    await agency.all(
        "UPDATE messages m SET body = 'Namaste' FROM conversations c "
        "WHERE c.id = m.conversation_id AND c.person_id = :p AND m.body = :b RETURNING m.id",
        p=second, b=filled)

    found = await broken(agency)
    assert len(found) == 1 and found[0].startswith("I40") and "in line" in found[0]


# --- whole days ----------------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(60, 66))
async def test_a_seeded_day_with_the_rule_on_breaks_no_rule(pooled: Database,
                                                            seed: int) -> None:
    outcome = await run_scenario(pooled, seed=seed, owner=True, workers=3, approval=True)
    assert outcome.violations == [], f"seed {seed}"


async def test_days_with_the_rule_on_really_ask_families(pooled: Database) -> None:
    """A measure that has only ever been nought has not been tested."""
    days = [await run_scenario(pooled, seed=seed, owner=True, approval=True)
            for seed in range(60, 66)]
    ended: dict[str, int] = {}
    for day in days:
        for how, count in day.waits_ended.items():
            ended[how] = ended.get(how, 0) + count
    assert sum(day.waits_asked for day in days) > 0
    assert ended.get("approved", 0) > 0 and ended.get("refused", 0) > 0
    assert sum(sum(day.families_not_asked.values()) for day in days) > 0
    assert all(day.violations == [] for day in days)


async def test_a_day_with_the_rule_off_asks_nobody(pooled: Database) -> None:
    outcome = await run_scenario(pooled, seed=60, owner=True)
    assert (outcome.waits, outcome.waits_asked, outcome.in_line) == (0, 0, 0)
    assert outcome.waits_ended == {} and outcome.families_not_asked == {}
