"""Spec 012, section 3.4: every person the seed makes has their chat row from
the start. Checks 345 to 348.

Before this, a person's chat was made the first time anything was sent to
them. Two jobs that each sent a first message to the same two caregivers, in
opposite order, each made one row and waited for the other's, and Postgres
ended one of them.
"""

import asyncio
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from kinshift import gateway, seed
from kinshift.db import Database


@pytest.fixture
async def seeded(db: Database, tenant: UUID) -> UUID:
    async with db.transaction(tenant) as conn:
        await seed.seed_demo_agency(conn, tenant)
    return tenant


async def _caregivers(db: Database, tenant: UUID, count: int) -> list[UUID]:
    async with db.transaction(tenant) as conn:
        rows = await conn.execute(
            text("SELECT id FROM people WHERE role = 'caregiver' ORDER BY phone LIMIT :n"),
            {"n": count})
        return [row.id for row in rows]


async def _chats(db: Database, tenant: UUID, person: UUID) -> list:
    async with db.transaction(tenant) as conn:
        return (await conn.execute(
            text("SELECT id, channel, external_id, human_control FROM conversations "
                 "WHERE person_id = :p ORDER BY created_at, id"), {"p": person})).all()


async def test_check_345_every_seeded_person_has_one_chat_row(
        db: Database, seeded: UUID) -> None:
    async with db.transaction(seeded) as conn:
        people = (await conn.execute(text(
            "SELECT p.id, p.role, count(c.id) AS chats, min(c.channel) AS channel, "
            "min(c.external_id) AS external, bool_or(c.human_control) AS held "
            "FROM people p LEFT JOIN conversations c ON c.person_id = p.id "
            "GROUP BY p.id, p.role"))).all()
        extra = (await conn.execute(text(
            "SELECT count(*) FROM conversations c WHERE NOT EXISTS "
            "(SELECT 1 FROM people p WHERE p.id = c.person_id)"))).scalar_one()

    # The owner, forty caregivers and twenty-five families.
    assert len(people) == 66 and {p.role for p in people} == {"owner", "caregiver", "family"}
    for person in people:
        # The row `gateway.conversation_for` would have made, with the same key.
        assert (person.chats, person.channel, person.external, person.held) == (
            1, "sim", str(person.id), False), person.role
    assert extra == 0


async def test_check_346_finding_a_seeded_persons_chat_writes_nothing(
        db: Database, seeded: UUID) -> None:
    (person,) = await _caregivers(db, seeded, 1)
    (chat,) = await _chats(db, seeded, person)

    async with db.transaction(seeded) as conn:
        await conn.execute(text("SET TRANSACTION READ ONLY"))
        found = await gateway.conversation_for(conn, seeded, person)

    assert found == chat.id


async def test_check_347_two_first_messages_to_the_same_two_people_do_not_wait(
        db: Database, seeded: UUID) -> None:
    first, second = await _caregivers(db, seeded, 2)

    async def the_other_way_round() -> None:
        async with db.transaction(seeded) as conn:
            await gateway.notify(conn, seeded, second, "Namaste", reason="A first message")
            await gateway.notify(conn, seeded, first, "Namaste", reason="A first message")

    async with db.transaction(seeded) as conn:
        await gateway.notify(conn, seeded, first, "Namaste", reason="A first message")
        # Still open. Before the seed made the rows, the other one waited here
        # for this one's new row, and this one would then wait for the other's.
        other = asyncio.create_task(the_other_way_round())
        done, _ = await asyncio.wait({other}, timeout=3)
        if not done:
            other.cancel()
        assert done, "the second transaction finished without waiting for the first"
        await gateway.notify(conn, seeded, second, "Namaste", reason="A first message")
    other.result()

    for person in (first, second):
        assert len(await _chats(db, seeded, person)) == 1


async def test_check_348_a_visitor_writing_as_a_seeded_caregiver_is_answered_on_the_web(
        db: Database, seeded: UUID) -> None:
    (person,) = await _caregivers(db, seeded, 1)
    (from_seed,) = await _chats(db, seeded, person)

    async with db.transaction(seeded) as conn:
        await gateway.receive(conn, gateway.Inbound(
            tenant_id=seeded, person_id=person, channel="web",
            external_conversation_id=str(person), external_message_id=str(uuid4()),
            body="Haan"))
    async with db.transaction(seeded) as conn:
        answered_in = await gateway.conversation_for(conn, seeded, person)

    chats = await _chats(db, seeded, person)
    assert [chat.channel for chat in chats] == ["sim", "web"]
    assert answered_in == chats[1].id and answered_in != from_seed.id


async def test_a_simulated_persons_own_message_uses_the_seeded_row(
        db: Database, seeded: UUID) -> None:
    (person,) = await _caregivers(db, seeded, 1)
    (from_seed,) = await _chats(db, seeded, person)

    async with db.transaction(seeded) as conn:
        await gateway.receive(conn, gateway.Inbound(
            tenant_id=seeded, person_id=person, channel="sim",
            external_conversation_id=str(person), external_message_id=str(uuid4()),
            body="Haan"))

    assert [chat.id for chat in await _chats(db, seeded, person)] == [from_seed.id]
