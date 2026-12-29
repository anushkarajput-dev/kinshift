# 015: The roster sheet

Status: **approved by the owner on 29 Dec 2026, as written, with the five choices in section 6 as recommended.**

The product plan promised that Kinshift can be "pointed at a real agency's
spreadsheet without rework". Today the only roster is the one `seed.py`
invents. A real agency keeps its caregivers in a spreadsheet, and that sheet
is messy: phone numbers written five ways, the same person twice, headings
in Hindi and in English, a column of identity numbers that must never be
kept.

This spec reads such a sheet. It does not connect to anybody's Google
account: the sheet arrives as text, the way a spreadsheet exports or pastes
it.

Reading the code for this spec found three things the design has to respect:

- **A person's lock is their own row** (`locks.lock_person`). A save that
  changed eighty people in one transaction would hold eighty locks, and
  every reply from those eighty caregivers would wait for it. The lock order
  (the person, then the shift, then the case) also has no rule for holding
  two people at once.
- **The simulator's dice are keyed on phone numbers** (`sim.person_key`). A
  stored phone number is never rewritten, or a seed stops giving the same
  run.
- **Nothing reads a caregiver's skills.** Ranking reads gender, shift types,
  the pincode, the language and two things no sheet holds (reliability, and
  whether urgent offers are welcome). Skills are kept as written and decide
  nothing.

## 1. What it does

The owner pastes the caregivers' sheet. Kinshift first says what it read and
what it would do: who would be added, who would change and how, who is the
same, who is on the roster but not in the sheet, and every row it could not
read, each in a sentence. Nothing is saved. If the owner agrees, the same
sheet is sent again with the answer's fingerprint, and those changes and no
others are saved. The roster and the confirmed visits can be taken out as
sheets too.

There is no screen. Four endpoints, and the steps on the timeline.

## 2. Rules it must never break

Rules R1 to R99 still apply. In addition:

- R100. Looking saves nothing. Only the second call changes anything, and it
  changes what the owner was shown and nothing else.
- R101. A person is their phone number. Two rows are the same person only
  if their numbers are the same ten digits; a name never matches anyone.
- R102. A sheet never removes a person and never touches a visit, an offer,
  a timer or a message. Someone who is not in the sheet is listed and left
  as they are.
- R103. A stored phone number is never rewritten, and neither is anything a
  sheet does not hold (reliability, urgent offers, an applicant's answers).
- R104. An identity number is never kept. A column whose heading names one
  is not read at all, and every other cell goes through
  `applications.without_id_numbers` before it is kept. Only a phone column
  may hold a long number.
- R105. A row that cannot be read is told in a sentence that names the row
  and the column and repeats nothing that was typed. It is never guessed at
  and never saved.
- R106. A sheet only ever adds or changes caregivers. A number that already
  belongs to a client's family, the owner or an applicant is a problem, not
  a change.
- R107. Only code reads a sheet. No model is asked.
- R108. Another agency's people are never matched, shown or changed.

## 3. Behaviour

### 3.1 The sheet

Text of up to 200,000 characters and 500 rows. The cells are separated by
commas, tabs or semicolons: a file a spreadsheet exports has commas, and
cells copied out of a spreadsheet arrive with tabs. Which one is decided
from the heading row. Quoted cells are read the way a spreadsheet writes
them (Python's `csv`). A byte-order mark, empty rows and empty columns are
dropped.

The first row that is not empty is the headings. Each heading is matched,
ignoring case, spaces and punctuation, against a list written before the
test sheet is opened (3.7):

| Column | What it holds | Needed |
|---|---|---|
| name | the caregiver's name | yes |
| phone | their mobile number | yes |
| area | an area the agency serves, or a six-digit pincode | no |
| gender | female or male | no |
| shift types | day, night or both | no |
| language | Hindi, Hinglish or English | no |
| skills | free text | no |
| identity | Aadhaar, PAN or any "ID number" heading | never read |

A sheet with no name heading or no phone heading is one problem and nothing
else is read. A heading nobody knows is listed as "not read" and its cells
are ignored. Two headings that mean the same column is a problem for the
sheet.

### 3.2 Reading a row (`sheet.read`, no database)

`read(text, facts)` returns the rows it could read, the problems, and the
columns it did not read. It has no database in it.

- **Name:** the cell without spaces at its ends, at most 80 characters. An
  empty name is a problem.
- **Phone:** digits in any script, with spaces, dashes, dots and brackets
  taken out, a leading apostrophe taken off, and a leading `+91`, `91` or
  `0` dropped when what is left is then ten digits. Anything that is not ten
  digits at the end of that is a problem. The first digit is not checked:
  invented numbers start with nought, and all of this project's are
  invented. Two numbers in one cell is a problem.
- **Area:** a six-digit pincode is kept as it is. A name is looked up, case
  ignored, in the areas the agency serves (`facts`); a name it does not
  serve leaves the pincode empty and is a note on the row, not a problem.
- **Gender, shift types, language:** matched against short word lists in
  English, Hindi and Hinglish. An empty cell is "not said". A word nobody
  knows is a problem for that row: a wrong gender or shift type changes who
  is offered a visit, so it is never guessed.
- **Skills:** split at commas and slashes, kept as written.
- **The same number twice:** rows that agree in every column are one row,
  with a note. Rows that do not agree are a problem and neither is used.

A row with a problem is out of the plan. The other rows go on.

### 3.3 The plan (`sheet.plan`, no database)

`plan(rows, roster)` takes what `read` returned and the agency's people as
the caller read them, and returns:

- **to add:** a number nobody in the agency has.
- **to change:** a caregiver with that number, and each detail that
  differs, old and new. A cell that is empty or "not said" changes nothing:
  a sheet without a gender column does not blank anybody's gender.
- **the same:** counted, not listed.
- **not in the sheet:** the agency's caregivers whose numbers are not in
  it, by name. Left as they are.
- **problems:** from `read`, plus a number that belongs to someone who is
  not a caregiver (R106).
- **a fingerprint:** a hash of the rows read and of every person the plan
  looked at, as they were. Two plans have the same fingerprint only if the
  same sheet met the same roster.

The plan is the whole answer of the first call. The order of everything in
it is fixed by phone number, never by the order rows sit in a table.

### 3.4 Saving (`sheet.apply`)

The second call carries the sheet again and the fingerprint.

1. The plan is made again from that text and the roster as it is now. If its
   fingerprint is not the one sent, nothing is saved and the answer says, in
   a sentence, that the roster or the sheet has changed and to look again.
2. Then each person is saved **in a transaction of their own**, in the
   order of their numbers: the person's lock is taken, their row is read
   again, and the change is made only if the row is still what the plan
   saw. If it is not, that person is skipped and listed. One step per
   person says what was added or what changed, old and new.
3. A new caregiver gets what a seeded one has: their chat row, the middle
   reliability the ranking already assumes for someone unknown, and no
   urgent offers. If the number has been taken since the plan was made, the
   database refuses the second row and the person is listed as skipped.
4. One last step says how many were added, changed and skipped, with the
   fingerprint.

A save that stops halfway (the app stops) leaves some people saved. Saving
the same sheet again finishes it: the new plan holds only what still
differs. A sheet saved twice changes nothing the second time and records
nothing but its last step.

Nothing that exists is touched (R102). A caregiver whose shift types change
from "day, night" to "day" keeps the night visit they are booked for and
any offer already sent; the next wave reads the new details. This is the
rulebook's rule for a change, used again.

### 3.5 Sheets going out

- **The roster:** the agency's caregivers with the same columns `read`
  knows, in the order of their numbers. Reading that sheet back gives a
  plan with nothing to add, nothing to change and no problem.
- **Confirmed visits:** between two dates (at most 31 days): the day, start
  and end on the agency's clock, the client, the area, the caregiver and
  the status, in the order of start time, then the client.

A cell that starts with `=`, `+`, `-` or `@` is written with an apostrophe
before it, so a spreadsheet does not run a name somebody typed as a
formula. A phone number starts with `+`, which is why `read` takes one
leading apostrophe off.

### 3.6 The API

- `POST /api/roster/sheet` with the text: the plan. Saves nothing.
- `POST /api/roster/sheet/save` with the text and the fingerprint: what was
  added, changed and skipped; or a refusal in a sentence (409).
- `GET /api/roster/caregivers.csv` and `GET /api/roster/visits.csv`.

In a sandbox the usual limits on strangers apply, and a sandbox may hold at
most 60 caregivers: a plan that would pass that is refused whole, in a
sentence, at the first call and again at the second.

Each new step has its words in `web/src/lib/timeline.ts` in the same
commit: `roster.person_added`, `roster.person_changed`,
`roster.person_skipped`, `roster.sheet_saved`.

### 3.7 The test sheet

A deliberately messy roster of about sixty rows and its key (what a careful
person would read from each row, and which rows cannot be read) are written
by a writer who never sees the code, before any code exists. They are opened
only after `read` and its word lists are written. A test searches every
heading and every cell of the sheet in the source: none is ever added to a
list. `scripts/score_sheet.py` writes `docs/results/roster-sheet.md` (rows
read as the key says, rows wrongly read, rows wrongly refused, by column),
and a test checks that file against the code.

A row wrongly read is worse than a row wrongly refused: a refused row costs
the owner a minute, a wrong gender or shift type sends offers to the wrong
people. The score sheet counts the two apart.

## 4. Acceptance checks

Each is a test, seen failing before the code that passes it.

Reading, with no database:

454. Commas, tabs and semicolons each give the same rows. A quoted cell
     with a comma and a line break in it is one cell. A byte-order mark,
     empty rows and empty columns are dropped.
455. Headings are found in any order and in either language. A heading
     nobody knows is listed as not read. No name heading, or no phone
     heading: one problem, no rows.
456. Two headings for the same column: a problem for the sheet, no rows.
457. A phone number written ten ways (spaces, dashes, dots, brackets,
     `+91`, `91`, a leading nought, a leading apostrophe, Devanagari
     digits, a trailing space) is the same ten digits. Nine digits, eleven
     that do not start `0` or `91`, letters, and two numbers in one cell
     are each a problem that names the row and the column.
458. No problem's sentence holds anything that was typed in the row.
459. An identity column is not read: its cells are in nothing `read`
     returns. A twelve-digit number in the name or the skills cell is
     replaced before it is kept. The phone column is the only place a long
     number survives.
460. A pincode is kept; an area the agency serves gives its pincode; an
     area it does not serve leaves the pincode empty with a note.
461. Gender, shift types and language are read from each word in the
     lists; an empty cell is "not said"; an unknown word is a problem for
     that row only. Each of the three has a case where it is the only
     thing wrong.
462. Skills are split and kept as written, and nothing in the plan or the
     product depends on them.
463. The same number twice, agreeing: one row and a note. Not agreeing:
     one problem and neither row.
464. A sheet over the size or over 500 rows is refused whole in a
     sentence.

The plan, with no database:

465. A new number is to add; a known caregiver with a different shift type
     is to change, with old and new; one with nothing different is counted
     as the same.
466. An empty cell, or a column the sheet does not have, changes nothing
     about anybody.
467. A caregiver not in the sheet is listed and is in no other part of the
     plan.
468. A number that is a client's family's, the owner's or an applicant's
     is a problem and not a change, each tried on its own.
469. The same sheet against the same roster gives the same fingerprint,
     with the rows in any order. One cell changed, or one person changed,
     gives another.
470. Everything in a plan is in the order of the numbers, whatever order
     the roster was read in.

Saving:

471. The first call saves nothing: every table has the rows it had, and no
     step is recorded.
472. The second call with the right fingerprint adds and changes exactly
     what the plan said, with one step for each person and one for the
     sheet.
473. A wrong fingerprint, a sheet changed since, and a roster changed
     since each save nothing and say so in a sentence.
474. A new caregiver has their chat row, reliability 0.5 and no urgent
     offers, and is offered the next visit they suit.
475. A changed caregiver keeps their reliability, their urgent offers and
     their stored phone number, character for character.
476. Saved twice, the second save changes nothing and records only its
     own last step.
477. A caregiver changed by someone else between the fingerprint check and
     their own save is skipped and listed, and the rest are saved. The
     state the race leaves is put in place by hand.
478. A number taken by someone else between the plan and the save: the
     database refuses the second row, and the person is listed as skipped.
479. A save waits for that person's lock: with the lock held elsewhere the
     person's row has not changed, and the people before them in the order
     have. Let go, it finishes.
480. A save never holds two people's locks at once (read from `pg_locks`
     while it waits in 479).
481. A save stopped after the third person: saving again finishes the rest
     and repeats nothing.
482. A booked visit, a sent offer and a set timer of a caregiver whose
     shift types change are all as they were; the next wave reads the new
     details.
483. Another agency with the same numbers: nobody of theirs is in the
     plan, and nothing of theirs changes.
484. A sandbox at its limit of caregivers refuses the plan whole at both
     calls.

Going out:

485. The roster's sheet read back gives nothing to add, nothing to change
     and no problem, for the seeded agency and for one whose people were
     added by a sheet.
486. The visits' sheet has each confirmed visit between the dates once, in
     order, with times on the agency's clock; a visit with nobody on it is
     not in it.
487. A name that starts with `=` goes out with an apostrophe before it and
     comes back as it was stored.

The API, the test sheet and the whole:

488. The four endpoints answer as 3.6 says; the limits on strangers apply.
489. Each new step has its words in the web app's list, and the web test
     that reads the backend's step types passes.
490. No test and no code path of the sheet can reach a model.
491. The test sheet is scored and `docs/results/roster-sheet.md` matches
     the code. No heading or cell of it is in the source.
492. With the roster's own sheet saved again at noon of the first day, the
     300 plain timelines are the same event for event as without it, apart
     from the one step of the save. One worker.
493. 300 agencies in which a sheet adds four caregivers and changes two at
     noon of the first day break no rule.
494. Deliberate breaks in a copy of the source: each is noticed, or gets a
     test seen failing against it.
495. The whole suite, ruff and the web tests pass.

## 5. Out of scope

- **A screen.** The other session's, agreed with the owner first.
- **Reading a live Google Sheet,** or any sheet fetched from an address.
- **Clients, their families and their visits from a sheet.** Caregivers
  only.
- **Removing anybody,** or marking someone as no longer working. A sheet
  lists who is missing; what to do about them is its own spec.
- **Changing a phone number.** A new number is a new person.
- **Making an applicant a caregiver.** The recruiter's shortlist and the
  roster stay apart until a spec joins them.
- **Excel files.** Text only; a spreadsheet exports it.
- **Undo.** The steps say what each person was before, which is enough to
  write the sheet that puts it back.
- **A model reading a sheet.**

## 6. Decisions, and what was turned down

Five choices are the owner's. Each has my recommendation first.

1. **Text first, no live Google Sheet (yours).** It needs no account and
   no key, and it can be tested whole. Turned down: a Google sign-in, which
   needs a Google Cloud project, a consent screen and a stored token before
   one row is read. The price: the owner pastes again when the sheet
   changes.
2. **Caregivers only (yours).** They are the roster, and they are what the
   shift monitor ranks. Turned down: clients and visits too, which is a
   second and third sheet, each with its own way to be wrong, and a visit
   read from a sheet would be the first thing outside the product that
   changes a shift.
3. **Good rows are saved and bad rows listed (yours).** One mistyped phone
   number should not stop seventy-nine people from being added, and the
   owner sees the plan before anything is saved. Turned down: one bad row
   saves nothing, which is the rulebook's rule. A rule is one value that
   other rules depend on; a row is one person that no other row depends on.
4. **Someone not in the sheet is left alone (yours).** A sheet pasted with
   a filter on, or the wrong tab, would otherwise take half the roster off
   the next wave. Turned down: treating the sheet as the whole truth.
5. **A person is their number, never their name (yours).** Two caregivers
   can share a name, and one can spell theirs three ways. Turned down:
   matching on a name when the number is new, which would quietly move one
   person's history to another. The price: a caregiver with a new number is
   a new person, and the old one is listed as not in the sheet.

Mine, and why:

6. **One transaction for each person, not one for the sheet.** A person's
   lock is their row, and the lock order has no rule for holding two
   people. The price is a save that can stop halfway; saving again finishes
   it, and each person's change is checked again under their own lock.
7. **A stale sheet is refused twice.** The fingerprint is checked before
   anything is saved; each person's row is checked again under their lock,
   because the first check cannot see a change made a moment later. This is
   "decided twice", as the offer limit and the owner's actions are.
8. **The second call carries the sheet again.** Nothing is stored between
   the two calls, so there is no table of waiting plans, no migration and
   nothing to clean up.
9. **A problem repeats nothing that was typed.** A row's problem may be an
   identity number in the wrong column; a sentence that quoted the cell
   would put it on a screen and in a log.
10. **An unknown gender or shift word is a problem, an unknown area is a
    note.** The first two decide who is offered a visit. An area only
    lowers a rank.
11. **The first digit of a phone number is not checked.** A real Indian
    mobile starts with six to nine; every number in this project is
    invented and starts with nought.

## 7. Amendments made while building

No migration was needed: nothing is stored between the two calls, and a
person's row already had every column.

| Where | What changed, and why |
|---|---|
| 3.1, headings | **A heading is matched whole, or by one of its parts** between slashes, brackets, a bar or a colon ("Mobile / WhatsApp"). A heading whose parts name two columns names neither. An identity word anywhere in a heading (whole, a part, or the word "ID" on its own) means the column is not read at all, even when another part names a known column ("Area / Card ID"). It errs toward not reading. |
| 3.1 | A tie between commas and semicolons in the first line goes to commas. |
| 3.2, the area | The spec kept "a six-digit pincode as it is". Built: a pincode in any script, with or without a space in it, or beside the name of a place; kept in Western digits. Two pincodes in one cell are not an area. The agency's areas are `settings["area_pincodes"]`, or the demo's when the settings name none, and only those it serves. |
| 3.2, what `read` returns | Two things the spec did not list. `numbers`: every number in the sheet, in a row that was read or not, so that a caregiver whose row has a problem is a problem to mend and is not listed as "not in the sheet". `refused`: each problem as (row, column), for the scorer. |
| 3.2, found by the test sheet (29 Dec 2026) | **Two rules of the reader were mended after the sheet was opened,** each with a failing test first, neither by adding a word to a list. A name or a skill that is nothing but a replaced identity number is no name and no skill (`_only_a_number`): before, the replacement's own words were kept as a skill. A country code in brackets is still one: the marks are taken out before the leading plus sign. Because of these two the published tables are no longer a blind reading, so the blind score is kept in the report word for word (`sheet_scoring.FIRST_READING`). |
| 3.3, the order | The spec said everything in a plan is in the order of the numbers. People to add and to change are. **Problems and notes are in the order of their rows,** the sheet's own problems first and then the roster's (a number that is not a caregiver's): an owner mends a sheet from the top. Both orders are fixed by the sheet, never by how rows sit in a table. |
| 3.3, the fingerprint | It holds the rows read, every caregiver, and **anybody else whose number is in the sheet**. Without the last, a family's number that stopped being theirs between the look and the save would turn a problem the owner was shown into a caregiver they never saw. |
| 3.4 | Saving is four functions: `look` (the plan), `agreed` (the plan again, refused if its fingerprint has moved), `save` (each person in their own transaction, then the sheet's step) and `apply` (the second call). |
| 3.4, a skipped person | `roster.person_skipped` says why in a sentence and in a word (`data.why`: `changed_since`, `number_taken`, `sandbox_full`), and names the sheet's row for an add. No step holds a phone number. |
| 3.4, a number taken since | Decided twice. The database's rule is on the characters of a number and the same ten digits can be stored another way, so an add first looks for the digits; a row not saved yet can be seen by no look, so the insert is `ON CONFLICT DO NOTHING` and the database has the last word. |
| 3.4, a new caregiver | Language is Hinglish when the sheet says none, the product's default for someone whose language is not known. What the sheet did not say is left out of their row and out of their step. |
| 3.5, the guard | A cell that starts with an apostrophe goes out with one more, so that taking one off always gives back what was stored. Coming in, only a guard is taken off: an apostrophe before a letter is what somebody typed. |
| 3.5, visits | "Confirmed visits" are every visit with a caregiver on it (booked, confirmed, arrived, done), with those words. The last day ends at the next midnight on the agency's clock. |
| 3.6 | A sheet that would pass a sandbox's limit is 429 at both calls, a stale fingerprint 409, a text or a fingerprint that is not one 422. **The limit is looked at a third time,** for each add, under the agency's row locked `FOR NO KEY UPDATE`: two sheets saved at once cannot see each other's plans. That person is skipped as `sandbox_full`. The limit is on adding: a sheet that adds nobody is never refused. A save is one owner action, however many people it saves; looking is none. |
| 3.7, check 491 | **"No heading or cell of it is in the source" became a frozen copy of the word lists.** A search of the source for every cell finds "F", "Day" and "Hindi", which were in the lists before the sheet existed. So the lists as they stood before the sheet was opened are kept beside it (`tests/data/roster_sheet_lists.json`, 21 lists, 305 words), and a test fails on any word added since that is a heading or a cell of the sheet. |
| 3.7, the score | 41 rows the key reads: 6 as the key, 19 with less, 7 wrongly read, 9 wrongly refused. The 23 rows that cannot be used: 22 refused, each for the key's reason, 1 wrongly read. All 4 repeats and all 6 empty rows right. **The area is lost in 25 of the 32 rows both read,** because the sheet's area heading joins two known words with a join word and the whole column is not read (the plan says so). Not fixed: a heading of the sheet is never the fix. Whether a heading may be split at a join word is the owner's decision, to be scored on a sheet written afterwards. |
| Rules after a run | **A rule that reads a caregiver now reads them as they were at its step** (`simulator.roster_changes`, `as_it_was`, `names_had`). An offer made in the morning to someone a sheet changed at noon was right when it was made. I4 judges an offer by its caregiver's gender and shift types at its `offer.sent` step; I14, I15 and I26 know every name a caregiver has had; I27 and I28 use the name at the message's step. With the rules as they were, 101 of 300 agencies with a sheet "broke" a rule (117 of 300 with care on), and the product was right in every one. |
| Rules after a run | **I41, new.** No two people of an agency have the same ten digits, however each is written; and the counts each save reports (added, changed, skipped), added up over every save, are the steps there are. |
| Checks 492 and 493 | A simulated owner saves a sheet at noon of the first day (`sim_sheet.py`), with the product's own `caregivers_csv`, `look` and `apply`. `run_simulation.py --sheet` prints and writes no file; `timelines.py run --sheet same` or `changes`; `timelines.py compare --but TYPE` leaves one step type out of both files and says how many it left out. |
| Check 492, made 29 Dec 2026 | 300 plain agencies, one worker: 97,129 events without the sheet and 97,429 with it; with the 300 `roster.sheet_saved` steps left out, no agency differs. Without leaving them out all 300 differ, so the comparison does see the step. |
| Check 493, made 29 Dec 2026 | 300 agencies, one worker: none broke a rule; 300 sheets saved, 1,200 caregivers added, 600 changed, none skipped; 108,011 events, and the same seeds a second time gave the same 108,011 event for event. With care and the simulated owner on, three workers: none of 300 broke a rule, 238,997 events. |
| Check 493, a limit | With several workers a wave can read the roster a moment before a save and write its `offer.sent` step a moment after it. I4 would then judge that offer by the new details and call a right offer wrong. Not seen in 300 agencies with three workers. The judgement is exact with one worker. |
| Check 494 | 173 breaks made in a copy of the source, 140 noticed, 33 not. One changes nothing a test can see (the rows kept are already in the sheet's order; the sort after them stays, with a comment). Each of the other 32 has a test in `tests/test_sheet_found.py`, seen failing against its break. On the last run 172 of the 173 are noticed, and the same 328 tests pass with no break before it and after it. None was a fault in the product. The one that mattered is the fingerprint's row above. |
