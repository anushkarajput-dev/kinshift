"""Spec 015, checks 465 to 470: what a sheet would do to a roster. No database."""

import random
from uuid import UUID

import pytest

from kinshift import sheet

FACTS = sheet.facts({"Sector 21": "122016", "Palam Vihar": "122017"})
HEAD = "Name,Phone,Area,Gender,Shift,Language,Skills"


def person(n: int, role: str = "caregiver", **details) -> sheet.Person:
    """Someone already in the agency, stored the way the product stores them."""
    return sheet.Person(**({
        "id": UUID(int=n), "role": role, "name": f"Person {n}", "phone": f"+91 00412 {n:05d}",
        "language": "hindi", "pincode": "122016", "gender": "female",
        "shift_types": ("day", "night"), "skills": ("elder care",),
    } | details))


def line(n: int, **cells) -> str:
    """The sheet's row for person n as they are stored, with some cells changed."""
    row = {"name": f"Person {n}", "phone": f"00412 {n:05d}", "area": "Sector 21",
           "gender": "F", "shift": "both", "language": "Hindi", "skills": "elder care"} | cells
    return ",".join(row[key] for key in ("name", "phone", "area", "gender", "shift",
                                         "language", "skills"))


def plan(lines: list[str], roster: list[sheet.Person], head: str = HEAD) -> sheet.Plan:
    return sheet.plan(sheet.read("\n".join([head, *lines]), FACTS), roster)


# --- check 465 ---------------------------------------------------------------------------


def test_check_465_a_new_number_is_to_add() -> None:
    found = plan([line(1), line(7, name="Asha K.", shift="night")], [person(1)])

    [new] = found.add
    assert (new.name, new.phone, new.pincode, new.gender, new.shift_types, new.language,
            new.skills) == ("Asha K.", "0041200007", "122016", "female", ("night",), "hindi",
                            ("elder care",))
    assert (found.change, found.same, found.missing, found.problems) == ((), 1, (), ())


def test_check_465_a_known_caregiver_who_differs_is_to_change_with_old_and_new() -> None:
    found = plan([line(1, shift="day"), line(2)], [person(1), person(2)])

    [change] = found.change
    assert (change.person_id, change.name, change.phone) == (UUID(int=1), "Person 1",
                                                             "0041200001")
    assert change.changes == (sheet.Detail("shift types", ("day", "night"), ("day",)),)
    assert (found.add, found.same) == ((), 1)


def test_check_465_every_detail_a_sheet_holds_can_change() -> None:
    found = plan([line(1, name="Asha K.", area="Palam Vihar", gender="M", shift="night",
                       language="English", skills="infant care / cooking")], [person(1)])

    [change] = found.change
    assert change.changes == (
        sheet.Detail("name", "Person 1", "Asha K."),
        sheet.Detail("area", "122016", "122017"),
        sheet.Detail("gender", "female", "male"),
        sheet.Detail("shift types", ("day", "night"), ("night",)),
        sheet.Detail("language", "hindi", "english"),
        sheet.Detail("skills", ("elder care",), ("infant care", "cooking")),
    )


def test_check_465_shift_types_stored_in_the_other_order_are_the_same() -> None:
    found = plan([line(1)], [person(1, shift_types=("night", "day"))])
    assert (found.change, found.same) == ((), 1)


@pytest.mark.parametrize("stored", ["+91 00412 00001", "0041200001", "+91-00412-00001",
                                    "00412 00001", "91 0041200001"])
def test_check_465_a_stored_number_is_matched_by_its_ten_digits(stored: str) -> None:
    found = plan([line(1, shift="day")], [person(1, phone=stored)])
    assert found.add == () and len(found.change) == 1


# --- check 466 ---------------------------------------------------------------------------


def test_check_466_an_empty_cell_changes_nothing_about_anybody() -> None:
    found = plan([line(1, area="", gender="", shift="", language="", skills="")], [person(1)])
    assert (found.add, found.change, found.same, found.problems) == ((), (), 1, ())


def test_check_466_a_column_the_sheet_does_not_have_changes_nothing() -> None:
    found = plan(["Person 1,00412 00001"], [person(1)], head="Name,Phone")
    assert (found.add, found.change, found.same) == ((), (), 1)


def test_check_466_an_area_that_is_not_kept_changes_nothing() -> None:
    found = plan([line(1, area="Wazirabad")], [person(1)])
    assert (found.change, found.same) == ((), 1)
    assert found.notes == ("Row 2, the area: not one of the agency's areas, so it is not kept.",)


def test_check_466_someone_new_with_no_shift_types_is_added_with_a_note() -> None:
    """Nobody is offered a visit without a shift type, and the owner should
    not find that out from silence."""
    found = plan(["Asha K.,00412 00009"], [], head="Name,Phone")

    [new] = found.add
    assert (new.gender, new.shift_types, new.language, new.pincode, new.skills) == (
        None, None, None, None, None)
    assert found.notes == ("Row 2: no shift types are said, so this caregiver will be "
                           "offered no visit until they are.",)


# --- check 467 ---------------------------------------------------------------------------


def test_check_467_a_caregiver_not_in_the_sheet_is_listed_and_nowhere_else() -> None:
    found = plan([line(1)], [person(1), person(2, name="Bina T."), person(3, name="Asha K.")])

    assert found.missing == ("Bina T.", "Asha K."), "in the order of their numbers"
    assert (found.add, found.change, found.same, found.problems) == ((), (), 1, ())


def test_check_467_someone_whose_row_had_a_problem_is_in_the_sheet() -> None:
    found = plan([line(1, gender="femail")], [person(1)])

    assert found.missing == ()
    assert found.problems == ("Row 2, the gender: not a word for female or male that is known.",)
    assert (found.add, found.change, found.same) == ((), (), 0)


def test_check_467_only_caregivers_are_missed() -> None:
    found = plan([line(1)], [person(1), person(2, role="family"), person(3, role="owner"),
                             person(4, role="applicant"), person(5, role="enquirer")])
    assert found.missing == ()


def test_check_467_a_caregiver_with_no_number_is_not_in_any_sheet() -> None:
    found = plan([line(1)], [person(1), person(2, phone=None, name="Bina T.")])
    assert found.missing == ("Bina T.",)


# --- check 468 ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["family", "owner", "applicant", "enquirer"])
def test_check_468_a_number_that_is_not_a_caregivers_is_a_problem_not_a_change(
        role: str) -> None:
    found = plan([line(1), line(2, shift="day")], [person(1), person(2, role=role)])

    assert found.problems == (
        "Row 3: this number belongs to someone who is not a caregiver, so the row is not used.",)
    assert (found.add, found.change, found.same, found.missing) == ((), (), 1, ())


# --- check 469: the fingerprint --------------------------------------------------------------


def test_check_469_the_same_sheet_and_roster_give_the_same_fingerprint_in_any_order() -> None:
    lines = [line(1, shift="day"), line(2), line(7, name="Asha K."), line(8, name="Bina T.")]
    roster = [person(1), person(2), person(3)]
    first = plan(lines, roster)

    assert len(first.fingerprint) == 64
    rng = random.Random(4)
    for _ in range(5):
        rng.shuffle(lines)
        rng.shuffle(roster)
        again = plan(lines, roster)
        assert again.fingerprint == first.fingerprint
        # And the plan itself, apart from which row of the sheet each person sat in.
        assert [row.told() for row in again.add] == [row.told() for row in first.add]
        assert (again.change, again.same, again.missing) == (
            first.change, first.same, first.missing)


@pytest.mark.parametrize("cells", [
    {"name": "Person One"}, {"area": "Palam Vihar"}, {"gender": "M"}, {"shift": "day"},
    {"language": "English"}, {"skills": "infant care"}, {"phone": "00412 00006"},
])
def test_check_469_one_cell_changed_gives_another_fingerprint(cells: dict) -> None:
    roster = [person(1), person(2)]
    assert plan([line(1, **cells), line(2)], roster).fingerprint != plan(
        [line(1), line(2)], roster).fingerprint


@pytest.mark.parametrize("details", [
    {"name": "Person One"}, {"pincode": "122017"}, {"gender": "male"},
    {"shift_types": ("day",)}, {"language": "english"}, {"skills": ()},
    {"role": "family"}, {"phone": "+91 00412 00006"},
])
def test_check_469_one_person_changed_gives_another_fingerprint(details: dict) -> None:
    lines = [line(1), line(2)]
    assert plan(lines, [person(1, **details), person(2)]).fingerprint != plan(
        lines, [person(1), person(2)]).fingerprint


def test_check_469_a_caregiver_who_joined_since_gives_another_fingerprint() -> None:
    lines = [line(1)]
    assert plan(lines, [person(1), person(2)]).fingerprint != plan(
        lines, [person(1)]).fingerprint


def test_check_469_someone_who_is_no_caregiver_and_not_in_the_sheet_changes_nothing() -> None:
    """A new enquiry arriving between the look and the save must not make
    the owner look again."""
    lines = [line(1)]
    assert plan(lines, [person(1), person(2, role="enquirer")]).fingerprint == plan(
        lines, [person(1)]).fingerprint


# --- check 470 ---------------------------------------------------------------------------


def test_check_470_everything_in_a_plan_is_in_the_order_of_the_numbers() -> None:
    lines = [line(9, name="Nine"), line(3, shift="day"), line(8, name="Eight"),
             line(1, shift="night"), line(2, shift="day")]
    roster = [person(6, name="Six"), person(3), person(5, name="Five"), person(1), person(2),
              person(4, name="Four")]

    found = plan(lines, roster)
    assert [new.phone for new in found.add] == ["0041200008", "0041200009"]
    assert [change.phone for change in found.change] == ["0041200001", "0041200002",
                                                         "0041200003"]
    assert found.missing == ("Four", "Five", "Six")


def test_a_plan_is_shown_as_plain_values_a_page_can_print() -> None:
    import json

    found = plan([line(1, shift="day"), line(7, name="Asha K."), line(3, gender="femail")],
                 [person(1), person(2, name="Bina T."), person(3)])
    shown = sheet.shown(found)

    assert json.loads(json.dumps(shown)) == shown
    assert set(shown) == {"add", "change", "same", "missing", "problems", "notes", "not_read",
                          "fingerprint"}
    assert shown["add"] == [{"name": "Asha K.", "phone": "+91 00412 00007", "area": "122016",
                             "gender": "female", "shift_types": ["day", "night"],
                             "language": "hindi", "skills": ["elder care"]}]
    assert shown["change"] == [{"person_id": str(UUID(int=1)), "name": "Person 1",
                                "phone": "+91 00412 00001",
                                "changes": [{"detail": "shift types", "old": ["day", "night"],
                                             "new": ["day"]}]}]
    assert (shown["same"], shown["missing"]) == (0, ["Bina T."])
    assert shown["problems"] == [
        "Row 4, the gender: not a word for female or male that is known."]
