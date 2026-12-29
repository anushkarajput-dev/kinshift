"""How well `sheet.read` reads a roster somebody else wrote (spec 015, 3.7).

The test sheet and its key were written by a writer who never saw the code,
before the code existed. The key says, row by row, what a careful person
would take from the sheet. This module compares that with what `read` does
and writes the score sheet. It tunes nothing: no heading or cell of the
sheet is ever added to a list.

A row wrongly read is worse than a row wrongly refused. A refused row costs
the owner a minute; a wrong gender or shift type sends offers to the wrong
people. The two are counted apart.
"""

import csv
import io
import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kinshift import seed, sheet

SHEET = "roster_sheet.csv"
KEY = "roster_sheet_key.jsonl"
LISTS = "roster_sheet_lists.json"

# The key's name for a detail, the reader's, and the words for it.
FIELDS = (("name", "name", "name"), ("phone", "phone", "phone number"),
          ("pincode", "pincode", "area"), ("gender", "gender", "gender"),
          ("shift_types", "shift_types", "shift types"),
          ("language", "language", "language"), ("skills", "skills", "skills"))
# The key's reason a row cannot be read, as the column the reader would blame.
WHY = {"no name": "name", "phone": "phone", "gender": "gender", "shift types": "shifts",
       "language": "language", "same number, different details": "clash"}
BLAMED = {"name": "the name", "phone": "the phone number", "gender": "the gender",
          "shifts": "the shift types", "language": "the language",
          "clash": "the same number on rows that disagree", "sheet": "the whole sheet",
          "repeat": "taken as a repeat", "empty": "taken as empty"}

AS_KEY = "as the key says"
LESS = "read with less"
WRONG = "wrongly read"
REFUSED = "wrongly refused"
LEFT_OUT = "left out without a word"
VERDICTS = (AS_KEY, LESS, WRONG, REFUSED, LEFT_OUT)


@dataclass(frozen=True)
class Scored:
    """One row of the sheet: what the key says, what the reader did, and
    which details they differ on."""

    line: int
    key: str                        # read, cannot_read, repeat, empty
    did: str                        # read, refused, repeat, empty
    verdict: str
    columns: tuple[str, ...] = ()   # words for what differs or was blamed
    same_reason: bool = False       # refused for the reason the key gives
    details: Mapping[str, str] | None = None   # per detail: same, less, wrong


def facts() -> sheet.Facts:
    """The demo agency's areas: the ones the sheet's writer was given."""
    return sheet.facts(dict(seed.AREAS))


def _plain(value: Any) -> Any:
    if isinstance(value, list | tuple):
        return tuple(value) or None
    return value


def _detail(key: Any, got: Any, field: str) -> str:
    key, got = _plain(key), _plain(got)
    if field == "shift_types" and key is not None:
        key = tuple(sorted(key))
    if key == got:
        return "same"
    return "less" if got is None else "wrong"


def score(words: str, key: list[dict[str, Any]], known: sheet.Facts | None = None
          ) -> list[Scored]:
    """Every row of the key, scored. No database, no model."""
    found = sheet.read(words, known or facts())
    read = {row.line: row for row in found.rows}
    repeat_of = {line: row.line for row in found.rows for line in row.repeats}
    blamed: dict[int, list[str]] = {}
    for line, column in found.refused:
        blamed.setdefault(line, []).append(column)
    # No headings, or too long: nothing was read and no row is to blame.
    whole = bool(found.problems) and not found.rows and not found.refused

    scored = []
    for case in key:
        line, said = case["sheet_row"], case["outcome"]
        if whole and said != "empty":
            did, columns = "refused", ["sheet"]
        elif line in read:
            did, columns = "read", []
        elif line in repeat_of:
            did, columns = "repeat", []
        elif line in blamed:
            did, columns = "refused", blamed[line]
        else:
            did, columns = "empty", []
        words_for = tuple(BLAMED[column] for column in columns)

        if said == "read":
            if did == "read":
                details = {words: _detail(case.get(name), getattr(read[line], attr), name)
                           for name, attr, words in FIELDS}
                differ = tuple(f"the {words}" for words, how in details.items()
                               if how != "same")
                verdict = (WRONG if "wrong" in details.values()
                           else LESS if "less" in details.values() else AS_KEY)
                scored.append(Scored(line, said, did, verdict, differ, details=details))
            else:
                scored.append(Scored(line, said, did, REFUSED,
                                     words_for or (BLAMED[did],)))
        elif said == "cannot_read":
            if did == "refused":
                scored.append(Scored(line, said, did, AS_KEY, words_for,
                                     same_reason=WHY.get(case.get("why")) in columns))
            elif did == "empty":
                scored.append(Scored(line, said, did, LEFT_OUT))
            else:
                scored.append(Scored(line, said, did, WRONG, ("a row nobody should use",)))
        elif said == "repeat":
            if did == "repeat" and repeat_of[line] == case.get("of"):
                scored.append(Scored(line, said, did, AS_KEY))
            elif did in ("read", "repeat"):
                scored.append(Scored(line, said, did, WRONG, ("not the repeat the key names",)))
            else:
                scored.append(Scored(line, said, did, REFUSED, words_for or (BLAMED[did],)))
        else:
            if did == "empty":
                scored.append(Scored(line, said, did, AS_KEY))
            elif did == "refused":
                scored.append(Scored(line, said, did, REFUSED, words_for))
            else:
                scored.append(Scored(line, said, did, WRONG, ("a row with nothing in it",)))
    return scored


def counts(scored: list[Scored]) -> dict[str, Counter]:
    """For each outcome the key gives, how many rows ended in each verdict."""
    table: dict[str, Counter] = {said: Counter() for said in
                                 ("read", "cannot_read", "repeat", "empty")}
    for row in scored:
        table[row.key][row.verdict] += 1
    return table


def by_detail(scored: list[Scored]) -> dict[str, Counter]:
    """For rows the key reads and the reader read: each detail, right, read
    with less (the reader kept nothing where the key has something) or wrong."""
    table: dict[str, Counter] = {words: Counter() for _, _, words in FIELDS}
    for row in scored:
        for words, how in (row.details or {}).items():
            table[words][how] += 1
    return table


def report(scored: list[Scored], not_read: tuple[sheet.NotRead, ...] = ()) -> str:
    """The score sheet. It names rows and columns and quotes nothing that is
    in the sheet."""
    table, details = counts(scored), by_detail(scored)
    people = len(scored) - sum(table["empty"].values())
    lines = [
        "# The roster sheet, read by code",
        "",
        "What `sheet.read` makes of a deliberately messy roster written by a writer who",
        "never saw the code (`tests/data/roster_sheet.csv`), against the writer's own key",
        "(`tests/data/roster_sheet_key.jsonl`). Made by `scripts/score_sheet.py`; a test",
        "checks this file against the code. No model reads a sheet. No heading or cell",
        "of the sheet is ever added to a word list, and none was. Two rules of the",
        "reader's were mended after the sheet was opened, so these tables are no longer",
        "a blind reading: the blind one is kept, as it was, further down.",
        "",
        f"The key has {len(scored)} rows after the headings, {people} of them with something",
        "in them.",
        "",
        "## Rows",
        "",
        "| The key says | Rows | As the key says | Read with less | Wrongly read | "
        "Wrongly refused | Left out |",
        "|---|---|---|---|---|---|---|",
    ]
    names = {"read": "A careful person can read it", "cannot_read": "It cannot be used",
             "repeat": "The same person again", "empty": "Nothing in the row"}
    for said, name in names.items():
        row = table[said]
        lines.append(f"| {name} | {sum(row.values())} | " + " | ".join(
            str(row[verdict]) for verdict in VERDICTS) + " |")
    refused = [row for row in scored if row.key == "cannot_read" and row.did == "refused"]
    lines += [
        "",
        "- **Wrongly read** is the worse mistake: a detail kept that the key does not",
        "  have, or a row used that nobody should use.",
        "- **Read with less** is a row read with a detail left empty where the key has",
        "  one. An empty detail changes nothing about anybody.",
        "- **Wrongly refused** is a row told to the owner as a problem where the key",
        "  reads it. It costs the owner a minute.",
        f"- Of the {len(refused)} rows refused as the key says, "
        f"{sum(row.same_reason for row in refused)} were refused for the key's own reason.",
        "",
        "## Details, in the rows both read",
        "",
        "| Detail | Right | Left empty | Wrong |",
        "|---|---|---|---|",
    ]
    for words, how in details.items():
        lines.append(f"| The {words} | {how['same']} | {how['less']} | {how['wrong']} |")
    differ = [row for row in scored if row.verdict != AS_KEY]
    lines += ["", "## Every row that differs from the key", ""]
    if not differ:
        lines.append("None.")
    for row in differ:
        about = ", ".join(row.columns)
        lines.append(f"- Row {row.line}: {row.verdict}" + (f" ({about})" if about else "")
                     + ".")
    lines += ["", "## Columns not read", ""]
    if not not_read:
        lines.append("None.")
    for column in not_read:
        why = ("an identity number, never read" if column.why == "identity"
               else "a heading that names nothing a roster holds")
        lines.append(f"- Column {column.column}: {why}.")
    return "\n".join(lines) + "\n"


# The first reading, made on 29 Dec 2026 in the minute the sheet was opened,
# with the reader and every word list as they were written without it. It is
# kept here word for word, because the tables above move when a rule of the
# reader's is mended and a score that has been looked at is no longer blind.
FIRST_READING = """
## The first reading, before anything was changed

Made on 29 Dec 2026, in the minute the sheet was opened. The tables above are
the reader as it is now; this is the one that was blind.

| The key says | Rows | As the key says | Read with less | Wrongly read | \
Wrongly refused | Left out |
|---|---|---|---|---|---|---|
| A careful person can read it | 41 | 6 | 18 | 8 | 9 | 0 |
| It cannot be used | 23 | 22 | 0 | 1 | 0 | 0 |
| The same person again | 4 | 4 | 0 | 0 | 0 | 0 |
| Nothing in the row | 6 | 6 | 0 | 0 | 0 | 0 |

In the 32 rows both read, the phone number, the gender, the shift types and
the language were right in all 32. The area was left empty in 25, the name
differed in 4 and the skills in 4.

## What was changed after the sheet was opened

Two rules of the reader's, each with a failing test first, and no word list:

- An identity number typed into the skills column was replaced, and the
  replacement was then kept as a skill of its own (row 32). A skill, or a name,
  that is nothing but a replaced number is now no skill and no name. Row 32
  went from wrongly read to read with less.
- A country code in brackets was not taken for one (row 73). The spec says
  brackets are taken out and then a leading +91 is dropped; the reader looked
  for the plus sign first. Row 73 is still refused, now for its shift alone.

## What was not changed, and why

Each of these is a heading or a cell of this sheet, and none is ever the fix.
Whether the reader grows, and from what, is the owner's decision; a reader
that has grown is scored on a sheet written afterwards.

- **The heading of the area column joins two words the reader knows with one
  it does not**, so the whole column was not read: 25 of the 32 rows lost their
  area. The plan says so ("Column D ... not read"), and nothing about anybody
  changes from an empty detail. It is the largest loss on this sheet.
- **A name with `=`, `+`, `-` or `@` typed before it** is kept as it was typed
  (rows 18, 40 and 41); the key takes the character for a slip. So is a name
  with the office's remark after it (row 43).
- **A cell a spreadsheet filled with its own error** was read as a name (row
  42): the one row on this sheet that nobody should use and the reader used.
  The owner sees the name in the plan before anything is saved.
- **Skills separated by a line break, a plus sign or a semicolon** stay one
  skill (rows 25, 64 and 67). Nothing acts on a skill.
- **Nine rows a careful person reads were refused**: a shift said as hours or
  in a word no list has (rows 39, 48, 59, 68 and 73), a language said as two
  (rows 19 and 68), and a number with a word beside it, two numbers one of
  them marked as their own, or a number in the identity column (rows 49, 50
  and 29). Each is told to the owner in a sentence. This is the side the
  reader is meant to err on.
"""


def from_files(data: Path) -> str:
    """The score sheet for the sheet and key in `data`."""
    words = (data / SHEET).read_text(encoding="utf-8")
    key = [json.loads(line) for line in (data / KEY).read_text(encoding="utf-8").splitlines()
           if line.strip()]
    return report(score(words, key), sheet.read(words, facts()).not_read) + FIRST_READING


def sheet_words(words: str) -> set[str]:
    """Every heading and cell of a sheet as it could turn up in a word list:
    whole, in lower case, with its spaces and punctuation taken out, and each
    of its words."""
    found = set()
    for row in csv.reader(io.StringIO(words.lstrip("\ufeff"), newline="")):
        for cell in row:
            cell = cell.strip().lower()
            if cell:
                found |= {cell, sheet._plain(cell), *sheet._words(cell)}
    return found - {""}
