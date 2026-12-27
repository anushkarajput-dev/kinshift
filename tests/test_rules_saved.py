"""Spec 013, checks 361 to 366: saving a change to the rules.

The save locks the agency's own row and nothing else, refuses a change made
from an old reading, checks the change again and records one step.
"""

import asyncio
from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import events, front_desk, rulebook, shift_monitor
from kinshift.db import Database, from_json
from kinshift.locks import lock_person
from tests.agency import CANCEL, Agency, build_agency
from tests.care import settings

START = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)  # 5:30 pm in India


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    await settings(db, tenant, **front_desk.DEMO_FACTS)
    return await build_agency(db, tenant, START)


async def save(agency: Agency, change: dict, version: int) -> rulebook.Rules:
    # No agency is set for the transaction: the save names its own.
    async with agency.db.transaction(agency.tenant) as conn:
        return await rulebook.save(conn, agency.tenant, change, version=version)


async def rules(agency: Agency) -> rulebook.Rules:
    async with agency.db.transaction(agency.tenant) as conn:
        return await rulebook.read(conn, agency.tenant)


async def steps(agency: Agency) -> list:
    return await agency.events("rules.changed")


async def test_check_361_a_good_change_is_saved_with_one_step(agency: Agency) -> None:
    before = await rules(agency)
    assert before.version == 0

    saved = await save(agency, {"wave_wait": 5, "quiet_hours": {"from": 20},
                                "offer_limit": 4}, 0)

    now = await rules(agency)
    assert now == saved
    assert (now.version, now.wave_wait, now.quiet_from, now.quiet_until, now.offer_limit) == (
        1, 5, 20, 6, 4)
    # Nothing else moved, and the front desk still reads its own facts there.
    assert (now.wave_sizes, now.search_time, dict(now.rate_card), now.areas) == (
        before.wave_sizes, before.search_time, dict(before.rate_card), before.areas)
    (step,) = await steps(agency)
    assert step.reason == ("The owner changed wait between waves, quiet hours and offers to "
                           "one caregiver")
    data = from_json(step.data)
    assert data["version"] == 1
    assert data["changes"] == {
        "wave_wait": {"old": 10, "new": 5, "was": "10 minutes", "now": "5 minutes"},
        "quiet_hours": {"old": {"from": 22, "until": 6}, "new": {"from": 20, "until": 6},
                        "was": "10 pm to 6 am", "now": "8 pm to 6 am"},
        "offer_limit": {"old": None, "new": 4, "was": "No limit", "now": "4 in any 24 hours"},
    }


async def test_check_361_made_to_fail_after_the_save_nothing_is_there(agency: Agency) -> None:
    with pytest.raises(RuntimeError, match="after the save"):
        async with agency.db.transaction(agency.tenant) as conn:
            await rulebook.save(conn, agency.tenant, {"wave_wait": 5}, version=0)
            raise RuntimeError("after the save")

    assert (await rules(agency)).wave_wait == 10
    assert (await rules(agency)).version == 0
    assert await steps(agency) == []


async def test_check_362_a_change_that_changes_nothing_saves_nothing(agency: Agency) -> None:
    same = await save(agency, {"wave_wait": 10, "wave_sizes": [3, 5, 10],
                               "offer_limit": None, "rate_card": {"day": 900}}, 0)

    assert same.version == 0
    assert (await rules(agency)).version == 0
    assert await steps(agency) == []
    # And after a real change, saying the same thing again is nothing too.
    await save(agency, {"wave_wait": 5}, 0)
    again = await save(agency, {"wave_wait": 5}, 1)
    assert again.version == 1 and len(await steps(agency)) == 1


async def test_check_363_a_change_from_an_old_reading_is_refused(agency: Agency) -> None:
    await save(agency, {"wave_wait": 5}, 0)

    with pytest.raises(rulebook.Stale) as refused:
        await save(agency, {"search_time": 60}, 0)

    assert str(refused.value) == rulebook.STALE
    now = await rules(agency)
    assert (now.version, now.wave_wait, now.search_time) == (1, 5, 45)
    assert len(await steps(agency)) == 1
    # A version from the future is no better, and neither is one that is not a number.
    for version in (2, -1, "1", True, None, 1.0):
        with pytest.raises(rulebook.Stale):
            await save(agency, {"search_time": 60}, version)
    assert (await rules(agency)).search_time == 45


async def test_a_change_that_fails_the_check_saves_nothing_of_it(agency: Agency) -> None:
    with pytest.raises(rulebook.NotAllowed) as refused:
        await save(agency, {"wave_wait": 5, "offer_limit": 2, "search_time": 5}, 0)

    assert refused.value.problems == [
        "Search time: a whole number of minutes from 10 to 240."]
    now = await rules(agency)
    assert (now.version, now.wave_wait, now.offer_limit) == (0, 10, None)
    assert await steps(agency) == []


async def test_check_364_the_save_waits_on_the_agencys_row_and_judges_what_it_finds(
        agency: Agency) -> None:
    async with agency.db.transaction(agency.tenant) as conn:
        # The first save is made and not yet committed.
        await rulebook.save(conn, agency.tenant, {"wave_wait": 5}, version=0)
        second = asyncio.create_task(save(agency, {"search_time": 60}, 0))
        finished, _ = await asyncio.wait({second}, timeout=0.5)
        assert not finished, "the second save waits for the first one's lock on the row"

    # Let go, it finishes, and it has judged the version it found then: of two
    # changes carrying the same version, one is saved.
    with pytest.raises(rulebook.Stale):
        await asyncio.wait_for(second, 5)
    now = await rules(agency)
    assert (now.version, now.wave_wait, now.search_time) == (1, 5, 45)
    assert len(await steps(agency)) == 1


async def test_check_364_let_go_without_a_change_the_waiting_save_goes_through(
        agency: Agency) -> None:
    async with agency.db.transaction() as conn:
        # Whoever else changes the agency's row (its clock, say) holds it too.
        await conn.execute(text("UPDATE tenants SET name = name WHERE id = :t"),
                           {"t": agency.tenant})
        waiting = asyncio.create_task(save(agency, {"search_time": 60}, 0))
        finished, _ = await asyncio.wait({waiting}, timeout=0.5)
        assert not finished

    saved = await asyncio.wait_for(waiting, 5)
    assert (saved.version, saved.search_time) == (1, 60)


async def test_check_365_a_save_takes_no_person_shift_or_case_lock(agency: Agency) -> None:
    await agency.says(agency.meena, CANCEL)
    for _ in range(5):                     # every wave, then the deadline: a case is opened
        await agency.advance(600)
        await agency.worker().run_until_idle()
    (case,) = await agency.cases()

    async with agency.db.transaction(agency.tenant) as conn:
        await lock_person(conn, agency.meena)
        await lock_person(conn, agency.family)
        await shift_monitor.lock_shift(conn, agency.shift)
        await conn.execute(text("SELECT 1 FROM cases WHERE id = :c FOR UPDATE"), {"c": case.id})
        # And a step of this agency's is written and not yet committed: every
        # row an agency owns points at the agency's row.
        await events.record(conn, agency.tenant, "test.held")

        saved = await asyncio.wait_for(save(agency, {"wave_wait": 5}, 0), 5)

    assert saved.version == 1


async def test_check_365_a_wave_is_sent_while_a_save_is_held_open(agency: Agency) -> None:
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE shifts SET status = 'open', caregiver_id = NULL "
                                "WHERE id = :s"), {"s": agency.shift})
    async with agency.db.transaction(agency.tenant) as conn:
        await rulebook.save(conn, agency.tenant, {"wave_sizes": [1]}, version=0)

        # A search starts and sends its first wave, in another transaction,
        # while the save is still open: offers, steps and messages are all
        # written, each pointing at the agency's row.
        async def search() -> None:
            async with agency.db.transaction(agency.tenant) as other:
                await shift_monitor.start_search(other, agency.tenant, agency.shift)

        await asyncio.wait_for(search(), 5)

        # It read the rules that were committed: three people, not one.
        assert len(await agency.offers()) == 3

    assert (await rules(agency)).wave_sizes == (1,)


async def test_check_366_the_history_lists_every_change_and_rebuilds_every_version(
        agency: Agency) -> None:
    read = [await rules(agency)]
    for version, change in enumerate([
            {"wave_wait": 5, "offer_limit": 2},
            {"rate_card": {"night": 1200, "full": None}, "areas": {
                front_desk.DEMO_FACTS["areas_served"][0]: False}},
            {"wave_wait": 8, "office_hours": {"closes": 18}, "offer_limit": None}]):
        await agency.advance(60)
        read.append(await save(agency, change, version))

    async with agency.db.transaction(agency.tenant) as conn:
        history = await rulebook.history(conn, agency.tenant)

    assert [step["version"] for step in history] == [3, 2, 1], "newest first"
    assert [sorted(step["changes"]) for step in history] == [
        ["offer_limit", "office_hours", "wave_wait"], ["areas", "rate_card"],
        ["offer_limit", "wave_wait"]]
    assert history[0]["at"] > history[1]["at"] > history[2]["at"]
    now = read[-1]
    for version, was in enumerate(read):
        assert rulebook.rules_at(now, history, version) == was
    # Each change's old value is what the change before it left.
    assert history[0]["changes"]["wave_wait"] == {
        "old": 5, "new": 8, "was": "5 minutes", "now": "8 minutes"}
    assert history[2]["changes"]["wave_wait"]["new"] == 5


async def test_another_agencys_rules_are_not_read_or_changed(db: Database, agency: Agency,
                                                             ) -> None:
    from kinshift import tenants

    async with db.transaction() as conn:
        other = await tenants.create(conn, name="Other agency", kind="test",
                                     clock_mode="manual", manual_now=START,
                                     settings=dict(front_desk.DEMO_FACTS))
    try:
        await save(agency, {"wave_wait": 5}, 0)
        async with db.transaction(other) as conn:
            theirs = await rulebook.read(conn, other)
            assert (theirs.version, theirs.wave_wait) == (0, 10)
            assert await rulebook.history(conn, other) == []
            # Fenced: the first agency's step cannot be seen from here at all.
            seen = (await conn.execute(text(
                "SELECT count(*) FROM events WHERE type = 'rules.changed'"))).scalar_one()
            assert seen == 0
            await rulebook.save(conn, other, {"wave_wait": 7}, version=0)
        assert (await rules(agency)).wave_wait == 5
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, other)
