# The roster sheet, read by code

What `sheet.read` makes of a deliberately messy roster written by a writer who
never saw the code (`tests/data/roster_sheet.csv`), against the writer's own key
(`tests/data/roster_sheet_key.jsonl`). Made by `scripts/score_sheet.py`; a test
checks this file against the code. No model reads a sheet. No heading or cell
of the sheet is ever added to a word list, and none was. Two rules of the
reader's were mended after the sheet was opened, so these tables are no longer
a blind reading: the blind one is kept, as it was, further down.

The key has 74 rows after the headings, 68 of them with something
in them.

## Rows

| The key says | Rows | As the key says | Read with less | Wrongly read | Wrongly refused | Left out |
|---|---|---|---|---|---|---|
| A careful person can read it | 41 | 6 | 19 | 7 | 9 | 0 |
| It cannot be used | 23 | 22 | 0 | 1 | 0 | 0 |
| The same person again | 4 | 4 | 0 | 0 | 0 | 0 |
| Nothing in the row | 6 | 6 | 0 | 0 | 0 | 0 |

- **Wrongly read** is the worse mistake: a detail kept that the key does not
  have, or a row used that nobody should use.
- **Read with less** is a row read with a detail left empty where the key has
  one. An empty detail changes nothing about anybody.
- **Wrongly refused** is a row told to the owner as a problem where the key
  reads it. It costs the owner a minute.
- Of the 22 rows refused as the key says, 22 were refused for the key's own reason.

## Details, in the rows both read

| Detail | Right | Left empty | Wrong |
|---|---|---|---|
| The name | 28 | 0 | 4 |
| The phone number | 32 | 0 | 0 |
| The area | 7 | 25 | 0 |
| The gender | 32 | 0 | 0 |
| The shift types | 32 | 0 | 0 |
| The language | 32 | 0 | 0 |
| The skills | 29 | 0 | 3 |

## Every row that differs from the key

- Row 3: read with less (the area).
- Row 4: read with less (the area).
- Row 5: read with less (the area).
- Row 6: read with less (the area).
- Row 7: read with less (the area).
- Row 8: read with less (the area).
- Row 10: read with less (the area).
- Row 18: wrongly read (the name, the area).
- Row 19: wrongly refused (the language).
- Row 25: wrongly read (the area, the skills).
- Row 26: read with less (the area).
- Row 27: read with less (the area).
- Row 29: wrongly refused (the phone number).
- Row 32: read with less (the area).
- Row 36: read with less (the area).
- Row 38: read with less (the area).
- Row 39: wrongly refused (the shift types).
- Row 40: wrongly read (the name, the area).
- Row 41: wrongly read (the name, the area).
- Row 42: wrongly read (a row nobody should use).
- Row 43: wrongly read (the name, the area).
- Row 45: read with less (the area).
- Row 47: read with less (the area).
- Row 48: wrongly refused (the shift types).
- Row 49: wrongly refused (the phone number).
- Row 50: wrongly refused (the phone number).
- Row 58: read with less (the area).
- Row 59: wrongly refused (the shift types).
- Row 60: read with less (the area).
- Row 61: read with less (the area).
- Row 62: read with less (the area).
- Row 64: wrongly read (the skills).
- Row 67: wrongly read (the area, the skills).
- Row 68: wrongly refused (the language, the shift types).
- Row 73: wrongly refused (the shift types).
- Row 74: read with less (the area).

## Columns not read

- Column D: a heading that names nothing a roster holds.
- Column H: an identity number, never read.
- Column I: a heading that names nothing a roster holds.
- Column J: a heading that names nothing a roster holds.
- Column K: a heading that names nothing a roster holds.

## The first reading, before anything was changed

Made on 29 Dec 2026, in the minute the sheet was opened. The tables above are
the reader as it is now; this is the one that was blind.

| The key says | Rows | As the key says | Read with less | Wrongly read | Wrongly refused | Left out |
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
