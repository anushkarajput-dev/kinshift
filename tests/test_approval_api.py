"""Spec 014, checks 442 to 444: what the API gives for a visit that waits for
a family, the owner's two actions over HTTP, and the web app's words. No
screen is built: a page would word nothing and decide nothing.
"""

import re
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import UUID

import httpx
import pytest
from sqlalchemy import text

from kinshift import approvals, owner, tenants
from kinshift.api.app import COOKIE, create_app
from kinshift.config import Settings
from kinshift.db import Database
from tests.agency import Agency
from tests.approval import WHEN, approval_agency, kept, later, said, waits

ROOT = Path(__file__).parent.parent
WEB = ROOT / "web" / "src" / "lib"


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await approval_agency(db, tenant)


@pytest.fixture
async def api(db: Database, agency: Agency) -> AsyncIterator[httpx.AsyncClient]:
    """The owner of the test's own agency, over HTTP: its row is given an
    access token, as a sandbox's has."""
    async with db.transaction() as conn:
        await conn.execute(text("UPDATE tenants SET access_token_hash = :h WHERE id = :t"),
                           {"h": tenants.hash_token("a-test-token"), "t": agency.tenant})
    app = create_app(db, Settings(_env_file=None, inline_worker=False))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test",
                                 cookies={COOKIE: "a-test-token"}) as client:
        yield client


async def got(client: httpx.AsyncClient, path: str, **params) -> object:
    response = await client.get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


async def the_case(client: httpx.AsyncClient) -> dict:
    [case] = [case for case in await got(client, "/api/cases") if case["kind"] == "approval"]
    return case


# --- check 442 ---------------------------------------------------------------------------


async def test_check_442_an_approval_case_in_full(agency: Agency,
                                                  api: httpx.AsyncClient) -> None:
    first = await kept(agency)
    [wait] = await waits(agency)
    await agency.says(agency.family, "kaun aa rahi hai?")      # answered; the wait stays
    await later(agency, 15 * 60)                               # and then their time is up
    await agency.says(agency.family, "Ek minute, ghar par pooch kar batati hoon")

    listed = await the_case(api)
    assert listed["actions"] == ["confirm", "let-go"]
    assert listed["person"] == {"id": str(first), "name": "Spare 0", "role": "caregiver"}
    assert listed["shift"]["status"] == "awaiting_family"
    assert listed["reason"] == approvals.TO_OWNER["lapsed"]

    full = await got(api, f"/api/cases/{listed['id']}")
    about = full["approval"]
    assert about["state"] == "with_owner" and about["why"] == "lapsed"
    assert about["kept_for"] == "Spare 0" and about["family"] == "Amit"
    assert about["question"] == said("approval_ask", caregiver="Spare 0", client="Mr Sharma",
                                     when=WHEN)
    assert about["asked_at"] is not None and about["minutes"] == 15
    assert about["due_at"] == wait.due_at.isoformat() and about["ended_at"] is None
    # What the family wrote since the question, whole and in order.
    assert [line["body"] for line in about["since"]] == [
        "kaun aa rahi hai?", "Ek minute, ghar par pooch kar batati hoon"]
    assert all(line["at"] for line in about["since"])
    assert full["actions"] == ["confirm", "let-go"]
    assert any(step["type"] == "approval.lapsed" for step in full["trail"])
    # Every other kind of case has no such part.
    assert all(case["approval"] is None for case in await got(api, "/api/cases")
               if case["kind"] != "approval")


async def test_check_442_a_wait_whose_family_was_never_asked_says_so(
        agency: Agency, api: httpx.AsyncClient) -> None:
    await agency.act(owner.take_over, agency.family)
    await kept(agency)
    about = (await the_case(api))["approval"]
    assert (about["state"], about["why"], about["question"], about["asked_at"],
            about["due_at"], about["minutes"], about["since"]) == (
        "with_owner", "chat_with_owner", None, None, None, None, [])


async def test_check_442_after_the_visits_time_the_api_offers_let_go_only(
        agency: Agency, api: httpx.AsyncClient) -> None:
    await kept(agency)
    await later(agency, 20 * 3600)
    assert (await the_case(api))["actions"] == ["let-go"]


# --- the two actions over HTTP ------------------------------------------------------------


async def test_the_owner_confirms_over_http(agency: Agency, api: httpx.AsyncClient) -> None:
    first = await kept(agency)
    await later(agency, 15 * 60)
    case = await the_case(api)

    response = await api.post(f"/api/cases/{case['id']}/confirm")
    assert response.status_code == 200, response.text
    after = response.json()
    assert (after["status"], after["outcome"], after["actions"]) == (
        "closed", "The owner confirmed Spare 0", [])
    assert after["approval"]["state"] == "confirmed" and after["approval"]["ended_at"]
    assert (await agency.shift_row()).caregiver_id == first

    # A screen that is out of date: a sentence, and nothing changes.
    for action in ("confirm", "let-go"):
        again = await api.post(f"/api/cases/{case['id']}/{action}")
        assert again.status_code == 409 and "already closed" in again.json()["detail"]
    assert (await agency.shift_row()).caregiver_id == first


async def test_the_owner_lets_go_over_http(agency: Agency, api: httpx.AsyncClient) -> None:
    await kept(agency)
    await later(agency, 15 * 60)
    case = await the_case(api)

    response = await api.post(f"/api/cases/{case['id']}/let-go")
    assert response.status_code == 200, response.text
    assert response.json()["outcome"] == "The owner let Spare 0 go"
    assert (await agency.shift_row()).status == "searching"


async def test_the_two_actions_are_refused_for_another_kind_of_case(
        agency: Agency, api: httpx.AsyncClient) -> None:
    await agency.act(owner.take_over, agency.spare[4])
    [chat] = await got(api, "/api/cases")
    for action in ("confirm", "let-go"):
        response = await api.post(f"/api/cases/{chat['id']}/{action}")
        assert response.status_code == 409 and "kind of case" in response.json()["detail"]


# --- check 443 ---------------------------------------------------------------------------


async def test_check_443_a_waiting_visit_and_who_it_is_kept_for(
        agency: Agency, api: httpx.AsyncClient) -> None:
    await kept(agency)
    [visit] = [row for row in await got(api, "/api/shifts") if row["id"] == str(agency.shift)]
    assert (visit["status"], visit["caregiver"], visit["kept_for"]) == (
        "awaiting_family", None, "Spare 0")
    assert visit["open_offers"] == 2, "the two still thinking"

    await agency.says(agency.family, "haan")
    [visit] = [row for row in await got(api, "/api/shifts") if row["id"] == str(agency.shift)]
    assert (visit["status"], visit["caregiver"], visit["kept_for"]) == (
        "confirmed", "Spare 0", None)


async def test_the_tenth_rule_is_changed_through_the_api(agency: Agency,
                                                         api: httpx.AsyncClient) -> None:
    book = await got(api, "/api/rules")
    tenth = book["rules"][-1]
    assert (tenth["name"], tenth["value"]) == ("family_approval", 15)
    response = await api.put("/api/rules", json={"version": book["version"],
                                                 "rules": {"family_approval": None}})
    assert response.status_code == 200, response.text
    assert (await got(api, "/api/rules"))["rules"][-1]["value"] is None


# --- check 444: the web app's words ---------------------------------------------------------


def steps_recorded() -> set[str]:
    """Every step type this spec's code can record, read from the source."""
    found: set[str] = set()
    for name in ("approvals.py", "shift_monitor.py", "owner.py", "care_family.py"):
        source = (ROOT / "src" / "kinshift" / name).read_text()
        found |= set(re.findall(r'"((?:approval|offer|owner|shift)\.[a-z_]+)"', source))
    return found


def keys_of(file: str, table: str) -> set[str]:
    source = (WEB / file).read_text()
    body = source[source.index(f"const {table}"):]
    body = body[:body.index("\n};")]
    return set(re.findall(r'^\s+"?([a-z_.-]+)"?:', body, flags=re.M))


def test_check_444_every_new_step_has_its_words_in_the_web_app() -> None:
    """The web app's own test reads the source for step types, but not for
    ones that begin "approval."; so this side checks them."""
    recorded = steps_recorded()
    assert {"shift.awaiting_family", "approval.to_owner", "approval.lapsed",
            "approval.answered", "approval.withdrawn", "offer.in_line",
            "owner.confirmed_kept", "owner.let_go"} <= recorded
    worded = keys_of("timeline.ts", "TITLES")
    assert recorded - worded == set()


def test_check_444_both_actions_the_new_case_and_the_new_state_have_words() -> None:
    assert {"confirm", "let-go"} <= keys_of("cases.ts", "ACTIONS")
    assert "approval" in keys_of("cases.ts", "KINDS")
    assert "awaiting_family" in keys_of("timeline.ts", "STATUSES")
    assert "awaiting_family" in keys_of("story.ts", "TITLES")
    # Every action the owner's rule can list for this kind is one of the two.
    for ended in (False, True):
        assert set(owner.allowed("approval", is_open=True, shift_status="awaiting_family",
                                 ended=ended, held=False)) <= {"confirm", "let-go"}
    assert set(owner.ACTIONS) >= {"owner.confirmed_kept", "owner.let_go"}
