"""Spec 015, check 494: what deliberate breaks got past.

173 breaks were made in a copy of the source, one at a time. 33 were noticed
by no test. One of them changes nothing (in `sheet.read` the rows that are
kept are already in the sheet's order, and the sort after them stays, with a
comment). Each of the other 32 has a test here, seen failing against its
break. None was a fault in the product: every one is a rule that was written
and never tried.

What they have in common, in the order of this file:

- a cell written a way no test wrote it (an apostrophe, a digit that is not a
  decimal, a pincode with a space, two pincodes, a short row);
- "which one": a tie, two problems, two notes, two agencies, and nothing
  that fixed their order;
- the edge of a limit and of a day, never stood on;
- a state the product cannot reach by itself, put in place by hand;
- a rule after a run that reads an old name, with nobody renamed.
"""

import asyncio
from datetime import date, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import text

from kinshift import sheet, sim_sheet, simulator, tenants
from kinshift.db import Database, from_json
from kinshift.sheet_scoring import WRONG
from tests import test_sheet_plan as planning
from tests.agency import Agency
from tests.conftest import START
from tests.roster import line, roster_agency, sheet_of, steps
from tests.test_rule_i15 import BRIEF, GOOD, _worded
from tests.test_sheet_api import ASHA as NEW_ASHA
from tests.test_sheet_api import owner, save  # noqa: F401
from tests.test_sheet_out import cells, visit
from tests.test_sheet_read import ASHA, BINA, FACTS, HEAD, only, read, told
from tests.test_sheet_score import one
from tests.test_sim_families import _enquirer, _said

INDIA = ZoneInfo("Asia/Kolkata")


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await roster_agency(db, tenant)


def asha(**cells: str) -> str:
    """Asha's row with some cells written another way."""
    row = {"name": "Asha K.", "phone": "00412 37765", "area": "Sector 21", "gender": "F",
           "shift": "Day", "language": "Hindi", "skills": "elder care"} | cells
    return ",".join(row.values())


# --- reading: a cell written a way no test wrote it -------------------------------------


def test_a_tie_between_commas_and_semicolons_goes_to_commas() -> None:
    """Two of each in the first line: a spreadsheet's file has commas."""
    row = only(read("Name,Phone,Notes; for the office; only",
                    "Asha K.,00412 37765,calls after six; not on Sundays; ok"))

    assert (row.name, row.phone) == ("Asha K.", "0041237765")


def test_only_a_guard_is_taken_off_a_cell() -> None:
    """An apostrophe before a letter was typed by somebody. The one a sheet
    going out puts before `=`, `+`, `-`, `@` or another apostrophe was not."""
    assert only(read(HEAD, asha(name="'Asha K."))).name == "'Asha K."
    assert only(read(HEAD, asha(name="'=Asha K."))).name == "=Asha K."
    assert only(read(HEAD, asha(name="''Asha K."))).name == "'Asha K."


@pytest.mark.parametrize("written", ["00412 3776\u00b2", "00412 3776\u2460"])
def test_a_digit_that_is_no_decimal_is_a_problem_and_not_a_crash(written: str) -> None:
    """A raised two and a two in a circle are digits to Python and have no
    value as a decimal."""
    found = read(HEAD, asha(phone=written))

    assert found.rows == ()
    [problem] = found.problems
    assert problem.startswith("Row 2,") and "not a ten-digit mobile number" in problem


def test_ten_digits_that_start_with_91_are_the_whole_number() -> None:
    assert sheet.ten_digits("91000 00412") == "9100000412"
    assert sheet.ten_digits("+91 91000 00412") == "9100000412"
    assert only(read(HEAD, asha(phone="91000 00412"))).phone == "9100000412"


def test_two_pincodes_in_one_cell_are_not_an_area() -> None:
    row = only(read(HEAD, asha(area="122016 / 122017")))

    assert row.pincode is None
    assert row.notes == (f"Row 2, the area: {sheet.NOT_SERVED}.",)


def test_a_pincode_with_a_space_in_it_is_read() -> None:
    row = only(read(HEAD, asha(area="122 016")))

    assert (row.pincode, row.notes) == ("122016", ())


def test_a_pincode_in_devanagari_is_kept_in_western_digits() -> None:
    row = only(read(HEAD, asha(area="\u0967\u0968\u0968\u0966\u0967\u096c")))

    assert (row.pincode, row.notes) == ("122016", ())


@pytest.mark.parametrize("written", ["shift", "duty only", "shift ka time"])
def test_a_shift_cell_that_says_no_shift_is_a_problem(written: str) -> None:
    """Words that say nothing are left out of a shift cell, and a cell with
    nothing left has not said "nothing here": that is a dash or an empty cell."""
    found = read(HEAD, asha(shift=written))

    assert found.rows == ()
    [problem] = found.problems
    assert "day, night or both" in problem


def test_a_row_shorter_than_the_headings_is_read_with_the_rest_empty() -> None:
    row = only(read(HEAD, "Asha K.,00412 37765"))

    assert told(row) == ("Asha K.", "0041237765", None, None, None, None, None)


# --- reading: the edge of a limit ---------------------------------------------------------


def test_a_sheet_of_exactly_the_limit_is_read_and_one_character_more_is_not() -> None:
    sheet_text = "\n".join([HEAD, ASHA])
    exactly = sheet_text + "\n" * (sheet.MAX_CHARS - len(sheet_text))
    assert len(exactly) == sheet.MAX_CHARS

    assert [told(row) for row in sheet.read(exactly, FACTS).rows] == [
        told(only(read(HEAD, ASHA)))]
    assert sheet.read(exactly + "\n", FACTS) == sheet.Read(problems=(sheet.TOO_LONG,))


# --- reading: which column, which problem first ------------------------------------------


def test_a_sheet_with_no_phone_heading_still_says_which_columns_it_did_not_read() -> None:
    found = read("Name,Remarks,Aadhaar No", "Asha K.,calls after six,x")

    assert found.rows == () and len(found.problems) == 1
    assert [(column.column, column.heading, column.why) for column in found.not_read] == [
        ("B", "Remarks", "unknown"), ("C", "Aadhaar No", "identity")]


def test_an_identity_word_anywhere_in_a_heading_means_the_column_is_not_read() -> None:
    """ "Area / Card ID" has a part that names a known column. The word "ID"
    on its own wins: the column is not read at all, and the reason says so."""
    found = read("Name,Phone,Area / Card ID,Staff ID", "Asha K.,00412 37765,Sector 21,7")

    assert [(column.column, column.why) for column in found.not_read] == [
        ("C", "identity"), ("D", "identity")]
    assert only(found).pincode is None, "nothing of that column is kept"


def test_a_heading_that_names_two_columns_names_neither() -> None:
    found = read("Name,Phone,Gender / Shift", "Asha K.,00412 37765,F")

    assert [(column.column, column.why) for column in found.not_read] == [("C", "unknown")]
    row = only(found)
    assert (row.gender, row.shift_types) == (None, None)


def test_a_column_past_z_has_a_spreadsheets_letters() -> None:
    headings = ",".join(["Name", "Phone", *[""] * 25, "Remark", *[""] * 673, "Remark too"])
    found = read(headings, "Asha K.,00412 37765")

    assert [column.column for column in found.not_read] == ["AB", "ZZ"]


def test_problems_are_in_the_order_of_their_rows_whatever_kind_they_are() -> None:
    """Two rows that disagree about one number are found after every row has
    been read, and their sentence still stands where their first row does."""
    found = read(HEAD, asha(), asha(shift="Night"), BINA.replace("female", "zzz"))

    assert [problem.split(" ")[0] + " " + problem.split(" ")[1] for problem in found.problems
            ] == ["Rows 2", "Row 4,"]


# --- the plan -----------------------------------------------------------------------------


def test_a_row_refused_for_its_name_is_still_somebody_in_the_sheet() -> None:
    """The number is read after the name. A caregiver whose row has no name
    is a problem to mend, not a caregiver missing from the sheet."""
    found = planning.plan([planning.line(1, name="")], [planning.person(1)])

    assert len(found.problems) == 1 and found.problems[0].startswith("Row 2,")
    assert found.missing == ()


def test_the_fingerprint_changes_when_a_number_stops_being_somebody_elses() -> None:
    """Row 3's number is a family's, so the owner was shown a problem. With
    that family gone the same sheet would add a caregiver the owner never
    saw: the plan must not be the one they agreed to."""
    found = sheet.read("\n".join([planning.HEAD, planning.line(1),
                                  planning.line(90, name="Mr Rao")]), planning.FACTS)
    shown = sheet.plan(found, [planning.person(1), planning.person(90, role="family")])
    later = sheet.plan(found, [planning.person(1)])

    assert shown.add == () and len(shown.problems) == 1
    assert [row.phone for row in later.add] == ["0041200090"]
    assert shown.fingerprint != later.fingerprint


def test_what_the_sheet_got_wrong_comes_before_what_the_roster_made_of_it() -> None:
    found = planning.plan(
        [planning.line(1), planning.line(90, name="Mr Rao"), planning.line(7, gender="zzz")],
        [planning.person(1), planning.person(90, role="family")])

    assert [problem[:5] for problem in found.problems] == ["Row 4", "Row 3"]


def test_notes_are_in_the_order_of_their_rows_not_of_their_numbers() -> None:
    found = planning.plan([planning.line(8, area="Nowhere"), planning.line(3, area="Elsewhere")],
                          [])

    assert [row.phone for row in found.add] == ["0041200003", "0041200008"]
    assert [note[:5] for note in found.notes] == ["Row 2", "Row 3"]


def test_only_the_areas_an_agency_serves_are_read_by_name() -> None:
    known = sheet.facts_from({"area_pincodes": {"Koramangala": "560034",
                                                "Indiranagar": "560038"},
                              "areas_served": ["Koramangala"]})

    assert dict(known.areas) == {"koramangala": "560034"}


def test_an_agencys_own_pincodes_are_the_ones_a_sheet_is_read_by() -> None:
    known = sheet.facts_from({"area_pincodes": {"Koramangala": "560034"}})

    assert dict(known.areas) == {"koramangala": "560034"}


# --- saving -------------------------------------------------------------------------------


async def test_the_step_for_a_new_caregiver_holds_only_what_the_sheet_said(
        agency: Agency) -> None:
    words = "Name,Phone\nZarina T.,00412 00901"
    made = await sheet.look(agency.db, agency.tenant, words)
    await sheet.apply(agency.db, agency.tenant, words, made.fingerprint)

    [added] = [step for step in await steps(agency) if step.type == "roster.person_added"]
    assert from_json(added.data) == {"name": "Zarina T."}


async def test_the_roster_is_named_by_agency_as_well_as_fenced(
        agency: Agency, db: Database) -> None:
    """Asked for one agency's people from inside another's fence, the answer
    is nobody: never the people of whichever fence the question came from."""
    async with db.transaction() as conn:
        other = await tenants.create(conn, name="Another agency", kind="test",
                                     clock_mode="manual", manual_now=START,
                                     settings={"debounce_seconds": 5})
    try:
        await roster_agency(db, other, spares=1)
        async with db.transaction(other) as conn:
            assert await sheet.roster(conn, agency.tenant) == []
            assert len(await sheet.roster(conn, other)) == 3
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, other)


async def sandbox_of(db: Database) -> UUID:
    async with db.transaction() as conn:
        return await tenants.create(conn, name="A sandbox", kind="sandbox",
                                    clock_mode="manual", manual_now=START,
                                    settings={"debounce_seconds": 5})


async def test_a_sandbox_over_its_limit_can_still_change_somebody(db: Database) -> None:
    """Put in place by hand: the product never lets a sandbox hold sixty-one.
    The limit is on adding, and a sheet that adds nobody is not refused."""
    sandbox = await sandbox_of(db)
    try:
        agency = await roster_agency(db, sandbox, spares=sheet.MAX_SANDBOX_CAREGIVERS)
        assert (await agency.one(
            "SELECT count(*) AS n FROM people WHERE role = 'caregiver'")).n == 61
        words = sheet_of(line(11, "Spare 0", shift="day"))

        made = await sheet.look(db, sandbox, words)
        done = await sheet.apply(db, sandbox, words, made.fingerprint)

        assert [who["name"] for who in done.changed] == ["Spare 0"] and done.skipped == ()
        with pytest.raises(sheet.TooMany):
            await sheet.look(db, sandbox, sheet_of(line(901, "Asha K.")))
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, sandbox)


async def test_counting_a_sandbox_does_not_wait_for_anybody_who_points_at_its_row(
        db: Database) -> None:
    """Every insert of a step, an offer or a message holds the agency's row
    FOR KEY SHARE until it commits. The count before an add locks that row
    FOR NO KEY UPDATE, which does not wait for them; FOR UPDATE would, and
    then a saved sheet would stop behind every other transaction."""
    sandbox = await sandbox_of(db)
    try:
        agency = await roster_agency(db, sandbox)
        words = sheet_of(line(901, "Asha K."))
        made = await sheet.look(db, sandbox, words)
        async with db.transaction(sandbox) as holder:
            await holder.execute(text("SELECT 1 FROM tenants WHERE id = :t FOR KEY SHARE"),
                                 {"t": sandbox})
            xid = (await holder.execute(text("SELECT txid_current()"))).scalar_one()
            saving = asyncio.create_task(sheet.apply(db, sandbox, words, made.fingerprint))
            for _ in range(600):
                if saving.done():
                    break
                behind = (await agency.one(
                    "SELECT count(*) AS n FROM pg_locks WHERE NOT granted "
                    f"AND locktype = 'transactionid' AND transactionid = '{int(xid)}'::xid")).n
                if behind:
                    saving.cancel()
                    raise AssertionError("the save waited for a lock that only points at "
                                         "the agency's row")
                await asyncio.sleep(0.05)
            done = await saving

        assert [who["name"] for who in done.added] == ["Asha K."]
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, sandbox)


# --- sheets going out: the edges of a day -------------------------------------------------


async def test_a_visit_at_the_midnight_after_the_last_day_is_the_next_days(
        agency: Agency) -> None:
    await visit(agency, 30.5, agency.spare[0], "scheduled")      # Wednesday 7th, 12:00 am

    two_days = cells(await sheet.visits_csv(agency.db, agency.tenant, date(2026, 1, 5),
                                            date(2026, 1, 6)))
    the_next = cells(await sheet.visits_csv(agency.db, agency.tenant, date(2026, 1, 7),
                                            date(2026, 1, 7)))

    assert [row[5] for row in two_days[1:]] == ["Meena"]
    assert [(row[0], row[1], row[5]) for row in the_next[1:]] == [
        ("2026-01-07", "00:00", "Spare 0")]


async def test_a_day_starts_at_midnight_on_the_agencys_clock(agency: Agency) -> None:
    """Two in the morning in India is the evening before in UTC."""
    await visit(agency, 8.5, agency.spare[1], "scheduled")       # Tuesday 6th, 2:00 am

    tuesday = cells(await sheet.visits_csv(agency.db, agency.tenant, date(2026, 1, 6),
                                           date(2026, 1, 6)))
    monday = cells(await sheet.visits_csv(agency.db, agency.tenant, date(2026, 1, 5),
                                          date(2026, 1, 5)))

    assert [(row[0], row[1], row[5]) for row in tuesday[1:]] == [
        ("2026-01-06", "02:00", "Spare 1")]
    assert [row[5] for row in monday[1:]] == ["Meena"]


# --- the endpoints ------------------------------------------------------------------------


async def test_a_fingerprint_longer_than_one_is_not_a_stale_plan(
        owner: httpx.AsyncClient) -> None:  # noqa: F811
    """Sixty-four characters that match nothing are a plan that has moved on
    (409). Sixty-five are not a fingerprint (422), and are not compared."""
    words = "\n".join([HEAD, NEW_ASHA])

    assert (await save(owner, words, "0" * 64)).status_code == 409
    assert (await save(owner, words, "0" * 65)).status_code == 422


# --- the score ----------------------------------------------------------------------------


def test_a_row_read_where_the_key_has_nothing_is_wrongly_read() -> None:
    scored = one("Asha K.,00412 37765,Sector 21,F,both,Hindi,elder care,", outcome="empty")

    assert (scored.did, scored.verdict, scored.columns) == (
        "read", WRONG, ("a row with nothing in it",))


# --- rules checked after a run: a name a caregiver used to have ----------------------------


@pytest.fixture
async def renamed(agency: Agency) -> Agency:
    """Meena is Zarina T. since a sheet the owner saved, by the product's own
    code, so the step a rule reads is the step the product writes."""
    words = sheet_of(line(1, "Zarina T."))
    made = await sheet.look(agency.db, agency.tenant, words)
    done = await sheet.apply(agency.db, agency.tenant, words, made.fingerprint)
    assert [who["name"] for who in done.changed] == ["Meena"]
    assert await broken(agency) == []
    return agency


async def broken(agency: Agency) -> list[str]:
    async with agency.db.transaction(agency.tenant) as conn:
        return [found for found in await simulator.check(conn, agency.tenant)
                if found.startswith(("I14", "I15"))]


async def test_i14_knows_the_name_a_caregiver_had_before_a_sheet(renamed: Agency) -> None:
    async with renamed.db.transaction(renamed.tenant) as conn:
        _, conversation = await _enquirer(conn, renamed.tenant)
        await _said(conn, renamed.tenant, conversation, "Kal Meena aayengi.")
        await _said(conn, renamed.tenant, conversation, "Kal coordinator call karenge.")

    [found] = await broken(renamed)
    assert found.startswith("I14") and "names a caregiver" in found


async def test_i15_knows_the_name_a_caregiver_had_before_a_sheet(renamed: Agency) -> None:
    async with renamed.db.transaction(renamed.tenant) as conn:
        await _worded(conn, renamed.tenant, GOOD, BRIEF)
        await _worded(conn, renamed.tenant, f"Meena aayengi. {GOOD}", BRIEF)

    # The same message is to a family, so I14 speaks of it too: read I15 alone.
    [found] = [found for found in await broken(renamed) if found.startswith("I15")]
    assert found.endswith("it named a caregiver: Meena")


# --- the simulated owner ------------------------------------------------------------------


async def test_the_simulated_sheet_is_saved_at_noon_of_the_first_day(
        db: Database, tenant: UUID) -> None:
    """A sheet saved before anything has happened changes nothing that
    exists: every offer of the run would be made after it, and no rule would
    ever have an offer from before the sheet to judge."""
    async with db.transaction(tenant) as conn:
        await sim_sheet.add(conn, tenant)
        [due] = (await conn.execute(text(
            "SELECT run_at FROM jobs WHERE tenant_id = :t AND kind = :kind"),
            {"t": tenant, "kind": sim_sheet.KIND})).scalars()

    assert due - START == timedelta(hours=6.5)
    assert (simulator.START + timedelta(seconds=sim_sheet.NOON)).astimezone(
        INDIA).time() == time(12, 0)
