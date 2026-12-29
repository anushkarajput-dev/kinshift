"""A small agency whose people have phone numbers, for the roster sheet's
tests (spec 015), and the sheet's lines for them.

Meena's number ends 00001, the client's family's 00090, and spare caregiver
k's ends 000(11 + k). Every number is invented and starts with nought."""

import asyncio
from uuid import UUID

from sqlalchemy import text

from kinshift.db import Database
from tests.agency import Agency, build_agency
from tests.conftest import START

HEAD = "Name,Phone,Area,Gender,Shift,Language,Skills"
FAMILY = 90


def stored(n: int) -> str:
    """Person n's number as the product stores it."""
    return f"+91 00412 {n:05d}"


def line(n: int, name: str, **cells: str) -> str:
    """A sheet's row for the person whose number ends n. With nothing else
    said it is the row of someone `build_agency` made: nothing would change."""
    row = {"area": "122016", "gender": "F", "shift": "both", "language": "Hinglish",
           "skills": ""} | cells
    return ",".join([name, f"00412 {n:05d}", row["area"], row["gender"], row["shift"],
                     row["language"], f'"{row["skills"]}"'])


def sheet_of(*lines: str) -> str:
    return "\n".join([HEAD, *lines])


def as_stored(agency: Agency) -> list[str]:
    """Every caregiver's row with nothing changed."""
    return [line(1, "Meena")] + [line(11 + k, f"Spare {k}")
                                 for k in range(len(agency.spare))]


async def roster_agency(db: Database, tenant: UUID, *, spares: int = 4) -> Agency:
    agency = await build_agency(db, tenant, START, spares=spares)
    numbers = [(agency.meena, 1), (agency.family, FAMILY)] + [
        (person, 11 + k) for k, person in enumerate(agency.spare)]
    async with db.transaction(tenant) as conn:
        await conn.execute(text("UPDATE people SET phone = :phone WHERE id = :id"),
                           [{"id": person, "phone": stored(n)} for person, n in numbers])
    return agency


async def person(agency: Agency, n: int):
    """The person whose number ends n, or nothing."""
    rows = await agency.all(
        "SELECT id, role, name, phone, language, pincode, attrs FROM people "
        "WHERE phone = :phone", phone=stored(n))
    return rows[0] if rows else None


async def steps(agency: Agency) -> list:
    """The roster's steps, oldest first."""
    return await agency.all(
        "SELECT type, subject_type, subject_id, reason, data, data ->> 'why' AS why "
        "FROM events WHERE type LIKE 'roster.%' ORDER BY id")


async def everything(agency: Agency) -> dict[str, tuple[int, str]]:
    """Every table that holds an agency's rows: how many this agency has and
    a hash of them all. Two of these are equal only if nothing changed."""
    tables = [row.table_name for row in await agency.all(
        "SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' "
        "AND column_name = 'tenant_id' ORDER BY table_name")]
    assert {"people", "events", "conversations", "messages", "jobs", "shifts",
            "offers"} <= set(tables)
    held = {}
    for table in tables:
        row = await agency.one(
            f"SELECT count(*) AS n, md5(coalesce(string_agg(t::text, '|' ORDER BY t::text), "
            f"'')) AS hash FROM {table} t WHERE tenant_id = :t", t=agency.tenant)
        held[table] = (row.n, row.hash)
    return held


async def waiting(agency: Agency, how_many: int, *doing: asyncio.Task, behind=None) -> None:
    """Wait until the database shows this many sessions waiting for a lock,
    never for a guessed time (`queued` in tests/test_approval_locks.py). With
    `behind`, a connection holding a lock, only sessions waiting for that
    transaction count."""
    whose = ""
    if behind is not None:
        xid = (await behind.execute(text("SELECT txid_current()"))).scalar_one()
        whose = f" AND locktype = 'transactionid' AND transactionid = '{int(xid)}'::xid"
    for _ in range(400):
        count = (await agency.one(
            f"SELECT count(*) AS n FROM pg_locks WHERE NOT granted{whose}")).n
        if count >= how_many:
            return
        assert not any(task.done() for task in doing), "it finished without waiting"
        await asyncio.sleep(0.05)
    raise AssertionError(f"{how_many} sessions never waited for a lock")
