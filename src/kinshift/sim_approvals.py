"""Simulated families answering the question about a replacement (spec 014,
section 3.11).

A scenario's clients have families, and with the owner's rule on they are
asked "may this caregiver come instead?". This module plays them. Like every
simulated person a family here only ever sends a message, through the same
gateway a real one uses, and the message carries what it means.

The habit is fixed by the seed, the family's phone and the visit's client and
start time, never by a database id, so a seed gives the same answers every
time. A second question about the same visit has dice of its own.
"""

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from kinshift import gateway, jobs, tenants
from kinshift.jobs import Job
from kinshift.locks import lock_person
from kinshift.sim import _say, person_key, roll, shift_key

MINUTE = 60
# How a family deals with the question, and how many do. The rest never
# answer, and the wait becomes the owner's.
HABITS = (("yes", 0.60), ("no", 0.15), ("words", 0.07))
# Fixed words, each written to be read as what it is meant as; a test holds
# them to that in every language.
SAYS = {
    "yes": {"hinglish": "Haan", "english": "Yes", "hindi": "हाँ"},
    "no": {"hinglish": "Nahi", "english": "No", "hindi": "नहीं"},
    "words": {"hinglish": "Ek minute, ghar par pooch kar batati hoon",
              "english": "One minute, let me ask at home and tell you",
              "hindi": "एक मिनट, घर पर पूछ कर बताती हूँ"},
}
# They answer between one and twenty minutes after the question, in whole
# minutes: with fifteen given, some answers come after the time is up, and
# some land at the very moment a timer or the owner does something.
LATEST = 20
# About one caregiver in twelve says "I cannot come after all" about a visit
# kept for them, one to twelve minutes after their yes: inside the family's
# minutes, so it meets the family's answer and the owner's hand.
BACKS_OUT = 0.08
BACKS_OUT_BY = 12


def habit(settings: Mapping[str, Any], family: str, which: str, nth: int) -> str | None:
    """What this family says to the `nth` question about this visit, or None
    for never answering."""
    pick = roll(settings.get("sim_seed", 0), family, which, nth, "family-approval")
    for name, share in HABITS:
        if pick < share:
            return name
        pick -= share
    return None


def delay(settings: Mapping[str, Any], family: str, which: str, nth: int) -> float:
    """Seconds from the question to their answer."""
    wait = roll(settings.get("sim_seed", 0), family, which, nth, "family-approval-when")
    return MINUTE * (1 + int(LATEST * wait))


async def on_asked(conn: AsyncConnection, tenant_id: UUID, family_id: UUID,
                   shift_id: UUID) -> None:
    """A family was just asked about a replacement. If the family is
    simulated, decide whether they answer, and how. Does nothing for a real
    agency, and nothing in a sandbox, where the visitor plays the family."""
    settings = await tenants.settings(conn, tenant_id)
    if not settings.get("sim_approval_families"):
        return
    # Which question about this visit this is, counting this one.
    nth = (await conn.execute(
        text("SELECT count(*) FROM approvals WHERE shift_id = :s "
             "AND question_message_id IS NOT NULL"), {"s": shift_id})).scalar_one()
    who, which = await person_key(conn, family_id), await shift_key(conn, shift_id)
    says = habit(settings, who, which, nth)
    if says is None:
        return
    await jobs.enqueue(
        conn, tenant_id, "sim_approval",
        {"person_id": str(family_id), "shift_id": str(shift_id), "says": says, "nth": nth},
        delay_seconds=delay(settings, who, which, nth))


async def writes(conn: AsyncConnection, job: Job) -> None:
    """A simulated family sends its answer."""
    person_id, shift_id = UUID(job.payload["person_id"]), UUID(job.payload["shift_id"])
    await lock_person(conn, person_id)
    row = (await conn.execute(text("SELECT language, phone FROM people WHERE id = :p"),
                              {"p": person_id})).one()
    says, words = job.payload["says"], SAYS[job.payload["says"]]
    await gateway.receive(conn, gateway.Inbound(
        tenant_id=job.tenant_id, person_id=person_id, channel="sim",
        external_conversation_id=str(person_id),
        external_message_id=(f"sim-approval-{row.phone}-{await shift_key(conn, shift_id)}-"
                             f"{job.payload['nth']}"),
        body=words.get(row.language, words["hinglish"]),
        sim={"kind": "approval", "says": says, "shift_id": str(shift_id)},
    ))


# --- a simulated caregiver who backs out of a kept visit ------------------------------


def backs_out(settings: Mapping[str, Any], caregiver: str, which: str) -> float | None:
    """Seconds after their yes that this caregiver says they cannot come
    after all, or None for the many who never do. Fixed by the seed, their
    phone and the visit."""
    seed = settings.get("sim_seed", 0)
    if roll(seed, caregiver, which, "backs-out") >= BACKS_OUT:
        return None
    return MINUTE * (1 + int(BACKS_OUT_BY * roll(seed, caregiver, which, "backs-out-when")))


async def on_kept(conn: AsyncConnection, tenant_id: UUID, caregiver_id: UUID, shift_id: UUID,
                  offer_id: UUID) -> None:
    """A visit was just kept for this caregiver. If the agency's people are
    simulated, decide whether this one will back out."""
    settings = await tenants.settings(conn, tenant_id)
    if not settings.get("sim_approval_families"):
        return
    wait = backs_out(settings, await person_key(conn, caregiver_id),
                     await shift_key(conn, shift_id))
    if wait is not None:
        await jobs.enqueue(
            conn, tenant_id, "sim_backs_out",
            {"person_id": str(caregiver_id), "shift_id": str(shift_id),
             "offer_id": str(offer_id)}, delay_seconds=wait)


async def backs_out_now(conn: AsyncConnection, job: Job) -> None:
    """They say it only while the visit is still kept for them. Once the
    family or the owner has settled it, it is another conversation. Reading
    is all this does: a simulated person only ever sends a message."""
    offer_id = UUID(job.payload["offer_id"])
    status = (await conn.execute(text("SELECT status FROM offers WHERE id = :o"),
                                 {"o": offer_id})).scalar_one_or_none()
    if status != "kept":
        return
    await _say(conn, job.tenant_id, await tenants.settings(conn, job.tenant_id),
               UUID(job.payload["person_id"]), "cancel", UUID(job.payload["shift_id"]),
               f"backs-out-{offer_id}")
