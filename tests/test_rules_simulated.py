"""Spec 013, check 388: whole made-up days in which a simulated owner changes
the rules, with everything else going on. No run breaks a rule, every bad
change is refused, and good changes really are made.

The 300 runs with three workers are made with `scripts/run_simulation.py
--rules`; these are the few that run with the tests.
"""

from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import front_desk, rulebook, sim_rules, simulator
from kinshift.db import Database, from_json
from kinshift.jobs import Job
from kinshift.simulator import Outcome, run_scenario
from tests.care import settings
from tests.test_invariants import pooled  # noqa: F401

RULES = rulebook.rules_from(front_desk.DEMO_FACTS, "Asia/Kolkata")


def total(outcomes: list[Outcome], name: str) -> dict[str, int]:
    summed: dict[str, int] = {}
    for outcome in outcomes:
        for key, count in getattr(outcome, name).items():
            summed[key] = summed.get(key, 0) + count
    return summed


@pytest.mark.parametrize("seed", range(40, 46))
async def test_check_388_a_day_with_the_rules_changing_breaks_no_rule(
        pooled: Database, seed: int) -> None:  # noqa: F811
    outcome = await run_scenario(pooled, seed=seed, workers=3, owner=True, families=12,
                                 care=True, rules=True)

    assert outcome.violations == [], f"seed {seed}"
    assert outcome.bad_rules_saved == 0
    assert sum(outcome.rules_changed.values()) > 0, "the rules really were changed"
    assert outcome.needed_cover > 0 and outcome.enquiries > 0


async def test_check_388_bad_changes_are_tried_and_every_one_is_refused(
        pooled: Database) -> None:  # noqa: F811
    outcomes = [await run_scenario(pooled, seed=seed, rules=True) for seed in range(50, 56)]

    assert [outcome.violations for outcome in outcomes] == [[]] * 6
    refused = total(outcomes, "rules_refused")
    assert refused.get("bad", 0) >= 6, refused
    assert sum(outcome.bad_rules_saved for outcome in outcomes) == 0
    assert len(total(outcomes, "rules_changed")) >= 5, "several rules, not one"


async def test_the_same_seed_gives_the_same_changes_twice(pooled: Database) -> None:  # noqa: F811
    first = await run_scenario(pooled, seed=41, rules=True)
    again = await run_scenario(pooled, seed=41, rules=True)

    assert first.summary() == again.summary()
    assert (first.rules_changed, first.rules_refused) == (
        again.rules_changed, again.rules_refused)


async def test_a_day_without_the_owner_changes_no_rule(pooled: Database) -> None:  # noqa: F811
    outcome = await run_scenario(pooled, seed=41)

    assert (outcome.rules_changed, outcome.rules_refused, outcome.bad_rules_saved,
            outcome.offers_not_sent) == ({}, {}, 0, 0)


# --- the simulated owner's own choices, with no database -------------------------------


def test_every_bad_change_on_the_list_is_refused_by_the_check() -> None:
    for bad in sim_rules.BAD:
        new, problems = rulebook.check(RULES, bad)
        assert new is None and problems, bad


def test_every_good_value_on_the_list_is_inside_its_rules_range() -> None:
    """Each alone, against the rules with nothing changed, is either saved or
    refused only for clashing with another rule."""
    for name, values in sim_rules.GOOD.items():
        for value in values:
            new, problems = rulebook.check(RULES, {name: value})
            assert new is not None or all(" and " in problem for problem in problems), (
                name, value, problems)


def test_the_owner_tries_good_bad_and_stale_changes_and_every_rule() -> None:
    later = rulebook.rules_from(front_desk.DEMO_FACTS | {"rules_version": 3}, "Asia/Kolkata")
    tried = [sim_rules.chosen(seed, day, nth, later)
             for seed in range(60) for day in range(2) for nth in range(sim_rules.CHANGES_A_DAY)]

    assert {meant for meant, _, _ in tried} == {"good", "bad", "stale"}
    assert {name for meant, change, _ in tried if meant == "good"
            for name in change} == set(rulebook.NAMES)
    assert all(version == 3 for meant, _, version in tried if meant != "stale")
    assert all(version == 2 for meant, _, version in tried if meant == "stale")
    # The same dice, the same choice.
    assert sim_rules.chosen(7, 1, 2, later) == sim_rules.chosen(7, 1, 2, later)
    # With nothing changed yet there is no older version to have read.
    assert "stale" not in {sim_rules.chosen(seed, 0, 0, RULES)[0] for seed in range(200)}


def test_a_good_change_never_turns_the_last_area_off() -> None:
    one_left = rulebook.rules_from(
        front_desk.DEMO_FACTS | {"areas_served": ["Sector 21"],
                                 "areas_all": front_desk.DEMO_FACTS["areas_served"]},
        "Asia/Kolkata")
    for seed in range(300):
        meant, change, _ = sim_rules.chosen(seed, 0, 0, one_left)
        if meant == "good" and "areas" in change:
            new, problems = rulebook.check(one_left, change)
            assert new is not None, (change, problems)


# --- what the owner writes down ---------------------------------------------------------


@pytest.mark.parametrize(("meant", "change", "version", "refused"), [
    ("bad", {"wave_wait": 1}, 0, "not allowed"),
    ("stale", {"wave_wait": 5}, 7, "stale"),
    # Good in itself, and three waves of it do not fit a search after a no-show.
    ("good", {"wave_wait": 20}, 0, "not allowed"),
])
async def test_a_refusal_is_written_down_with_what_the_owner_meant(
        db: Database, tenant: UUID, monkeypatch, meant: str, change: dict, version: int,
        refused: str) -> None:
    await settings(db, tenant, **front_desk.DEMO_FACTS)
    monkeypatch.setattr(sim_rules, "chosen", lambda *_: (meant, change, version))
    job = Job(id=1, tenant_id=tenant, kind="sim_rules", payload={"day": 0, "nth": 0},
              attempts=1, max_attempts=5)
    async with db.transaction(tenant) as conn:
        await sim_rules.act(conn, job)
        outcome = await simulator.measure(conn, tenant, 0, {})
        (step,) = (await conn.execute(text(
            "SELECT data FROM events WHERE type = 'sim.rules_refused'"))).all()
        now = await rulebook.read(conn, tenant)

    assert from_json(step.data) == {"meant": meant, "refused": refused, "names": ["wave_wait"]}
    assert (outcome.rules_refused, outcome.rules_changed, outcome.bad_rules_saved) == (
        {meant: 1}, {}, 0)
    assert (now.version, now.wave_wait) == (0, 10)


# --- the owner's own alarm --------------------------------------------------------------


@pytest.mark.parametrize(("meant", "alarm"), [("bad", True), ("stale", True), ("good", False)])
async def test_a_change_meant_to_be_refused_that_is_saved_is_written_down_and_found(
        db: Database, tenant: UUID, monkeypatch, meant: str, alarm: bool) -> None:
    """Every bad change on the list is refused, so the alarm never rings in a
    run. Here a change the check allows is called bad, which is what a hole in
    the check would look like from the simulated owner's side."""
    await settings(db, tenant, **front_desk.DEMO_FACTS)
    monkeypatch.setattr(sim_rules, "chosen", lambda *_: (meant, {"wave_wait": 5}, 0))
    job = Job(id=1, tenant_id=tenant, kind="sim_rules", payload={"day": 0, "nth": 0},
              attempts=1, max_attempts=5)
    async with db.transaction(tenant) as conn:
        await sim_rules.act(conn, job)

        found = [rule for rule in await simulator.check(conn, tenant) if rule.startswith("I36")]
        outcome = await simulator.measure(conn, tenant, 0, {})
    assert (len(found), outcome.bad_rules_saved) == ((1, 1) if alarm else (0, 0))
    assert outcome.rules_changed == {"wave_wait": 1}
