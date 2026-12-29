"""Spec 015: a roster sheet taken to the old rules that read a caregiver's
details (I4, I14, I27, I28).

Each of these rules is checked after a run, and each read the caregiver as
they are now. A sheet changes a caregiver in the middle of a run, so an offer
or a message from before the change was judged by details nobody had then.
A rule checked after a run is judged by what was so at its step."""

from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import events, sheet, simulator
from kinshift.db import Database
from tests.agency import CANCEL, Agency
from tests.roster import line, roster_agency, sheet_of, stored
from tests.test_sim_notes import noted  # noqa: F401  (a fixture)


async def broken(agency: Agency, rule: str) -> list[str]:
    async with agency.db.transaction(agency.tenant) as conn:
        return [found for found in await simulator.check(conn, agency.tenant)
                if found.startswith(rule)]


async def save(agency: Agency, *lines: str) -> sheet.Saved:
    words = sheet_of(*lines)
    made = await sheet.look(agency.db, agency.tenant, words)
    return await sheet.apply(agency.db, agency.tenant, words, made.fingerprint)


async def offer_by_hand(agency: Agency, person: UUID) -> None:
    """An offer saved the way a wave saves one, with nothing having chosen
    who it goes to."""
    async with agency.db.transaction(agency.tenant) as conn:
        offer = (await conn.execute(text(
            "INSERT INTO offers (tenant_id, shift_id, caregiver_id, wave, round, score, reason, "
            "created_at) SELECT :t, id, :p, 1, search_round, 0, 'by hand', tenant_now(:t) "
            "FROM shifts WHERE id = :s RETURNING id"),
            {"t": agency.tenant, "s": agency.shift, "p": person})).scalar_one()
        await events.record(conn, agency.tenant, "offer.sent", subject_type="offer",
                            subject_id=str(offer), reason="Wave 1: by hand",
                            data={"shift_id": str(agency.shift), "caregiver_id": str(person)})


@pytest.fixture
async def searching(db: Database, tenant: UUID) -> Agency:
    """Meena's night visit is being refilled, and Spares 0, 1 and 2 have
    each been sent an offer."""
    agency = await roster_agency(db, tenant, spares=6)
    await agency.says(agency.meena, CANCEL)
    assert set(await agency.offers()) == set(agency.spare[:3])
    assert await broken(agency, "I4") == []
    return agency


# --- I4 --------------------------------------------------------------------------------


async def test_found_while_building_i4_judges_an_offer_by_the_shift_types_of_its_day(
        searching: Agency) -> None:
    """Spare 0 took night visits when they were asked. A sheet saved after
    that makes them day only, and the offer was right when it was made."""
    await save(searching, line(11, "Spare 0", shift="day"))

    assert await broken(searching, "I4") == []


async def test_i4_judges_an_offer_by_the_gender_of_its_day(searching: Agency) -> None:
    async with searching.db.transaction(searching.tenant) as conn:
        await conn.execute(text(
            "UPDATE clients SET prefs = prefs || '{\"caregiver_gender\": \"female\"}'"))
    assert await broken(searching, "I4") == []

    await save(searching, line(12, "Spare 1", gender="M"))

    assert await broken(searching, "I4") == []


async def test_i4_still_notices_an_offer_made_after_the_sheet_to_someone_it_ruled_out(
        searching: Agency) -> None:
    """The other side: the details in force are the new ones from the
    moment they are saved."""
    await save(searching, line(14, "Spare 3", shift="day"))
    await offer_by_hand(searching, searching.spare[3])

    assert await broken(searching, "I4") == [
        f"I4 an offer went to someone who does not work that shift type: {searching.shift}"]


async def test_i4_takes_back_only_the_changes_made_after_the_offer(searching: Agency) -> None:
    """Three sheets: night only, then day only, then both. An offer made
    between the second and the third went to someone who took days only."""
    await save(searching, line(14, "Spare 3", shift="night"))
    await save(searching, line(14, "Spare 3", shift="day"))
    await offer_by_hand(searching, searching.spare[3])
    await save(searching, line(14, "Spare 3", shift="both"))

    assert len(await broken(searching, "I4")) == 1

    await offer_by_hand(searching, searching.spare[4])        # always took both
    assert len(await broken(searching, "I4")) == 1


async def test_i4_with_no_sheet_reads_the_caregiver_as_they_are(searching: Agency) -> None:
    """As it always did: a detail changed by anything but a sheet leaves no
    step to take back."""
    async with searching.db.transaction(searching.tenant) as conn:
        await conn.execute(
            text("UPDATE people SET attrs = attrs || '{\"shift_types\": [\"day\"]}' "
                 "WHERE id = :p"), {"p": searching.spare[0]})

    assert len(await broken(searching, "I4")) == 1


# --- I27 and I28: a name ------------------------------------------------------------------


async def renamed(agency: Agency) -> None:
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE people SET phone = :phone WHERE id = :p"),
                           {"p": agency.meena, "phone": stored(1)})
    done = await save(agency, "Meena Kumari,00412 00001,,,,,")
    assert [who["name"] for who in done.changed] == ["Meena"]


async def test_i27_and_i28_judge_a_message_by_the_name_of_its_day(noted: Agency) -> None:  # noqa: F811
    """The family was told "Meena" in a roster answer and in a note. A sheet
    saved afterwards gives her her full name."""
    assert await broken(noted, "I27") == [] and await broken(noted, "I28") == []

    await renamed(noted)

    assert await broken(noted, "I27") == []
    assert await broken(noted, "I28") == []


async def test_found_while_building_i26_knows_a_sentence_by_a_name_a_caregiver_had(
        noted: Agency) -> None:  # noqa: F811
    """A fixed sentence is known by the names in its blanks. The family was
    told "Meena"; after the sheet nobody is called that."""
    assert await broken(noted, "I26") == []

    await renamed(noted)

    assert await broken(noted, "I26") == []


async def test_i27_and_i28_still_notice_a_message_with_a_name_that_was_not_hers_then(
        noted: Agency) -> None:  # noqa: F811
    """The same rename, put before both messages by hand: now the name in
    force when they were sent is the new one, and they say the old."""
    await renamed(noted)
    async with noted.db.transaction(noted.tenant) as conn:
        await conn.execute(text(
            "UPDATE events SET id = 0 WHERE type = 'roster.person_changed'"))

    assert any("does not name the booked caregiver" in found
               for found in await broken(noted, "I27"))
    assert any("as the shift's row has it" in found for found in await broken(noted, "I28"))


# --- I14: a caregiver's name to a new family -----------------------------------------------


def test_the_names_a_caregiver_has_had_are_all_names_of_theirs() -> None:
    changes = {"a": [(9, {"name": "Meena D."}), (4, {"name": "Meena", "area": "122016"})],
               "b": [(6, {"skills": ["x"]})]}
    assert simulator.names_had(["Meena Devi", "Asha K."], changes) == [
        "Asha K.", "Meena", "Meena D.", "Meena Devi"]


def test_details_as_they_were_at_a_step() -> None:
    now = {"name": "C", "shift types": ["day", "night"]}
    changes = [(9, {"name": "B"}), (4, {"name": "A", "shift types": ["night"]})]

    assert simulator.as_it_was(now, changes, 10) == now
    assert simulator.as_it_was(now, changes, 9) == now, "the change at a step is in force"
    assert simulator.as_it_was(now, changes, 8) == {"name": "B",
                                                    "shift types": ["day", "night"]}
    assert simulator.as_it_was(now, changes, 3) == {"name": "A", "shift types": ["night"]}
    assert simulator.as_it_was(now, changes, None) == now
    assert simulator.as_it_was(now, [], 3) == now
