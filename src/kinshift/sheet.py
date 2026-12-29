"""The roster sheet (spec 015): an agency's caregivers, pasted as text.

Three steps, and the first two have no database in them:

- `read(text, facts)` turns the text into rows, and says in a sentence what
  it could not read. A problem names the row and the column and repeats
  nothing that was typed: the cell may be an identity number in the wrong
  column.
- `plan(read, roster)` says what the rows would do to the people the agency
  has: who is new, who changes and how, who is the same, who is missing.
- `apply` (further down) saves a plan, one person at a time.

Only code reads a sheet. A word nobody knows for a gender, a shift or a
language is a problem for that row and is never guessed, because a wrong
one sends offers to the wrong people. The word lists here were written
before the test sheet (`tests/data/roster_sheet.csv`) was opened, and no
heading or cell of that sheet is ever added to them.
"""

import csv
import hashlib
import io
import json
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import text as sql
from sqlalchemy.ext.asyncio import AsyncConnection

from kinshift import events, seed
from kinshift.applications import REPLACED, without_id_numbers
from kinshift.db import Database, to_json
from kinshift.locks import lock_person

MAX_CHARS = 200_000
MAX_ROWS = 500
MAX_NAME = 80

# The columns a sheet may have, in the order a problem names them and a
# sheet going out writes them. `identity` is known so that it is never read.
COLUMNS = ("name", "phone", "area", "gender", "shifts", "language", "skills")
SAID = {"name": "the name", "phone": "the phone number", "area": "the area",
        "gender": "the gender", "shifts": "the shift types", "language": "the language",
        "skills": "the skills"}

# Headings, with case, spaces and punctuation taken out. A heading matches a
# column if the whole of it, or one part of it between slashes or brackets,
# is in that column's list.
HEADINGS: dict[str, frozenset[str]] = {
    "name": frozenset({
        "name", "names", "naam", "nam", "fullname", "caregiver", "caregivername",
        "caregiversname", "staff", "staffname", "attendant", "attendantname", "employee",
        "employeename", "worker", "workername", "नाम", "पूरानाम", "caretaker",
        "caretakername"}),
    "phone": frozenset({
        "phone", "phoneno", "phonenumber", "phonenum", "ph", "phno", "mobile", "mobileno",
        "mobilenumber", "mob", "mobno", "mobnumber", "contact", "contactno",
        "contactnumber", "number", "cell", "cellno", "tel", "telephone", "whatsapp",
        "whatsappno", "whatsappnumber", "फोन", "फ़ोन", "फोननंबर", "फ़ोननंबर", "मोबाइल",
        "मोबाइलनंबर", "नंबर", "संपर्क", "sampark"}),
    "area": frozenset({
        "area", "areas", "locality", "location", "address", "addr", "pincode", "pin",
        "pincodes", "zip", "sector", "ilaka", "ilaaka", "ilaqa", "jagah", "residence",
        "livesin", "livesat", "home", "homearea", "zone", "इलाका", "क्षेत्र", "पता",
        "पिन", "पिनकोड", "जगह", "pata", "rehnekijagah"}),
    "gender": frozenset({
        "gender", "sex", "mf", "fm", "malefemale", "femalemale", "ling", "लिंग",
        "mahilapurush", "पुरुषमहिला", "महिलापुरुष"}),
    "shifts": frozenset({
        "shift", "shifts", "shifttype", "shifttypes", "shifttime", "shifttiming",
        "shifttimings", "shiftpreference", "preferredshift", "timing", "timings",
        "daynight", "duty", "dutytime", "dutytype", "dutytiming", "availability",
        "available", "शिफ्ट", "शिफ़्ट", "ड्यूटी", "समय", "samay"}),
    "language": frozenset({
        "language", "languages", "lang", "bhasha", "bhasa", "bhaasha", "भाषा", "speaks",
        "spokenlanguage", "preferredlanguage", "comfortlanguage", "boli", "बोली"}),
    "skills": frozenset({
        "skill", "skills", "expertise", "speciality", "specialty", "specialisation",
        "specialization", "kaam", "काम", "कौशल", "work", "worktype", "typeofwork",
        "caretype", "typeofcare", "services", "cando", "trainedin", "training"}),
}
# A heading with any of these in it names an identity number, and its column
# is not read at all. It errs toward not reading: "Paid" is not "PAN", but a
# heading that holds the word "id" on its own is taken to be one.
IDENTITY_WHOLE = frozenset({
    "id", "ids", "idno", "idnumber", "idnum", "idproof", "idcard", "identity", "identityno",
    "identitynumber", "identityproof", "govtid", "governmentid", "uid", "uidai", "kyc",
    "pan", "panno", "pannumber", "pancard", "voterid", "voteridno", "epic", "dl",
    "drivinglicence", "drivinglicense", "licence", "license", "passport", "passportno",
    "rationcard", "document", "documents", "documentno", "proof"})
IDENTITY_WITHIN = ("aadha", "adhar", "adhaar", "aadh", "आधार", "पैन", "पहचान", "identity",
                   "passport", "voterid", "pancard", "idproof", "idnumber", "idno")

# Words for what a cell says. Lower case, one word each.
FEMALE = frozenset({"f", "female", "fem", "woman", "women", "lady", "ladies", "mahila",
                    "aurat", "stri", "girl", "ladki", "महिला", "औरत", "स्त्री", "लड़की"})
MALE = frozenset({"m", "male", "man", "men", "gent", "gents", "purush", "aadmi", "admi",
                  "mard", "boy", "ladka", "पुरुष", "आदमी", "मर्द", "लड़का"})
DAY = frozenset({"d", "day", "days", "din", "दिन", "morning", "mornings", "subah", "सुबह",
                 "daytime"})
NIGHT = frozenset({"n", "night", "nights", "raat", "रात", "nighttime"})
BOTH = frozenset({"both", "dono", "donon", "दोनों", "दोनो", "any", "anytime", "either",
                  "daynight", "dinraat", "दिनरात"})
# Words in a shift cell that say nothing: "day shift", "night only".
SHIFT_FILLER = frozenset({"shift", "shifts", "only", "duty", "time", "timing", "ki", "ka",
                          "me", "mein", "में", "शिफ्ट", "शिफ़्ट", "ड्यूटी"})
SHIFT_JOINS = frozenset({"and", "aur", "और", "or", "ya", "या"})
LANGUAGES = {
    "hindi": frozenset({"hindi", "hin", "hi", "हिंदी", "हिन्दी"}),
    "hinglish": frozenset({"hinglish", "hing", "हिंग्लिश"}),
    "english": frozenset({"english", "eng", "en", "angrezi", "angreji", "अंग्रेजी",
                          "अंग्रेज़ी", "इंग्लिश"}),
}
LANGUAGE_FILLER = frozenset({"only", "language", "bhasha", "भाषा"})
# A cell that says "nothing here" in so many words.
NOT_SAID = frozenset({"", "-", "--", "---", "—", "–", "na", "n/a", "n.a.", "nil"})



def word_lists() -> dict[str, list[str]]:
    """Every list a sheet is read by, by name. A copy made before the test
    sheet was opened is kept beside it (`tests/data/roster_sheet_lists.json`),
    and a test checks that no word added since is a heading or a cell of
    that sheet (spec 015, section 3.7)."""
    lists: dict[str, Iterable[str]] = {
        **{f"heading: {column}": words for column, words in HEADINGS.items()},
        "identity, whole": IDENTITY_WHOLE, "identity, within": IDENTITY_WITHIN,
        "female": FEMALE, "male": MALE, "day": DAY, "night": NIGHT, "both": BOTH,
        "shift filler": SHIFT_FILLER, "shift joins": SHIFT_JOINS,
        **{f"language: {language}": words for language, words in LANGUAGES.items()},
        "language filler": LANGUAGE_FILLER, "not said": NOT_SAID,
    }
    return {name: sorted(words) for name, words in lists.items()}


EMPTY_SHEET = "The sheet is empty."
TOO_LONG = "The sheet is longer than 200,000 characters. Send it in parts."
TOO_MANY = "The sheet has more than 500 rows of people. Send it in parts."
NOT_SERVED = "not one of the agency's areas, so it is not kept"
NO_SHIFTS = ("no shift types are said, so this caregiver will be offered no visit until "
             "they are")
NOT_A_CAREGIVER = ("this number belongs to someone who is not a caregiver, so the row is "
                   "not used")


@dataclass(frozen=True)
class Facts:
    """What a reader needs to know of the agency: its areas, each with its
    pincode, by the name in lower case."""

    areas: Mapping[str, str]


def facts(areas: Mapping[str, str]) -> Facts:
    return Facts({_squeezed(name).lower(): pincode for name, pincode in areas.items()})


@dataclass(frozen=True)
class Row:
    """One caregiver as a sheet tells them. `None` is "the sheet does not
    say", which changes nothing about anybody."""

    line: int                                   # the row a spreadsheet shows
    name: str
    phone: str                                  # ten digits
    pincode: str | None = None
    gender: str | None = None
    shift_types: tuple[str, ...] | None = None
    language: str | None = None
    skills: tuple[str, ...] | None = None
    notes: tuple[str, ...] = ()
    # Later rows of the sheet that are this person again, with the same details.
    repeats: tuple[int, ...] = ()

    def told(self) -> tuple:
        """Everything but where the row sat."""
        return (self.name, self.phone, self.pincode, self.gender, self.shift_types,
                self.language, self.skills)


@dataclass(frozen=True)
class NotRead:
    """A column that was not read: its letter, its heading and why
    ("unknown", or "identity" for a column that is never read)."""

    column: str
    heading: str
    why: str


@dataclass(frozen=True)
class Read:
    rows: tuple[Row, ...] = ()
    problems: tuple[str, ...] = ()
    not_read: tuple[NotRead, ...] = ()
    # Every number the sheet holds, in a row that was read or not: someone
    # whose row had a problem is in the sheet, not missing from it.
    numbers: frozenset[str] = frozenset()
    # Each problem of a row as (row, column), for whoever counts them: the
    # column is one of COLUMNS, or "clash" for a number on rows that disagree.
    refused: tuple[tuple[int, str], ...] = ()


# --- the text ---------------------------------------------------------------------


def _squeezed(words: str) -> str:
    return " ".join(words.split())


def _plain(heading: str) -> str:
    """A heading with case, spaces and punctuation taken out. Marks that
    belong to a letter (the vowel signs of Devanagari) stay."""
    return "".join(ch for ch in unicodedata.normalize("NFC", heading).lower()
                   if ch.isalnum() or unicodedata.category(ch).startswith("M"))


def _column_of(heading: str) -> str | None:
    """Which column a heading names: one of COLUMNS, "identity", or nothing."""
    whole = _plain(heading)
    parts = [whole] + [_plain(part) for part in re.split(r"[/()\[\]|:]", heading)]
    words = [_plain(word) for word in re.split(r"[^\w]+", heading.lower())]
    if (any(part in IDENTITY_WHOLE for part in parts + words)
            or any(piece in whole for piece in IDENTITY_WITHIN)):
        return "identity"
    found = {column for column in COLUMNS for part in parts
             if part and part in HEADINGS[column]}
    return found.pop() if len(found) == 1 else None


def _letter(index: int) -> str:
    """A spreadsheet's name for a column: A, B, ... Z, AA."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def _separator(text: str) -> str:
    """Commas, tabs or semicolons, decided from the first line with anything
    in it: a spreadsheet's file has commas, copied cells arrive with tabs."""
    for line in text.splitlines():
        if line.strip(" \t,;"):
            counts = {mark: line.count(mark) for mark in (",", "\t", ";")}
            return max(counts, key=lambda mark: (counts[mark], mark == ","))
    return ","


def _clean(cell: str) -> str:
    """A cell as it is kept: no spaces at its ends, no identity number, and
    without the apostrophe a sheet going out puts before `=`, `+`, `-` or `@`
    (3.5)."""
    return without_id_numbers(_unguarded(cell.strip()))[0]


# A cell that starts with one of these is run as a formula by a spreadsheet.
FORMULA_STARTS = ("=", "+", "-", "@")


def _guarded(cell: str) -> str:
    """A cell as a sheet going out writes it: an apostrophe before anything a
    spreadsheet would run, and before an apostrophe, so that taking one off
    again always gives back what was stored."""
    return f"'{cell}" if cell.startswith((*FORMULA_STARTS, "'")) else cell


def _unguarded(cell: str) -> str:
    return cell[1:] if cell.startswith("'") and cell[1:].startswith(
        (*FORMULA_STARTS, "'")) else cell

# --- a cell -----------------------------------------------------------------------

_PHONE_SPLIT = re.compile(r"[/,;|\n]|\b(?:or|ya|aur|and)\b", re.IGNORECASE)
_PHONE_MARKS = str.maketrans("", "", " \t-.()[]\u00a0")
_SIX_DIGITS = re.compile(r"(?<!\d)\d{6}(?!\d)")


def _digits(written: str) -> str | None:
    """The digits of a number as it was written, in any script, or nothing
    if it holds anything that is not part of writing a number."""
    written = written.strip()
    if written.startswith("'"):
        written = written[1:]
    # The marks first, then the plus sign: "(+91)" has a bracket before it
    # (found by the test sheet, 29 Dec 2026).
    written = written.translate(_PHONE_MARKS)
    if written.startswith("+"):
        written = written[1:]
    if not written or not written.isdecimal():
        return None
    return "".join(str(unicodedata.decimal(ch)) for ch in written)


def ten_digits(written: str | None) -> str | None:
    """A mobile number as its ten digits, or nothing. One leading `91` or `0`
    is dropped only when ten digits are left. The first digit is not checked:
    an invented number starts with nought."""
    digits = _digits(written or "")
    if digits is None:
        return None
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits if len(digits) == 10 else None


def written_phone(digits: str) -> str:
    """Ten digits the way the product stores every number it makes."""
    return f"+91 {digits[:5]} {digits[5:]}"


def _phone(cell: str) -> tuple[str | None, str | None]:
    """(the ten digits, nothing) or (nothing, what is wrong)."""
    if not cell.strip():
        return None, "empty"
    one = ten_digits(cell)
    if one is not None:
        return one, None
    parts = [part for part in _PHONE_SPLIT.split(cell) if any(ch.isdecimal() for ch in part)]
    groups = cell.split()
    halves = [(" ".join(groups[:cut]), " ".join(groups[cut:])) for cut in range(1, len(groups))]
    if len(parts) > 1 or any(ten_digits(a) and ten_digits(b) for a, b in halves):
        return None, "two numbers in one cell"
    return None, "not a ten-digit mobile number"


def _area(cell: str, known: Facts) -> tuple[str | None, bool]:
    """(the pincode, whether the cell was understood)."""
    cell = _squeezed(cell)
    if cell.lower() in NOT_SAID:
        return None, True
    if cell.lower() in known.areas:
        return known.areas[cell.lower()], True
    # A pincode, in any script, with or without a space in it; or a place
    # with its pincode beside it. Two pincodes in one cell are not one.
    western = "".join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in cell)
    if western.replace(" ", "").isdigit():
        western = western.replace(" ", "")
    six = _SIX_DIGITS.findall(western)
    return (six[0], True) if len(six) == 1 else (None, False)


def _words(cell: str) -> list[str]:
    return [word for word in re.split(r"[\s/,&+|.\-]+", cell.strip().lower()) if word]


def _gender(cell: str) -> tuple[str | None, bool]:
    if _squeezed(cell).lower() in NOT_SAID:
        return None, True
    words = _words(cell)
    if len(words) == 1 and words[0] in FEMALE:
        return "female", True
    if len(words) == 1 and words[0] in MALE:
        return "male", True
    return None, False


def _shifts(cell: str) -> tuple[tuple[str, ...] | None, bool]:
    if _squeezed(cell).lower() in NOT_SAID:
        return None, True
    said: set[str] = set()
    words = [word for word in _words(cell) if word not in SHIFT_FILLER | SHIFT_JOINS]
    for word in words:
        if word in DAY:
            said.add("day")
        elif word in NIGHT:
            said.add("night")
        elif word in BOTH:
            said |= {"day", "night"}
        else:
            return None, False
    return (tuple(sorted(said)), True) if said else (None, False)


def _language(cell: str) -> tuple[str | None, bool]:
    if _squeezed(cell).lower() in NOT_SAID:
        return None, True
    words = [word for word in _words(cell) if word not in LANGUAGE_FILLER]
    if len(words) == 1:
        for language, known in LANGUAGES.items():
            if words[0] in known:
                return language, True
    return None, False


def _only_a_number(cell: str) -> bool:
    """Nothing is left of the cell but a replaced identity number: no word
    was typed there (found by the test sheet, 29 Dec 2026)."""
    return REPLACED in cell and not any(ch.isalnum() for ch in cell.replace(REPLACED, ""))


def _skills(cell: str) -> tuple[str, ...] | None:
    skills = tuple(skill for skill in (_clean(part) for part in re.split(r"[,/]", cell))
                   if skill and not _only_a_number(skill))
    return skills or None


UNKNOWN = {
    "gender": "not a word for female or male that is known",
    "shifts": "not a word for day, night or both that is known",
    "language": "not Hindi, Hinglish or English in a word that is known",
}

# --- reading ----------------------------------------------------------------------


def _listed(lines: list[int]) -> str:
    numbers = [str(line) for line in lines]
    return numbers[0] if len(numbers) == 1 else f"{', '.join(numbers[:-1])} and {numbers[-1]}"


def read(text: Any, known: Facts) -> Read:
    """The rows of a sheet that could be read, every problem as a sentence,
    and the columns that were not read. No database, no model."""
    if not isinstance(text, str) or not text.lstrip("\ufeff").strip():
        return Read(problems=(EMPTY_SHEET,))
    if len(text) > MAX_CHARS:
        return Read(problems=(TOO_LONG,))
    text = text.lstrip("\ufeff")
    records = list(csv.reader(io.StringIO(text, newline=""), delimiter=_separator(text)))
    filled = [(number, cells) for number, cells in enumerate(records, start=1)
              if any(cell.strip() for cell in cells)]
    if not filled:
        return Read(problems=(EMPTY_SHEET,))
    (_, headings), people = filled[0], filled[1:]

    where: dict[str, list[int]] = {}
    not_read = []
    for index, heading in enumerate(headings):
        if not heading.strip():
            continue                              # an empty column, or cells with no heading
        column = _column_of(heading)
        if column in COLUMNS:
            where.setdefault(column, []).append(index)
        else:
            not_read.append(NotRead(_letter(index), _clean(_squeezed(heading))[:40],
                                    "identity" if column == "identity" else "unknown"))
    sheet_problems = [f"The sheet has no heading for {SAID[column]}."
                      for column in ("name", "phone") if column not in where]
    sheet_problems += [
        f"Columns {_listed_letters(indexes)} are both headed as {SAID[column]}. Keep one."
        for column, indexes in where.items() if len(indexes) > 1]
    if sheet_problems:
        return Read(problems=tuple(sheet_problems), not_read=tuple(not_read))
    if len(people) > MAX_ROWS:
        return Read(problems=(TOO_MANY,), not_read=tuple(not_read))
    at = {column: indexes[0] for column, indexes in where.items()}

    def cell(cells: list[str], column: str) -> str | None:
        if column not in at:
            return None
        return cells[at[column]] if at[column] < len(cells) else ""

    rows: list[Row] = []
    problems: list[tuple[int, int, str]] = []       # (row, column's place, sentence)
    refused: list[tuple[int, str]] = []
    numbers: set[str] = set()
    for line, cells in people:
        wrong: list[tuple[str, str]] = []
        notes: list[str] = []
        name = _clean(cell(cells, "name") or "")
        if not name or _only_a_number(name):
            wrong.append(("name", "empty"))
        elif len(name) > MAX_NAME:
            wrong.append(("name", f"longer than {MAX_NAME} characters"))
        phone, why = _phone(cell(cells, "phone") or "")
        if why:
            wrong.append(("phone", why))
        else:
            numbers.add(phone)
        pincode, understood = _area(cell(cells, "area") or "", known)
        if not understood:
            notes.append(f"Row {line}, {SAID['area']}: {NOT_SERVED}.")
        said: dict[str, Any] = {}
        for column, reader in (("gender", _gender), ("shifts", _shifts),
                               ("language", _language)):
            said[column], understood = reader(cell(cells, column) or "")
            if not understood:
                wrong.append((column, UNKNOWN[column]))
        if wrong:
            problems += [(line, COLUMNS.index(column), f"Row {line}, {SAID[column]}: {why}.")
                         for column, why in wrong]
            refused += [(line, column) for column, _ in wrong]
            continue
        rows.append(Row(line, name, phone, pincode, said["gender"], said["shifts"],
                        said["language"], _skills(cell(cells, "skills") or ""),
                        tuple(notes)))

    # The same number twice: rows that agree are one row, rows that do not
    # are a problem and none of them is used.
    by_number: dict[str, list[Row]] = {}
    for row in rows:
        by_number.setdefault(row.phone, []).append(row)
    kept: list[Row] = []
    for same in by_number.values():
        first, lines = same[0], [row.line for row in same]
        if len(same) == 1:
            kept.append(first)
        elif all(row.told() == first.told() for row in same):
            kept.append(replace(first, repeats=tuple(lines[1:]), notes=first.notes + (
                f"Rows {_listed(lines)} are the same person with the same details: "
                "read once.",)))
        else:
            refused += [(line, "clash") for line in lines]
            problems.append((lines[0], len(COLUMNS),
                             f"Rows {_listed(lines)} have the same phone number and "
                             f"different details. {'Neither' if len(same) == 2 else 'None'} "
                             "is used."))
    # Implied by the lines above: a number's rows are met in the sheet's order
    # and `kept` is filled in the order numbers were first met. Taking this
    # line out changes nothing a test can see (spec 015, break r50); it stays
    # so that the order is said, not only true.
    kept.sort(key=lambda row: row.line)
    return Read(tuple(kept), tuple(sentence for _, _, sentence in sorted(problems)),
                tuple(not_read), frozenset(numbers), tuple(sorted(refused)))


def _listed_letters(indexes: list[int]) -> str:
    letters = [_letter(index) for index in indexes]
    return f"{', '.join(letters[:-1])} and {letters[-1]}"


# --- the plan ---------------------------------------------------------------------


@dataclass(frozen=True)
class Person:
    """Someone the agency already has, as much of them as a sheet can hold."""

    id: UUID
    role: str
    name: str
    phone: str | None
    language: str | None = None
    pincode: str | None = None
    gender: str | None = None
    shift_types: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()

    @property
    def digits(self) -> str | None:
        return ten_digits(self.phone)

    def held(self) -> tuple:
        """What a plan looks at, and what a save checks is still so."""
        return (self.role, self.name, self.phone, self.language, self.pincode, self.gender,
                tuple(sorted(self.shift_types)), tuple(self.skills))


def person_from(row: Any) -> Person:
    """A `people` row as a plan sees it."""
    attrs = row.attrs if isinstance(row.attrs, Mapping) else json.loads(row.attrs or "{}")
    return Person(
        id=row.id, role=row.role, name=row.name, phone=row.phone, language=row.language,
        pincode=row.pincode, gender=attrs.get("gender") or None,
        shift_types=tuple(attrs.get("shift_types") or ()),
        skills=tuple(attrs.get("skills") or ()))


@dataclass(frozen=True)
class Detail:
    """One thing about a caregiver that a sheet would change."""

    detail: str
    old: Any
    new: Any


@dataclass(frozen=True)
class Change:
    person_id: UUID
    name: str                   # as stored: who the owner knows them as
    phone: str                  # ten digits
    changes: tuple[Detail, ...]
    was: tuple = ()             # the person as the plan saw them (`Person.held`)


@dataclass(frozen=True)
class Plan:
    add: tuple[Row, ...] = ()
    change: tuple[Change, ...] = ()
    same: int = 0
    missing: tuple[str, ...] = ()
    problems: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    not_read: tuple[NotRead, ...] = ()
    fingerprint: str = ""

    @property
    def nothing_read(self) -> bool:
        """The sheet itself could not be read (no headings, too long)."""
        return not (self.add or self.change or self.same) and bool(self.problems)


def _differences(row: Row, person: Person) -> tuple[Detail, ...]:
    """Each detail the sheet says and the person does not have. What a sheet
    does not say (`None`) changes nothing."""
    pairs = (
        ("name", person.name, row.name),
        ("area", person.pincode, row.pincode),
        ("gender", person.gender, row.gender),
        ("shift types", tuple(sorted(person.shift_types)), row.shift_types),
        ("language", person.language, row.language),
        ("skills", tuple(person.skills), row.skills),
    )
    return tuple(Detail(detail, old, new) for detail, old, new in pairs
                 if new is not None and new != old)


def _fingerprint(rows: Iterable[Row], people: Iterable[Person]) -> str:
    """Two plans have the same one only if the same rows met the same people."""
    told = sorted([list(row.told()) for row in rows], key=lambda row: row[1])
    held = sorted(([person.digits or "", *person.held()] for person in people),
                  key=lambda person: json.dumps(person))
    return hashlib.sha256(
        json.dumps([told, held], ensure_ascii=True, sort_keys=True).encode()).hexdigest()


def plan(found: Read, roster: Iterable[Person]) -> Plan:
    """What the rows would do to the people the agency has. No database.

    Everything is in the order of the numbers, so the same sheet and roster
    give the same plan whatever order either was read in."""
    people = list(roster)
    by_number = {person.digits: person for person in people if person.digits}
    add, change, problems, notes, same = [], [], list(found.problems), [], 0
    for row in sorted(found.rows, key=lambda row: row.phone):
        person = by_number.get(row.phone)
        if person is not None and person.role != "caregiver":
            problems.append((row.line, f"Row {row.line}: {NOT_A_CAREGIVER}."))
            continue
        notes += [(row.line, note) for note in row.notes]
        if person is None:
            add.append(row)
            if row.shift_types is None:
                notes.append((row.line, f"Row {row.line}: {NO_SHIFTS}."))
            continue
        differences = _differences(row, person)
        if differences:
            change.append(Change(person.id, person.name, row.phone, differences,
                                 person.held()))
        else:
            same += 1
    caregivers = [person for person in people if person.role == "caregiver"]
    missing = sorted((person for person in caregivers if person.digits not in found.numbers),
                     key=lambda person: (person.digits is None, person.digits or "",
                                         person.name))
    looked_at = caregivers + [person for person in people if person.role != "caregiver"
                              and person.digits in found.numbers]
    own = [sentence for sentence in problems if isinstance(sentence, str)]
    late = [sentence for _, sentence in sorted(item for item in problems
                                               if not isinstance(item, str))]
    return Plan(
        add=tuple(add), change=tuple(change), same=same,
        missing=tuple(person.name for person in missing),
        problems=tuple(own + late),
        notes=tuple(sentence for _, sentence in sorted(notes)),
        not_read=found.not_read,
        fingerprint=_fingerprint(found.rows, looked_at))


def _plain_value(value: Any) -> Any:
    return list(value) if isinstance(value, tuple) else value


def shown(found: Plan) -> dict[str, Any]:
    """A plan as plain values. A page prints these and words nothing."""
    return {
        "add": [{"name": row.name, "phone": written_phone(row.phone), "area": row.pincode,
                 "gender": row.gender, "shift_types": _plain_value(row.shift_types),
                 "language": row.language, "skills": _plain_value(row.skills)}
                for row in found.add],
        "change": [{"person_id": str(change.person_id), "name": change.name,
                    "phone": written_phone(change.phone),
                    "changes": [{"detail": detail.detail, "old": _plain_value(detail.old),
                                 "new": _plain_value(detail.new)}
                                for detail in change.changes]}
                   for change in found.change],
        "same": found.same,
        "missing": list(found.missing),
        "problems": list(found.problems),
        "notes": list(found.notes),
        "not_read": [{"column": column.column, "heading": column.heading, "why": column.why}
                     for column in found.not_read],
        "fingerprint": found.fingerprint,
    }


# --- saving -----------------------------------------------------------------------

# A sandbox is anybody's, so it holds at most this many caregivers (3.6).
MAX_SANDBOX_CAREGIVERS = 60
# What a caregiver nobody knows yet is taken to be: the middle reliability
# the ranking already assumes, and no offers at night.
NEW_RELIABILITY = 0.5

CHANGED_SINCE = ("The roster or the sheet has changed since you looked. Look at the sheet "
                 "again before saving.")
WHY_SKIPPED = {
    "changed_since": "They were changed by someone else after you looked.",
    "number_taken": "The number was taken by someone else after you looked.",
    "sandbox_full": f"The sandbox already holds {MAX_SANDBOX_CAREGIVERS} caregivers.",
}
# The same, as the timeline says it of somebody else's sheet.
SKIPPED_BECAUSE = {
    "changed_since": "Changed by someone else after the owner looked at the sheet, so the "
                     "sheet's change was not made",
    "number_taken": "The number was taken by someone else after the owner looked at the "
                    "sheet, so nobody was added",
    "sandbox_full": f"The sandbox already holds {MAX_SANDBOX_CAREGIVERS} caregivers, so "
                    "nobody was added",
}
# A detail's name in a plan, and where it is kept.
COLUMN_OF = {"name": "name", "area": "pincode", "language": "language"}
ATTR_OF = {"gender": "gender", "shift types": "shift_types", "skills": "skills"}


class Stale(Exception):
    """The fingerprint sent is not the plan's now: nothing is saved."""

    def __init__(self) -> None:
        super().__init__(CHANGED_SINCE)


class TooMany(Exception):
    """The sheet would take a sandbox past its caregivers: refused whole."""

    def __init__(self, would_be: int) -> None:
        super().__init__(
            f"A sandbox holds at most {MAX_SANDBOX_CAREGIVERS} caregivers. This sheet would "
            f"make it {would_be}, so it is refused whole.")


@dataclass(frozen=True)
class Saved:
    """What a save did. Each person is plain values a page can print."""

    added: tuple[dict[str, Any], ...] = ()
    changed: tuple[dict[str, Any], ...] = ()
    skipped: tuple[dict[str, Any], ...] = ()
    fingerprint: str = ""


def saved_shown(done: Saved) -> dict[str, Any]:
    return {"added": list(done.added), "changed": list(done.changed),
            "skipped": list(done.skipped), "fingerprint": done.fingerprint}


def facts_from(settings: Mapping[str, Any]) -> Facts:
    """The agency's areas with their pincodes. An agency whose settings name
    no pincodes has the demo's, as its other facts do."""
    pincodes = settings.get("area_pincodes") or dict(seed.AREAS)
    served = settings.get("areas_served") or list(pincodes)
    return facts({name: pincodes[name] for name in served if name in pincodes})


_PEOPLE = "SELECT id, role, name, phone, language, pincode, attrs FROM people"


async def roster(conn: AsyncConnection, tenant_id: UUID) -> list[Person]:
    """Everyone the agency has. Named by agency as well as fenced by it."""
    rows = await conn.execute(
        sql(f"{_PEOPLE} WHERE tenant_id = :t ORDER BY phone NULLS LAST, id"), {"t": tenant_id})
    return [person_from(row) for row in rows]


async def _made(conn: AsyncConnection, tenant_id: UUID, words: Any) -> Plan:
    agency = (await conn.execute(
        sql("SELECT kind, settings FROM tenants WHERE id = :t"), {"t": tenant_id})).one()
    people = await roster(conn, tenant_id)
    made = plan(read(words, facts_from(agency.settings or {})), people)
    would_be = sum(person.role == "caregiver" for person in people) + len(made.add)
    if agency.kind == "sandbox" and made.add and would_be > MAX_SANDBOX_CAREGIVERS:
        raise TooMany(would_be)
    return made


async def look(db: Database, tenant_id: UUID, words: Any) -> Plan:
    """What the sheet would do. Saves nothing (R100)."""
    async with db.transaction(tenant_id) as conn:
        return await _made(conn, tenant_id, words)


async def agreed(db: Database, tenant_id: UUID, words: Any, fingerprint: Any) -> Plan:
    """The plan made again from the text and the roster as it is now, if it
    is still the one the owner was shown."""
    made = await look(db, tenant_id, words)
    if not isinstance(fingerprint, str) or fingerprint != made.fingerprint:
        raise Stale
    return made


def _who(name: str, phone: str, **more: Any) -> dict[str, Any]:
    return {"name": name, "phone": written_phone(phone), **more}


async def _change(conn: AsyncConnection, tenant_id: UUID, change: Change) -> str | None:
    """One caregiver's change, under their lock. Why it was skipped, or
    nothing."""
    await lock_person(conn, change.person_id)
    row = (await conn.execute(sql(f"{_PEOPLE} WHERE id = :p"),
                              {"p": change.person_id})).first()
    # The second look. The plan saw them before the lock; anything a plan
    # looks at may have moved since, and then the owner has not seen it.
    if row is None or person_from(row).held() != change.was:
        await events.record(conn, tenant_id, "roster.person_skipped", subject_type="person",
                            subject_id=str(change.person_id),
                            reason=SKIPPED_BECAUSE["changed_since"],
                            data={"why": "changed_since"})
        return "changed_since"
    columns = {COLUMN_OF[detail.detail]: detail.new for detail in change.changes
               if detail.detail in COLUMN_OF}
    attrs = {ATTR_OF[detail.detail]: _plain_value(detail.new) for detail in change.changes
             if detail.detail in ATTR_OF}
    # Only what the sheet said differently is written: the stored number,
    # the reliability and everything else in `attrs` stay (R103).
    await conn.execute(
        sql("UPDATE people SET name = coalesce(:name, name), "
            "pincode = coalesce(:pincode, pincode), language = coalesce(:language, language), "
            "attrs = attrs || CAST(:attrs AS jsonb) WHERE id = :p"),
        {"p": change.person_id, "name": columns.get("name"),
         "pincode": columns.get("pincode"), "language": columns.get("language"),
         "attrs": to_json(attrs)})
    await events.record(
        conn, tenant_id, "roster.person_changed", subject_type="person",
        subject_id=str(change.person_id), reason="Changed by the roster sheet the owner saved",
        data={"changes": [{"detail": detail.detail, "old": _plain_value(detail.old),
                           "new": _plain_value(detail.new)} for detail in change.changes]})
    return None


async def _add(conn: AsyncConnection, tenant_id: UUID, row: Row) -> tuple[UUID | None, str]:
    """One new caregiver: (their id, "") or (nothing, why not)."""
    async def skipped(why: str) -> tuple[None, str]:
        await events.record(conn, tenant_id, "roster.person_skipped",
                            reason=SKIPPED_BECAUSE[why], data={"why": why, "row": row.line})
        return None, why

    agency = (await conn.execute(sql("SELECT kind FROM tenants WHERE id = :t"),
                                 {"t": tenant_id})).one()
    if agency.kind == "sandbox":
        # Locked before counting, so two sheets saved at once cannot pass the
        # limit between them. NO KEY: every row an agency owns points here.
        await conn.execute(sql("SELECT 1 FROM tenants WHERE id = :t FOR NO KEY UPDATE"),
                           {"t": tenant_id})
        caregivers = (await conn.execute(
            sql("SELECT count(*) FROM people WHERE tenant_id = :t AND role = 'caregiver'"),
            {"t": tenant_id})).scalar_one()
        if caregivers >= MAX_SANDBOX_CAREGIVERS:
            return await skipped("sandbox_full")
    # The database's rule is on the characters of a number, and the same ten
    # digits can be stored another way: look for the digits.
    numbers = await conn.execute(
        sql("SELECT phone FROM people WHERE tenant_id = :t AND phone IS NOT NULL"),
        {"t": tenant_id})
    if any(ten_digits(number.phone) == row.phone for number in numbers):
        return await skipped("number_taken")
    attrs: dict[str, Any] = {"reliability": NEW_RELIABILITY, "urgent_offers": False}
    for key, value in (("gender", row.gender), ("shift_types", row.shift_types),
                       ("skills", row.skills)):
        if value is not None:
            attrs[key] = _plain_value(value)
    # And somebody whose row is not saved yet cannot be seen by any look, so
    # the database has the last word.
    person_id = (await conn.execute(
        sql("INSERT INTO people (id, tenant_id, role, name, phone, language, pincode, attrs) "
            "VALUES (:id, :t, 'caregiver', :name, :phone, :language, :pincode, "
            "CAST(:attrs AS jsonb)) ON CONFLICT (tenant_id, phone) DO NOTHING RETURNING id"),
        {"id": uuid4(), "t": tenant_id, "name": row.name, "phone": written_phone(row.phone),
         "language": row.language or "hinglish", "pincode": row.pincode,
         "attrs": to_json(attrs)})).scalar_one_or_none()
    if person_id is None:
        return await skipped("number_taken")
    # Their chat row, as the seed gives everyone (spec 012).
    await conn.execute(
        sql("INSERT INTO conversations (tenant_id, person_id, channel, external_id) "
            "VALUES (:t, :p, 'sim', :external)"),
        {"t": tenant_id, "p": person_id, "external": str(person_id)})
    said = {"name": row.name, "area": row.pincode, "gender": row.gender,
            "shift_types": _plain_value(row.shift_types), "language": row.language,
            "skills": _plain_value(row.skills)}
    await events.record(conn, tenant_id, "roster.person_added", subject_type="person",
                        subject_id=str(person_id),
                        reason="New in the roster sheet the owner saved",
                        data={key: value for key, value in said.items() if value is not None})
    return person_id, ""


async def save(db: Database, tenant_id: UUID, made: Plan) -> Saved:
    """Save a plan: each person in a transaction of their own, in the order
    of their numbers, and one last step for the sheet.

    One person's lock at a time and never two, so a sheet of five hundred
    holds nobody up and cannot deadlock with anything. A save that stops
    halfway leaves the people before it saved; saving again finishes it."""
    added, changed, skipped = [], [], []
    for item in sorted([*made.add, *made.change], key=lambda item: item.phone):
        async with db.transaction(tenant_id) as conn:
            if isinstance(item, Change):
                why = await _change(conn, tenant_id, item)
                if why is None:
                    changed.append(_who(item.name, item.phone, person_id=str(item.person_id)))
            else:
                person_id, why = await _add(conn, tenant_id, item)
                if person_id is not None:
                    added.append(_who(item.name, item.phone, person_id=str(person_id)))
            if why:
                skipped.append(_who(item.name, item.phone, why=WHY_SKIPPED[why]))
    async with db.transaction(tenant_id) as conn:
        await events.record(conn, tenant_id, "roster.sheet_saved",
                            reason="The owner saved a roster sheet",
                            data={"added": len(added), "changed": len(changed),
                                  "skipped": len(skipped), "fingerprint": made.fingerprint})
    return Saved(tuple(added), tuple(changed), tuple(skipped), made.fingerprint)


async def apply(db: Database, tenant_id: UUID, words: Any, fingerprint: Any) -> Saved:
    """The second call: the sheet again and the fingerprint of the plan the
    owner was shown."""
    return await save(db, tenant_id, await agreed(db, tenant_id, words, fingerprint))


# --- sheets going out ---------------------------------------------------------------

ROSTER_HEADINGS = ("Name", "Phone", "Area", "Gender", "Shift", "Language", "Skills")
VISIT_HEADINGS = ("Day", "Start", "End", "Client", "Area", "Caregiver", "Status")
# A visit with a caregiver on it, in the words an owner uses.
VISIT_STATUS = {"scheduled": "Booked", "confirmed": "Confirmed", "checked_in": "Arrived",
                "completed": "Done"}
MAX_VISIT_DAYS = 31


class BadDates(Exception):
    """The two dates of a visits sheet cannot be used; `str()` says why."""


def _written(headings: tuple[str, ...], rows: Iterable[Iterable[Any]]) -> str:
    """Rows as a spreadsheet's file, every cell guarded."""
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(headings)
    for row in rows:
        writer.writerow([_guarded("" if cell is None else str(cell)) for cell in row])
    return out.getvalue()


def roster_sheet(people: Iterable[Person]) -> str:
    """The agency's caregivers with the columns `read` knows, in the order of
    their numbers. No database. Read back, it changes nobody (check 485)."""
    caregivers = sorted((person for person in people if person.role == "caregiver"),
                        key=lambda person: (person.digits is None, person.digits or "",
                                            person.name))
    return _written(ROSTER_HEADINGS, (
        (person.name, person.phone, person.pincode, person.gender,
         "/".join(sorted(person.shift_types)), person.language, ", ".join(person.skills))
        for person in caregivers))


def visits_sheet(visits: Iterable[Any], zone: ZoneInfo) -> str:
    """Visits as rows, with times on the agency's clock. No database."""
    def row(visit: Any) -> tuple:
        starts, ends = visit.starts_at.astimezone(zone), visit.ends_at.astimezone(zone)
        later = "" if ends.date() == starts.date() else " next day"
        return (starts.date().isoformat(), f"{starts:%H:%M}", f"{ends:%H:%M}{later}",
                visit.client, visit.area or visit.pincode, visit.caregiver,
                VISIT_STATUS[visit.status])
    return _written(VISIT_HEADINGS, (row(visit) for visit in visits))


async def caregivers_csv(db: Database, tenant_id: UUID) -> str:
    async with db.transaction(tenant_id) as conn:
        return roster_sheet(await roster(conn, tenant_id))


async def visits_csv(db: Database, tenant_id: UUID, first: date, last: date) -> str:
    """Every visit with a caregiver on it that starts on a day from `first`
    to `last`, days on the agency's clock, in the order of start time and
    then the client. A visit nobody is on is not in it."""
    if last < first:
        raise BadDates("The last day is before the first.")
    if (last - first).days >= MAX_VISIT_DAYS:
        raise BadDates(f"A visits sheet covers at most {MAX_VISIT_DAYS} days.")
    async with db.transaction(tenant_id) as conn:
        zone = ZoneInfo((await conn.execute(
            sql("SELECT timezone FROM tenants WHERE id = :t"), {"t": tenant_id})).scalar_one())
        visits = (await conn.execute(
            sql("SELECT s.starts_at, s.ends_at, s.status, c.name AS client, c.pincode, "
                "c.prefs ->> 'area' AS area, p.name AS caregiver "
                "FROM shifts s JOIN clients c ON c.id = s.client_id "
                "JOIN people p ON p.id = s.caregiver_id "
                "WHERE s.tenant_id = :t AND s.status = ANY(:statuses) "
                "AND s.starts_at >= :first AND s.starts_at < :until "
                "ORDER BY s.starts_at, c.name, s.id"),
            {"t": tenant_id, "statuses": list(VISIT_STATUS),
             "first": datetime.combine(first, time(), zone),
             "until": datetime.combine(last + timedelta(days=1), time(), zone)})).all()
    return visits_sheet(visits, zone)
