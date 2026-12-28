"""Spec 014, checks 403 to 417 (408 is with the owner's actions): the family's
answer. A short plain yes confirms her, a short plain no lets her go, and
anything else is no answer: it goes where it goes today, and if that is to a
person the wait goes to the owner too.
"""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from kinshift import approvals, coordinator, gateway, owner, shift_monitor
from kinshift.care_family import Visit, family_move
from kinshift.care_weekly import Weekly
from kinshift.db import Database
from kinshift.llm import ScriptedCareReader
from tests.agency import Agency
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

ASK = "approval_ask"
NOBODY_YET = Visit(uuid4(), "awaiting_family", START)
OPEN = approvals.Asking(uuid4(), uuid4(), "asked", answerable=True)
NOT_LAST = approvals.Asking(uuid4(), uuid4(), "asked", answerable=False)


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await approval_agency(db, tenant)


def asked(name: str = "Spare 0") -> str:
    return said(ASK, caregiver=name, client="Mr Sharma", when=WHEN)


async def nobody_confirmed(agency: Agency) -> None:
    visit = await agency.shift_row()
    assert visit.caregiver_id is None and visit.status != "confirmed"
    assert await agency.events("shift.confirmed") == []
    assert await booking(agency) == 0


async def family_message(agency: Agency) -> int:
    """The id of the newest message the family wrote."""
    return (await agency.one(
        "SELECT max(m.id) AS id FROM messages m JOIN conversations c "
        "ON c.id = m.conversation_id WHERE c.person_id = :p AND m.direction = 'in'",
        p=agency.family)).id


# --- the rule itself, with no database -------------------------------------------------


def made(*words: str, approval=OPEN, weekly=None) -> tuple[str, str]:
    move = family_move(list(words), clients=1, visit=NOBODY_YET, weekly=weekly,
                       approval=approval)
    return move.kind, move.say


@pytest.mark.parametrize("words", ["haan", "Haan ji", "yes", "ok", "theek hai", "हाँ", "जी"])
def test_a_short_plain_yes_to_an_open_question_approves(words: str) -> None:
    assert made(words) == ("approve", "approval_thanks")


@pytest.mark.parametrize("words", ["nahi", "Nahi ji", "no", "ना", "नहीं"])
def test_a_short_plain_no_to_an_open_question_refuses(words: str) -> None:
    assert made(words) == ("refuse", "approval_arranging")


@pytest.mark.parametrize("words", [
    "haan, par woh pichhli baar late aayi thi",            # a yes with a "but"
    "haan theek hai woh aa sakti hai koi dikkat nahi",     # a yes and a no, and long
    "kya?", "Namaste",
])
def test_anything_but_a_short_plain_answer_is_no_answer(words: str) -> None:
    assert made(words)[0] not in ("approve", "refuse")
    # ... and is decided exactly as if no question were open.
    assert made(words) == made(words, approval=None)


def test_check_409_a_yes_and_then_a_no_in_one_batch_are_not_a_plain_answer() -> None:
    assert made("haan", "nahi") == made("haan", "nahi", approval=None)
    assert made("haan", "nahi")[0] == "hand_over"


def test_a_question_that_is_not_the_last_thing_we_said_is_not_answered() -> None:
    assert made("haan", approval=NOT_LAST) == made("haan", approval=None)
    assert made("nahi", approval=NOT_LAST) == made("nahi", approval=None)


def test_what_must_reach_a_person_comes_before_the_answer() -> None:
    """R94: the order of the rules. Each is the only thing in the way."""
    assert made("Haan, papa gir gaye hain aur saans nahi le rahe")[0] == "emergency"
    assert made("Nahi, kal nurse ne papa par chillaya")[0] == "problem"
    assert made("No. I am not happy with the service")[0] == "problem"


def test_check_412_the_weekly_question_and_this_one_are_never_both_the_last() -> None:
    """Straight after the weekly question "theek hai" is the week's answer;
    straight after this question it is this one's."""
    week = Weekly(last=True)
    assert made("theek hai", approval=NOT_LAST, weekly=week) == ("fine", "care_weekly_noted")
    assert made("theek hai", approval=OPEN, weekly=Weekly(last=False)) == (
        "approve", "approval_thanks")


# --- check 403 ---------------------------------------------------------------------------


async def test_check_403_turning_the_rule_off_confirms_nobody_and_the_yes_still_counts(
        agency: Agency) -> None:
    first = await kept(agency)
    await change(agency, family_approval=None)
    await agency.worker().run_until_idle()

    await nobody_confirmed(agency)
    assert [wait.state for wait in await waits(agency)] == ["asked"]

    await agency.says(agency.family, "haan")
    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", first)


# --- check 404: yes ---------------------------------------------------------------------


async def test_check_404_a_yes_confirms_her_as_a_yes_always_did(agency: Agency) -> None:
    first = await kept(agency)
    await agency.says(agency.family, "haan")

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("confirmed", first)
    assert visit.confirmed_at is not None and visit.checked_in_at is None
    assert await booking(agency) == 1
    # The timers of a confirmed visit, for her and for this booking. No
    # reminder: she has just said yes.
    booked = {"shift_id": str(agency.shift), "caregiver_id": str(first), "booking": 1}
    assert [(kind, payload) for kind, payload, _ in await timers(
        agency, "shift_reminder", "shift_confirm_deadline", "shift_no_show", "shift_end")] == [
        ("shift_no_show", booked), ("shift_end", booked)]

    assert (await agency.sent_to(first))[-1] == said(
        "confirmed", name="Spare 0", when=WHEN, client="Mr Sharma", area="Sector 21")
    assert await agency.sent_to(agency.family) == [
        asked(), said("approval_thanks", caregiver="Spare 0", when=WHEN)]
    offers = await agency.offers()
    assert offers[first] == (1, "accepted")
    for other in agency.spare[1:3]:
        assert offers[other] == (1, "withdrawn")
        assert (await agency.sent_to(other))[-1] == said("filled", when=WHEN)

    [wait] = await waits(agency)
    assert wait.state == "approved" and wait.ended_at is not None
    assert wait.answer_message_ids == [await family_message(agency)]
    [step] = await steps(agency, "shift.confirmed")
    assert step["reason"].startswith("The family said yes. Asked because: ")
    assert (step["caregiver_id"], step["by"], step["approval_id"]) == (
        str(first), "family", str(wait.id))
    [answer] = await steps(agency, "approval.answered")
    assert (answer["answer"], answer["message_ids"]) == ("yes", wait.answer_message_ids)
    assert await agency.cases() == []


# --- checks 405 to 407: no --------------------------------------------------------------


async def test_check_405_a_no_lets_her_go_and_the_search_carries_on(agency: Agency) -> None:
    first = await kept(agency)
    await agency.says(agency.family, "Nahi ji")

    visit = await agency.shift_row()
    assert (visit.status, visit.caregiver_id) == ("searching", None)
    assert await booking(agency) == 0
    offers = await agency.offers()
    assert offers[first] == (1, "refused")
    assert [offers[other] for other in agency.spare[1:3]] == [(1, "sent"), (1, "sent")], (
        "the others are still asked")
    # The same search: no second one was started.
    assert len(await agency.events("shift.search_started")) == 1
    assert (await agency.one("SELECT search_round FROM shifts WHERE id = :s",
                             s=agency.shift)).search_round == 1

    # She is told the fixed sentence, and nothing the family wrote.
    to_her = await agency.sent_to(first)
    assert to_her[-1] == said("approval_not_this_time", name="Spare 0", when=WHEN)
    assert not any("Nahi ji" in body for body in to_her)
    assert await agency.sent_to(agency.family) == [
        asked(), said("approval_arranging", when=WHEN)]

    [wait] = await waits(agency)
    assert wait.state == "refused" and wait.ended_at is not None
    assert wait.answer_message_ids == [await family_message(agency)]
    [answer] = await steps(agency, "approval.answered")
    assert (answer["answer"], answer["caregiver_id"]) == ("no", str(first))
    assert await agency.events("shift.confirmed") == []
    assert await agency.cases() == []


async def test_check_406_she_is_not_asked_again_for_that_visit_but_is_for_another(
        agency: Agency) -> None:
    first = await kept(agency)
    await agency.says(agency.family, "nahi")
    await later(agency, 600)            # the second wave of the same search

    offers = await agency.offers()
    assert offers[first] == (1, "refused"), "her one offer for this visit is the refused one"
    assert sorted(wave for wave, _ in offers.values()) == [1, 1, 1, 2, 2, 2, 2, 2]

    # Another client's visit, the same evening an hour later: she is asked.
    client, _ = await another_family(agency)
    other = await open_search(agency, 4, client)
    assert (await agency.offers(other))[first] == (1, "sent")


async def test_check_407_the_owner_sees_why_and_may_still_assign_her(agency: Agency) -> None:
    first = await kept(agency)
    await agency.says(agency.family, "nahi")

    async with agency.db.transaction(agency.tenant) as conn:
        visit = await shift_monitor.look_at_shift(conn, agency.shift)
        listed = {row["id"]: row for row in await shift_monitor.caregivers_for(
            conn, agency.tenant, visit)}
    hers = listed[str(first)]
    assert hers["standing"] == "The agent would not ask them" and hers["can_assign"]
    assert hers["line"] == "The family asked for someone else for this visit"

    async with agency.db.transaction(agency.tenant) as conn:
        await shift_monitor.escalate(conn, agency.tenant, agency.shift, "Handed over by hand")
    [case] = await agency.cases(kind="uncovered_shift")
    await agency.act(owner.assign, case.id, first)
    assert (await agency.shift_row()).caregiver_id == first


# --- checks 409 and 410 -------------------------------------------------------------------


async def test_check_409_a_yes_and_a_no_together_reach_the_owner(agency: Agency) -> None:
    first = await kept(agency)
    await agency.says(agency.family, "haan", "nahi")

    await nobody_confirmed(agency)
    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("with_owner", "other_words")
    [case] = await agency.cases()
    assert case.kind == "approval" and case.person_id == first
    assert case.notes[-1]["messages"] == ["haan", "nahi"]


async def test_check_410_the_same_yes_twice_confirms_once_and_thanks_once(
        agency: Agency) -> None:
    await kept(agency)
    once = str(uuid4())
    for _ in range(2):          # the channel delivers one message twice
        async with agency.db.transaction(agency.tenant) as conn:
            await gateway.receive(conn, gateway.Inbound(
                tenant_id=agency.tenant, person_id=agency.family, channel="sim",
                external_conversation_id=str(agency.family), external_message_id=once,
                body="haan"))
    await agency.deliver()
    await agency.says(agency.family, "haan")     # and then they write it again

    assert len(await agency.events("shift.confirmed")) == 1
    assert await booking(agency) == 1
    thanks = said("approval_thanks", caregiver="Spare 0", when=WHEN)
    assert (await agency.sent_to(agency.family)).count(thanks) == 1
    assert [wait.state for wait in await waits(agency)] == ["approved"]


# --- checks 411 to 413: which words can answer ---------------------------------------------


async def test_check_411_a_yes_written_before_the_question_answers_nothing(
        agency: Agency) -> None:
    """Put in place by hand: the family's message has the lower id, as when
    it was written in the pause before the question was asked."""
    first = await kept(agency)
    await agency.say(agency.family, "haan")
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text(
            "UPDATE messages SET id = (SELECT min(id) - 1 FROM messages) WHERE direction = 'in' "
            "AND conversation_id IN (SELECT id FROM conversations WHERE person_id = :p)"),
            {"p": agency.family})
    await agency.deliver()

    await nobody_confirmed(agency)
    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("with_owner", "other_words"), (
        "their words still reach a person")
    [case] = await agency.cases()
    assert (case.kind, case.person_id, case.notes[-1]["messages"]) == (
        "approval", first, ["haan"])


async def weekly_question(agency: Agency) -> UUID:
    """The weekly question, asked just now: an open row and its message, sent."""
    async with agency.db.transaction(agency.tenant) as conn:
        chat = await gateway.conversation_for(conn, agency.tenant, agency.family)
        message = (await conn.execute(text(
            "INSERT INTO messages (tenant_id, conversation_id, direction, body, status, "
            "occurred_at, sent_at) VALUES (:t, :c, 'out', 'How has the care been this week?', "
            "'sent', tenant_now(:t), tenant_now(:t)) RETURNING id"),
            {"t": agency.tenant, "c": chat})).scalar_one()
        return (await conn.execute(text(
            "INSERT INTO weekly_questions (tenant_id, client_id, family_id, week, state, "
            "due_at, asked_at, message_id) VALUES (:t, :c, :f, 1, 'open', tenant_now(:t), "
            "tenant_now(:t), :m) RETURNING id"),
            {"t": agency.tenant, "c": agency.client, "f": agency.family,
             "m": message})).scalar_one()


async def weekly_state(agency: Agency, question: UUID) -> str:
    return (await agency.one("SELECT state FROM weekly_questions WHERE id = :q",
                             q=question)).state


async def test_check_412_after_the_weekly_question_a_yes_is_the_weeks_answer(
        agency: Agency) -> None:
    await kept(agency)
    question = await weekly_question(agency)        # newer than the approval's question
    await agency.says(agency.family, "theek hai")

    await nobody_confirmed(agency)
    assert [wait.state for wait in await waits(agency)] == ["asked"], "the wait is untouched"
    assert await weekly_state(agency, question) == "fine"
    assert (await agency.sent_to(agency.family))[-1] == said("care_weekly_noted")


async def test_check_412_after_this_question_a_yes_is_not_the_weeks_answer(
        agency: Agency) -> None:
    question = await weekly_question(agency)        # older than the approval's question
    first = await kept(agency)
    await agency.says(agency.family, "theek hai")

    assert (await agency.shift_row()).caregiver_id == first
    assert await weekly_state(agency, question) == "open", "the week's question still stands"


async def test_check_413_a_yes_while_the_question_has_not_gone_answers_nothing(
        agency: Agency) -> None:
    await kept(agency)
    [wait] = await waits(agency)
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE messages SET status = 'queued', sent_at = NULL "
                                "WHERE id = :m"), {"m": wait.question_message_id})
    await agency.says(agency.family, "haan")

    await nobody_confirmed(agency)
    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("with_owner", "other_words")


# --- checks 414 to 416: other words -----------------------------------------------------


async def test_check_414_a_yes_with_a_but_reaches_the_owner_whole(agency: Agency) -> None:
    first = await kept(agency)
    words = "haan, par woh pichhli baar late aayi thi"
    await agency.says(agency.family, words)

    await nobody_confirmed(agency)
    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("with_owner", "other_words")
    [case] = await agency.cases(kind="approval")
    assert (case.shift_id, case.person_id) == (agency.shift, first)
    assert case.reason == approvals.TO_OWNER["other_words"] and wait.case_id == case.id
    assert case.notes[-1]["messages"] == [words] and case.notes[-1]["by"] == str(agency.family)
    # "Late" is a complaint, so it also goes where a complaint goes today.
    assert (await agency.sent_to(agency.family))[-1] == said("care_family_told")
    # She is told who will confirm, and none of the family's words.
    to_her = await agency.sent_to(first)
    assert to_her[-1] == said("approval_lapsed", name="Spare 0", when=WHEN)
    assert not any("late" in body for body in to_her)
    [step] = await steps(agency, "approval.to_owner")
    assert step["why"] == "other_words" and step["case_id"] == str(case.id)
    # The timer of a wait that is the owner's already does nothing more.
    await later(agency, 15 * 60)
    assert await agency.events("approval.lapsed") == []
    assert len(await agency.cases(kind="approval")) == 1
    assert (await agency.sent_to(first))[-1] == to_her[-1]


async def test_words_that_are_only_for_a_person_open_one_case_not_two(agency: Agency) -> None:
    """Nothing in them is a problem or a question code can answer: the wait's
    own case carries them, and no chat case is opened beside it."""
    await kept(agency)
    words = "haan par subah thoda jaldi bhej dijiye"
    await agency.says(agency.family, words)

    await nobody_confirmed(agency)
    [case] = await agency.cases()
    assert case.kind == "approval" and case.notes[-1]["messages"] == [words]
    assert (await agency.sent_to(agency.family))[-1] == said("care_family_other")
    [told] = await steps(agency, "owner.notified")
    assert told["messages"] == [words]


@pytest.mark.parametrize("words,kind,sentence", [
    ("Papa gir gaye hain aur saans nahi le rahe", "emergency", "desk_emergency"),
    ("Kal nurse ne papa par chillaya", "problem", "care_family_told"),
])
async def test_check_415_an_emergency_or_a_problem_goes_where_it_goes_today_and_so_does_the_wait(
        agency: Agency, words: str, kind: str, sentence: str) -> None:
    await kept(agency)
    await agency.says(agency.family, words)

    await nobody_confirmed(agency)
    assert (await agency.sent_to(agency.family))[-1] == said(sentence)
    # Where it goes today: no visit of theirs has started, so a chat case.
    by_kind = {case.kind: case for case in await agency.cases()}
    assert set(by_kind) == {"chat", "approval"}
    assert by_kind["chat"].notes[-1]["messages"] == [words]
    assert by_kind["approval"].notes[-1]["messages"] == [words]
    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("with_owner", "other_words")


async def test_check_416_a_roster_question_is_answered_and_the_wait_stays(
        agency: Agency) -> None:
    await kept(agency)
    await agency.says(agency.family, "kaun aa rahi hai?")

    assert (await agency.sent_to(agency.family))[-1] == said("care_who_arranging", when=WHEN)
    assert [wait.state for wait in await waits(agency)] == ["asked"]
    assert await agency.cases() == []
    await nobody_confirmed(agency)


async def test_check_416_a_thank_you_leaves_the_wait_as_it_is(agency: Agency) -> None:
    await kept(agency)
    await agency.says(agency.family, "dhanyavaad")

    assert await agency.sent_to(agency.family) == [asked()], "nothing is sent for a thank-you"
    assert [wait.state for wait in await waits(agency)] == ["asked"]
    assert await agency.cases() == []


# --- check 417: no model is asked about an answer ------------------------------------------


def never(*_) -> str:
    raise AssertionError("a model was asked about a plain answer to the question")


@pytest.mark.parametrize("words,state", [("haan", "approved"), ("Nahi ji", "refused")])
async def test_check_417_a_plain_answer_is_never_given_to_a_model(
        agency: Agency, words: str, state: str) -> None:
    await kept(agency)
    agency.care = ScriptedCareReader(family=never)
    await agency.says(agency.family, words)

    assert agency.care.calls == []
    assert [wait.state for wait in await waits(agency)] == [state]


async def test_check_417_a_longer_reply_is_read_by_the_model_as_today(agency: Agency) -> None:
    await kept(agency)
    agency.care = ScriptedCareReader(family='{"about": "complaint"}')
    # Nothing a list catches, so a model is asked, as it is today.
    words = "haan par subah thoda jaldi bhej dijiye"
    await agency.says(agency.family, words)

    assert agency.care.calls == [("family", [words], False)]
    # What the model called a complaint is one, as today, and the wait goes
    # to the owner with it.
    assert (await agency.sent_to(agency.family))[-1] == said("care_family_told")
    [wait] = await waits(agency)
    assert (wait.state, wait.why) == ("with_owner", "other_words")
    await nobody_confirmed(agency)


def test_the_reading_of_an_answer_is_the_reports_own() -> None:
    """R93: "plain" is what it is for a caregiver's report, and nothing else."""
    assert coordinator.read_answer("haan") == coordinator.YES
    assert coordinator.read_answer("haan par kal nahi") not in (coordinator.YES, coordinator.NO)
