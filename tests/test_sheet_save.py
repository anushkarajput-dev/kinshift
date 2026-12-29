"""Spec 015, checks 471 to 484: looking at a sheet and saving it."""

import asyncio
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from kinshift import events, sheet, tenants
from kinshift.db import Database, from_json, to_json
from tests.agency import CANCEL, Agency
from tests.conftest import START
from tests.roster import (
    FAMILY,
    as_stored,
    everything,
    line,
    person,
    roster_agency,
    sheet_of,
    steps,
    stored,
    waiting,
)

ASHA = line(50, "Asha K.", gender="M", shift="night", language="English",
            skills="elder care, cooking", area="Palam Vihar")


@pytest.fixture
async def agency(db: Database, tenant: UUID) -> Agency:
    return await roster_agency(db, tenant)


def attrs(row) -> dict:
    return from_json(row.attrs)


async def look(agency: Agency, *lines: str) -> tuple[str, sheet.Plan]:
    words = sheet_of(*lines)
    return words, await sheet.look(agency.db, agency.tenant, words)


async def saved(agency: Agency, *lines: str) -> sheet.Saved:
    words, made = await look(agency, *lines)
    return await sheet.apply(agency.db, agency.tenant, words, made.fingerprint)


# --- check 471 ---------------------------------------------------------------------------


async def test_check_471_looking_saves_nothing(agency: Agency) -> None:
    before = await everything(agency)

    _, made = await look(agency, line(1, "Meena", shift="day"), ASHA, line(11, "Spare 0"))

    assert (len(made.add), len(made.change), made.same) == (1, 1, 1)
    assert made.missing == ("Spare 1", "Spare 2", "Spare 3")
    assert await everything(agency) == before
    assert await steps(agency) == []


# --- check 472 ---------------------------------------------------------------------------


async def test_check_472_a_save_adds_and_changes_exactly_what_the_plan_said(
        agency: Agency) -> None:
    untouched = {n: tuple(await person(agency, n)) for n in (11, 13, 14, FAMILY)}

    done = await saved(agency, line(1, "Meena", shift="day"), line(11, "Spare 0"),
                       line(12, "Spare One", area="Palam Vihar"), ASHA)

    assert [who["name"] for who in done.added] == ["Asha K."]
    assert [who["name"] for who in done.changed] == ["Meena", "Spare 1"]
    assert done.skipped == ()

    meena, one, asha = [await person(agency, n) for n in (1, 12, 50)]
    assert attrs(meena)["shift_types"] == ["day"] and meena.name == "Meena"
    assert (one.name, one.pincode) == ("Spare One", "122017")
    assert (asha.role, asha.name, asha.language, asha.pincode) == (
        "caregiver", "Asha K.", "english", "122017")
    assert (attrs(asha)["gender"], attrs(asha)["shift_types"], attrs(asha)["skills"]) == (
        "male", ["night"], ["elder care", "cooking"])
    for n, before in untouched.items():
        assert tuple(await person(agency, n)) == before

    recorded = await steps(agency)
    assert [(step.type, step.subject_id) for step in recorded] == [
        ("roster.person_changed", str(meena.id)),
        ("roster.person_changed", str(one.id)),
        ("roster.person_added", str(asha.id)),
        ("roster.sheet_saved", None),
    ], "one step for each person, in the order of their numbers, and one for the sheet"
    assert recorded[0].data == {"changes": [
        {"detail": "shift types", "old": ["day", "night"], "new": ["day"]}]}
    assert recorded[1].data == {"changes": [
        {"detail": "name", "old": "Spare 1", "new": "Spare One"},
        {"detail": "area", "old": "122016", "new": "122017"}]}
    assert recorded[2].data == {
        "name": "Asha K.", "area": "122017", "gender": "male", "shift_types": ["night"],
        "language": "english", "skills": ["elder care", "cooking"]}
    assert recorded[3].data == {"added": 1, "changed": 2, "skipped": 0,
                                "fingerprint": done.fingerprint}
    assert all(step.subject_type == "person" for step in recorded[:3])


async def test_check_472_no_step_holds_a_phone_number(agency: Agency) -> None:
    await saved(agency, line(1, "Meena", shift="day"), ASHA)

    for step in await steps(agency):
        assert "00412" not in to_json(step.data) and "0041" not in (step.reason or "")


# --- check 473 ---------------------------------------------------------------------------


async def test_check_473_a_wrong_fingerprint_saves_nothing_and_says_so(agency: Agency) -> None:
    words, made = await look(agency, line(1, "Meena", shift="day"), ASHA)
    before = await everything(agency)

    for wrong in ("", "0" * 64, made.fingerprint[:-1], made.fingerprint.upper()):
        with pytest.raises(sheet.Stale) as refused:
            await sheet.apply(agency.db, agency.tenant, words, wrong)
        assert str(refused.value) == ("The roster or the sheet has changed since you "
                                      "looked. Look at the sheet again before saving.")
    assert await everything(agency) == before


async def test_check_473_a_sheet_changed_since_saves_nothing(agency: Agency) -> None:
    _, made = await look(agency, line(1, "Meena", shift="day"), ASHA)
    before = await everything(agency)

    with pytest.raises(sheet.Stale):
        await sheet.apply(agency.db, agency.tenant,
                          sheet_of(line(1, "Meena", shift="night"), ASHA), made.fingerprint)
    assert await everything(agency) == before


async def test_check_473_a_roster_changed_since_saves_nothing(agency: Agency) -> None:
    words, made = await look(agency, line(1, "Meena", shift="day"), ASHA)
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE people SET pincode = '122017' WHERE id = :p"),
                           {"p": agency.meena})
    before = await everything(agency)

    with pytest.raises(sheet.Stale):
        await sheet.apply(agency.db, agency.tenant, words, made.fingerprint)
    assert await everything(agency) == before


# --- check 474 ---------------------------------------------------------------------------


async def test_check_474_a_new_caregiver_is_as_a_seeded_one_and_is_offered_a_visit(
        db: Database, tenant: UUID) -> None:
    agency = await roster_agency(db, tenant, spares=0)
    await saved(agency, line(50, "Asha K."))

    asha = await person(agency, 50)
    assert (attrs(asha)["reliability"], attrs(asha)["urgent_offers"]) == (0.5, False)
    chat = await agency.all(
        "SELECT channel, external_id FROM conversations WHERE person_id = :p", p=asha.id)
    assert [tuple(row) for row in chat] == [("sim", str(asha.id))]

    await agency.says(agency.meena, CANCEL)
    assert await agency.offers() == {asha.id: (1, "sent")}
    assert len(await agency.sent_to(asha.id)) == 1


async def test_check_474_what_a_sheet_does_not_say_is_left_out(agency: Agency) -> None:
    words = "Name,Phone\nAsha K.,00412 00050"
    made = await sheet.look(agency.db, agency.tenant, words)
    await sheet.apply(agency.db, agency.tenant, words, made.fingerprint)

    asha = await person(agency, 50)
    assert (asha.language, asha.pincode) == ("hinglish", None)
    assert attrs(asha) == {"reliability": 0.5, "urgent_offers": False}


# --- check 475 ---------------------------------------------------------------------------


async def test_check_475_a_changed_caregiver_keeps_what_a_sheet_does_not_hold(
        agency: Agency) -> None:
    oddly = "0041200011"                       # a number stored some other way
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(
            text("UPDATE people SET phone = :phone, attrs = attrs || CAST(:more AS jsonb) "
                 "WHERE id = :p"),
            {"p": agency.spare[0], "phone": oddly,
             "more": to_json({"urgent_offers": True, "worked_since": "2024"})})
    before = await agency.one("SELECT phone, attrs, created_at FROM people WHERE id = :p",
                              p=agency.spare[0])

    done = await saved(agency, line(11, "Sunita K.", shift="night", gender="M",
                                    skills="infant care"))

    assert [who["name"] for who in done.changed] == ["Spare 0"]
    after = await agency.one("SELECT name, phone, attrs, created_at FROM people "
                             "WHERE id = :p", p=agency.spare[0])
    assert after.phone == oddly, "character for character"
    assert after.created_at == before.created_at
    assert attrs(after) == attrs(before) | {"gender": "male", "shift_types": ["night"],
                                            "skills": ["infant care"]}
    assert attrs(after)["reliability"] == 0.95 and attrs(after)["worked_since"] == "2024"
    assert after.name == "Sunita K."


# --- check 476 ---------------------------------------------------------------------------


async def test_check_476_saved_twice_the_second_changes_nothing(agency: Agency) -> None:
    lines = [line(1, "Meena", shift="day"), ASHA]
    await saved(agency, *lines)
    before = await everything(agency)
    earlier = await steps(agency)

    again = await saved(agency, *lines)

    assert (again.added, again.changed, again.skipped) == ((), (), ())
    after = await everything(agency)
    assert {table for table in after if after[table] != before[table]} == {"events"}
    new = (await steps(agency))[len(earlier):]
    assert [step.type for step in new] == ["roster.sheet_saved"]
    assert new[0].data == {"added": 0, "changed": 0, "skipped": 0,
                           "fingerprint": again.fingerprint}


# --- check 477: someone else got there first ----------------------------------------------


async def test_check_477_a_caregiver_changed_since_the_check_is_skipped_and_the_rest_saved(
        agency: Agency) -> None:
    words, made = await look(agency, line(1, "Meena", shift="day"),
                             line(11, "Spare 0", shift="day"), line(12, "Spare 1", shift="day"))
    agreed = await sheet.agreed(agency.db, agency.tenant, words, made.fingerprint)
    # The state the race leaves: after the fingerprint was checked, somebody
    # else changed Spare 0.
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text("UPDATE people SET language = 'hindi' WHERE id = :p"),
                           {"p": agency.spare[0]})

    done = await sheet.save(agency.db, agency.tenant, agreed)

    assert [who["name"] for who in done.changed] == ["Meena", "Spare 1"]
    assert done.skipped == ({"name": "Spare 0", "phone": stored(11),
                             "why": "They were changed by someone else after you looked."},)
    zero = await person(agency, 11)
    assert (zero.language, attrs(zero)["shift_types"]) == ("hindi", ["day", "night"])
    assert [attrs(await person(agency, n))["shift_types"] for n in (1, 12)] == [["day"]] * 2
    recorded = await steps(agency)
    assert [(step.type, step.subject_id, step.why) for step in recorded] == [
        ("roster.person_changed", str(agency.meena), None),
        ("roster.person_skipped", str(agency.spare[0]), "changed_since"),
        ("roster.person_changed", str(agency.spare[1]), None),
        ("roster.sheet_saved", None, None)]
    assert [step.reason for step in recorded] == [
        "Changed by the roster sheet the owner saved",
        "Changed by someone else after the owner looked at the sheet, so the sheet's change "
        "was not made",
        "Changed by the roster sheet the owner saved",
        "The owner saved a roster sheet"]
    assert recorded[-1].data["skipped"] == 1 and recorded[-1].data["changed"] == 2


@pytest.mark.parametrize("what", ["role", "name", "phone", "language", "pincode", "gender",
                                  "shift_types", "skills", "gone"])
async def test_check_477_any_one_thing_changed_since_is_enough_to_skip(
        agency: Agency, what: str) -> None:
    """Each thing a plan looked at, changed on its own."""
    words, made = await look(agency, line(11, "Spare 0", shift="day"))
    agreed = await sheet.agreed(agency.db, agency.tenant, words, made.fingerprint)
    change = {
        "role": "UPDATE people SET role = 'applicant' WHERE id = :p",
        "name": "UPDATE people SET name = 'Somebody' WHERE id = :p",
        "phone": "UPDATE people SET phone = '+91 00412 00077' WHERE id = :p",
        "language": "UPDATE people SET language = 'english' WHERE id = :p",
        "pincode": "UPDATE people SET pincode = NULL WHERE id = :p",
        "gender": "UPDATE people SET attrs = attrs || '{\"gender\": \"male\"}' WHERE id = :p",
        "shift_types": "UPDATE people SET attrs = attrs || '{\"shift_types\": [\"night\"]}' "
                       "WHERE id = :p",
        "skills": "UPDATE people SET attrs = attrs || '{\"skills\": [\"x\"]}' WHERE id = :p",
        "gone": "DELETE FROM people WHERE id = :p",
    }[what]
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(text(change), {"p": agency.spare[0]})
    before = await agency.all("SELECT p::text AS row FROM people p WHERE id = :p",
                              p=agency.spare[0])

    done = await sheet.save(agency.db, agency.tenant, agreed)

    assert done.changed == () and len(done.skipped) == 1
    after = await agency.all("SELECT p::text AS row FROM people p WHERE id = :p",
                             p=agency.spare[0])
    assert after == before


async def test_check_477_what_a_sheet_does_not_look_at_may_change_meanwhile(
        agency: Agency) -> None:
    """Reliability moves with every visit. A save that skipped for it would
    skip people for no reason the owner could see."""
    words, made = await look(agency, line(11, "Spare 0", shift="day"))
    agreed = await sheet.agreed(agency.db, agency.tenant, words, made.fingerprint)
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(
            text("UPDATE people SET attrs = attrs || '{\"reliability\": 0.4}' WHERE id = :p"),
            {"p": agency.spare[0]})

    done = await sheet.save(agency.db, agency.tenant, agreed)

    assert [who["name"] for who in done.changed] == ["Spare 0"]
    zero = await person(agency, 11)
    assert (attrs(zero)["reliability"], attrs(zero)["shift_types"]) == (0.4, ["day"])


async def test_check_477_the_second_look_is_made_under_the_persons_lock(
        agency: Agency) -> None:
    """Through the lock: the save is already waiting for Spare 0 when
    somebody else changes them."""
    words, made = await look(agency, line(11, "Spare 0", shift="day"))
    async with agency.db.transaction(agency.tenant) as holder:
        await holder.execute(text("SELECT 1 FROM people WHERE id = :p FOR NO KEY UPDATE"),
                             {"p": agency.spare[0]})
        saving = asyncio.create_task(
            sheet.apply(agency.db, agency.tenant, words, made.fingerprint))
        await waiting(agency, 1, saving, behind=holder)
        await holder.execute(text("UPDATE people SET language = 'hindi' WHERE id = :p"),
                             {"p": agency.spare[0]})
    done = await saving

    assert done.changed == () and [who["name"] for who in done.skipped] == ["Spare 0"]
    zero = await person(agency, 11)
    assert (zero.language, attrs(zero)["shift_types"]) == ("hindi", ["day", "night"])


# --- check 478: the number is taken --------------------------------------------------------


async def test_check_478_a_number_taken_since_is_refused_by_the_database(
        agency: Agency) -> None:
    """Through the lock: somebody else's row with that number is not yet
    saved when the sheet's row is written, so no look could have seen it."""
    words, made = await look(agency, ASHA, line(51, "Bina T."))
    async with agency.db.transaction(agency.tenant) as holder:
        await holder.execute(
            text("INSERT INTO people (tenant_id, role, name, phone) "
                 "VALUES (:t, 'applicant', 'Applicant 1', :phone)"),
            {"t": agency.tenant, "phone": stored(50)})
        saving = asyncio.create_task(
            sheet.apply(agency.db, agency.tenant, words, made.fingerprint))
        await waiting(agency, 1, saving, behind=holder)
    done = await saving

    assert [who["name"] for who in done.added] == ["Bina T."]
    assert done.skipped == ({"name": "Asha K.", "phone": stored(50),
                             "why": "The number was taken by someone else after you "
                                    "looked."},)
    taken = await person(agency, 50)
    assert (taken.role, taken.name) == ("applicant", "Applicant 1")
    assert (await agency.one("SELECT count(*) AS n FROM people WHERE phone = :p",
                             p=stored(50))).n == 1
    recorded = await steps(agency)
    assert [(step.type, step.why) for step in recorded] == [
        ("roster.person_skipped", "number_taken"), ("roster.person_added", None),
        ("roster.sheet_saved", None)]
    assert recorded[0].subject_id is None
    assert recorded[0].data == {"why": "number_taken", "row": 2}
    assert recorded[0].reason == ("The number was taken by someone else after the owner "
                                  "looked at the sheet, so nobody was added")
    assert recorded[1].reason == "New in the roster sheet the owner saved"
    assert (await agency.one("SELECT count(*) AS n FROM conversations c JOIN people p "
                             "ON p.id = c.person_id WHERE p.phone = :p", p=stored(50))).n == 0


async def test_check_478_a_number_taken_since_and_stored_some_other_way_is_seen(
        agency: Agency) -> None:
    """The database's rule is on the characters. The same ten digits written
    another way get past it, so the save looks for the digits itself."""
    words, made = await look(agency, ASHA)
    agreed = await sheet.agreed(agency.db, agency.tenant, words, made.fingerprint)
    async with agency.db.transaction(agency.tenant) as conn:
        await conn.execute(
            text("INSERT INTO people (tenant_id, role, name, phone) "
                 "VALUES (:t, 'family', 'Somebody', '0041200050')"), {"t": agency.tenant})

    done = await sheet.save(agency.db, agency.tenant, agreed)

    assert done.added == () and [who["why"] for who in done.skipped] == [
        "The number was taken by someone else after you looked."]
    assert await person(agency, 50) is None


# --- checks 479 and 480 ---------------------------------------------------------------------


async def test_check_479_a_save_waits_for_the_persons_lock_and_480_holds_no_other(
        agency: Agency) -> None:
    lines = [line(1, "Meena", shift="day"), line(11, "Spare 0", shift="day"),
             line(12, "Spare 1", shift="day"), line(13, "Spare 2", shift="day"), ASHA]
    words, made = await look(agency, *lines)

    async def shifts_of(n: int) -> list[str]:
        return attrs(await person(agency, n))["shift_types"]

    async with agency.db.transaction(agency.tenant) as holder:
        await holder.execute(text("SELECT 1 FROM people WHERE id = :p FOR NO KEY UPDATE"),
                             {"p": agency.spare[1]})
        saving = asyncio.create_task(
            sheet.apply(agency.db, agency.tenant, words, made.fingerprint))
        await waiting(agency, 1, saving, behind=holder)

        # What the lock protects has not happened, and neither has anything
        # after it; the people before them in the order are saved.
        assert await shifts_of(1) == ["day"] and await shifts_of(11) == ["day"]
        assert await shifts_of(12) == ["day", "night"]
        assert await shifts_of(13) == ["day", "night"]
        assert await person(agency, 50) is None
        assert [step.type for step in await steps(agency)] == ["roster.person_changed"] * 2

        # Check 480: the waiting save holds nobody else's lock. Anyone but
        # the person it waits for can be locked at once by somebody else.
        async with agency.db.transaction(agency.tenant) as other:
            for free in (agency.meena, agency.spare[0], agency.spare[2], agency.spare[3]):
                await other.execute(
                    text("SELECT 1 FROM people WHERE id = :p FOR NO KEY UPDATE NOWAIT"),
                    {"p": free})
        assert (await agency.one(
            "SELECT count(*) AS n FROM pg_locks WHERE NOT granted")).n == 1
        assert not saving.done()

    done = await saving
    assert [who["name"] for who in done.changed] == ["Meena", "Spare 0", "Spare 1", "Spare 2"]
    assert [who["name"] for who in done.added] == ["Asha K."] and done.skipped == ()
    assert await shifts_of(12) == ["day"] and await shifts_of(13) == ["day"]


# --- check 481 ---------------------------------------------------------------------------


async def test_check_481_a_save_stopped_after_the_third_person_is_finished_by_saving_again(
        agency: Agency, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [line(1, "Meena", shift="day"), line(11, "Spare 0", shift="day"),
             line(12, "Spare 1", shift="day"), line(13, "Spare 2", shift="day"), ASHA]
    words, made = await look(agency, *lines)
    record, calls = events.record, []

    async def stops(*args, **kwargs):
        calls.append(args[2])
        if len(calls) == 4:
            raise RuntimeError("the app stopped")
        return await record(*args, **kwargs)

    monkeypatch.setattr(events, "record", stops)
    with pytest.raises(RuntimeError):
        await sheet.apply(agency.db, agency.tenant, words, made.fingerprint)
    monkeypatch.setattr(events, "record", record)

    async def shifts_of(n: int) -> list[str]:
        return attrs(await person(agency, n))["shift_types"]

    assert [await shifts_of(n) for n in (1, 11, 12)] == [["day"]] * 3
    assert await shifts_of(13) == ["day", "night"], "the fourth person's save was undone whole"
    assert await person(agency, 50) is None
    assert [step.type for step in await steps(agency)] == ["roster.person_changed"] * 3

    with pytest.raises(sheet.Stale):
        await sheet.apply(agency.db, agency.tenant, words, made.fingerprint)
    again = await saved(agency, *lines)

    assert [who["name"] for who in again.changed] == ["Spare 2"]
    assert [who["name"] for who in again.added] == ["Asha K."]
    recorded = await steps(agency)
    assert [step.type for step in recorded] == (
        ["roster.person_changed"] * 4 + ["roster.person_added", "roster.sheet_saved"])
    assert len({step.subject_id for step in recorded[:5]}) == 5, "nobody's step is repeated"
    assert recorded[-1].data["changed"] == 1 and recorded[-1].data["added"] == 1


# --- check 482 ---------------------------------------------------------------------------


async def test_check_482_a_sheet_touches_no_visit_offer_timer_or_message(
        db: Database, tenant: UUID) -> None:
    agency = await roster_agency(db, tenant, spares=10)
    await agency.says(agency.meena, CANCEL)
    assert await agency.offers() == {p: (1, "sent") for p in agency.spare[:3]}
    before = await everything(agency)

    # Spare 0 has an offer already; Spare 5 would be asked in the next wave.
    # The visit is at night, and both now take day visits only.
    done = await saved(agency, line(11, "Spare 0", shift="day"),
                       line(16, "Spare 5", shift="day"))
    assert len(done.changed) == 2

    after = await everything(agency)
    assert {table for table in after if after[table] != before[table]} == {"people", "events"}
    assert (await agency.offers())[agency.spare[0]] == (1, "sent")

    await agency.advance(600)
    await agency.worker().run_until_idle()
    second = {p for p, (wave, _) in (await agency.offers()).items() if wave == 2}
    assert agency.spare[5] not in second, "the next wave reads the new details"
    assert second == {agency.spare[n] for n in (3, 4, 6, 7, 8)}


# --- check 483 ---------------------------------------------------------------------------


async def test_check_483_another_agency_with_the_same_numbers_is_never_touched(
        agency: Agency, db: Database) -> None:
    async with db.transaction() as conn:
        other = await tenants.create(conn, name="Another agency", kind="test",
                                     clock_mode="manual", manual_now=START,
                                     settings={"debounce_seconds": 5})
    try:
        theirs = await roster_agency(db, other)
        before = await everything(theirs)
        lines = [line(1, "Meena", shift="day"), line(11, "Spare 0"), ASHA]

        words, made = await look(agency, *lines)
        ids = {change.person_id for change in made.change}
        assert ids == {agency.meena} and theirs.meena not in ids
        assert made.missing == ("Spare 1", "Spare 2", "Spare 3"), "ours alone, once each"
        await sheet.apply(agency.db, agency.tenant, words, made.fingerprint)

        assert await everything(theirs) == before
        assert await person(theirs, 50) is None
        assert (await theirs.one("SELECT count(*) AS n FROM people WHERE phone = :p",
                                 p=stored(50))).n == 0
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, other)


# --- check 484 ---------------------------------------------------------------------------


async def test_check_484_a_sandbox_at_its_limit_refuses_the_plan_whole_at_both_calls(
        db: Database) -> None:
    async with db.transaction() as conn:
        sandbox = await tenants.create(conn, name="A sandbox", kind="sandbox",
                                       clock_mode="manual", manual_now=START,
                                       settings={"debounce_seconds": 5})
    try:
        agency = await roster_agency(db, sandbox, spares=sheet.MAX_SANDBOX_CAREGIVERS - 3)
        # 58 caregivers: Meena and 57 spares. Two more fit, three do not.
        three = sheet_of(*as_stored(agency), line(901, "Asha K."), line(902, "Bina T."),
                         line(903, "Chitra M."))
        two = sheet_of(*as_stored(agency), line(901, "Asha K."), line(902, "Bina T."))
        before = await everything(agency)

        with pytest.raises(sheet.TooMany) as refused:
            await sheet.look(db, sandbox, three)
        assert str(refused.value) == (
            "A sandbox holds at most 60 caregivers. This sheet would make it 61, so it "
            "is refused whole.")

        made = await sheet.look(db, sandbox, two)
        assert len(made.add) == 2
        # Somebody joins between the look and the save, by a second sheet.
        other = sheet_of(line(904, "Deepa R."))
        await sheet.apply(db, sandbox, other, (await sheet.look(db, sandbox, other)).fingerprint)
        before = await everything(agency)
        with pytest.raises(sheet.TooMany):
            await sheet.apply(db, sandbox, two, made.fingerprint)
        assert await everything(agency) == before
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, sandbox)


async def test_check_484_an_agency_that_is_no_sandbox_has_no_such_limit(
        db: Database, tenant: UUID) -> None:
    agency = await roster_agency(db, tenant, spares=sheet.MAX_SANDBOX_CAREGIVERS)
    done = await saved(agency, line(901, "Asha K."), line(902, "Bina T."))
    assert len(done.added) == 2
    assert (await agency.one("SELECT count(*) AS n FROM people WHERE role = 'caregiver'")).n \
        == sheet.MAX_SANDBOX_CAREGIVERS + 3


async def test_a_person_added_by_a_sheet_has_a_random_id_of_their_own(agency: Agency) -> None:
    done = await saved(agency, ASHA, line(51, "Bina T."))
    ids = [UUID(who["person_id"]) for who in done.added]
    assert len(set(ids)) == 2 and all(one.version == uuid4().version for one in ids)


async def test_check_484_a_sandbox_that_filled_up_since_the_check_takes_nobody_more(
        db: Database) -> None:
    """The count under the agency's lock, with the state the race leaves put
    in place by hand: the sandbox filled up after the fingerprint was checked."""
    async with db.transaction() as conn:
        sandbox = await tenants.create(conn, name="A sandbox", kind="sandbox",
                                       clock_mode="manual", manual_now=START,
                                       settings={"debounce_seconds": 5})
    try:
        agency = await roster_agency(db, sandbox, spares=sheet.MAX_SANDBOX_CAREGIVERS - 3)
        words = sheet_of(line(901, "Asha K."), line(902, "Bina T."),
                         line(11, "Spare 0", shift="day"))
        agreed = await sheet.agreed(db, sandbox, words,
                                    (await sheet.look(db, sandbox, words)).fingerprint)
        async with db.transaction(sandbox) as conn:
            await conn.execute(
                text("INSERT INTO people (tenant_id, role, name, phone) "
                     "VALUES (:t, 'caregiver', 'Somebody', '+91 00412 00990')"),
                {"t": sandbox})

        done = await sheet.save(db, sandbox, agreed)

        assert [who["name"] for who in done.added] == ["Asha K."], "the sixtieth"
        assert done.skipped == ({"name": "Bina T.", "phone": stored(902),
                                 "why": "The sandbox already holds 60 caregivers."},)
        assert [who["name"] for who in done.changed] == ["Spare 0"], "a change adds nobody"
        assert (await agency.one(
            "SELECT count(*) AS n FROM people WHERE role = 'caregiver'")).n == 60
        recorded = await steps(agency)
        assert [(step.type, step.why) for step in recorded] == [
            ("roster.person_changed", None), ("roster.person_added", None),
            ("roster.person_skipped", "sandbox_full"), ("roster.sheet_saved", None)]
        assert recorded[2].reason == ("The sandbox already holds 60 caregivers, so nobody "
                                      "was added")
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, sandbox)


async def test_check_484_two_sheets_saved_at_once_cannot_pass_the_limit_between_them(
        db: Database) -> None:
    """Through the lock: the count waits for whoever holds the agency's row."""
    async with db.transaction() as conn:
        sandbox = await tenants.create(conn, name="A sandbox", kind="sandbox",
                                       clock_mode="manual", manual_now=START,
                                       settings={"debounce_seconds": 5})
    try:
        agency = await roster_agency(db, sandbox, spares=sheet.MAX_SANDBOX_CAREGIVERS - 2)
        words = sheet_of(line(901, "Asha K."))
        made = await sheet.look(db, sandbox, words)
        async with db.transaction(sandbox) as holder:
            await holder.execute(text("SELECT 1 FROM tenants WHERE id = :t FOR NO KEY UPDATE"),
                                 {"t": sandbox})
            saving = asyncio.create_task(sheet.apply(db, sandbox, words, made.fingerprint))
            await waiting(agency, 1, saving, behind=holder)
            assert await person(agency, 901) is None, "not added while the count waits"
            # The other sheet's caregiver, the sixtieth, saved first.
            await holder.execute(
                text("INSERT INTO people (tenant_id, role, name, phone) "
                     "VALUES (:t, 'caregiver', 'Somebody', '+91 00412 00990')"),
                {"t": sandbox})
        done = await saving

        assert done.added == () and [who["name"] for who in done.skipped] == ["Asha K."]
        assert await person(agency, 901) is None
    finally:
        async with db.transaction() as conn:
            await tenants.delete(conn, sandbox)
