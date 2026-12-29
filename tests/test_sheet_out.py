"""Spec 015, checks 485 to 487: the sheets that go out."""

import csv
import io
from datetime import date, timedelta
from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import seed, sheet
from kinshift.db import Database
from tests.agency import Agency
from tests.conftest import START
from tests.roster import line, person, roster_agency, sheet_of, stored


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await roster_agency(db, tenant)


def cells(words: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(words, newline="")))


async def nothing_to_do(agency: Agency, caregivers: int) -> str:
    words = await sheet.caregivers_csv(agency.db, agency.tenant)
    made = await sheet.look(agency.db, agency.tenant, words)
    assert (made.add, made.change, made.problems, made.missing, made.not_read) == (
        (), (), (), (), ())
    assert made.same == caregivers
    return words


# --- check 485 ---------------------------------------------------------------------------


async def test_check_485_the_seeded_agencys_own_sheet_read_back_changes_nothing(
        db: Database, tenant: UUID) -> None:
    async with db.transaction(tenant) as conn:
        await seed.seed_demo_agency(conn, tenant)
    agency = Agency(db, tenant, *[None] * 4, [])

    words = await nothing_to_do(agency, 40)

    rows = cells(words)
    assert rows[0] == ["Name", "Phone", "Area", "Gender", "Shift", "Language", "Skills"]
    assert len(rows) == 41
    numbers = [row[1] for row in rows[1:]]
    assert numbers == sorted(numbers), "in the order of the numbers"
    assert all(number.startswith("'+91 00000 ") for number in numbers)
    assert {row[3] for row in rows[1:]} == {"female", "male"}
    assert {row[4] for row in rows[1:]} <= {"day", "night", "day/night"}


async def test_check_485_an_agency_whose_people_came_from_a_sheet_reads_back_the_same(
        agency: Agency) -> None:
    words = sheet_of(
        line(50, "Asha K.", gender="M", shift="night", language="English",
             skills="elder care, post-surgery care / cooking", area="Palam Vihar"),
        line(51, "Bina T.", gender="", shift="", language="", skills="", area="Wazirabad"),
        "\"Chitra, M.\",00412 00052,110075,F,D/N,हिंदी,\"\"",
        line(11, "Spare 0", shift="day"))
    made = await sheet.look(agency.db, agency.tenant, words)
    await sheet.apply(agency.db, agency.tenant, words, made.fingerprint)

    out = await nothing_to_do(agency, 8)

    rows = {row[1]: row for row in cells(out)[1:]}
    assert rows["'" + stored(50)] == ["Asha K.", "'" + stored(50), "122017", "male", "night",
                                      "english", "elder care, post-surgery care, cooking"]
    assert rows["'" + stored(51)] == ["Bina T.", "'" + stored(51), "", "", "", "hinglish", ""]
    assert rows["'" + stored(52)][:5] == ["Chitra, M.", "'" + stored(52), "110075", "female",
                                          "day/night"]
    assert rows["'" + stored(11)][4] == "day"


async def test_check_485_only_caregivers_are_in_the_roster_sheet(agency: Agency) -> None:
    rows = cells(await sheet.caregivers_csv(agency.db, agency.tenant))
    assert [row[0] for row in rows[1:]] == ["Meena", "Spare 0", "Spare 1", "Spare 2", "Spare 3"]
    assert "Amit" not in str(rows)


async def test_check_485_a_caregiver_with_no_number_is_written_and_is_a_problem_coming_back(
        agency: Agency) -> None:
    """The sheet that goes out is the whole roster. Somebody with no number
    cannot be matched by a sheet, and reading it back says so."""
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE people SET phone = NULL WHERE id = :p"),
                           {"p": agency.spare[3]})

    words = await sheet.caregivers_csv(agency.db, agency.tenant)

    assert cells(words)[-1][:2] == ["Spare 3", ""], "after everyone who has a number"
    made = await sheet.look(agency.db, agency.tenant, words)
    assert made.problems == ("Row 6, the phone number: empty.",)
    assert (made.add, made.change, made.same) == ((), (), 4)


# --- check 486 ---------------------------------------------------------------------------


async def visit(agency: Agency, hours: float, caregiver: UUID | None, status: str,
                client: UUID | None = None) -> UUID:
    shift = await agency.add_shift(START + timedelta(hours=hours), caregiver)
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(
            text("UPDATE shifts SET status = :status, client_id = coalesce(:c, client_id) "
                 "WHERE id = :s"), {"s": shift, "status": status, "c": client})
    return shift


async def test_check_486_each_confirmed_visit_between_the_dates_once_in_order(
        agency: Agency) -> None:
    async with agency.db.transaction(agency.tenant) as conn:
        other = (await conn.execute(
            text("INSERT INTO clients (tenant_id, name, pincode, family_id, prefs) "
                 "VALUES (:t, 'Mrs Bose', '122017', :f, '{}') RETURNING id"),
            {"t": agency.tenant, "f": agency.family})).scalar_one()
    # START is 5:30 pm on Monday 5 January in India, and the agency's first
    # visit (Meena's) is at 8:30 that evening.
    await visit(agency, 3, agency.spare[0], "confirmed", other)      # 8:30 pm too: by client
    await visit(agency, 16.5, agency.spare[1], "checked_in")         # Tuesday 10:00 am
    await visit(agency, 40, agency.spare[2], "completed")            # Wednesday 9:30 am
    await visit(agency, 17, None, "searching")                       # nobody on it
    await visit(agency, 18, None, "escalated")
    await visit(agency, 19, None, "unfilled")
    await visit(agency, 20, None, "awaiting_family")
    await visit(agency, 21, agency.spare[3], "cancelled")
    await visit(agency, 6.4, agency.spare[3], "scheduled")           # Monday 11:54 pm
    await visit(agency, 6.6, agency.spare[3], "scheduled", other)    # Tuesday 12:06 am

    words = await sheet.visits_csv(agency.db, agency.tenant, date(2026, 1, 5),
                                   date(2026, 1, 6))

    assert cells(words) == [
        ["Day", "Start", "End", "Client", "Area", "Caregiver", "Status"],
        ["2026-01-05", "20:30", "08:30 next day", "Mr Sharma", "Sector 21", "Meena", "Booked"],
        ["2026-01-05", "20:30", "08:30 next day", "Mrs Bose", "122017", "Spare 0",
         "Confirmed"],
        ["2026-01-05", "23:54", "11:54 next day", "Mr Sharma", "Sector 21", "Spare 3",
         "Booked"],
        ["2026-01-06", "00:06", "12:06", "Mrs Bose", "122017", "Spare 3", "Booked"],
        ["2026-01-06", "10:00", "22:00", "Mr Sharma", "Sector 21", "Spare 1", "Arrived"],
    ]

    one_day = cells(await sheet.visits_csv(agency.db, agency.tenant, date(2026, 1, 7),
                                           date(2026, 1, 7)))
    assert [row[0] + " " + row[5] + " " + row[6] for row in one_day[1:]] == [
        "2026-01-07 Spare 2 Done"]


async def test_check_486_a_day_with_no_visit_is_the_headings_alone(agency: Agency) -> None:
    words = await sheet.visits_csv(agency.db, agency.tenant, date(2026, 3, 1),
                                   date(2026, 3, 31))
    assert cells(words) == [["Day", "Start", "End", "Client", "Area", "Caregiver", "Status"]]


@pytest.mark.parametrize(("first", "last", "why"), [
    (date(2026, 1, 6), date(2026, 1, 5), "The last day is before the first."),
    (date(2026, 1, 1), date(2026, 2, 1), "A visits sheet covers at most 31 days."),
])
async def test_check_486_dates_the_wrong_way_round_or_too_far_apart_are_refused(
        agency: Agency, first: date, last: date, why: str) -> None:
    with pytest.raises(sheet.BadDates) as refused:
        await sheet.visits_csv(agency.db, agency.tenant, first, last)
    assert str(refused.value) == why


async def test_check_486_thirty_one_days_are_allowed(agency: Agency) -> None:
    words = await sheet.visits_csv(agency.db, agency.tenant, date(2026, 1, 1),
                                   date(2026, 1, 31))
    assert len(cells(words)) == 2


async def test_check_486_another_agencys_visits_are_not_in_it(
        agency: Agency, db: Database) -> None:
    from kinshift import tenants

    async with db.transaction() as conn:
        other = await tenants.create(conn, name="Another agency", kind="test",
                                     clock_mode="manual", manual_now=START,
                                     settings={"debounce_seconds": 5})
    try:
        await roster_agency(db, other)
        words = await sheet.visits_csv(db, agency.tenant, date(2026, 1, 5), date(2026, 1, 5))
        assert len(cells(words)) == 2
        assert len(cells(await sheet.caregivers_csv(db, agency.tenant))) == 6
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, other)


# --- check 487 ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["=Sunita K.", "+Sunita", "-Sunita", "@sunita", "=1+1",
                                  "=HYPERLINK(\"x\")", "'Sunita", "''=Sunita", "'=Sunita"])
async def test_check_487_a_name_that_could_be_a_formula_goes_out_guarded_and_comes_back(
        agency: Agency, name: str) -> None:
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE people SET name = :name WHERE id = :p"),
                           {"p": agency.spare[0], "name": name})

    words = await sheet.caregivers_csv(agency.db, agency.tenant)

    [written] = [row[0] for row in cells(words) if row[1] == "'" + stored(11)]
    assert written == "'" + name, "an apostrophe before it"
    assert written[0] not in "=+-@"
    made = await sheet.look(agency.db, agency.tenant, words)
    assert (made.change, made.problems, made.same) == ((), (), 5), "and back as it was stored"
    assert (await person(agency, 11)).name == name


async def test_check_487_every_cell_is_guarded_not_only_the_name(agency: Agency) -> None:
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(
            text("UPDATE people SET pincode = '=1+1', language = '@x', attrs = attrs || "
                 "'{\"skills\": [\"=cmd\", \"-x\"], \"gender\": \"+f\"}' WHERE id = :p"),
            {"p": agency.spare[0]})
        await conn.execute(text("UPDATE clients SET name = '=Mr Sharma' WHERE id = :c"),
                           {"c": agency.client})

    for words in (await sheet.caregivers_csv(agency.db, agency.tenant),
                  await sheet.visits_csv(agency.db, agency.tenant, date(2026, 1, 5),
                                         date(2026, 1, 5))):
        for row in cells(words):
            for cell in row:
                assert not cell or cell[0] not in "=+-@", cell


def test_the_roster_sheet_is_made_with_no_database() -> None:
    from uuid import uuid4

    people = [sheet.Person(uuid4(), "caregiver", "B", "+91 00412 00002", "hindi", "122016",
                           "female", ("night", "day"), ("elder care",)),
              sheet.Person(uuid4(), "family", "F", "+91 00412 00003"),
              sheet.Person(uuid4(), "caregiver", "A", "0041200001")]
    assert sheet.roster_sheet(people) == (
        "Name,Phone,Area,Gender,Shift,Language,Skills\n"
        "A,0041200001,,,,,\n"
        "B,'+91 00412 00002,122016,female,day/night,hindi,elder care\n")
