"""A simulated owner who changes the rules in the middle of a run (spec 013,
section 3.8).

It is there to test three things against everything else that is going on:
a change takes effect from the next decision and never touches one already
made, a change that is not allowed is refused whole, and a change made from
an old reading is refused.

Like the other simulated people it changes no row itself. Each change is one
job that calls `rulebook.save`, the function the API calls. Some of its
changes are bad on purpose: outside a range, naming no rule the agency has,
or carrying an old version.

The dice are keyed on the seed, the day and which change of the day it is,
never on a database id, so a seed gives the same owner every time.
"""

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncConnection

from kinshift import events, jobs, rulebook
from kinshift.jobs import Job
from kinshift.sim import roll

A_DAY = 24 * 3600
CHANGES_A_DAY = 4
BAD_SHARE = 0.3

# Changes that are each inside their rule's range. Whether one is saved still
# depends on the rules it meets: four waves twelve minutes apart do not fit
# inside a half-hour search, and that is refused, as it should be.
GOOD: dict[str, tuple[Any, ...]] = {
    "wave_sizes": ([2, 4], [1, 2, 3], [5], [4, 8], [3, 5, 10], [2, 2, 2, 2]),
    "wave_wait": (4, 5, 8, 10, 12),
    "search_time": (40, 45, 60, 90),
    "no_show_search_time": (25, 30, 45),
    "quiet_hours": ({"from": 21}, {"until": 7}, {"from": 23, "until": 5},
                    {"from": 22, "until": 6}, {"from": 20, "until": 8}),
    "offer_limit": (1, 2, 3, None),
    "rate_card": ({"night": 1100}, {"day": 950}, {"full": 1800}, {"full": None},
                  {"day": 900, "night": 1000, "full": 1700}),
    "office_hours": ({"closes": 18}, {"opens": 10}, {"opens": 8, "closes": 20},
                     {"opens": 9, "closes": 19}),
    # A family approves a replacement (spec 014): on with a wait, and off again.
    "family_approval": (10, 15, 30, None),
}
# Changes that must never be saved, each with one thing wrong.
BAD: tuple[dict[str, Any], ...] = (
    {"wave_wait": 1},
    {"wave_wait": 10.0},
    {"family_approval": 4},
    {"family_approval": True},
    {"wave_sizes": []},
    {"wave_sizes": [3, 0]},
    {"wave_sizes": [1, 1, 1, 1, 1, 1]},
    {"search_time": 500},
    {"no_show_search_time": 5},
    {"quiet_hours": {"from": 12}},
    {"quiet_hours": {"until": 11}},
    {"offer_limit": 0},
    {"offer_limit": 21},
    {"rate_card": {"night": 5}},
    {"rate_card": {"evening": 800}},
    {"office_hours": {"opens": 20}},
    {"office_hours": {"opens": 12, "closes": 13}, "wave_wait": True},
    {"areas": {"Nowhere at all": True}},
    {"colour": "lime"},
    {},
    # A good part does not carry a bad one through.
    {"wave_wait": 5, "search_time": 5},
    # Each alone is inside its range; together they do not fit.
    {"wave_sizes": [1, 1, 1, 1, 1], "wave_wait": 60, "search_time": 60},
)


async def add(conn: AsyncConnection, tenant_id: UUID, settings: dict, days: int) -> None:
    """Set every change of the run, each at a moment the seed fixes."""
    seed = settings.get("sim_seed", 0)
    for day in range(days):
        for nth in range(CHANGES_A_DAY):
            at = day * A_DAY + roll(seed, "rules", day, nth, "when") * A_DAY
            await jobs.enqueue(conn, tenant_id, "sim_rules", {"day": day, "nth": nth},
                               delay_seconds=at)


def chosen(seed: int, day: int, nth: int, rules: rulebook.Rules) -> tuple[str, dict, int]:
    """What this owner tries: what it means ("good", "bad" or "stale"), the
    change, and the version it says it read."""
    key = ("rules", day, nth)
    kind = roll(seed, *key, "kind")
    if kind < BAD_SHARE:
        bad = BAD[int(roll(seed, *key, "which") * len(BAD))]
        return "bad", dict(bad), rules.version
    names = [*GOOD, "areas"] if rules.area_list else list(GOOD)
    name = names[int(roll(seed, *key, "rule") * len(names))]
    pick = roll(seed, *key, "value")
    if name == "areas":
        # One area turned off, or one that is off turned on again. Never the
        # last one on: that would be a bad change, and this is a good one.
        area = rules.area_list[int(pick * len(rules.area_list))]
        on = area not in rules.areas
        if not on and len(rules.areas) == 1:
            area, on = rules.areas[0], True
        change: dict[str, Any] = {"areas": {area: on}}
    else:
        change = {name: GOOD[name][int(pick * len(GOOD[name]))]}
    if rules.version and kind > 0.9:
        # A second tab, left open since before the last change.
        return "stale", change, rules.version - 1
    return "good", change, rules.version


async def act(conn: AsyncConnection, job: Job) -> None:
    """One change, tried once. A refusal is the system working: it is noted,
    with what the owner meant, and nothing else has changed."""
    from kinshift import tenants

    tenant_id = job.tenant_id
    settings = await tenants.settings(conn, tenant_id)
    now = await rulebook.read(conn, tenant_id)
    meant, change, version = chosen(settings.get("sim_seed", 0), job.payload["day"],
                                    job.payload["nth"], now)
    try:
        # A savepoint, so that a refusal undoes the save's lock on the
        # agency's row while this job itself still finishes.
        async with conn.begin_nested():
            saved = await rulebook.save(conn, tenant_id, change, version=version)
    except rulebook.Stale:
        refused = "stale"
    except rulebook.NotAllowed:
        refused = "not allowed"
    else:
        if meant != "good":
            # This must never be written. The rules after a run look for it.
            await events.record(
                conn, tenant_id, "sim.bad_rules_saved", subject_type="rules",
                subject_id=str(tenant_id), reason=f"A {meant} change of the rules was saved",
                data={"meant": meant, "names": sorted(change), "version": saved.version})
        return
    await events.record(
        conn, tenant_id, "sim.rules_refused", subject_type="rules", subject_id=str(tenant_id),
        reason="A simulated owner's change of the rules was refused",
        data={"meant": meant, "refused": refused, "names": sorted(change)})
