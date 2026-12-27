"""Spec 013, checks 389 and 390: the rules a run is checked against.

Each of I32 to I36 is given a case, put in place by hand, where it is the
only one of the five that is broken, and a second wave, caregiver, note or
version where "which one" could go wrong. I11 and I13 pass a price told and
a callback offered before a change, and fail one the rules in force then
did not allow.

Where it can be, the broken state is made by the product's own code with one
guard taken away, so that the names a rule reads (a step's type, a message's
status) are the ones the product writes.
"""

from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from kinshift import clock, enquiries, events, gateway, rulebook, shift_monitor, simulator
from kinshift.db import Database, to_json
from tests.agency import Agency
from tests.care import settings
from tests.desk import NIGHT, SECOND, build_desk, enquiry_of, new_family
from tests.test_desk_turns import HALF_PAST_SIX, INDIA, SIX, choosing
from tests.test_rules_in_force import (  # noqa: F401
    START,
    agency,
    change,
    later,
    open_search,
    waves,
)
from tests.test_rules_quiet_hours import LEFT, at, left_at, line_due, weekly_agency

FIVE = ("I32", "I33", "I34", "I35", "I36")
DAY = 24 * 3600


async def broken(agency: Agency, rules: tuple[str, ...] = FIVE) -> list[str]:  # noqa: F811
    async with agency.db.transaction(agency.tenant) as conn:
        return [found for found in await simulator.check(conn, agency.tenant)
                if found.startswith(rules)]


async def hand_offer(agency: Agency, shift: UUID, person: UUID, *, wave: int = 1,  # noqa: F811
                     version: int = 0, decided: datetime | None = None,
                     message: bool = False) -> UUID:
    """An offer saved the way a wave saves one, with nothing having chosen it."""
    async with agency.db.transaction(agency.tenant) as conn:
        now = await clock.now(conn, agency.tenant)
        offer = (await conn.execute(text(
            "INSERT INTO offers (tenant_id, shift_id, caregiver_id, wave, round, score, reason, "
            "created_at) SELECT :t, id, :p, :w, search_round, 0, 'by hand', tenant_now(:t) "
            "FROM shifts WHERE id = :s RETURNING id"),
            {"t": agency.tenant, "s": shift, "p": person, "w": wave})).scalar_one()
        stamp = {"rules": version, "decided_at": (decided or now).isoformat()} if version else {}
        await events.record(
            conn, agency.tenant, "offer.sent", subject_type="offer", subject_id=str(offer),
            reason=f"Wave {wave}: by hand",
            data={"shift_id": str(shift), "caregiver_id": str(person), "wave": wave, **stamp})
        if message:
            sent = await gateway.notify(conn, agency.tenant, person, f"By hand, about {offer}",
                                        reason="Offering the shift (by hand)")
            await conn.execute(text("UPDATE offers SET message_id = :m WHERE id = :o"),
                               {"m": sent, "o": offer})
    return offer


async def hand_change(agency: Agency, changes: dict, **held) -> None:  # noqa: F811
    """A change of the rules that no check saw: its step, and the settings
    put to what it says, straight into the tables."""
    async with agency.db.transaction(agency.tenant) as conn:
        version = (await rulebook.read(conn, agency.tenant)).version + 1
        await events.record(
            conn, agency.tenant, "rules.changed", subject_type="rules",
            subject_id=str(agency.tenant), reason="By hand",
            data={"version": version, "changes": {
                name: {"old": old, "new": new} for name, (old, new) in changes.items()}})
    await settings(agency.db, agency.tenant, rules_version=version, **held)


async def not_asked(agency: Agency, shift: UUID) -> UUID:  # noqa: F811
    asked = await agency.offers(shift)
    return next(person for person in agency.spare if person not in asked)


# --- I32: waves ------------------------------------------------------------------------


@pytest.mark.parametrize(("then", "now"), [([2], [4]), ([4], [2])])
async def test_i32_goes_by_the_sizes_in_force_when_each_wave_was_sent(
        agency: Agency, then: list[int], now: list[int]) -> None:  # noqa: F811
    await change(agency, wave_sizes=then)
    first = await open_search(agency, 30)
    await change(agency, wave_sizes=now)
    second = await open_search(agency, 60)

    assert (await waves(agency, first), await waves(agency, second)) == (then, now)
    # One of the two waves is larger than one of the two versions allows.
    assert await broken(agency) == []


async def test_check_389_i32_a_wave_larger_than_the_size_in_force_is_found(
        agency: Agency) -> None:  # noqa: F811
    await change(agency, wave_sizes=[2])
    first = await open_search(agency, 30)
    await change(agency, wave_sizes=[4])
    second = await open_search(agency, 60)
    assert await broken(agency) == []

    await hand_offer(agency, first, await not_asked(agency, first), version=1)

    (found,) = await broken(agency)
    assert found.startswith("I32 a wave is larger than the size in force: 3 asked in wave 1")
    assert str(first) in found and str(second) not in found


async def test_check_389_i32_a_wave_past_the_end_of_the_list_in_force_is_found(
        agency: Agency) -> None:  # noqa: F811
    await change(agency, wave_sizes=[1, 1])
    shift = await open_search(agency, 30)
    await later(agency, 600)
    assert await waves(agency, shift) == [1, 1]
    await change(agency, wave_sizes=[1, 1, 1], no_show_search_time=45)
    assert await broken(agency) == []

    # Under the longer list a third wave is allowed ...
    await hand_offer(agency, shift, await not_asked(agency, shift), wave=3, version=2)
    assert await broken(agency) == []
    # ... and under the list of two it is not.
    other = await open_search(agency, 60)
    await hand_offer(agency, other, await not_asked(agency, other), wave=3, version=1)

    (found,) = await broken(agency)
    assert found.startswith("I32 a search has more waves than the list in force: wave 3")
    assert str(other) in found


async def test_i32_one_wave_is_chosen_by_one_version(agency: Agency) -> None:  # noqa: F811
    await change(agency, wave_sizes=[2])
    shift = await open_search(agency, 30)
    await change(agency, wave_sizes=[4])

    await hand_offer(agency, shift, await not_asked(agency, shift), version=2)

    (found,) = await broken(agency)
    assert found.startswith("I32 one wave was chosen by two versions of the rules")


# --- I33: the limit on offers ----------------------------------------------------------


async def three_searches(agency: Agency, limit: int) -> list[UUID]:  # noqa: F811
    """One person a wave: Meena, who knows the client, is every search's
    first choice until the limit rules her out."""
    await change(agency, wave_sizes=[1], offer_limit=limit)
    shifts = []
    for hours in (30, 60, 90):
        shifts.append(await open_search(agency, hours))
        await agency.worker().run_until_idle()
    return shifts


async def another_shift(agency: Agency) -> UUID:  # noqa: F811
    """A shift with no search, so that an offer made by hand is its only one."""
    return await agency.add_shift(START + timedelta(hours=200), None)


async def asked(agency: Agency, shifts: list[UUID]) -> list[UUID]:  # noqa: F811
    return [person for shift in shifts for person in await agency.offers(shift)]


async def test_check_389_i33_an_offer_sent_past_the_limit_in_force_is_found(
        agency: Agency, monkeypatch) -> None:  # noqa: F811
    shifts = await three_searches(agency, limit=2)
    other = agency.spare[0]
    assert await asked(agency, shifts) == [agency.meena, agency.meena, other]
    assert await broken(agency) == []

    # A third offer to Meena, with the send job's own check taken away.
    async def nobody_is(*_) -> bool:
        return False
    monkeypatch.setattr(shift_monitor, "over_the_limit", nobody_is)
    await hand_offer(agency, await another_shift(agency), agency.meena, version=1, message=True)
    await agency.worker().run_until_idle()

    (found,) = await broken(agency)
    assert found == (f"I33 a caregiver was sent more offers in 24 hours than the limit in "
                     f"force: {agency.meena} was sent 3, and the limit was 2")


async def test_i33_does_not_count_an_offer_the_send_job_stopped(agency: Agency) -> None:  # noqa: F811
    await three_searches(agency, limit=2)

    await hand_offer(agency, await another_shift(agency), agency.meena, version=1, message=True)
    await agency.worker().run_until_idle()

    assert len(await agency.events("offer.not_sent")) == 1
    assert await broken(agency) == []


async def test_i33_goes_by_the_limit_in_force_when_the_offer_was_sent(
        agency: Agency) -> None:  # noqa: F811
    shifts = await three_searches(agency, limit=3)
    assert await asked(agency, shifts) == [agency.meena] * 3

    await change(agency, offer_limit=1)     # nothing sent is taken back

    assert await broken(agency) == []


async def test_i33_judges_an_offer_that_went_while_the_limit_was_being_changed_by_the_larger(
        agency: Agency) -> None:  # noqa: F811
    """The send job read the limit as three and sent Meena's third offer; the
    change to two was already written and not yet committed. By the order of
    the steps the change comes first. It broke neither version it could have
    read, so it is not a break."""
    await change(agency, wave_sizes=[1], offer_limit=3)
    for hours in (30, 60):
        await open_search(agency, hours)
        await agency.worker().run_until_idle()
    third = await open_search(agency, 90)           # chosen, and not yet sent
    async with agency.db.transaction(agency.tenant) as saving:
        await rulebook.save(saving, agency.tenant, {"offer_limit": 2}, version=1)
        await agency.worker().run_until_idle()
    assert list(await agency.offers(third)) == [agency.meena]
    assert await agency.events("offer.not_sent") == []

    assert await broken(agency) == []

    # One more than the larger of the two is a break.
    fourth = await another_shift(agency)
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE tenants SET settings = settings - 'offer_limit' "
                                "WHERE id = :t"), {"t": agency.tenant})
    await hand_offer(agency, fourth, agency.meena, version=2, message=True)
    await agency.worker().run_until_idle()
    await settings(agency.db, agency.tenant, offer_limit=2)
    (found,) = await broken(agency)
    assert found.endswith("was sent 4, and the limit was 2")


async def test_i33_passes_an_offer_that_went_under_a_limit_raised_since_it_was_chosen(
        agency: Agency) -> None:  # noqa: F811
    """Two searches choose Meena at the same moment, each seeing one offer
    sent and a limit of two. Before either goes the limit is raised to three,
    and the send job, which reads the rules then, rightly lets both go. Three
    is more than the rules the waves read allowed, and it is not a break."""
    from tests.test_rules_offer_limit import at_once

    await change(agency, wave_sizes=[1], offer_limit=2)
    await open_search(agency, 30)
    await agency.worker().run_until_idle()
    first, second = await at_once(agency, 60, 90)
    await change(agency, offer_limit=3)

    await agency.worker().run_until_idle()

    assert [list(await agency.offers(shift)) for shift in (first, second)] == [
        [agency.meena], [agency.meena]]
    assert await agency.events("offer.not_sent") == []
    assert await broken(agency) == []


async def test_i33_counts_back_a_day_and_no_further(agency: Agency) -> None:  # noqa: F811
    shifts = await three_searches(agency, limit=3)
    await change(agency, offer_limit=2)
    await later(agency, DAY + 60)

    fourth = await open_search(agency, 150)
    await agency.worker().run_until_idle()

    assert list(await agency.offers(fourth)) == [agency.meena]
    assert await asked(agency, shifts) == [agency.meena] * 3
    assert await broken(agency) == []


# --- I34: quiet hours ------------------------------------------------------------------


@pytest.mark.parametrize(("version", "night_offers", "found"), [
    (1, False, False),    # nine at night, quiet from ten: allowed
    (2, False, True),     # nine at night, quiet from eight
    (2, True, False),     # ... and they have agreed to be asked at night
])
async def test_check_389_i34_an_offer_in_the_quiet_hours_in_force_is_found(
        agency: Agency, version: int, night_offers: bool, found: bool) -> None:  # noqa: F811
    await change(agency, quiet_hours={"until": 7})      # version 1: ten to seven
    await change(agency, quiet_hours={"from": 20})      # version 2: eight to seven
    person = agency.spare[3]
    await agency.all("UPDATE people SET attrs = attrs || CAST(:a AS jsonb) WHERE id = :p "
                     "RETURNING id", a=to_json({"urgent_offers": night_offers}), p=person)
    nine = datetime(2026, 1, 5, 21, 0, tzinfo=INDIA)

    offer = await hand_offer(agency, agency.shift, person, version=version, decided=nine)

    assert await broken(agency) == ([
        f"I34 someone who has not agreed to night-time offers was asked in quiet hours: "
        f"offer {offer}"] if found else [])


async def by_hand(agency: Agency, type: str, subject: str, *, version: int,  # noqa: F811
                  decided: datetime) -> None:
    async with agency.db.transaction(agency.tenant) as conn:
        await events.record(
            conn, agency.tenant, type, subject_type="by hand", subject_id=subject,
            reason="By hand", data={"rules": version, "decided_at": decided.isoformat()})


async def test_check_389_i34_a_note_in_the_quiet_hours_in_force_is_found(
        db: Database, tenant: UUID) -> None:
    care = await left_at(db, tenant, 10, None)        # 3:30 am: moved to six
    await change(care, quiet_hours={"until": 8})
    await at(care, 12.6)                              # 6:06, inside a night that ends at eight
    assert len(await care.events("care.note_sent")) == 1
    # It went in what are now quiet hours, and it had been moved to that time.
    assert await broken(care) == []

    # Another note, which nothing moved, at the same moment.
    another = str(uuid4())
    await by_hand(care, "care.note_sent", another, version=1,
                  decided=datetime(2026, 1, 6, 6, 6, tzinfo=INDIA))

    assert await broken(care) == [
        f"I34 a family was written to in quiet hours: care.note_sent for {another}"]


async def test_check_389_i34_a_familys_line_in_the_quiet_hours_in_force_is_found(
        db: Database, tenant: UUID) -> None:
    care = await line_due(db, tenant, 15, None)       # moved at 10:30 pm, to six
    await change(care, quiet_hours={"until": 8})
    await at(care, LEFT + 22.6)                       # 6:06
    assert len(await care.events("care.family_told")) == 1
    assert await broken(care) == []

    another = str(uuid4())
    await by_hand(care, "care.family_told", another, version=1,
                  decided=datetime(2026, 1, 6, 6, 6, tzinfo=INDIA))

    assert await broken(care) == [
        f"I34 a family was written to in quiet hours: care.family_told for {another}"]


@pytest.mark.parametrize(("hour", "found"), [(21, True), (19, False)])
async def test_check_389_i34_a_weekly_question_in_the_quiet_hours_in_force_is_found(
        agency: Agency, hour: int, found: bool) -> None:  # noqa: F811
    await change(agency, quiet_hours={"from": 20})
    week = str(uuid4())

    await by_hand(agency, "care.weekly_asked", week, version=1,
                  decided=datetime(2026, 1, 5, hour, 30, tzinfo=INDIA))

    assert await broken(agency) == ([
        f"I34 a family was written to in quiet hours: care.weekly_asked for {week}"]
        if found else [])


# The same four, made by the product itself with its one guard taken away: the
# rules say it is never quiet. What the rule reads (each step's type, the
# version it names and the moment it read the clock) is then what the product
# wrote.


def never_quiet(monkeypatch):
    patch = monkeypatch.context()
    quiet = patch.__enter__()
    quiet.setattr(rulebook.Rules, "quiet", lambda self, hour: False)
    return patch


async def test_i34_finds_a_real_offer_made_at_night_with_the_guard_taken_away(
        db: Database, tenant: UUID, monkeypatch) -> None:
    from tests.agency import build_agency

    await settings(db, tenant, wave_sizes=[2])
    night = await build_agency(db, tenant, START, spares=4)
    await night.advance(6 * 3600)                    # half past eleven at night
    # Only Meena has agreed to be asked at night.
    await night.all("UPDATE people SET attrs = attrs || CAST(:a AS jsonb) WHERE id <> :m "
                    "AND role = 'caregiver' RETURNING id",
                    a=to_json({"urgent_offers": False}), m=night.meena)
    await change(night, quiet_hours={"until": 7})

    first = await open_search(night, 30)             # with the guard: Meena only
    assert list(await night.offers(first)) == [night.meena]
    assert await broken(night) == []

    patch = never_quiet(monkeypatch)
    second = await open_search(night, 60)
    patch.__exit__(None, None, None)

    asked_at_night = [person for person in await night.offers(second) if person != night.meena]
    assert len(asked_at_night) == 1
    (found,) = await broken(night)
    assert found.startswith("I34 someone who has not agreed to night-time offers was asked")


async def test_i34_finds_a_real_note_sent_at_night_with_the_guard_taken_away(
        db: Database, tenant: UUID, monkeypatch) -> None:
    patch = never_quiet(monkeypatch)
    care = await left_at(db, tenant, 10, {"until": 7})      # 3:30 am
    await at(care, 10.7)
    patch.__exit__(None, None, None)

    assert len(await care.events("care.note_sent")) == 1
    (found,) = await broken(care)
    assert found.startswith("I34 a family was written to in quiet hours: care.note_sent for ")


async def test_i34_finds_a_real_line_sent_at_night_with_the_guard_taken_away(
        db: Database, tenant: UUID, monkeypatch) -> None:
    patch = never_quiet(monkeypatch)
    care = await line_due(db, tenant, 15, {"until": 7})     # 10:30 pm
    patch.__exit__(None, None, None)

    assert len(await care.events("care.family_told")) == 1
    (found,) = await broken(care)
    assert found.startswith("I34 a family was written to in quiet hours: care.family_told for ")


async def test_i34_finds_a_real_weekly_question_asked_at_night_with_the_guard_taken_away(
        db: Database, tenant: UUID, monkeypatch) -> None:
    care = await weekly_agency(db, tenant, 22)
    await change(care, quiet_hours={"until": 7})
    patch = never_quiet(monkeypatch)
    await at(care, 72 + 22 - 17.5 + 0.1)                    # three days on, at ten at night
    patch.__exit__(None, None, None)

    assert len(await care.events("care.weekly_asked")) == 1
    (found,) = await broken(care)
    assert found.startswith("I34 a family was written to in quiet hours: care.weekly_asked for ")


# --- I35: the history adds up ----------------------------------------------------------


async def test_i35_and_i36_pass_real_changes_and_read_only_this_agencys(
        agency: Agency, db: Database) -> None:  # noqa: F811
    from kinshift import tenants

    await change(agency, wave_wait=5)
    await change(agency, rate_card={"night": 1200, "full": None}, areas={"Sector 21": False})
    with pytest.raises(rulebook.NotAllowed):
        await change(agency, wave_wait=1)
    await change(agency, quiet_hours={"from": 21}, offer_limit=3)
    async with db.transaction() as conn:
        other = await tenants.create(conn, name="Other agency", kind="test")
    try:
        async with db.transaction(other) as conn:
            await rulebook.save(conn, other, {"wave_wait": 7}, version=0)

        assert await broken(agency) == []
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, other)


async def test_check_389_i35_a_version_with_no_change_behind_it_is_found(
        agency: Agency) -> None:  # noqa: F811
    await change(agency, wave_wait=5)

    await settings(agency.db, agency.tenant, rules_version=3)

    (found,) = await broken(agency)
    assert found == ("I35 the versions of the rules do not go up by one: the rules are at "
                     "version 3 and the changes are numbered [1]")


async def test_check_389_i35_a_rule_changed_with_no_step_is_found(agency: Agency) -> None:  # noqa: F811
    await change(agency, wave_wait=5)
    await change(agency, search_time=60)

    await settings(agency.db, agency.tenant, wave_wait_minutes=7)

    (found,) = await broken(agency)
    assert found == ("I35 a change of the rules does not join the one after it: version 1 "
                     "left wave_wait as 5, and the next change found 7")


async def test_check_389_i35_a_change_that_does_not_start_where_the_last_ended_is_found(
        agency: Agency) -> None:  # noqa: F811
    await change(agency, wave_wait=5)

    await hand_change(agency, {"wave_wait": (4, 6)}, wave_wait_minutes=6)

    (found,) = await broken(agency)
    assert found == ("I35 a change of the rules does not join the one after it: version 1 "
                     "left wave_wait as 5, and the next change found 4")


async def test_check_389_i35_a_change_that_changes_nothing_is_found(agency: Agency) -> None:  # noqa: F811
    await change(agency, wave_wait=5)

    await hand_change(agency, {"wave_wait": (5, 5)})

    (found,) = await broken(agency)
    assert found == ("I35 a change of the rules lists what it did not change, or changed "
                     "nothing: version 2")


async def test_check_389_i35_a_step_that_names_a_version_that_never_was_is_found(
        agency: Agency) -> None:  # noqa: F811
    await change(agency, wave_wait=5)

    await hand_offer(agency, agency.shift, agency.spare[0], version=2)

    (found,) = await broken(agency)
    assert found.startswith("I35 a step names a version of the rules that never was")


# --- I36: every version would pass the check -------------------------------------------


async def test_check_389_i36_a_value_outside_its_range_is_found(agency: Agency) -> None:  # noqa: F811
    await change(agency, search_time=60)

    await hand_change(agency, {"wave_wait": (rulebook.WAVE_WAIT, 1)}, wave_wait_minutes=1)
    await change(agency, offer_limit=3)       # and a good change after it

    (found,) = await broken(agency)
    assert found.startswith("I36 a change of the rules would not pass the check: version 2, ")
    assert rulebook.MAY_BE["wave_wait"] in found


async def test_check_389_i36_values_that_do_not_fit_each_other_are_found(
        agency: Agency) -> None:  # noqa: F811
    # Twenty minutes is inside its range. Three waves of it are not inside
    # the half hour a search gets after a no-show.
    await hand_change(agency, {"wave_wait": (rulebook.WAVE_WAIT, 20)}, wave_wait_minutes=20)

    (found,) = await broken(agency)
    assert found.startswith("I36 a change of the rules would not pass the check: version 1, ")


async def test_check_389_i36_a_bad_change_the_simulated_owner_got_saved_is_found(
        agency: Agency) -> None:  # noqa: F811
    async with agency.db.transaction(agency.tenant) as conn:
        await events.record(conn, agency.tenant, "sim.bad_rules_saved", subject_type="rules",
                            subject_id=str(agency.tenant), reason="By hand", data={})

    (found,) = await broken(agency)
    assert found.startswith("I36 a simulated owner's bad change of the rules was saved")


# --- I11 and I13 by the rules in force (check 390) --------------------------------------


@pytest.fixture
async def desk(db: Database, tenant: UUID) -> Agency:
    return await build_desk(db, tenant)


async def quoted(desk: Agency) -> tuple[UUID, UUID]:
    """One family told the night price before it changed, one after."""
    first = await new_family(desk)
    await desk.says(first, NIGHT)
    await change(desk, rate_card={"night": 1200})
    second = await new_family(desk)
    await desk.says(second, NIGHT)
    return first, second


async def test_check_390_i11_passes_a_price_told_before_the_card_changed(desk: Agency) -> None:
    first, second = await quoted(desk)

    assert ((await enquiry_of(desk, first)).price_told,
            (await enquiry_of(desk, second)).price_told) == (1000, 1200)
    assert await broken(desk, ("I11",)) == []


@pytest.mark.parametrize(("amount", "version", "found"), [
    (1000, 0, False),     # the card then
    (1200, 1, False),     # the card now
    (1100, 1, True),      # on neither card
    (1200, 0, True),      # the card now, told by rules that did not have it yet
    (1000, 1, True),      # the card then, told by rules that no longer had it
])
async def test_check_390_i11_fails_a_price_the_rules_it_was_told_by_did_not_have(
        desk: Agency, amount: int, version: int, found: bool) -> None:
    first, _ = await quoted(desk)
    enquiry = (await enquiry_of(desk, first)).id

    async with desk.db.transaction(desk.tenant) as conn:
        await events.record(
            conn, desk.tenant, "enquiry.quoted", subject_type="enquiry",
            subject_id=str(enquiry), reason="By hand",
            data={"hours": "night", "amount": amount,
                  "line": enquiries.rate_line("night", amount),
                  **({"rules": version} if version else {})})

    assert await broken(desk, ("I11",)) == ([
        f"I11 a price told is not the rate card's: {enquiry} was told "
        f"{enquiries.rate_line('night', amount)!r}"] if found else [])


async def test_check_390_i13_passes_a_callback_offered_before_the_hours_changed(
        desk: Agency) -> None:
    family = await choosing(desk)                         # offered six and half past
    await change(desk, office_hours={"closes": 18})
    assert await broken(desk, ("I13",)) == []

    await desk.says(family, SECOND)                       # and takes one after the change

    # Half past six is outside the hours now. It was inside them when offered.
    assert (await enquiry_of(desk, family)).callback_at == HALF_PAST_SIX
    assert await broken(desk, ("I13",)) == []


async def test_check_390_i13_fails_a_callback_the_hours_it_was_offered_by_did_not_have(
        desk: Agency) -> None:
    before = await choosing(desk)                         # offered six and half past
    await desk.says(before, SECOND)
    await change(desk, office_hours={"closes": 18})
    after = await choosing(desk)                          # offered times before six
    theirs = await enquiry_of(desk, after)
    assert all(datetime.fromisoformat(time).astimezone(INDIA).hour < 18
               for time in theirs.offered)
    assert await broken(desk, ("I13",)) == []

    # Six o'clock was offered to the first family, under the old hours. It
    # was never offered to this one.
    await desk.all("UPDATE enquiries SET callback_at = :at WHERE id = :e RETURNING id",
                   at=SIX, e=theirs.id)

    assert await broken(desk, ("I13",)) == [
        f"I13 a callback is outside office hours or off the half hour: {theirs.id} at Mon 18:00"]
    # And a time no hours of the agency's ever had.
    await desk.all("UPDATE enquiries SET callback_at = :at WHERE id = :e RETURNING id",
                   at=SIX + timedelta(hours=3), e=theirs.id)
    assert await broken(desk, ("I13",)) == [
        f"I13 a callback is outside office hours or off the half hour: {theirs.id} at Mon 21:00"]
