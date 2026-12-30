"""Spec 016, section 3.3: how long a person waits for a reply, in real time.

Checks 506 to 514. A reply names the message it answers (`messages.answers`,
set for a whole transaction by `gateway.answering`), the send job stamps the
real time it went (`messages.went_at`), and the first reply to a message
leaves one row in `reply_times`, a table with no text and no ids in it.

`reply_times` belongs to no agency, so a test cannot ask for "its" rows. It
counts the rows before and reads the ones after.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from kinshift import gateway, handlers, jobs, owner, reply_times, tenants
from kinshift.db import Database
from kinshift.llm import ScriptedReader
from kinshift.worker import Worker
from tests import care
from tests.agency import CANCEL, YES, Agency, build_agency
from tests.desk import build_desk, new_family
from tests.recruit import build_recruiter, new_applicant

START = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
COLUMNS = {"id", "at", "who", "channel", "worded", "model", "milliseconds"}


# --- which message a reply answers (checks 506 to 508) -----------------------


async def _chat(agency: Agency, person: UUID) -> list:
    return await agency.all(
        "SELECT m.id, m.direction, m.answers FROM messages m "
        "JOIN conversations c ON c.id = m.conversation_id "
        "WHERE c.person_id = :p ORDER BY m.id", p=person)


async def _answered(agency: Agency, person: UUID) -> None:
    """Everything sent to this person since their newest message names it."""
    chat = await _chat(agency, person)
    newest = max(row.id for row in chat if row.direction == "in")
    replies = [row for row in chat if row.direction == "out" and row.id > newest]
    assert replies, "they were answered"
    assert [row.answers for row in replies] == [newest] * len(replies)
    assert all(row.answers is None for row in chat if row.direction == "in")
    # Read with the agency set, so a message of another agency's cannot be found.
    strays = await agency.one(
        "SELECT count(*) AS n FROM messages m WHERE m.answers IS NOT NULL AND NOT EXISTS ("
        "SELECT 1 FROM messages i WHERE i.id = m.answers AND i.direction = 'in')")
    assert strays.n == 0


async def test_a_caregivers_reply_names_the_newest_message_of_the_batch(
        db: Database, tenant: UUID) -> None:
    agency = await build_agency(db, tenant, START)
    await agency.says(agency.spare[0], "Namaste", "koi kaam hai kya")
    await _answered(agency, agency.spare[0])
    first, second, *_ = await _chat(agency, agency.spare[0])
    assert (first.direction, second.direction) == ("in", "in")


async def test_a_new_familys_reply_names_their_message(db: Database, tenant: UUID) -> None:
    agency = await build_desk(db, tenant)
    family = await new_family(agency)
    await agency.says(family, "Namaste")
    await _answered(agency, family)


async def test_an_applicants_reply_names_their_message(db: Database, tenant: UUID) -> None:
    agency = await build_recruiter(db, tenant)
    applicant = await new_applicant(agency)
    await agency.says(applicant, "Namaste")
    await _answered(agency, applicant)


async def test_a_report_answers_reply_names_it(db: Database, tenant: UUID) -> None:
    agency = await care.care_agency(db, tenant)
    await care.visit(agency)
    await agency.says(agency.meena, "haan sab theek tha")
    await _answered(agency, agency.meena)


async def test_a_clients_familys_reply_names_their_message(db: Database, tenant: UUID) -> None:
    agency = await care.care_agency(db, tenant)
    await agency.says(agency.family, "kal kaun aa rahi hai?")
    await _answered(agency, agency.family)


async def test_what_a_timer_sends_answers_nothing(db: Database, tenant: UUID) -> None:
    """Check 507: a reminder is nobody's reply."""
    agency = await care.care_agency(db, tenant)
    await care.at(agency, 1)
    chat = await _chat(agency, agency.meena)
    assert [row.direction for row in chat] == ["out"], "the reminder, and nothing said yet"
    assert chat[0].answers is None


async def test_an_offer_from_a_later_wave_answers_nothing(db: Database, tenant: UUID) -> None:
    """Check 507: the first wave is made while the cancellation is being
    saved and is caused by it; a wave a timer sends is caused by no message."""
    agency = await build_agency(db, tenant, START)
    await agency.says(agency.meena, CANCEL)
    cancelled = max(row.id for row in await _chat(agency, agency.meena)
                    if row.direction == "in")
    await agency.advance(11 * 60)
    await agency.worker().run_until_idle()
    waves = await agency.all(
        "SELECT o.wave, m.answers FROM offers o JOIN messages m ON m.id = o.message_id "
        "ORDER BY o.wave, o.id")
    assert {wave.wave for wave in waves} >= {1, 2}
    assert {wave.answers for wave in waves if wave.wave == 1} == {cancelled}
    assert {wave.answers for wave in waves if wave.wave > 1} == {None}


async def test_what_a_yes_makes_us_tell_others_carries_its_id_and_is_no_reply(
        db: Database, tenant: UUID) -> None:
    """Check 508: the family is told because of the caregiver's yes."""
    agency = await build_agency(db, tenant, START)
    await agency.says(agency.meena, CANCEL)
    await agency.says(agency.spare[0], YES)
    yes = max(row.id for row in await _chat(agency, agency.spare[0]) if row.direction == "in")
    told = [row for row in await _chat(agency, agency.family) if row.answers == yes]
    assert told, "the family was told, and the message says what caused it"
    assert all(row.direction == "out" for row in told)


# --- one row for a reply (checks 509 to 513) ---------------------------------


@pytest.fixture
async def running(db: Database) -> AsyncIterator[UUID]:
    """An agency whose clock runs by itself, sixty times fast, as a sandbox's
    does. Nothing waits for follow-ups, so a message is read at once."""
    async with db.transaction() as conn:
        tenant_id = await tenants.create(
            conn, name="Timed agency", kind="test", clock_mode="scaled", clock_scale=60.0,
            settings={"debounce_seconds": 0})
    yield tenant_id
    async with db.transaction() as conn:
        await tenants.delete(conn, tenant_id)


def _worker(db: Database, tenant: UUID, *, model: bool = False) -> Worker:
    plain, staged, on_failure = handlers.build(ScriptedReader([]), reads_with_model=model)
    return Worker(db, plain, staged=staged, on_failure=on_failure, only_tenant=tenant)


async def _person(db: Database, tenant: UUID, role: str = "caregiver") -> UUID:
    async with db.transaction(tenant) as conn:
        return (await conn.execute(
            text("INSERT INTO people (tenant_id, role, name) VALUES (:t, :role, 'Sunita') "
                 "RETURNING id"), {"t": tenant, "role": role})).scalar_one()


async def _say(db: Database, tenant: UUID, person: UUID, body: str = "Namaste",
               channel: str = "sim") -> int:
    async with db.transaction(tenant) as conn:
        return await gateway.receive(conn, gateway.Inbound(
            tenant_id=tenant, person_id=person, channel=channel,
            external_conversation_id=str(person), external_message_id=str(uuid4()), body=body))


async def _times(db: Database) -> list:
    async with db.transaction() as conn:
        return (await conn.execute(text(
            "SELECT who, channel, worded, model, milliseconds FROM reply_times "
            "ORDER BY id"))).all()


async def _queue(db: Database, tenant: UUID, person: UUID, answers: int | None,
                 **more) -> int:
    """A message put in the outbox by hand, naming what it answers."""
    async with db.transaction(tenant) as conn:
        if answers is not None:
            await gateway.answering(conn, answers)
        return await gateway.notify(conn, tenant, person, "Ek minute.", reason="By hand",
                                    **more)


async def test_the_first_reply_to_a_message_leaves_one_row(db: Database, running: UUID) -> None:
    person = await _person(db, running)
    before = await _times(db)
    await _say(db, running, person)
    await _worker(db, running).run_until_idle()
    [row] = (await _times(db))[len(before):]
    assert (row.who, row.channel, row.worded, row.model) == ("caregiver", "sim", False, False)
    assert 0 <= row.milliseconds < 60_000


async def test_the_row_says_whether_the_app_reads_with_a_model(
        db: Database, running: UUID) -> None:
    person = await _person(db, running)
    before = await _times(db)
    await _say(db, running, person)
    await _worker(db, running, model=True).run_until_idle()
    [row] = (await _times(db))[len(before):]
    assert row.model is True


async def test_a_second_reply_to_the_same_message_leaves_no_second_row(
        db: Database, running: UUID) -> None:
    """Check 509: the person stopped waiting at the first."""
    person = await _person(db, running)
    before = await _times(db)
    said = await _say(db, running, person)
    await _worker(db, running).run_until_idle()
    await _queue(db, running, person, said)
    await _worker(db, running).run_until_idle()
    assert len(await _times(db)) == len(before) + 1
    async with db.transaction(running) as conn:
        went = (await conn.execute(text(
            "SELECT count(*) FROM messages WHERE answers = :m AND went_at IS NOT NULL"),
            {"m": said})).scalar_one()
    assert went == 2, "both went; only the first was timed"


async def test_the_same_send_job_twice_leaves_one_row(db: Database, running: UUID) -> None:
    person = await _person(db, running)
    before = await _times(db)
    said = await _say(db, running, person)
    await _worker(db, running).run_until_idle()
    async with db.transaction(running) as conn:
        reply = (await conn.execute(text(
            "SELECT id FROM messages WHERE answers = :m"), {"m": said})).scalar_one()
        await jobs.enqueue(conn, running, "send_message", {"message_id": reply})
    await _worker(db, running).run_until_idle()
    assert len(await _times(db)) == len(before) + 1


async def test_a_message_to_somebody_else_is_not_a_reply(db: Database, running: UUID) -> None:
    """Check 508, by hand: it names the message that caused it, and it goes
    to another chat."""
    person, other = await _person(db, running), await _person(db, running, "family")
    said = await _say(db, running, person)
    async with db.transaction(running) as conn:
        await conn.execute(text("UPDATE messages SET status = 'processed' WHERE id = :m"),
                           {"m": said})
        await conn.execute(text("DELETE FROM jobs WHERE tenant_id = :t"), {"t": running})
    before = await _times(db)
    await _queue(db, running, other, said)
    await _worker(db, running).run_until_idle()
    assert len(await _times(db)) == len(before)


async def test_the_owners_own_words_are_not_timed(db: Database, running: UUID) -> None:
    """Check 510: a person answered, not the product. The message names what
    it answers, so being the owner's is the only reason."""
    person = await _person(db, running)
    said = await _say(db, running, person)
    async with db.transaction(running) as conn:
        await conn.execute(text("UPDATE messages SET status = 'processed' WHERE id = :m"),
                           {"m": said})
        await conn.execute(text("DELETE FROM jobs WHERE tenant_id = :t"), {"t": running})
        await gateway.answering(conn, said)
        chat = await gateway.conversation_for(conn, running, person)
        await gateway.queue_reply(conn, running, chat, "Main dekhti hoon.", reason="By hand",
                                  owner_message_id=str(uuid4()))
    before = await _times(db)
    await _worker(db, running).run_until_idle()
    assert len(await _times(db)) == len(before)


async def test_a_reply_in_a_chat_the_owner_took_over_is_not_timed(
        db: Database, running: UUID) -> None:
    """Check 510: the reply is cancelled, and what did not go was not waited for."""
    person = await _person(db, running)
    await _say(db, running, person)
    worker = _worker(db, running)
    assert await worker.run_once() is True, "read, and a reply queued"
    async with db.transaction(running) as conn:
        await conn.execute(text("UPDATE conversations SET human_control = true"))
    before = await _times(db)
    await worker.run_until_idle()
    assert len(await _times(db)) == len(before)


async def test_an_agency_whose_clock_is_set_by_hand_is_not_timed(
        db: Database, tenant: UUID) -> None:
    """Check 510: a test or a simulation moves such a clock, and real time
    there means nothing. The reply goes and is stamped; no row is written."""
    agency = await build_agency(db, tenant, START)
    before = await _times(db)
    await agency.says(agency.spare[0], "Namaste")
    await _answered(agency, agency.spare[0])
    went = await agency.one("SELECT count(*) AS n FROM messages WHERE went_at IS NOT NULL")
    assert went.n == 1
    assert len(await _times(db)) == len(before)


async def test_the_time_is_real_seconds_whatever_the_agencys_clock_says(
        db: Database, running: UUID) -> None:
    """Check 511: this clock runs sixty times fast. Seven real seconds of
    waiting are seven thousand milliseconds, not seven minutes."""
    person = await _person(db, running)
    said = await _say(db, running, person)
    async with db.transaction(running) as conn:
        await conn.execute(text(
            "UPDATE messages SET created_at = now() - interval '7 seconds' WHERE id = :m"),
            {"m": said})
    before = await _times(db)
    await _worker(db, running).run_until_idle()
    [row] = (await _times(db))[len(before):]
    assert 7_000 <= row.milliseconds < 30_000
    async with db.transaction(running) as conn:
        reply = (await conn.execute(text(
            "SELECT went_at, sent_at, created_at FROM messages WHERE answers = :m"),
            {"m": said})).one()
    assert abs((reply.went_at - reply.created_at).total_seconds()) < 30, "real time"


async def test_a_typed_message_is_told_from_a_simulated_one(db: Database, running: UUID) -> None:
    person = await _person(db, running)
    before = await _times(db)
    await _say(db, running, person, channel="web")
    await _worker(db, running).run_until_idle()
    [row] = (await _times(db))[len(before):]
    assert row.channel == "web"


async def test_the_table_has_no_column_for_text_or_for_an_id(db: Database, running: UUID) -> None:
    """Check 512 (migration 0016): the row can name nobody."""
    async with db.transaction() as conn:
        columns = {row.column_name: row.data_type for row in await conn.execute(text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name = 'reply_times'"))}
        policies = (await conn.execute(text(
            "SELECT count(*) FROM pg_policies WHERE tablename = 'reply_times'"))).scalar_one()
    assert set(columns) == COLUMNS
    assert "uuid" not in columns.values()
    assert {name for name, kind in columns.items() if kind == "text"} == {"who", "channel"}
    assert policies == 0, "a system table, like jobs"

    person = await _person(db, running)
    before = await _times(db)
    said = await _say(db, running, person)
    await _worker(db, running).run_until_idle()
    async with db.transaction(running) as conn:
        chat = await gateway.conversation_for(conn, running, person)
        whole = (await conn.execute(text(
            "SELECT to_jsonb(r)::text FROM reply_times r ORDER BY id DESC LIMIT 1"))).scalar_one()
    assert len(await _times(db)) == len(before) + 1
    for known in (running, person, chat):
        assert str(known) not in whole
    assert f": {said}" not in whole or said < 1000, "the message's id is not kept"


async def test_a_deleted_sandbox_leaves_its_reply_times(db: Database) -> None:
    """Check 513: a sandbox is gone in an hour, and the numbers are for the site."""
    async with db.transaction() as conn:
        sandbox = await tenants.create(
            conn, name="Gone soon", kind="sandbox", clock_mode="scaled", clock_scale=60.0,
            settings={"debounce_seconds": 0})
    person = await _person(db, sandbox)
    before = await _times(db)
    await _say(db, sandbox, person)
    await _worker(db, sandbox).run_until_idle()
    assert len(await _times(db)) == len(before) + 1
    async with db.transaction() as conn:
        await tenants.delete(conn, sandbox)
    assert len(await _times(db)) == len(before) + 1


async def test_a_held_message_is_never_answered_so_never_timed(
        db: Database, running: UUID) -> None:
    """After the owner hands a chat back, what was written during the
    takeover is still not the agent's to answer."""
    person = await _person(db, running)
    async with db.transaction(running) as conn:
        await gateway.conversation_for(conn, running, person)
        await owner.take_over(conn, running, person)
    before = await _times(db)
    await _say(db, running, person)
    await _worker(db, running).run_until_idle()
    assert len(await _times(db)) == len(before)


# --- the measure (check 514) -------------------------------------------------


def test_under_a_hundred_replies_there_is_a_count_and_no_percentage() -> None:
    found = reply_times.summary([900] * 99)
    assert (found.replies, found.within, found.share) == (99, 99, None)
    assert found.enough is False


def test_ninety_five_in_a_hundred_within_the_limit_is_ninety_five_percent() -> None:
    found = reply_times.summary([14_999] * 94 + [15_000] + [15_001] * 5)
    assert (found.replies, found.within, found.share, found.enough) == (100, 95, 95.0, True)
    short = reply_times.summary([14_999] * 94 + [15_001] * 6)
    assert (short.within, short.share) == (94, 94.0)


def test_the_median_and_the_ninety_fifth_are_replies_that_happened() -> None:
    found = reply_times.summary(list(range(1_000, 101_000, 1_000)))
    assert (found.median, found.p95) == (50_000, 95_000)
    assert reply_times.summary([]).median is None


async def test_the_measure_reads_one_channels_last_thirty_days(db: Database) -> None:
    """The table is the whole site's. Nothing else writes this channel, so
    these rows are the only ones the measure can find."""
    async with db.transaction() as conn:
        await conn.execute(text("DELETE FROM reply_times WHERE channel = 'whatsapp'"))
        await conn.execute(text(
            "INSERT INTO reply_times (who, channel, worded, model, milliseconds, at) "
            "SELECT 'caregiver', 'whatsapp', false, false, 1000 * n, "
            "now() - CASE WHEN n > 3 THEN interval '31 days' ELSE interval '1 day' END "
            "FROM generate_series(1, 5) AS n"))
        found = await reply_times.measure(conn, "whatsapp")
        await conn.execute(text("DELETE FROM reply_times WHERE channel = 'whatsapp'"))
    assert (found.replies, found.median) == (3, 2_000)
