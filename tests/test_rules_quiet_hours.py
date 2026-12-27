"""Spec 013, checks 371 to 373: one pair of quiet hours, read by everything
that used to read the constant.

Who may be asked in a wave is in `test_rules_in_force.py`. Here are the other
four readers: the family's line, the note after a visit, the weekly question
and "ask now". Each has a case at an hour that is quiet only under a changed
rule, and one at an hour that is quiet only under the old one.
"""

from uuid import UUID

import pytest

from kinshift import care_weekly
from kinshift.db import Database, from_json
from tests.agency import LEAVING
from tests.care import HOUR, arrive, at, care_agency, settings, visit
from tests.test_care_cases import LEFT, LINE, care_case
from tests.test_rules_in_force import change
from tests.test_visit_notes import TOLD_US, WHO, note, plain
from tests.test_weekly_question import ASKED

# START is 5:30 pm in India, so `at(agency, n)` is n hours after that.


# --- the family's line ---------------------------------------------------------------


async def line_due(db: Database, tenant: UUID, hours_on: int, quiet: dict | None):
    """A problem raised at 7:30 am, with the family's line due `hours_on` later."""
    agency = await care_agency(db, tenant)
    await settings(db, tenant, care_family_line_seconds=hours_on * HOUR)
    await visit(agency)
    await agency.says(agency.meena, "Nahi")
    if quiet:
        await change(agency, quiet_hours=quiet)
    await at(agency, LEFT + hours_on + 0.1)
    return agency


@pytest.mark.parametrize(("hours_on", "quiet", "moved"), [
    (13, None, False),                # 8:30 pm with nothing changed: it goes
    (13, {"from": 20}, True),         # quiet only under the changed rule
    (15, None, True),                 # 10:30 pm with nothing changed: it waits
    (15, {"from": 23}, False),        # quiet only under the old rule
])
async def test_check_371_the_familys_line_goes_by_the_quiet_hours_in_force(
        db: Database, tenant: UUID, hours_on: int, quiet: dict | None, moved: bool) -> None:
    agency = await line_due(db, tenant, hours_on, quiet)

    assert await agency.sent_to(agency.family) == ([] if moved else [LINE])
    assert len(await agency.events("care.line_moved")) == (1 if moved else 0)
    for step in await agency.events("care.line_moved") + await agency.events(
            "care.family_told"):
        assert from_json(step.data).get("rules") == (1 if quiet else None)


async def test_a_line_moved_under_a_longer_night_waits_for_that_nights_end(
        db: Database, tenant: UUID) -> None:
    agency = await line_due(db, tenant, 15, {"until": 7})

    (moved,) = await agency.events("care.line_moved")
    assert moved.reason == "Quiet hours: the family's line waits until seven"
    await at(agency, LEFT + 22.6)       # 6:06 in the morning
    assert await agency.sent_to(agency.family) == []
    await at(agency, LEFT + 23.4)       # 6:54
    assert await agency.sent_to(agency.family) == []
    await at(agency, LEFT + 23.6)       # 7:06

    assert await agency.sent_to(agency.family) == [LINE]
    case = await care_case(agency)
    due = (await agency.one(
        "SELECT (family_line_due_at AT TIME ZONE 'Asia/Kolkata') AS at FROM cases "
        "WHERE id = :c", c=case.id)).at
    assert (due.hour, due.minute) == (7, 0)


@pytest.mark.parametrize("until", [8, 4])
async def test_check_372_a_line_moved_to_the_morning_keeps_the_time_it_was_moved_to(
        db: Database, tenant: UUID, until: int) -> None:
    agency = await line_due(db, tenant, 15, None)      # moved at 10:30 pm, to six
    (moved,) = await agency.events("care.line_moved")
    assert moved.reason == "Quiet hours: the family's line waits until six"

    await change(agency, quiet_hours={"until": until})
    await at(agency, LEFT + 22.4)       # 5:54: past the end of a night that ends at four
    assert await agency.sent_to(agency.family) == []
    await at(agency, LEFT + 22.6)       # 6:06: still inside a night that ends at eight

    assert await agency.sent_to(agency.family) == [LINE]
    assert len(await agency.events("care.line_moved")) == 1


# --- the note after a visit ----------------------------------------------------------


async def left_at(db: Database, tenant: UUID, hours: float, quiet: dict | None):
    """Meena leaves `hours` after START and gives three plain answers."""
    agency = await care_agency(db, tenant)
    await settings(db, tenant, care_notes=True)
    await arrive(agency)
    if quiet:
        await change(agency, quiet_hours=quiet)
    await at(agency, hours)
    await agency.says(agency.meena, LEAVING)
    await plain(agency)
    return agency


@pytest.mark.parametrize(("hours", "quiet", "held", "until"), [
    (12, None, True, "six"),               # 5:30 am with nothing changed: it waits
    (12, {"until": 5}, False, None),       # quiet only under the old rule
    (13, None, False, None),               # 6:30 am with nothing changed: it goes
    (13, {"until": 7}, True, "seven"),     # quiet only under the changed rule
])
async def test_check_371_the_note_goes_by_the_quiet_hours_in_force(
        db: Database, tenant: UUID, hours: float, quiet: dict | None, held: bool,
        until: str | None) -> None:
    agency = await left_at(db, tenant, hours, quiet)

    assert (await agency.sent_to(agency.family) == []) is held
    row = await note(agency)
    if held:
        assert (row.state, row.waiting_for) == ("held", "six")
        (moved,) = await agency.events("care.note_moved")
        assert moved.reason == f"Quiet hours: the note waits until {until}"
        assert from_json(moved.data).get("rules") == (1 if quiet else None)
    else:
        assert row.state == "sent"
        (sent,) = await agency.events("care.note_sent")
        assert from_json(sent.data).get("rules") == (1 if quiet else None)


async def test_a_note_moved_under_a_longer_night_goes_at_that_nights_end(
        db: Database, tenant: UUID) -> None:
    agency = await left_at(db, tenant, 13, {"until": 7})     # 6:30 am

    await at(agency, 13.4)                  # 6:54
    assert await agency.sent_to(agency.family) == []
    await at(agency, 13.6)                  # 7:06

    assert await agency.sent_to(agency.family) == [WHO + ", check-out 6:30 am par." + TOLD_US]


@pytest.mark.parametrize("until", [8, 4])
async def test_check_372_a_note_moved_to_the_morning_keeps_the_time_it_was_moved_to(
        db: Database, tenant: UUID, until: int) -> None:
    agency = await left_at(db, tenant, 10, None)             # 3:30 am: moved to six
    assert ((await note(agency)).state, (await note(agency)).waiting_for) == ("held", "six")

    await change(agency, quiet_hours={"until": until})
    # The report's thirty-minute timer runs at about four. With the night now
    # ending at four it is no longer quiet then, and the note still waits: it
    # was moved to six.
    await at(agency, 10.7)                  # 4:12
    assert await agency.sent_to(agency.family) == []
    await at(agency, 12.4)                  # 5:54
    assert await agency.sent_to(agency.family) == []
    await at(agency, 12.6)                  # 6:06: inside a night that ends at eight

    assert await agency.sent_to(agency.family) == [WHO + ", check-out 3:30 am par." + TOLD_US]
    assert len(await agency.events("care.note_sent")) == 1
    assert len(await agency.events("care.note_moved")) == 1


# --- the weekly question ---------------------------------------------------------------


async def weekly_agency(db: Database, tenant: UUID, hour: int = 11):
    agency = await care_agency(db, tenant)
    await settings(db, tenant, care_weekly=True, care_weekly_days=3, care_weekly_hour=hour)
    async with db.transaction(tenant) as conn:
        await care_weekly.start(conn, tenant)
    await visit(agency)
    return agency


@pytest.mark.parametrize(("hour", "quiet", "asked"), [
    (20, None, True),                 # due at 8 pm with nothing changed: asked
    (20, {"from": 20}, False),        # quiet only under the changed rule
    (22, None, False),                # due at 10 pm with nothing changed: not asked
    (22, {"from": 23}, True),         # quiet only under the old rule
])
async def test_check_371_the_weekly_question_goes_by_the_quiet_hours_in_force(
        db: Database, tenant: UUID, hour: int, quiet: dict | None, asked: bool) -> None:
    agency = await weekly_agency(db, tenant, hour)
    if quiet:
        await change(agency, quiet_hours=quiet)

    # Three days after 5:30 pm, at that hour.
    await at(agency, 72 + hour - 17.5 + 0.1)

    assert await agency.sent_to(agency.family) == ([ASKED] if asked else [])
    (step,) = await agency.events("care.weekly_asked" if asked else "care.weekly_not_asked")
    data = from_json(step.data)
    assert data.get("rules") == (1 if quiet else None)
    if not asked:
        assert data["why"] == "quiet_hours"


# --- "ask now", and the sentence about night (check 373) ---------------------------------


@pytest.mark.parametrize(("hour", "quiet", "night"), [
    (20, None, None),
    (20, {"from": 20, "until": 7}, "8 pm and 7 am"),
    (22, None, "10 pm and 6 am"),     # with nothing changed it says ten, as the rule is
    (22, {"from": 23}, None),
    (6, {"until": 9}, "10 pm and 9 am"),
])
async def test_check_371_and_373_ask_now_goes_by_the_hours_in_force_and_names_them(
        db: Database, tenant: UUID, hour: int, quiet: dict | None, night: str | None) -> None:
    agency = await weekly_agency(db, tenant)
    if quiet:
        await change(agency, quiet_hours=quiet)
    # Half past that hour, on the day after the visit ended.
    await at(agency, 24 + (hour if hour > 12 else hour + 24) + 0.5 - 17.5)

    async with db.transaction(tenant) as conn:
        if night is None:
            await care_weekly.ask_now(conn, tenant)
        else:
            with pytest.raises(care_weekly.CannotAsk) as no:
                await care_weekly.ask_now(conn, tenant)
            assert str(no.value) == ("It is night in this sandbox. A family is not written "
                                     f"to between {night}.")
    await agency.worker().run_until_idle()

    assert await agency.sent_to(agency.family) == ([ASKED] if night is None else [])
