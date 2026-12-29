"""Spec 015, checks 454 to 464: reading a roster sheet. No database.

Every sheet here is written in this file. The messy sheet an outside writer
made (`tests/data/roster_sheet.csv`) is scored in its own test and is never
the source of a word in a list.
"""

import pytest

from kinshift import sheet

FACTS = sheet.facts({"Sector 21": "122016", "Palam Vihar": "122017", "DLF Phase 2": "122002"})

HEAD = "Name,Phone,Area,Gender,Shift,Language,Skills"
ASHA = "Asha K.,00412 37765,Sector 21,F,Day,Hindi,elder care"
BINA = "Bina T.,00412 37766,122017,female,night,english,infant care"


def read(*lines: str, facts: sheet.Facts = FACTS) -> sheet.Read:
    return sheet.read("\n".join(lines), facts)


def only(found: sheet.Read) -> sheet.Row:
    assert found.problems == (), found.problems
    [row] = found.rows
    return row


def told(row: sheet.Row) -> tuple:
    """A row without where it sat in the sheet."""
    return (row.name, row.phone, row.pincode, row.gender, row.shift_types, row.language,
            row.skills)


# --- check 454: the text ---------------------------------------------------------------


def test_check_454_a_row_is_read_into_what_the_product_keeps() -> None:
    row = only(read(HEAD, ASHA))

    assert told(row) == ("Asha K.", "0041237765", "122016", "female", ("day",), "hindi",
                         ("elder care",))
    assert row.line == 2, "the row a spreadsheet shows: the headings are row 1"
    assert row.notes == ()


@pytest.mark.parametrize("separator", [",", "\t", ";"])
def test_check_454_commas_tabs_and_semicolons_give_the_same_rows(separator: str) -> None:
    with_commas = read(HEAD, ASHA, BINA)
    found = read(*(line.replace(",", separator) for line in (HEAD, ASHA, BINA)))

    assert found.problems == () and len(found.rows) == 2
    assert [told(row) for row in found.rows] == [told(row) for row in with_commas.rows]


def test_check_454_a_quoted_cell_with_a_comma_and_a_line_break_is_one_cell() -> None:
    found = read(
        HEAD, 'Asha K.,00412 37765,Sector 21,F,Day,Hindi,"elder care, cooking\nand company"',
        BINA)

    assert found.problems == ()
    asha, bina = found.rows
    assert asha.skills == ("elder care", "cooking\nand company")
    # The line break is inside row 2, so the next row is the spreadsheet's row 3.
    assert (asha.line, bina.line) == (2, 3)


def test_check_454_a_byte_order_mark_empty_rows_and_empty_columns_are_dropped() -> None:
    found = sheet.read(
        "\ufeff,,,,,,,\n"
        "Name,,Phone,Area,Gender,Shift,Language,Skills\n"
        ",,,,,,,\n"
        "Asha K.,,00412 37765,Sector 21,F,Day,Hindi,elder care\n"
        "   ,  ,,,,,,\n", FACTS)

    row = only(found)
    assert told(row)[:2] == ("Asha K.", "0041237765")
    assert row.line == 4, "empty rows are still rows a spreadsheet counts"
    assert found.not_read == ()


def test_check_454_a_sheet_with_headings_and_nobody_is_no_problem() -> None:
    found = read(HEAD)
    assert (found.rows, found.problems) == ((), ())


def test_check_454_nothing_at_all_is_one_problem() -> None:
    for nothing in ("", "   \n\n", "\ufeff"):
        found = sheet.read(nothing, FACTS)
        assert found.rows == () and found.problems == ("The sheet is empty.",)


# --- check 455: the headings ------------------------------------------------------------


def test_check_455_headings_are_found_in_any_order_and_either_language() -> None:
    found = read("भाषा, Shift Timing ,GENDER,  Mobile No. ,इलाका,नाम,Kaam",
                 "Hindi,Day,F,00412 37765,Sector 21,Asha K.,elder care")

    assert told(only(found)) == ("Asha K.", "0041237765", "122016", "female", ("day",),
                                 "hindi", ("elder care",))
    assert found.not_read == ()


def test_check_455_a_heading_nobody_knows_is_listed_and_its_cells_ignored() -> None:
    found = read("Name,Phone,Joined on,Shoe size", "Asha K.,00412 37765,2 March,six")

    row = only(found)
    assert told(row) == ("Asha K.", "0041237765", None, None, None, None, None)
    assert found.not_read == (sheet.NotRead("C", "Joined on", "unknown"),
                              sheet.NotRead("D", "Shoe size", "unknown"))
    assert "six" not in repr(found) and "2 March" not in repr(found)


@pytest.mark.parametrize(("headings", "missing"), [
    ("Phone,Gender", "name"), ("Name,Gender", "phone number"),
])
def test_check_455_no_name_or_no_phone_heading_is_one_problem_and_no_rows(
        headings: str, missing: str) -> None:
    found = read(headings, "00412 37765,F", "00412 37766,M")

    assert found.rows == ()
    assert found.problems == (f"The sheet has no heading for the {missing}.",)


def test_check_455_with_neither_heading_both_are_said() -> None:
    found = read("Gender,Shift", "F,Day")
    assert found.rows == () and found.problems == (
        "The sheet has no heading for the name.",
        "The sheet has no heading for the phone number.")


# --- check 456 -------------------------------------------------------------------------


def test_check_456_two_headings_for_one_column_is_a_problem_for_the_sheet() -> None:
    found = read("Name,Phone,Gender,Mobile", "Asha K.,00412 37765,F,00412 37766")

    assert found.rows == ()
    assert found.problems == (
        "Columns B and D are both headed as the phone number. Keep one.",)


# --- check 457: a phone number ----------------------------------------------------------


@pytest.mark.parametrize("written", [
    "0041237765", "00412 37765", "00412-37765", "004.123.7765", "(00412) 37765",
    "+91 00412 37765", "+91-0041237765", "910041237765", "91 00412 37765", "00041237765",
    "'0041237765", "'+91 00412 37765", "००४१२३७७६५", "+९१ ००४१२ ३७७६५", "  0041237765  ",
    "0 0 4 1 2 3 7 7 6 5",
])
def test_check_457_a_number_written_many_ways_is_the_same_ten_digits(written: str) -> None:
    row = only(read("Name\tPhone", f"Asha K.\t{written}"))
    assert row.phone == "0041237765"


@pytest.mark.parametrize(("written", "why"), [
    ("004123776", "not a ten-digit mobile number"),              # nine
    ("50412377651", "not a ten-digit mobile number"),            # eleven, no 0 or 91 to drop
    ("12041237765", "not a ten-digit mobile number"),
    ("9100412377651", "not a ten-digit mobile number"),          # thirteen
    ("0910041237765", "not a ten-digit mobile number"),          # two prefixes
    ("00412 3776O", "not a ten-digit mobile number"),            # a letter O
    ("ask her", "not a ten-digit mobile number"),
    ("4.12E+07", "not a ten-digit mobile number"),
    ("0041237765 / 0041237766", "two numbers in one cell"),
    ("0041237765, 0041237766", "two numbers in one cell"),
    ("00412 37765 or +91 00412 37766", "two numbers in one cell"),
    ("0041237765 0041237766", "two numbers in one cell"),
    ("", "empty"),
])
def test_check_457_a_number_that_is_not_one_is_a_problem_naming_row_and_column(
        written: str, why: str) -> None:
    found = read("Name\tPhone", "Bina T.\t00412 37766", f"Asha K.\t{written}")

    assert [row.name for row in found.rows] == ["Bina T."], "the other row goes on"
    assert found.problems == (f"Row 3, the phone number: {why}.",)


def test_check_457_the_first_digit_is_not_checked() -> None:
    for number in ("0000000001", "5555555555", "9876501234"):
        assert only(read("Name,Phone", f"Asha K.,{number}")).phone == number


# --- check 458: a problem repeats nothing --------------------------------------------------


def test_check_458_no_problem_holds_anything_that_was_typed() -> None:
    typed = ["Zubeida Q.", "00412-3776", "Wazirabad", "femail", "afternoons", "Bhojpuri",
             "cupping", "Yasmin R.", "0041 2377 6600 1", "Xavier P.", "Umar V."]
    found = read(
        HEAD,
        "Zubeida Q.,00412-3776,Wazirabad,F,Day,Hindi,cupping",          # a short number
        "Yasmin R.,0041 2377 6600 1,Sector 21,femail,Day,Hindi,",        # a long number
        "Xavier P.,00412 37701,Sector 21,femail,Day,Hindi,",
        "Umar V.,00412 37702,Sector 21,M,afternoons,Hindi,",
        "Umar V.,00412 37703,Sector 21,M,Day,Bhojpuri,",
        ",00412 37704,Sector 21,M,Day,Hindi,",
        "Asha K.,00412 37705,Sector 21,F,Day,Hindi,",
        "Asha K.,00412 37705,Sector 21,F,Night,Hindi,",
    )

    # Row 3 has two things wrong, and rows 8 and 9 are one clash.
    assert found.rows == () and len(found.problems) == 8
    said = " ".join(found.problems)
    for words in typed:
        assert words not in said, words
    assert "37705" not in said and "Asha" not in said


# --- check 459: identity numbers ----------------------------------------------------------


@pytest.mark.parametrize("heading", ["Aadhaar", "AADHAR NO.", "Aadhaar Card Number", "PAN",
                                     "Pan No", "ID Number", "Govt ID", "आधार नंबर",
                                     "ID proof (Aadhaar/PAN)", "पहचान पत्र"])
def test_check_459_an_identity_column_is_not_read_at_all(heading: str) -> None:
    found = read(f"Name,{heading},Phone", "Asha K.,0000 1234 5678,00412 37765",
                 "Bina T.,ABCDE0000F,00412 37766")

    assert [row.name for row in found.rows] == ["Asha K.", "Bina T."]
    [column] = found.not_read
    assert (column.column, column.why) == ("B", "identity")
    everything = repr(found)
    for kept in ("0000 1234 5678", "000012345678", "ABCDE0000F", "1234"):
        assert kept not in everything


def test_check_459_a_long_number_outside_the_phone_column_is_replaced() -> None:
    found = read(HEAD,
                 "Asha K. 000012345678,00412 37765,Sector 21,F,Day,Hindi,"
                 "\"elder care, aadhaar 0000 1234 5678\"",
                 "Bina T.,00412 37766,Sector 21,F,Day,Hindi,PAN ABCDE0000F / cooking")

    asha, bina = found.rows
    assert found.problems == ()
    assert "1234" not in repr(found) and "ABCDE0000F" not in repr(found)
    assert asha.name.startswith("Asha K.") and asha.phone == "0041237765"
    assert asha.skills[0] == "elder care" and bina.skills[1] == "cooking"


def test_check_459_a_heading_that_is_an_identity_number_is_not_repeated() -> None:
    found = read("Name,Phone,0000 1234 5678", "Asha K.,00412 37765,x")
    assert "1234" not in repr(found)
    assert [column.column for column in found.not_read] == ["C"]


# --- check 460: where they live -----------------------------------------------------------


def test_check_460_a_pincode_is_kept_and_a_served_area_gives_its_pincode() -> None:
    found = read("Name,Phone,Area",
                 "Asha K.,00412 37765,110075",
                 "Bina T.,00412 37766,  palam VIHAR ",
                 "Chitra M.,00412 37767,")

    assert found.problems == ()
    assert [row.pincode for row in found.rows] == ["110075", "122017", None]
    assert [row.notes for row in found.rows] == [(), (), ()]


def test_check_460_an_area_the_agency_does_not_serve_is_a_note_not_a_problem() -> None:
    found = read("Name,Phone,Area", "Asha K.,00412 37765,Wazirabad")

    row = only(found)
    assert row.pincode is None
    assert row.notes == ("Row 2, the area: not one of the agency's areas, so it is not kept.",)
    assert "Wazirabad" not in repr(found)


# --- check 461: gender, shift types, language ---------------------------------------------


@pytest.mark.parametrize(("cell", "gender"), [
    ("F", "female"), ("female", "female"), ("FEMALE ", "female"), ("Mahila", "female"),
    ("महिला", "female"), ("Lady", "female"), ("woman", "female"), ("M", "male"),
    ("male", "male"), ("Purush", "male"), ("पुरुष", "male"), ("Gents", "male"),
    ("man", "male"), ("", None), ("  ", None), ("-", None),
])
def test_check_461_gender_is_read_from_each_word_in_the_list(cell: str, gender) -> None:
    assert only(read("Name,Phone,Gender", f"Asha K.,00412 37765,{cell}")).gender == gender


@pytest.mark.parametrize(("cell", "shifts"), [
    ("Day", ("day",)), ("day shift", ("day",)), ("din", ("day",)), ("दिन", ("day",)),
    ("D", ("day",)), ("morning", ("day",)), ("Night", ("night",)), ("raat", ("night",)),
    ("रात", ("night",)), ("N", ("night",)), ("night only", ("night",)),
    ("both", ("day", "night")), ("Day/Night", ("day", "night")),
    ("day & night", ("day", "night")), ("night and day", ("day", "night")),
    ("din raat", ("day", "night")), ("दोनों", ("day", "night")), ("dono", ("day", "night")),
    ("D/N", ("day", "night")), ("any", ("day", "night")), ("", None), ("-", None),
])
def test_check_461_shift_types_are_read_from_each_word_in_the_list(cell: str, shifts) -> None:
    row = only(read("Name\tPhone\tShift", f"Asha K.\t00412 37765\t{cell}"))
    assert row.shift_types == shifts


@pytest.mark.parametrize(("cell", "language"), [
    ("Hindi", "hindi"), ("हिंदी", "hindi"), ("हिन्दी", "hindi"), ("HINDI ", "hindi"),
    ("English", "english"), ("Eng", "english"), ("अंग्रेजी", "english"),
    ("Hinglish", "hinglish"), ("हिंग्लिश", "hinglish"), ("", None), ("-", None),
])
def test_check_461_language_is_read_from_each_word_in_the_list(cell: str, language) -> None:
    row = only(read("Name\tPhone\tLanguage", f"Asha K.\t00412 37765\t{cell}"))
    assert row.language == language


@pytest.mark.parametrize(("column", "cell", "words"), [
    ("Gender", "femail", "the gender: not a word for female or male that is known"),
    ("Gender", "F/M", "the gender: not a word for female or male that is known"),
    ("Gender", "?", "the gender: not a word for female or male that is known"),
    ("Shift", "afternoons", "the shift types: not a word for day, night or both that is known"),
    ("Shift", "day (sometimes)", "the shift types: not a word for day, night or both that "
                                 "is known"),
    ("Shift", "no nights", "the shift types: not a word for day, night or both that is known"),
    ("Language", "Bhojpuri", "the language: not Hindi, Hinglish or English in a word that "
                             "is known"),
    ("Language", "Hindi, English", "the language: not Hindi, Hinglish or English in a word "
                                   "that is known"),
])
def test_check_461_an_unknown_word_is_a_problem_for_that_row_only(
        column: str, cell: str, words: str) -> None:
    """Each of the three where it is the only thing wrong: the row has a
    good name and number and nothing else."""
    found = read(f"Name\tPhone\t{column}", "Bina T.\t00412 37766\t",
                 f"Asha K.\t00412 37765\t{cell}", "Chitra M.\t00412 37767\t")

    assert [row.name for row in found.rows] == ["Bina T.", "Chitra M."]
    assert found.problems == (f"Row 3, {words}.",)


def test_check_461_a_row_says_every_one_of_its_problems() -> None:
    found = read(HEAD, ",00412,Sector 21,femail,afternoons,Bhojpuri,x")
    assert found.rows == ()
    assert [problem.split(":")[0] for problem in found.problems] == [
        "Row 2, the name", "Row 2, the phone number", "Row 2, the gender",
        "Row 2, the shift types", "Row 2, the language"]
    assert found.refused == ((2, "gender"), (2, "language"), (2, "name"), (2, "phone"),
                             (2, "shifts"))


def test_check_461_a_name_is_trimmed_and_may_not_be_empty_or_too_long() -> None:
    found = read("Name,Phone", "   Asha   K.  ,00412 37765", "   ,00412 37766",
                 f"{'A' * 81},00412 37767", f"{'B' * 80},00412 37768")

    assert [row.name for row in found.rows] == ["Asha   K.", "B" * 80]
    assert found.problems == ("Row 3, the name: empty.",
                              "Row 4, the name: longer than 80 characters.")


# --- check 462: skills --------------------------------------------------------------------


def test_check_462_skills_are_split_and_kept_as_written() -> None:
    row = only(read("Name\tPhone\tSkills",
                    "Asha K.\t00412 37765\t Elder Care, post-surgery care / Dementia ,, "))
    assert row.skills == ("Elder Care", "post-surgery care", "Dementia")

    assert only(read("Name\tPhone\tSkills", "Asha K.\t00412 37765\t")).skills is None
    assert only(read("Name\tPhone", "Asha K.\t00412 37765")).skills is None


# --- check 463: the same number twice ------------------------------------------------------


def test_check_463_the_same_row_twice_is_one_row_and_a_note() -> None:
    found = read(HEAD, ASHA, BINA,
                 "  Asha K. ,+91 00412-37765,sector 21,Female,din,HINDI,elder care")

    assert found.problems == ()
    assert [row.name for row in found.rows] == ["Asha K.", "Bina T."]
    assert found.rows[0].line == 2
    assert found.rows[0].notes == ("Rows 2 and 4 are the same person with the same details: "
                                   "read once.",)
    assert found.rows[0].repeats == (4,) and found.rows[1].repeats == ()
    assert found.refused == ()


def test_check_463_the_same_number_with_different_details_uses_neither() -> None:
    found = read(HEAD, ASHA, BINA, "Asha K.,00412 37765,Sector 21,F,Night,Hindi,elder care")

    assert [row.name for row in found.rows] == ["Bina T."]
    assert found.problems == (
        "Rows 2 and 4 have the same phone number and different details. Neither is used.",)
    assert found.refused == ((2, "clash"), (4, "clash"))


def test_check_463_three_rows_of_one_number_two_agreeing_still_uses_none() -> None:
    found = read(HEAD, ASHA, ASHA, "Asha Kumari,00412 37765,Sector 21,F,Day,Hindi,elder care")

    assert found.rows == ()
    assert found.problems == (
        "Rows 2, 3 and 4 have the same phone number and different details. None is used.",)


def test_check_463_a_row_with_its_own_problem_is_not_also_a_clash() -> None:
    """Two things wrong at once: the second row's gender cannot be read, so it
    is out for that, and the first row stands alone."""
    found = read(HEAD, ASHA, "Asha K.,00412 37765,Sector 21,femail,Day,Hindi,elder care")

    assert [row.name for row in found.rows] == ["Asha K."]
    assert found.problems == (
        "Row 3, the gender: not a word for female or male that is known.",)


# --- check 464: too much ------------------------------------------------------------------


def test_check_464_a_sheet_over_the_size_is_refused_whole() -> None:
    long = HEAD + "\n" + (ASHA + "\n") * 4000
    assert len(long) > sheet.MAX_CHARS

    found = sheet.read(long, FACTS)
    assert found.rows == () and found.problems == (
        "The sheet is longer than 200,000 characters. Send it in parts.",)


def test_check_464_a_sheet_over_500_rows_is_refused_whole() -> None:
    def people(count: int) -> list[str]:
        return [f"P{n},00412 {n:05d}" for n in range(count)]

    assert len(read("Name,Phone", *people(500)).rows) == 500
    found = read("Name,Phone", *people(501))
    assert found.rows == () and found.problems == (
        "The sheet has more than 500 rows of people. Send it in parts.",)


def test_what_is_not_text_is_a_problem_and_not_an_error() -> None:
    for wrong in (None, 7, ["Name,Phone"], {"text": "x"}):
        found = sheet.read(wrong, FACTS)
        assert found.rows == () and found.problems == ("The sheet is empty.",)


# --- found by the test sheet, 29 Dec 2026 ------------------------------------------------


def test_found_by_the_test_sheet_a_skill_that_is_only_a_replaced_number_is_no_skill() -> None:
    """An identity number typed into the skills column was replaced, and the
    replacement was then kept as a skill of its own (row 32 of the writer's
    sheet). Nothing of the number was stored, but a caregiver had a skill
    called "[number]"."""
    alone = only(read(HEAD, "Asha K.,00412 37765,Sector 21,F,Day,Hindi,0000 1234 5678"))
    assert alone.skills is None

    beside = only(read(HEAD, 'Asha K.,00412 37765,Sector 21,F,Day,Hindi,'
                             '"elder care, 0000 1234 5678 / ABCDE0000F, cooking"'))
    assert beside.skills == ("elder care", "cooking")

    # A skill with a number in it and words too is still that skill.
    within = only(read(HEAD, 'Asha K.,00412 37765,Sector 21,F,Day,Hindi,'
                             '"dementia care (id 0000 1234 5678)"'))
    assert within.skills == ("dementia care (id [number])",)


def test_a_name_that_is_only_a_replaced_number_is_no_name() -> None:
    """The same slip in the name column. Thought of while fixing the one
    above; the writer's sheet has no such row."""
    found = read(HEAD, "0000 1234 5678,00412 37765,Sector 21,F,Day,Hindi,",
                 "ABCDE0000F,00412 37766,Sector 21,F,Day,Hindi,", BINA.replace("37766", "37767"))

    assert [row.name for row in found.rows] == ["Bina T."]
    assert found.problems == ("Row 2, the name: empty.", "Row 3, the name: empty.")
    assert "[number]" not in repr(found.rows)


@pytest.mark.parametrize("written", ["(+91) 00412 37765", "(+91)0041237765", "[+91] 00412-37765",
                                     "(91) 00412 37765", "(0) 00412 37765", " ( +91 ) 0041237765"])
def test_found_by_the_test_sheet_a_country_code_in_brackets_is_still_a_country_code(
        written: str) -> None:
    """The spec takes brackets out and then drops a leading +91. The reader
    looked for the plus sign first, found a bracket in front of it, and
    refused the number (row 73 of the writer's sheet)."""
    row = only(read("Name\tPhone", f"Asha K.\t{written}"))
    assert row.phone == "0041237765"


def test_a_plus_sign_anywhere_but_in_front_is_not_part_of_a_number() -> None:
    for written in ("00412+37765", "0041237765+", "+91+0041237765"):
        found = read("Name\tPhone", f"Asha K.\t{written}")
        assert found.rows == (), written
