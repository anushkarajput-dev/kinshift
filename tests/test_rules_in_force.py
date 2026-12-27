"""Spec 013, checks 368 to 370 and the wave's part of 371: the shift monitor
reads the agency's rules, and a change made in the middle of a search takes
effect from the next decision. A wave already sent, a timer already set and a
deadline already given all stand.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import front_desk, rulebook, shift_monitor
from kinshift.db import Database, from_json
from tests.agency import CANCEL, COMING, NO, Agency, build_agency
from tests.care import settings

START = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)  # 5:30 pm in India: not quiet hours


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    await settings(db, tenant, **front_desk.DEMO_FACTS)
    return await build_agency(db, tenant, START, spares=12)


async def change(agency: Agency, **rules) -> rulebook.Rules:
    async with agency.db.transaction(agency.tenant) as conn:
        now = await rulebook.read(conn, agency.tenant)
        return await rulebook.save(conn, agency.tenant, rules, version=now.version)


async def later(agency: Agency, seconds: float) -> None:
    await agency.advance(seconds)
    await agency.worker().run_until_idle()


async def waves(agency: Agency, shift: UUID | None = None) -> list[int]:
    """How many people each wave asked."""
    offers = await agency.offers(shift)
    return [sum(1 for wave, _ in offers.values() if wave == n)
            for n in range(1, max((wave for wave, _ in offers.values()), default=0) + 1)]


async def open_search(agency: Agency, hours_ahead: float) -> UUID:
    """Another shift of the same client, open, with a search started."""
    shift = await agency.add_shift(START + timedelta(hours=hours_ahead), None)
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE shifts SET status = 'open' WHERE id = :s"), {"s": shift})
        await shift_monitor.start_search(conn, agency.tenant, shift)
    return shift


# --- wave sizes (check 368) --------------------------------------------------------


async def test_with_no_rule_changed_a_search_is_as_it_always_was(agency: Agency) -> None:
    await agency.says(agency.meena, CANCEL)
    await later(agency, 600)
    await later(agency, 600)

    assert await waves(agency) == [3, 5, 4]
    # And no step says which rules it read: there is only one set.
    for step in await agency.events():
        assert "rules" not in from_json(step.data or "{}"), step.type


async def test_check_368_a_wave_already_sent_stands_and_the_next_has_the_new_size(
        agency: Agency) -> None:
    await agency.says(agency.meena, CANCEL)
    assert await waves(agency) == [3]

    # Four waves ten minutes apart need more than the half hour a no-show gets.
    await change(agency, wave_sizes=[1, 2, 4, 1], no_show_search_time=45)
    assert await waves(agency) == [3], "nothing is taken back, and nobody new is asked yet"
    await later(agency, 600)
    assert await waves(agency) == [3, 2]
    await later(agency, 600)
    assert await waves(agency) == [3, 2, 4]
    await later(agency, 600)

    assert await waves(agency) == [3, 2, 4, 1], "a fourth wave, which the old rules never had"
    sent = [from_json(step.data) for step in await agency.events("offer.sent")]
    assert [step.get("rules") for step in sent] == [None] * 3 + [1] * 7
    # After the last wave of the list in force no timer is left for a fifth.
    await later(agency, 600)
    assert await waves(agency) == [3, 2, 4, 1]


async def test_check_368_a_list_made_shorter_than_the_waves_sent_sends_no_more(
        agency: Agency) -> None:
    await agency.says(agency.meena, CANCEL)
    await later(agency, 600)
    assert await waves(agency) == [3, 5]

    await change(agency, wave_sizes=[4])
    await later(agency, 600)      # the timer the second wave set still runs

    assert await waves(agency) == [3, 5]
    assert (await agency.shift_row()).status == "searching", "eight people are still thinking"
    # It ends as a search does after its last wave: when the last of them says no.
    for person in agency.spare[:8]:
        await agency.says(person, NO)
    shift = await agency.shift_row()
    assert (shift.status, shift.escalation_reason) == (
        "escalated", "Everyone who was asked has declined")


async def test_check_368_everyone_had_said_no_before_the_list_was_made_shorter(
        agency: Agency) -> None:
    """With people left to ask, three nos leave the search waiting for its next
    wave. The list is then made one wave long. Nobody is thinking it over and
    no wave will come, so the timer that was to send the second wave hands the
    shift to the owner: it must not sit there until the deadline."""
    await agency.says(agency.meena, CANCEL)
    for person in agency.spare[:3]:
        await agency.says(person, NO)
    assert (await agency.shift_row()).status == "searching"

    await change(agency, wave_sizes=[3])
    await later(agency, 570)      # the three nos took fifteen seconds of the ten minutes
    assert (await agency.shift_row()).status == "searching"
    await later(agency, 30)

    shift = await agency.shift_row()
    assert (shift.status, shift.escalation_reason) == (
        "escalated", "Everyone who was asked has declined")
    assert await waves(agency) == [3]


# --- the wait between waves (check 369) --------------------------------------------


async def test_check_369_the_timer_already_set_keeps_its_time_and_the_next_wait_is_new(
        agency: Agency) -> None:
    await agency.says(agency.meena, CANCEL)

    await change(agency, wave_wait=4)
    await later(agency, 240)
    assert await waves(agency) == [3], "the first wave's timer was set for ten minutes"
    await later(agency, 359)
    assert await waves(agency) == [3]
    await later(agency, 1)
    assert await waves(agency) == [3, 5]

    await later(agency, 239)
    assert await waves(agency) == [3, 5], "the second wave waits four minutes"
    await later(agency, 1)
    assert await waves(agency) == [3, 5, 4]


# --- the search time (check 370) ----------------------------------------------------


async def test_check_370_a_search_under_way_keeps_its_deadline(agency: Agency) -> None:
    await agency.says(agency.meena, CANCEL)
    assert (await agency.shift_row()).deadline_in == pytest.approx(2700, abs=1)

    await change(agency, search_time=60)

    assert (await agency.shift_row()).deadline_in == pytest.approx(2700, abs=1)
    other = await open_search(agency, hours_ahead=30)
    assert (await agency.shift_row(other)).deadline_in == pytest.approx(3600, abs=1)
    (_, second) = await agency.events("shift.search_started")
    assert from_json(second.data)["rules"] == 1
    # The first search ends when it was always going to.
    await later(agency, 2699)
    assert (await agency.shift_row()).status == "searching"
    await later(agency, 1)
    assert (await agency.shift_row()).status == "escalated"
    assert (await agency.shift_row(other)).status == "searching"


async def test_check_370_the_same_after_a_no_show(db: Database, tenant: UUID) -> None:
    await settings(db, tenant, **front_desk.DEMO_FACTS)
    agency = await build_agency(db, tenant, START, timers=True)
    await later(agency, 3600)                      # the reminder, two hours before
    await agency.says(agency.meena, COMING)
    await change(agency, no_show_search_time=25, search_time=90)

    await later(agency, 2 * 3600 + 15 * 60)        # a quarter of an hour after the start

    shift = await agency.shift_row()
    assert (shift.status, shift.opened_because) == ("searching", "no_show")
    assert shift.deadline_in == pytest.approx(25 * 60, abs=10)
    # Changed while that search runs: it keeps its twenty-five minutes.
    await change(agency, no_show_search_time=60)
    assert (await agency.shift_row()).deadline_in == pytest.approx(25 * 60, abs=10)


# --- quiet hours, for who may be asked (check 371) ------------------------------------


def at(hour: int, minute: int) -> datetime:
    """That time of day in India, on the evening of START or the morning after."""
    day = START.date() + timedelta(days=1 if hour < 12 else 0)
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC) - timedelta(
        hours=5, minutes=30)


async def asked_at(db: Database, tenant: UUID, hour: int, minute: int,
                   quiet: dict | None) -> int:
    """How many caregivers who have not agreed to night-time offers are asked,
    when a search starts at that time of day."""
    await settings(db, tenant, **front_desk.DEMO_FACTS)
    agency = await build_agency(db, tenant, at(hour, minute), spares=4,
                                spare_attrs={"urgent_offers": False})
    await agency.advance((at(hour, minute) - START).total_seconds())
    if quiet:
        await change(agency, quiet_hours=quiet)
    await agency.says(agency.meena, CANCEL)
    return len(await agency.offers())


@pytest.mark.parametrize(("hour", "minute", "quiet", "asked"), [
    (20, 30, None, 3),                           # 8:30 pm is not night with nothing changed
    (20, 30, {"from": 20, "until": 7}, 0),       # and is, once the night starts at eight
    (19, 59, {"from": 20, "until": 7}, 3),
    (22, 30, None, 0),                           # 10:30 pm is night with nothing changed
    (22, 30, {"from": 23, "until": 5}, 3),       # and is not, once the night starts at eleven
    (6, 30, {"until": 7}, 0),
    (6, 30, None, 3),
    (5, 30, {"until": 5}, 3),
    (5, 30, None, 0),
])
async def test_check_371_a_wave_asks_by_the_quiet_hours_in_force(
        db: Database, tenant: UUID, hour: int, minute: int, quiet: dict | None,
        asked: int) -> None:
    assert await asked_at(db, tenant, hour, minute, quiet) == asked


async def test_check_371_someone_who_agreed_to_night_offers_is_asked_at_night(
        db: Database, tenant: UUID) -> None:
    await settings(db, tenant, **front_desk.DEMO_FACTS)
    agency = await build_agency(db, tenant, at(20, 30), spares=4)
    await agency.advance((at(20, 30) - START).total_seconds())
    await change(agency, quiet_hours={"from": 20})
    await agency.says(agency.meena, CANCEL)
    assert len(await agency.offers()) == 3
