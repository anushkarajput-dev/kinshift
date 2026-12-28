"""Helpers for the tests of a family approving a replacement (spec 014).

The agency is the refill tests' one (`tests/agency.py`): Meena is booked for
Mr Sharma's visit, which starts three hours after START, Amit is the family
contact, and the spares are asked in order. START is 5:30 pm in India, so it
is not quiet hours and the family's minutes fit before the visit.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import text

from kinshift import front_desk, rulebook, shift_monitor
from kinshift.db import Database, from_json
from kinshift.templates import render
from tests.agency import CANCEL, YES, Agency, build_agency
from tests.care import settings

START = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)
WHEN = "5 Jan, 8:30 pm"  # the visit, as people say it


def said(sentence: str, **blanks: str) -> str:
    """A fixed sentence as this agency's people are sent it."""
    return render(sentence, "hinglish", **blanks)


async def approval_agency(db: Database, tenant: UUID, *, minutes: int | None = 15,
                          **kwargs) -> Agency:
    """The refill agency with the owner's rule on: a family is given `minutes`."""
    await settings(db, tenant, **front_desk.DEMO_FACTS)
    agency = await build_agency(db, tenant, START, **kwargs)
    # A phone fixes the order people are told things in.
    async with db.transaction(tenant) as conn:
        for n, person in enumerate(agency.spare):
            await conn.execute(text("UPDATE people SET phone = :phone WHERE id = :p"),
                               {"phone": f"+9190000000{n:02d}", "p": person})
    if minutes is not None:
        await change(agency, family_approval=minutes)
    return agency


async def change(agency: Agency, **rules) -> rulebook.Rules:
    async with agency.db.transaction(agency.tenant) as conn:
        now = await rulebook.read(conn, agency.tenant)
        return await rulebook.save(conn, agency.tenant, rules, version=now.version)


async def later(agency: Agency, seconds: float) -> None:
    await agency.advance(seconds)
    await agency.worker().run_until_idle()


async def kept(agency: Agency, who: int = 0) -> UUID:
    """Meena cancels and a spare says yes: the visit is kept for her."""
    await agency.says(agency.meena, CANCEL)
    await agency.says(agency.spare[who], YES)
    return agency.spare[who]


async def waits(agency: Agency, shift: UUID | None = None) -> list:
    """Every wait for a family, oldest first."""
    return await agency.all(
        "SELECT id, shift_id, offer_id, caregiver_id, family_id, state, why, minutes, "
        "question_message_id, case_id, began_at, due_at, ended_at, answer_message_ids "
        "FROM approvals WHERE (CAST(:s AS uuid) IS NULL OR shift_id = CAST(:s AS uuid)) "
        "ORDER BY seq", s=shift)


async def booking(agency: Agency, shift: UUID | None = None) -> int:
    return (await agency.one("SELECT booking FROM shifts WHERE id = :s",
                             s=shift or agency.shift)).booking


async def timers(agency: Agency, *kinds: str) -> list:
    """Jobs of these kinds that have not run, with their payloads decoded."""
    rows = await agency.all(
        "SELECT kind, payload, extract(epoch FROM run_at - tenant_now(tenant_id)) AS due_in "
        # `jobs` is not fenced by agency: name this one, or a full run reads
        # every other test's timers too.
        "FROM jobs WHERE tenant_id = :t AND status = 'queued' AND kind = ANY(:kinds) "
        "ORDER BY id", t=agency.tenant, kinds=list(kinds))
    return [(row.kind, from_json(row.payload), row.due_in) for row in rows]


async def steps(agency: Agency, type: str) -> list[dict]:
    return [{"reason": step.reason, **from_json(step.data or "{}")}
            for step in await agency.events(type)]


async def open_search(agency: Agency, hours_ahead: float, client: UUID | None = None) -> UUID:
    """Another visit, open, with a search started. Of the same client unless
    another is named."""
    start = START + timedelta(hours=hours_ahead)
    async with agency.db.transaction(agency.tenant) as conn:
        shift = (await conn.execute(text(
            "INSERT INTO shifts (tenant_id, client_id, caregiver_id, starts_at, ends_at, "
            "status) VALUES (:t, :c, NULL, :s, :e, 'open') RETURNING id"),
            {"t": agency.tenant, "c": client or agency.client, "s": start,
             "e": start + timedelta(hours=12)})).scalar_one()
        await shift_monitor.start_search(conn, agency.tenant, shift)
    return shift


async def another_family(agency: Agency, name: str = "Mrs Kapoor") -> tuple[UUID, UUID]:
    """A second client with a family contact of its own: (client, family)."""
    client, family = uuid4(), uuid4()
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text(
            "INSERT INTO people (id, tenant_id, role, name, language, pincode, attrs) "
            "VALUES (:id, :t, 'family', 'Ritu', 'hinglish', '122016', '{}')"),
            {"id": family, "t": agency.tenant})
        await conn.execute(text(
            "INSERT INTO clients (id, tenant_id, name, pincode, family_id, prefs) "
            "VALUES (:id, :t, :name, '122016', :family, "
            "CAST('{\"caregiver_gender\": \"any\", \"area\": \"Sector 21\"}' AS jsonb))"),
            {"id": client, "t": agency.tenant, "name": name, "family": family})
    return client, family
