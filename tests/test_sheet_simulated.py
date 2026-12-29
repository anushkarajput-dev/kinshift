"""Spec 015, checks 492 and 493 in small: a simulated owner saves a roster
sheet at noon of a run's first day, and one rule checked after every run is
about the sheet itself (I41)."""

import csv
import io
from dataclasses import asdict
from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import seed as demo
from kinshift import sheet, sim_sheet, simulator
from kinshift.db import Database
from kinshift.simulator import run_scenario
from tests.agency import Agency
from tests.roster import as_stored, line, roster_agency, sheet_of
from tests.test_invariants import pooled  # noqa: F401


def rows(words: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(words, newline="")))


def people(count: int) -> list[sheet.Person]:
    return [sheet.Person(id=UUID(int=n), role="caregiver", name=f"Person {n}",
                         phone=f"+91 00000 {n:05d}", language="hinglish", pincode="122016",
                         gender="female" if n % 3 else "male",
                         shift_types=(("day",), ("night",), ("day", "night"))[n % 3],
                         skills=("elder care",))
            for n in range(1, count + 1)]


# --- the sheet this owner writes: no database ---------------------------------------------


def test_the_simulated_sheet_changes_two_rows_and_adds_four() -> None:
    now = sheet.roster_sheet(people(9))
    before, after = rows(now), rows(sim_sheet.edited(7, now))

    assert after[0] == before[0]
    assert after[-4:] == [list(new) for new in sim_sheet.NEW]
    differ = [(old, new) for old, new in zip(before[1:], after[1:10], strict=True) if old != new]
    assert len(differ) == 2
    by_what = sorted(tuple(n for n in range(7) if old[n] != new[n]) for old, new in differ)
    assert by_what == [(0, 3), (4,)], "one by name and gender, one by shift types"
    for old, new in differ:
        assert old[1] == new[1], "never the number: it is who they are"


def test_what_the_simulated_owner_changes_is_read_as_meant() -> None:
    """The edited sheet through the product's own reader and plan: four to
    add, two to change, nothing wrong with any row."""
    roster = people(9)
    found = sheet.read(sim_sheet.edited(7, sheet.roster_sheet(roster)),
                       sheet.facts(dict(demo.AREAS)))
    made = sheet.plan(found, roster)

    assert (len(made.add), len(made.change), made.same) == (4, 2, 7)
    assert made.problems == () and found.problems == ()
    assert sorted(tuple(detail.detail for detail in change.changes)
                  for change in made.change) == [("name", "gender"), ("shift types",)]
    assert {new.gender for new in made.add} == {"female", "male"}
    assert {new.shift_types for new in made.add} == {("day",), ("night",), ("day", "night")}
    assert all(new.pincode for new in made.add), "each lives in an area the agency serves"


def test_the_same_seed_changes_the_same_two_and_another_seed_others() -> None:
    now = sheet.roster_sheet(people(14))
    table = rows(now)[1:]

    assert sim_sheet.edited(7, now) == sim_sheet.edited(7, now)
    assert len({sim_sheet.chosen(seed, table) for seed in range(40)}) > 20
    for seed in range(40):
        first, second = sim_sheet.chosen(seed, table)
        assert first != second
    # Keyed on the number, not on where the row sits in the sheet.
    turned = list(reversed(table))
    first, second = sim_sheet.chosen(7, table)
    assert sim_sheet.chosen(7, turned) == (len(table) - 1 - first, len(table) - 1 - second)


def test_nobody_the_simulated_owner_adds_has_a_name_or_number_a_seed_gives() -> None:
    names = {name.split()[0] for name, *_ in sim_sheet.NEW}
    assert not names & {*demo.CAREGIVER_NAMES, *demo.FAMILY_NAMES}
    numbers = [sheet.ten_digits(number) for _, number, *_ in sim_sheet.NEW]
    assert len(set(numbers)) == 4 and all(number.startswith("00000") for number in numbers)
    assert not {int(number) for number in numbers} & set(range(0, 20_000)), \
        "caregivers are numbered from 1 and families from 100"
    assert all(number[5] == "7" for number in numbers), \
        "simulated families write from 8.... and 9...."


# --- a whole run ---------------------------------------------------------------------------


async def test_check_492_in_small_the_rosters_own_sheet_changes_nothing_but_its_step(
        pooled: Database) -> None:  # noqa: F811
    plain = await run_scenario(pooled, seed=41)
    saved = await run_scenario(pooled, seed=41, sheet="same")

    assert saved.sheet == {"sheet_saved": 1}
    assert saved.violations == plain.violations == []
    there, here = asdict(plain), asdict(saved)
    assert here.pop("events") == there.pop("events") + 1
    assert here.pop("sheet") == {"sheet_saved": 1} and there.pop("sheet") == {}
    assert here == there, "every count of the run is the same"


async def test_check_493_in_small_a_sheet_that_changes_people_breaks_no_rule(
        pooled: Database) -> None:  # noqa: F811
    for seed in (41, 42, 43):
        outcome = await run_scenario(pooled, seed=seed, sheet="changes")

        assert outcome.violations == [], seed
        assert outcome.sheet == {"sheet_saved": 1, "person_added": 4, "person_changed": 2}, seed


async def test_a_run_without_a_sheet_has_none(pooled: Database) -> None:  # noqa: F811
    assert (await run_scenario(pooled, seed=41)).sheet == {}


# --- rule I41 ------------------------------------------------------------------------------


async def broken(agency: Agency) -> list[str]:
    async with agency.db.transaction(agency.tenant) as conn:
        return [found for found in await simulator.check(conn, agency.tenant)
                if found.startswith("I41")]


async def every_other_rule(agency: Agency) -> list[str]:
    async with agency.db.transaction(agency.tenant) as conn:
        return [found for found in await simulator.check(conn, agency.tenant)
                if not found.startswith("I41")]


@pytest.fixture
async def saved(db: Database, tenant: UUID) -> Agency:
    """A sheet that added two people and changed one has been saved."""
    agency = await roster_agency(db, tenant)
    words = sheet_of(*as_stored(agency)[1:], line(1, "Meena Kumari"),
                     line(901, "Zarina T."), line(902, "Bimla R."))
    made = await sheet.look(db, tenant, words)
    done = await sheet.apply(db, tenant, words, made.fingerprint)
    assert (len(done.added), len(done.changed), len(done.skipped)) == (2, 1, 0)
    assert await broken(agency) == []
    return agency


@pytest.mark.parametrize("written", ["0041200901", "+91-00412-00901", "91 00412 00901"])
async def test_i41_notices_two_people_with_the_same_ten_digits(
        saved: Agency, written: str) -> None:
    """The database's rule is on the characters of a number. The same ten
    digits stored another way get past it, and then one phone is two people."""
    before = await every_other_rule(saved)
    async with saved.db.transaction(saved.tenant) as conn:
        await conn.execute(text(
            "INSERT INTO people (tenant_id, role, name, phone) "
            "VALUES (:t, 'caregiver', 'By hand', :phone)"), {"t": saved.tenant, "phone": written})

    (found,) = await broken(saved)
    assert "the same ten digits" in found
    assert await every_other_rule(saved) == before, "the only rule that speaks"


async def test_i41_allows_people_with_no_number_and_numbers_that_differ(saved: Agency) -> None:
    async with saved.db.transaction(saved.tenant) as conn:
        await conn.execute(text(
            "INSERT INTO people (tenant_id, role, name, phone) VALUES "
            "(:t, 'caregiver', 'No number', NULL), (:t, 'caregiver', 'No number too', NULL), "
            "(:t, 'caregiver', 'One off', '+91 00412 00903')"), {"t": saved.tenant})

    assert await broken(saved) == []


@pytest.mark.parametrize("step,what", [
    ("roster.person_added", "added"), ("roster.person_changed", "changed"),
    ("roster.person_skipped", "skipped"),
])
async def test_i41_notices_a_step_about_a_person_that_no_save_counted(
        saved: Agency, step: str, what: str) -> None:
    before = await every_other_rule(saved)
    async with saved.db.transaction(saved.tenant) as conn:
        await conn.execute(text(
            "INSERT INTO events (tenant_id, type, subject_type, subject_id, reason, data, "
            "occurred_at) SELECT tenant_id, :type, subject_type, subject_id, 'By hand', "
            "CAST(:data AS jsonb), occurred_at FROM events WHERE type = 'roster.sheet_saved'"),
            {"type": step, "data": '{"changes": [], "why": "number_taken"}'})

    (found,) = await broken(saved)
    assert f"{what}" in found and "the saves say" in found
    assert await every_other_rule(saved) == before


@pytest.mark.parametrize("key", ["added", "changed", "skipped"])
async def test_i41_notices_a_save_that_counts_what_no_step_says(saved: Agency, key: str) -> None:
    async with saved.db.transaction(saved.tenant) as conn:
        await conn.execute(text(
            "UPDATE events SET data = jsonb_set(data, CAST(:path AS text[]), "
            "to_jsonb((data ->> :key)::int + 1)) WHERE type = 'roster.sheet_saved'"),
            {"path": [key], "key": key})

    (found,) = await broken(saved)
    assert key in found


async def test_i41_adds_up_every_save_of_a_run(saved: Agency) -> None:
    """Two saves: the counts are added up, not taken from the last."""
    words = sheet_of(line(903, "Hemlata S."))
    made = await sheet.look(saved.db, saved.tenant, words)
    await sheet.apply(saved.db, saved.tenant, words, made.fingerprint)

    assert await broken(saved) == []
