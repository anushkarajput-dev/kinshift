"""Spec 013, checks 383 to 386: the rulebook's API.

A sandbox's visitor is its owner, and may read the rules, change them inside
their ranges, and read the changes. The pages decide nothing: every value
comes with the words to show it in.
"""

from collections.abc import AsyncIterator
from uuid import UUID

import httpx
import pytest

from kinshift import enquiries, rulebook
from kinshift.config import Settings
from kinshift.db import Database
from tests.test_console_api import SETTINGS, _caregiver, _client, _start

LIMIT = "This sandbox has reached its limit of owner actions. Start a new sandbox to carry on."


@pytest.fixture
async def owner(db: Database) -> AsyncIterator[httpx.AsyncClient]:
    async with _client(db) as client:
        await _start(client)
        yield client


async def rules(client: httpx.AsyncClient) -> dict:
    response = await client.get("/api/rules")
    assert response.status_code == 200, response.text
    return response.json()


async def history(client: httpx.AsyncClient) -> list[dict]:
    response = await client.get("/api/rules/history")
    assert response.status_code == 200, response.text
    return response.json()


async def put(client: httpx.AsyncClient, version, **change) -> httpx.Response:
    return await client.put("/api/rules", json={"version": version, "rules": change})


def by_name(book: dict) -> dict[str, dict]:
    return {rule["name"]: rule for rule in book["rules"]}


# --- check 383 ------------------------------------------------------------------------


async def test_check_383_the_rules_come_with_their_values_ranges_and_sentences(
        owner: httpx.AsyncClient) -> None:
    book = await rules(owner)

    assert book["version"] == 0
    assert [rule["name"] for rule in book["rules"]] == list(rulebook.NAMES)
    for rule in book["rules"]:
        assert set(rule) == {"name", "title", "value", "unchanged", "shown", "may_be", "does",
                             "takes_effect", "choices"}
        assert rule["title"] == rulebook.TITLES[rule["name"]]
        assert rule["may_be"] == rulebook.MAY_BE[rule["name"]]
        assert rule["does"] == rulebook.DOES[rule["name"]]
        # When a change takes effect is the API's sentence too: a page words
        # nothing itself (spec 013, section 3.4).
        assert rule["takes_effect"] == rulebook.TAKES_EFFECT[rule["name"]]
        assert rule["takes_effect"].startswith("From the next ")
        assert rule["takes_effect"].endswith(".")
        assert rule["value"] == rule["unchanged"], "nothing has been changed yet"
    named = by_name(book)
    # An hour rule comes with the hours it may be, each with its words: a
    # page formats no hour and knows no range (spec 013, section 7).
    assert [name for name, rule in named.items() if rule["choices"] is not None] == [
        "quiet_hours", "office_hours"]
    assert named["quiet_hours"]["choices"]["from"] == [
        {"value": 19, "words": "7 pm"}, {"value": 20, "words": "8 pm"},
        {"value": 21, "words": "9 pm"}, {"value": 22, "words": "10 pm"},
        {"value": 23, "words": "11 pm"}]
    assert [hour["words"] for hour in named["quiet_hours"]["choices"]["until"]] == [
        "4 am", "5 am", "6 am", "7 am", "8 am", "9 am"]
    assert list(named["office_hours"]["choices"]) == ["opens", "closes"]
    assert named["office_hours"]["choices"]["opens"][-1] == {"value": 12, "words": "12 pm"}
    assert named["wave_wait"]["takes_effect"] == (
        "From the next wave sent. A wait already running keeps its time.")
    assert (named["wave_sizes"]["value"], named["wave_sizes"]["shown"]) == (
        [3, 5, 10], "3, then 5, then 10")
    assert (named["wave_wait"]["value"], named["wave_wait"]["shown"]) == (10, "10 minutes")
    assert named["quiet_hours"]["value"] == {"from": 22, "until": 6}
    assert (named["offer_limit"]["value"], named["offer_limit"]["shown"]) == (None, "No limit")
    # The rate card's lines come formatted: a screen formats no amount.
    assert named["rate_card"]["value"] == {"day": 900, "night": 1000, "full": 1700}
    assert named["rate_card"]["shown"] == "; ".join(
        enquiries.rate_line(hours, amount)
        for hours, amount in (("day", 900), ("night", 1000), ("full", 1700)))
    assert named["office_hours"]["shown"] == "9 am to 7 pm"
    assert all(on is True for on in named["areas"]["value"].values())
    assert "Sector 21" in named["areas"]["value"]


async def test_check_383_a_change_changes_only_what_it_names(owner: httpx.AsyncClient) -> None:
    before = by_name(await rules(owner))

    changed = await put(owner, 0, wave_wait=5, rate_card={"night": 1200},
                        areas={"Sector 21": False})

    assert changed.status_code == 200, changed.text
    book = changed.json()
    assert book == await rules(owner), "the answer is the new rulebook"
    assert book["version"] == 1
    after = by_name(book)
    assert (after["wave_wait"]["value"], after["wave_wait"]["shown"]) == (5, "5 minutes")
    assert after["rate_card"]["value"] == {"day": 900, "night": 1200, "full": 1700}
    assert after["areas"]["value"]["Sector 21"] is False
    assert "Sector 21" not in after["areas"]["shown"]
    for name in rulebook.NAMES:
        # What it would be with nothing changed is still told, for every rule.
        assert after[name]["unchanged"] == before[name]["value"]
        if name not in ("wave_wait", "rate_card", "areas"):
            assert after[name] == before[name]


async def test_check_383_the_history_lists_the_changes_newest_first(
        owner: httpx.AsyncClient) -> None:
    assert await history(owner) == []
    await put(owner, 0, wave_wait=5)
    await put(owner, 1, wave_wait=8, offer_limit=3)

    newest, oldest = await history(owner)

    assert (newest["version"], oldest["version"]) == (2, 1)
    assert newest["changes"] == {
        "wave_wait": {"old": 5, "new": 8, "was": "5 minutes", "now": "8 minutes"},
        "offer_limit": {"old": None, "new": 3, "was": "No limit", "now": "3 in any 24 hours"}}
    assert newest["reason"] == "The owner changed wait between waves and offers to one caregiver"
    assert newest["at"] >= oldest["at"]
    # And the timeline has the step.
    steps = [step for step in (await owner.get("/api/timeline")).json()
             if step["type"] == "rules.changed"]
    assert len(steps) == 2


# --- check 384 ------------------------------------------------------------------------


async def test_check_384_another_agencys_cookie_reads_and_changes_only_its_own(
        db: Database, owner: httpx.AsyncClient) -> None:
    await put(owner, 0, wave_wait=5)
    async with _client(db) as other:
        await _start(other)

        theirs = await rules(other)
        assert (theirs["version"], by_name(theirs)["wave_wait"]["value"]) == (0, 10)
        assert await history(other) == []
        assert (await put(other, 0, search_time=60)).status_code == 200

    mine = by_name(await rules(owner))
    assert (mine["wave_wait"]["value"], mine["search_time"]["value"]) == (5, 45)
    assert len(await history(owner)) == 1


async def test_check_384_no_cookie_gets_nothing(db: Database) -> None:
    async with _client(db) as stranger:
        assert (await stranger.get("/api/rules")).status_code == 401
        assert (await stranger.get("/api/rules/history")).status_code == 401
        assert (await put(stranger, 0, wave_wait=5)).status_code == 401


# --- check 385 ------------------------------------------------------------------------


async def test_check_385_an_old_version_is_409_with_a_sentence_and_saves_nothing(
        owner: httpx.AsyncClient) -> None:
    await put(owner, 0, wave_wait=5)
    before = await rules(owner)

    stale = await put(owner, 0, search_time=60)

    assert (stale.status_code, stale.json()["detail"]) == (409, rulebook.STALE)
    assert await rules(owner) == before
    assert len(await history(owner)) == 1


async def test_check_385_a_bad_change_is_422_with_every_problem_and_saves_nothing(
        owner: httpx.AsyncClient) -> None:
    before = await rules(owner)

    bad = await put(owner, 0, wave_wait=1, search_time=5, offer_limit=4, colour="lime")

    assert bad.status_code == 422
    # Every problem, and none of them repeats what was sent: it may be a
    # stranger's words.
    assert bad.json()["detail"] == [
        rulebook.NO_SUCH_RULE,
        "Wait between waves: a whole number of minutes from 2 to 60.",
        "Search time: a whole number of minutes from 10 to 240.",
    ]
    assert "lime" not in bad.text and "colour" not in bad.text
    assert await rules(owner) == before, "not even the part that was good"
    assert await history(owner) == []
    for body in ({"rules": {"wave_wait": 5}}, {"version": "0", "rules": {"wave_wait": 5}},
                 {"version": 0}, {"version": 0, "rules": {}}, {"version": 0, "rules": [1]}):
        assert (await owner.put("/api/rules", json=body)).status_code == 422, body
    assert await rules(owner) == before


# --- check 386 ------------------------------------------------------------------------


async def test_check_386_a_change_is_one_owner_action_and_a_refused_one_is_none(
        db: Database) -> None:
    tight = Settings(inline_worker=False, debounce_seconds=0.05, sandbox_max_owner_actions=2)
    async with _client(db, tight) as owner:
        await _start(owner)

        assert (await put(owner, 0, wave_wait=5)).status_code == 200            # action 1
        assert (await put(owner, 1, wave_wait=1)).status_code == 422            # refused
        assert (await put(owner, 0, wave_wait=6)).status_code == 409            # refused
        assert (await put(owner, 1, wave_wait=5)).status_code == 200            # nothing changed
        assert (await rules(owner))["version"] == 1
        assert (await put(owner, 1, wave_wait=6)).status_code == 200            # action 2

        third = await put(owner, 2, wave_wait=7)
        assert (third.status_code, third.json()["detail"]) == (429, LIMIT)
        assert by_name(await rules(owner))["wave_wait"]["value"] == 6
        # It is the same count the other actions use, both ways round.
        person = await _caregiver(owner)
        taken = await owner.post(f"/api/chats/{person['id']}/take-over")
        assert (taken.status_code, taken.json()["detail"]) == (429, LIMIT)


async def test_check_386_the_other_actions_count_against_a_change_too(db: Database) -> None:
    tight = Settings(inline_worker=False, debounce_seconds=0.05, sandbox_max_owner_actions=1)
    async with _client(db, tight) as owner:
        await _start(owner)
        person = await _caregiver(owner)
        assert (await owner.post(f"/api/chats/{person['id']}/take-over")).status_code == 200

        refused = await put(owner, 0, wave_wait=5)

        assert (refused.status_code, refused.json()["detail"]) == (429, LIMIT)
        assert (await rules(owner))["version"] == 0


def test_the_settings_these_tests_share_run_no_worker_of_their_own() -> None:
    assert SETTINGS.inline_worker is False and UUID(int=0).int == 0
