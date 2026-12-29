"""Spec 015, check 488: the roster sheet's four endpoints.

A sandbox's visitor is its owner. The pages decide nothing: a plan and a
save come back as plain values and sentences."""

import csv
import io
import re
import subprocess
import sys
from collections.abc import AsyncIterator
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

from kinshift import sheet
from kinshift.config import Settings
from kinshift.db import Database
from tests.test_console_api import _client, _start, _timeline

LIMIT = "This sandbox has reached its limit of owner actions. Start a new sandbox to carry on."
HEAD = "Name,Phone,Area,Gender,Shift,Language,Skills"
ASHA = "Asha K.,00000 60001,Sector 21,F,both,Hindi,elder care"
BINA = "Bina T.,00000 60002,Palam Vihar,M,night,English,"


@pytest.fixture
async def owner(db: Database) -> AsyncIterator[httpx.AsyncClient]:
    async with _client(db) as client:
        await _start(client)
        yield client


def cells(words: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(words, newline="")))


async def roster(client: httpx.AsyncClient) -> str:
    response = await client.get("/api/roster/caregivers.csv")
    assert response.status_code == 200, response.text
    return response.text


async def look(client: httpx.AsyncClient, words) -> httpx.Response:
    return await client.post("/api/roster/sheet", json={"text": words})


async def save(client: httpx.AsyncClient, words, fingerprint) -> httpx.Response:
    return await client.post("/api/roster/sheet/save",
                             json={"text": words, "fingerprint": fingerprint})


async def test_check_488_the_roster_comes_out_as_a_sheet_a_spreadsheet_opens(
        owner: httpx.AsyncClient) -> None:
    response = await owner.get("/api/roster/caregivers.csv")

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == 'attachment; filename="caregivers.csv"'
    rows = cells(response.text)
    assert rows[0] == HEAD.split(",") and len(rows) == 41


async def test_check_488_looking_gives_the_plan_and_saves_nothing(
        owner: httpx.AsyncClient) -> None:
    own = await roster(owner)
    first = cells(own)[1]
    changed = ",".join([first[0], first[1].lstrip("'"), "", "", "", "", "massage"])

    plan = await look(owner, "\n".join([HEAD, changed, ASHA, BINA, "No Number,,,,,,"]))

    assert plan.status_code == 200, plan.text
    body = plan.json()
    assert set(body) == {"add", "change", "same", "missing", "problems", "notes", "not_read",
                         "fingerprint"}
    assert body["add"] == [
        {"name": "Asha K.", "phone": "+91 00000 60001", "area": "122016", "gender": "female",
         "shift_types": ["day", "night"], "language": "hindi", "skills": ["elder care"]},
        {"name": "Bina T.", "phone": "+91 00000 60002", "area": "122017", "gender": "male",
         "shift_types": ["night"], "language": "english", "skills": None}]
    [change] = body["change"]
    assert change["name"] == first[0] and change["changes"][0]["detail"] == "skills"
    assert change["changes"][0]["new"] == ["massage"]
    assert (body["same"], len(body["missing"])) == (0, 39)
    assert body["problems"] == ["Row 5, the phone number: empty."]
    assert len(body["fingerprint"]) == 64
    assert await roster(owner) == own, "nothing was saved"
    assert not [step for step in await _timeline(owner) if step["type"].startswith("roster.")]


async def test_check_488_saving_with_the_fingerprint_does_what_the_plan_said(
        owner: httpx.AsyncClient) -> None:
    words = "\n".join([HEAD, ASHA, BINA])
    fingerprint = (await look(owner, words)).json()["fingerprint"]

    done = await save(owner, words, fingerprint)

    assert done.status_code == 200, done.text
    body = done.json()
    assert set(body) == {"added", "changed", "skipped", "fingerprint"}
    assert [(who["name"], who["phone"]) for who in body["added"]] == [
        ("Asha K.", "+91 00000 60001"), ("Bina T.", "+91 00000 60002")]
    assert (body["changed"], body["skipped"], body["fingerprint"]) == ([], [], fingerprint)
    rows = cells(await roster(owner))
    assert len(rows) == 43 and ["Asha K.", "'+91 00000 60001", "122016", "female",
                                "day/night", "hindi", "elder care"] in rows
    people = (await owner.get("/api/people", params={"role": "caregiver"})).json()
    assert {"Asha K.", "Bina T."} <= {person["name"] for person in people}
    steps = [step["type"] for step in await _timeline(owner)
             if step["type"].startswith("roster.")]
    assert steps == ["roster.person_added", "roster.person_added", "roster.sheet_saved"]


async def test_check_488_a_stale_save_is_409_with_a_sentence_and_saves_nothing(
        owner: httpx.AsyncClient) -> None:
    words = "\n".join([HEAD, ASHA])
    fingerprint = (await look(owner, words)).json()["fingerprint"]
    own = await roster(owner)

    for sent_words, sent in ((words, "0" * 64), ("\n".join([HEAD, ASHA, BINA]), fingerprint)):
        refused = await save(owner, sent_words, sent)
        assert (refused.status_code, refused.json()["detail"]) == (409, sheet.CHANGED_SINCE)
    assert await roster(owner) == own

    assert (await save(owner, words, fingerprint)).status_code == 200
    again = await save(owner, words, fingerprint)
    assert again.status_code == 409, "the roster has changed: the owner looks again"


async def test_check_488_a_sheet_that_cannot_be_read_is_an_answer_not_an_error(
        owner: httpx.AsyncClient) -> None:
    for words, problem in (
            ("", "The sheet is empty."),
            ("Gender\nF", "The sheet has no heading for the name."),
            ("x" * (sheet.MAX_CHARS + 1),
             "The sheet is longer than 200,000 characters. Send it in parts.")):
        plan = await look(owner, words)
        assert plan.status_code == 200, plan.text
        assert plan.json()["problems"][0] == problem
        assert (plan.json()["add"], plan.json()["change"]) == ([], [])


@pytest.mark.parametrize("body", [{}, {"text": None}, {"text": 7}, {"text": ["Name,Phone"]},
                                  {"text": "x" * (2 * sheet.MAX_CHARS + 1)}])
async def test_check_488_what_is_not_a_sheet_at_all_is_422(
        owner: httpx.AsyncClient, body: dict) -> None:
    assert (await owner.post("/api/roster/sheet", json=body)).status_code == 422
    assert (await owner.post("/api/roster/sheet/save",
                             json={**body, "fingerprint": "0" * 64})).status_code == 422


async def test_check_488_a_save_with_no_fingerprint_is_422(owner: httpx.AsyncClient) -> None:
    words = "\n".join([HEAD, ASHA])
    for body in ({"text": words}, {"text": words, "fingerprint": None},
                 {"text": words, "fingerprint": 7}):
        assert (await owner.post("/api/roster/sheet/save", json=body)).status_code == 422
    assert len(cells(await roster(owner))) == 41


async def test_check_488_a_sandbox_holds_at_most_sixty_caregivers(
        owner: httpx.AsyncClient) -> None:
    def people(count: int) -> str:
        return "\n".join(["Name,Phone", *(f"New {n},00000 6{n:04d}" for n in range(count))])

    refused = await look(owner, people(21))
    assert (refused.status_code, refused.json()["detail"]) == (
        429, "A sandbox holds at most 60 caregivers. This sheet would make it 61, so it is "
             "refused whole.")
    refused = await save(owner, people(21), "0" * 64)
    assert refused.status_code == 429

    twenty = await look(owner, people(20))
    assert twenty.status_code == 200 and len(twenty.json()["add"]) == 20
    done = await save(owner, people(20), twenty.json()["fingerprint"])
    assert done.status_code == 200 and len(done.json()["added"]) == 20
    assert len(cells(await roster(owner))) == 61
    assert (await look(owner, "Name,Phone\nOne More,00000 69999")).status_code == 429


async def test_check_488_a_save_is_one_owner_action_and_the_limit_applies(
        db: Database) -> None:
    tight = Settings(inline_worker=False, debounce_seconds=0.05, sandbox_max_owner_actions=1)
    async with _client(db, tight) as owner:
        await _start(owner)
        words = "\n".join([HEAD, ASHA])
        assert (await save(owner, words,
                           (await look(owner, words)).json()["fingerprint"])).status_code == 200

        more = "\n".join([HEAD, ASHA, BINA])
        plan = await look(owner, more)
        assert plan.status_code == 200, "looking saves nothing and is no action"
        refused = await save(owner, more, plan.json()["fingerprint"])

        assert (refused.status_code, refused.json()["detail"]) == (429, LIMIT)
        assert len(cells(await roster(owner))) == 42
        person = (await owner.get("/api/people", params={"role": "caregiver"})).json()[0]
        taken = await owner.post(f"/api/chats/{person['id']}/take-over")
        assert (taken.status_code, taken.json()["detail"]) == (429, LIMIT), \
            "and a save counts against the other actions"


async def test_check_488_the_visits_come_out_between_two_dates(
        owner: httpx.AsyncClient) -> None:
    today = date.today()
    response = await owner.get("/api/roster/visits.csv", params={
        "from": (today - timedelta(days=1)).isoformat(),
        "to": (today + timedelta(days=3)).isoformat()})

    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"] == 'attachment; filename="visits.csv"'
    rows = cells(response.text)
    assert rows[0] == ["Day", "Start", "End", "Client", "Area", "Caregiver", "Status"]
    assert len(rows) > 10 and all(len(row) == 7 and all(row[:2] + row[3:]) for row in rows)
    assert [row[:2] for row in rows[1:]] == sorted(row[:2] for row in rows[1:])


async def test_check_488_dates_that_cannot_be_used_are_422_with_a_sentence(
        owner: httpx.AsyncClient) -> None:
    for params, why in (
            ({"from": "2026-01-06", "to": "2026-01-05"}, "The last day is before the first."),
            ({"from": "2026-01-01", "to": "2026-02-01"},
             "A visits sheet covers at most 31 days.")):
        refused = await owner.get("/api/roster/visits.csv", params=params)
        assert (refused.status_code, refused.json()["detail"]) == (422, why)
    for params in ({}, {"from": "2026-01-01"}, {"from": "yesterday", "to": "2026-01-01"}):
        assert (await owner.get("/api/roster/visits.csv", params=params)).status_code == 422


async def test_check_488_the_sheet_needs_a_sandbox_and_shows_only_its_own(
        db: Database, owner: httpx.AsyncClient) -> None:
    words = "\n".join([HEAD, ASHA])
    await save(owner, words, (await look(owner, words)).json()["fingerprint"])

    async with _client(db) as stranger:
        for call in (stranger.get("/api/roster/caregivers.csv"),
                     stranger.get("/api/roster/visits.csv",
                                  params={"from": "2026-01-01", "to": "2026-01-02"}),
                     stranger.post("/api/roster/sheet", json={"text": words}),
                     stranger.post("/api/roster/sheet/save",
                                   json={"text": words, "fingerprint": "0" * 64})):
            assert (await call).status_code == 401
        await _start(stranger)
        theirs = await roster(stranger)
        assert "Asha K." not in theirs and len(cells(theirs)) == 41
        plan = (await look(stranger, words)).json()
        assert [who["name"] for who in plan["add"]] == ["Asha K."], "new to them"


# --- check 489: the web app's words ---------------------------------------------------------

ROOT = Path(__file__).resolve().parents[1]


def test_check_489_every_step_a_sheet_records_has_its_words_in_the_web_app() -> None:
    """The web app's own test reads the source for step types, but not for
    ones that begin "roster."; so this side checks them."""
    source = (ROOT / "src" / "kinshift" / "sheet.py").read_text()
    recorded = set(re.findall(r'"(roster\.[a-z_]+)"', source))
    assert recorded == {"roster.person_added", "roster.person_changed",
                        "roster.person_skipped", "roster.sheet_saved"}
    web = (ROOT / "web" / "src" / "lib" / "timeline.ts").read_text()
    titles = web[web.index("const TITLES"):]
    titles = titles[:titles.index("\n};")]
    assert recorded <= set(re.findall(r'^\s+"([a-z_.]+)":', titles, flags=re.M))


def test_check_489_every_step_a_sheet_records_says_why_in_a_sentence() -> None:
    assert set(sheet.SKIPPED_BECAUSE) == set(sheet.WHY_SKIPPED)
    for sentence in (*sheet.SKIPPED_BECAUSE.values(), *sheet.WHY_SKIPPED.values()):
        assert sentence[0].isupper() and " " in sentence


# --- check 490: no model -------------------------------------------------------------------


def test_check_490_the_sheet_cannot_reach_a_model() -> None:
    """Only code reads a sheet (R107). Loading the module loads nothing that
    asks a model, and every test in these files also ran under the stand-in
    that fails a test which reaches a provider (tests/conftest.py)."""
    loaded = subprocess.run(
        [sys.executable, "-c",
         "import sys, kinshift.sheet; "
         "print(sorted(name for name in sys.modules if name.startswith('kinshift')))"],
        check=True, capture_output=True, text=True, cwd=ROOT).stdout
    assert "kinshift.sheet" in loaded
    for module in ("llm", "drafts", "spend", "interpreter", "marks", "care_reading",
                   "front_desk", "recruiter", "handlers"):
        assert f"'kinshift.{module}'" not in loaded, module
    source = (ROOT / "src" / "kinshift" / "sheet.py").read_text()
    assert set(re.findall(r"^from kinshift(?:\.\w+)? import .+$", source, flags=re.M)) == {
        "from kinshift import events, seed",
        "from kinshift.applications import REPLACED, without_id_numbers",
        "from kinshift.db import Database, to_json",
        "from kinshift.locks import lock_person"}
