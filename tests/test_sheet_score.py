"""Spec 015, check 491: the test sheet is scored, and the score can be less
than perfect in every way it counts.

The sheets in the first half of this file are written here, so that each
verdict has a row where it is the only thing to say. The last tests open the
writer's sheet."""

import json
from pathlib import Path

from kinshift import sheet, sheet_scoring
from kinshift.sheet_scoring import AS_KEY, LEFT_OUT, LESS, REFUSED, WRONG, Scored, score

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "tests" / "data"
RESULTS = ROOT / "docs" / "results" / "roster-sheet.md"

HEAD = "Name,Phone,Area,Gender,Shift,Language,Skills,Remark"
ASHA = {"outcome": "read", "name": "Asha K.", "phone": "0041237765", "pincode": "122016",
        "gender": "female", "shift_types": ["night", "day"], "language": "hindi",
        "skills": ["elder care"]}


def one(row: str, **key) -> Scored:
    """A sheet of one row and the key's line for it."""
    [scored] = score(f"{HEAD}\n{row}", [{"sheet_row": 2, **key}])
    return scored


def test_a_row_read_as_the_key_says() -> None:
    scored = one("Asha K.,00412 37765,Sector 21,F,both,Hindi,elder care,", **ASHA)
    assert (scored.verdict, scored.columns, scored.did) == (AS_KEY, (), "read")
    assert set(scored.details.values()) == {"same"}


def test_a_detail_left_empty_where_the_key_has_one_is_read_with_less() -> None:
    scored = one("Asha K.,00412 37765,Somewhere Else,F,both,Hindi,elder care,", **ASHA)
    assert (scored.verdict, scored.columns) == (LESS, ("the area",))
    assert scored.details["area"] == "less"


def test_each_detail_read_differently_is_wrongly_read() -> None:
    for row, column in (
            ("Asha Kumari,00412 37765,Sector 21,F,both,Hindi,elder care,", "the name"),
            ("Asha K.,00412 37766,Sector 21,F,both,Hindi,elder care,", "the phone number"),
            ("Asha K.,00412 37765,Palam Vihar,F,both,Hindi,elder care,", "the area"),
            ("Asha K.,00412 37765,Sector 21,M,both,Hindi,elder care,", "the gender"),
            ("Asha K.,00412 37765,Sector 21,F,night,Hindi,elder care,", "the shift types"),
            ("Asha K.,00412 37765,Sector 21,F,both,English,elder care,", "the language"),
            ("Asha K.,00412 37765,Sector 21,F,both,Hindi,\"elder, care\",", "the skills")):
        scored = one(row, **ASHA)
        assert (scored.verdict, scored.columns) == (WRONG, (column,)), row


def test_a_detail_kept_where_the_key_has_none_is_wrong_not_less() -> None:
    scored = one("Asha K.,00412 37765,Sector 21,F,both,Hindi,elder care,",
                 **(ASHA | {"gender": None, "skills": []}))
    assert (scored.verdict, scored.columns) == (WRONG, ("the gender", "the skills"))


def test_a_row_the_key_reads_and_the_reader_refuses_is_wrongly_refused() -> None:
    scored = one("Asha K.,00412 37765,Sector 21,femail,both,Hindi,elder care,", **ASHA)
    assert (scored.verdict, scored.columns, scored.did) == (REFUSED, ("the gender",),
                                                            "refused")


def test_a_row_that_cannot_be_used_and_is_refused_is_as_the_key_says() -> None:
    same = one("Asha K.,00412,Sector 21,F,both,Hindi,,", outcome="cannot_read", why="phone")
    assert (same.verdict, same.same_reason, same.columns) == (
        AS_KEY, True, ("the phone number",))

    other = one("Asha K.,00412,Sector 21,F,both,Hindi,,", outcome="cannot_read",
                why="gender")
    assert (other.verdict, other.same_reason) == (AS_KEY, False)


def test_a_row_that_cannot_be_used_and_is_read_is_wrongly_read() -> None:
    scored = one("Asha K.,00412 37765,Sector 21,F,both,Hindi,,", outcome="cannot_read",
                 why="language")
    assert (scored.verdict, scored.did) == (WRONG, "read")


def test_a_row_that_cannot_be_used_and_is_passed_over_is_left_out() -> None:
    scored = one(",,,,,,,", outcome="cannot_read", why="no name")
    assert (scored.verdict, scored.did) == (LEFT_OUT, "empty")


def test_a_repeat_is_right_only_as_a_repeat_of_the_row_the_key_names() -> None:
    row = "Asha K.,00412 37765,Sector 21,F,both,Hindi,elder care,"
    words = "\n".join([HEAD, row, "Bina T.,00412 37766,,,,,,", row])

    right = score(words, [{"sheet_row": 2, **ASHA}, {"sheet_row": 4, "outcome": "repeat",
                                                     "of": 2}])
    assert [scored.verdict for scored in right] == [AS_KEY, AS_KEY]

    wrong = score(words, [{"sheet_row": 4, "outcome": "repeat", "of": 3}])
    assert wrong[0].verdict == WRONG

    differs = "\n".join([HEAD, row, row.replace("both", "night")])
    refused = score(differs, [{"sheet_row": 3, "outcome": "repeat", "of": 2}])
    assert (refused[0].verdict, refused[0].columns) == (
        REFUSED, ("the same number on rows that disagree",))


def test_an_empty_row_is_right_only_if_nothing_is_said_about_it() -> None:
    assert one(",,,,,,,", outcome="empty").verdict == AS_KEY
    remark = one(",,,,,,,left in March", outcome="empty")
    assert (remark.verdict, remark.did) == (REFUSED, "refused")


def test_a_sheet_whose_headings_cannot_be_read_refuses_every_row() -> None:
    scored = score("Who,Number\nAsha K.,00412 37765\n,\n",
                   [{"sheet_row": 2, **ASHA}, {"sheet_row": 3, "outcome": "empty"}])
    assert [(row.verdict, row.columns) for row in scored] == [
        (REFUSED, ("the whole sheet",)), (AS_KEY, ())]


def test_the_score_sheet_counts_each_verdict_and_quotes_nothing() -> None:
    words = "\n".join([
        HEAD,
        "Asha K.,00412 37765,Sector 21,F,both,Hindi,elder care,",      # as the key says
        "Zubeida Q.,00412 37766,Sector 21,M,both,Hindi,elder care,",   # wrong gender
        "Yasmin R.,00412 37767,Sector 21,femail,both,Hindi,,",          # wrongly refused
        "Xavier P.,00412,Sector 21,M,both,Hindi,,",                     # refused, as keyed
        ",,,,,,,"])
    key = [{"sheet_row": 2, **ASHA},
           {"sheet_row": 3, **(ASHA | {"name": "Zubeida Q.", "phone": "0041237766"})},
           {"sheet_row": 4, **(ASHA | {"name": "Yasmin R.", "phone": "0041237767",
                                       "skills": []})},
           {"sheet_row": 5, "outcome": "cannot_read", "why": "phone"},
           {"sheet_row": 6, "outcome": "empty"}]

    text = sheet_scoring.report(score(words, key),
                                sheet.read(words, sheet_scoring.facts()).not_read)

    assert "| A careful person can read it | 3 | 1 | 0 | 1 | 1 | 0 |" in text
    assert "| It cannot be used | 1 | 1 | 0 | 0 | 0 | 0 |" in text
    assert "| Nothing in the row | 1 | 1 | 0 | 0 | 0 | 0 |" in text
    assert "| The gender | 1 | 0 | 1 |" in text
    assert "- Row 3: wrongly read (the gender)." in text
    assert "- Row 4: wrongly refused (the gender)." in text
    assert "- Column H: a heading that names nothing a roster holds." in text
    assert "Of the 1 rows refused as the key says, 1 were refused for the key's own" in text
    for typed in ("Zubeida", "Yasmin", "Xavier", "femail", "37766", "Remark"):
        assert typed not in text


# --- the writer's sheet ---------------------------------------------------------------------


def key() -> list[dict]:
    return [json.loads(line) for line in (DATA / sheet_scoring.KEY).read_text().splitlines()
            if line.strip()]


def test_check_491_the_key_has_a_line_for_every_row_after_the_headings() -> None:
    lines = key()
    assert len(lines) >= 60
    assert [line["sheet_row"] for line in lines] == list(
        range(lines[0]["sheet_row"], lines[0]["sheet_row"] + len(lines)))
    assert {line["outcome"] for line in lines} == {"read", "cannot_read", "repeat", "empty"}
    for line in lines:
        if line["outcome"] == "read":
            assert len(line["phone"]) == 10 and line["phone"].startswith("00"), "invented"
        if line["outcome"] == "cannot_read":
            assert line["why"] in sheet_scoring.WHY


def test_check_491_the_score_sheet_matches_the_code() -> None:
    assert RESULTS.read_text(encoding="utf-8") == sheet_scoring.from_files(DATA), (
        "run `uv run python scripts/score_sheet.py` again")


def test_check_491_no_word_added_to_a_list_since_is_in_the_sheet() -> None:
    """The lists as they stood before the sheet was opened are kept beside
    it. A list may grow, from a source of its own; never by a heading or a
    cell of the sheet that scores it."""
    before = json.loads((DATA / sheet_scoring.LISTS).read_text(encoding="utf-8"))
    now = sheet.word_lists()
    in_the_sheet = sheet_scoring.sheet_words((DATA / sheet_scoring.SHEET).read_text("utf-8"))

    assert set(now) == set(before), "a new list is a new way to read: score it first"
    for name, words in now.items():
        added = set(words) - set(before[name])
        assert not added & in_the_sheet, (name, sorted(added & in_the_sheet))
        assert not {sheet._plain(word) for word in added} & in_the_sheet, name


def test_check_491_a_word_from_the_sheet_added_to_a_list_would_be_noticed() -> None:
    """The check above, seen failing: a list with one of the sheet's own
    words in it that was not there before."""
    in_the_sheet = sheet_scoring.sheet_words((DATA / sheet_scoring.SHEET).read_text("utf-8"))
    before = json.loads((DATA / sheet_scoring.LISTS).read_text(encoding="utf-8"))
    known = {word for words in before.values() for word in words}
    assert in_the_sheet - known, "the sheet has words the lists did not have"
    assert len(in_the_sheet) > 100
