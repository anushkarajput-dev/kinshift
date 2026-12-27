"""Spec 013, checks 374 to 376: the front desk under a changed rulebook.

The rate card, the office hours and the areas were already the agency's own
facts. What is new is that they can change while families are writing in: the
next price told, the next times offered and the next enquiry read go by the
rules in force, and what a family was already told stands.
"""

import json
from datetime import datetime
from uuid import UUID

import pytest

from kinshift import console, enquiries
from kinshift.db import Database, from_json
from kinshift.llm import ScriptedDeskReader
from tests.agency import Agency
from tests.desk import (
    ALL,
    ALL_DAY,
    ANY,
    AREA,
    DAY_AFTER,
    HELLO,
    NIGHT,
    SECOND,
    build_desk,
    enquiry_of,
    new_family,
    says,
    understood,
)
from tests.test_desk_turns import HALF_PAST_SIX, INDIA, SIX, TIMES, WAITING, choosing
from tests.test_rules_in_force import change


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await build_desk(db, tenant)


# --- the rate card (check 374) --------------------------------------------------------


async def test_check_374_a_new_family_is_told_the_new_price_and_the_old_one_keeps_theirs(
        agency: Agency) -> None:
    first = await new_family(agency)
    await agency.says(first, NIGHT)

    await change(agency, rate_card={"night": 1200})
    second = await new_family(agency)
    await agency.says(second, NIGHT)

    assert await agency.sent_to(second) == [
        says("desk_hello", ("desk_price_night", {"amount": "₹1,200"}), "desk_ask_area")]
    assert ((await enquiry_of(agency, second)).price_told,
            (await enquiry_of(agency, first)).price_told) == (1200, 1000)
    # The first family carries on, and is not told a price again.
    await agency.says(first, AREA)
    assert await agency.sent_to(first) == [
        says("desk_hello", ("desk_price_night", {"amount": "₹1,000"}), "desk_ask_area"),
        says("desk_ask_start")]
    assert (await enquiry_of(agency, first)).price_told == 1000
    # Each price's step says which rules it was told by.
    old, new = await agency.events("enquiry.quoted")
    assert (from_json(old.data).get("rules"), from_json(new.data)["rules"]) == (None, 1)
    assert (from_json(old.data)["amount"], from_json(new.data)["amount"]) == (1000, 1200)


async def test_check_374_a_line_taken_off_the_card_is_a_hand_over_for_those_hours(
        agency: Agency) -> None:
    await change(agency, rate_card={"full": None})
    family = await new_family(agency)

    await agency.says(family, ALL_DAY)

    assert await agency.sent_to(family) == [WAITING]
    [case] = await agency.cases(kind="chat")
    assert case.reason == "No rate for the hours asked"
    assert await agency.events("enquiry.quoted") == []
    # The other lines are still told.
    other = await new_family(agency)
    await agency.says(other, NIGHT)
    assert (await enquiry_of(agency, other)).price_told == 1000


async def test_check_374_the_consoles_facts_show_the_card_in_force(agency: Agency) -> None:
    await change(agency, rate_card={"night": 1200, "full": None},
                 office_hours={"closes": 18}, areas={"Sector 21": False})

    async with agency.db.transaction(agency.tenant) as conn:
        facts = await console.desk_facts(conn, agency.tenant)

    assert facts["rate_card"] == [enquiries.rate_line("day", 900),
                                  enquiries.rate_line("night", 1200)]
    assert facts["office_hours"] == "9 am to 6 pm"
    assert "Sector 21" not in facts["areas"] and "Sector 45" in facts["areas"]


# --- office hours (check 375) -----------------------------------------------------------


async def test_check_375_times_offered_are_inside_the_office_hours_in_force(
        agency: Agency) -> None:
    await change(agency, office_hours={"closes": 18})

    family = await choosing(agency)       # at five in the evening

    offered = [datetime.fromisoformat(time).astimezone(INDIA)
               for time in (await enquiry_of(agency, family)).offered]
    assert len(offered) == 2
    assert all(9 <= time.hour < 18 for time in offered), offered
    assert SIX not in offered and HALF_PAST_SIX not in offered
    (step,) = await agency.events("enquiry.times_offered")
    assert from_json(step.data)["rules"] == 1


async def test_check_375_a_callback_already_booked_stands(agency: Agency) -> None:
    family = await choosing(agency)
    await agency.says(family, SECOND)
    assert (await enquiry_of(agency, family)).callback_at == HALF_PAST_SIX

    await change(agency, office_hours={"closes": 18})
    await agency.says(family, DAY_AFTER)      # they write again, about something else

    enquiry = await enquiry_of(agency, family)
    assert (enquiry.stage, enquiry.callback_at) == ("booked", HALF_PAST_SIX)


async def test_check_375_a_time_offered_before_the_change_can_still_be_taken(
        agency: Agency) -> None:
    """The offer was made under the hours then in force. The family was told
    6:00 or 6:30, and one of the two is what they get."""
    family = await choosing(agency)

    await change(agency, office_hours={"closes": 18})
    await agency.says(family, SECOND)

    enquiry = await enquiry_of(agency, family)
    assert (enquiry.stage, enquiry.callback_at) == ("booked", HALF_PAST_SIX)
    assert (await agency.sent_to(family))[-2:] == [
        says(TIMES), says(("desk_booked", {"when": "5 Jan, 6:30 pm"}))]


# --- areas (check 376) --------------------------------------------------------------------


def reader(messages: list[str], context: dict) -> str:
    """The stand-in reader, for an agency whose list of areas can change: a
    place that is not on the list it was shown is "elsewhere", as a real
    reader says it."""
    if AREA in " ".join(messages) and AREA not in context["areas"]:
        return json.dumps({"area": "elsewhere", "place": AREA})
    return understood(messages, context)


async def test_check_376_a_family_from_an_area_turned_off_is_told_it_is_not_served(
        agency: Agency) -> None:
    agency.desk = ScriptedDeskReader(reader)
    before = await new_family(agency)
    await agency.says(before, ALL)             # Sector 21, while it is served
    assert (await enquiry_of(agency, before)).stage == "collecting"

    await change(agency, areas={AREA: False})
    family = await new_family(agency)
    await agency.says(family, HELLO)
    await agency.says(family, AREA)

    enquiry = await enquiry_of(agency, family)
    assert (enquiry.stage, enquiry.outcome) == ("closed", "not_served")
    last = (await agency.sent_to(family))[-1]
    assert last.startswith("Maaf kijiye") and "Sector 45" in last and AREA not in last
    [closed] = await agency.events("enquiry.closed")
    assert closed.reason == "The area is not one the agency serves"
    assert from_json(closed.data)["rules"] == 1
    # The family that was already being looked after is not sent away.
    await agency.says(before, ANY)
    assert (await enquiry_of(agency, before)).stage == "choosing"
    # Turned on again, the next family from there is served.
    await change(agency, areas={AREA: True})
    again = await new_family(agency)
    await agency.says(again, ALL)
    assert (await enquiry_of(agency, again)).details["area"] == AREA
