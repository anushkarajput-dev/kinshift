# Week 10, second part: the roster sheet

Read this with `docs/specs/015-the-roster-sheet.md` open. Its section 7 lists
what changed while building, each with its reason.

## 1. Where things stand

**Built 29 Dec 2026 from spec 015, which you approved that day as written.
It is committed on `main`; nothing is pushed or deployed.**

What exists now:

- `src/kinshift/sheet.py`: reading a sheet (`read`), what it would do to the
  roster (`plan`), saving it (`look`, `agreed`, `save`, `apply`) and the two
  sheets going out. The first two have no database in them.
- Four endpoints under `/api/roster`: look at a sheet, save it, the
  caregivers as a sheet, the visits between two dates as a sheet. There is
  no screen and no migration.
- Four new steps with their words in `web/src/lib/timeline.ts`:
  `roster.person_added`, `roster.person_changed`, `roster.person_skipped`,
  `roster.sheet_saved`.
- A messy test sheet of 74 rows and its key, written by a writer who never
  saw the code, before the code; `sheet_scoring.py`, `scripts/score_sheet.py`
  and `docs/results/roster-sheet.md`.
- A simulated owner who saves a sheet at noon of a run's first day
  (`sim_sheet.py`); `run_simulation.py --sheet`, `timelines.py run --sheet`
  and `timelines.py compare --but`.
- Rule I41 checked after every run, and six older rules (I4, I14, I15, I26,
  I27, I28) taught to read a caregiver as they were at the step they judge.
- 181 test functions in nine new files, 32 of them in
  `tests/test_sheet_found.py` for what the deliberate breaks got past.

What was checked, and what it showed:

| Check | Result |
|---|---|
| The writer's sheet, 41 rows a careful person reads | 6 read as the key says, 19 with a detail left empty, 7 wrongly read, 9 wrongly refused |
| The same sheet, 23 rows nobody should use | 22 refused, each for the key's own reason; 1 read |
| The same sheet, by detail, in the 32 rows both read | phone, gender, shift types and language right in all 32; the area left empty in 25; the name different in 4; the skills in 3 |
| The roster's own sheet saved again at noon, 300 plain agencies, one worker (check 492) | 97,129 events without the sheet (the number from before the sheet existed) and 97,429 with it; with the 300 save steps left out, 0 agencies differ |
| A sheet that changes two caregivers and adds four at noon, 300 agencies, one worker (check 493) | 0 broke a rule; 1,200 added, 600 changed, 0 skipped; the same seeds twice gave the same 108,011 events |
| The same with care and a simulated owner, three workers | 0 of 300 broke a rule; 238,997 events |
| The same 300 with the rules as they were before this week | 101 of 300 "broke" a rule (117 with care on). The product was right in each (section 5) |
| Deliberate breaks (check 494) | 173 made in a copy of the source, 140 noticed, 33 not. 32 have a test now, seen failing against its break; one changes nothing a test can see. On the last run 172 are noticed. None was a fault in the product |
| The whole suite (check 495) | 3,616 tests pass in one run of 35 minutes, made after the last change to the code or a test. `ruff check .` is clean; the web app's 626 unit tests pass |

Still open:

- **The area column of the writer's sheet is not read** (section 6, first
  item). Whether a heading may be split at a join word is yours to decide.
- **A screen** for the sheet is the other session's, agreed with you first.
- **Nothing is pushed.** A deploy, when you ask for one, would still be
  the rulebook's first; this spec adds no migration to it.
- The recruiter's recordings (check 209) are a day overdue.

## 2. What it does, in one page

Until today the only roster was the one `seed.py` invents. A real agency
keeps its caregivers in a spreadsheet, and that sheet is messy.

The owner pastes the sheet as text, the way a spreadsheet exports or copies
it. **The first call saves nothing.** It answers with a plan: who would be
added, who would change and how (old and new), how many are the same, who is
on the roster and not in the sheet, every row it could not read (each in a
sentence that names the row and the column and repeats nothing that was
typed), every column it did not read, and a fingerprint.

**The second call carries the sheet again and that fingerprint.** If the
roster or the sheet has moved since, nothing is saved and a sentence says to
look again. Otherwise each person is saved in a transaction of their own, and
the timeline gets one step for each person and one for the sheet.

Five things it never does:

- It never removes anybody. Someone missing from the sheet is listed.
- It never touches a visit, an offer, a timer or a message. A caregiver
  whose shift types change at noon keeps tonight's visit; the next wave
  reads the new details.
- It never rewrites a stored phone number. A person is their ten digits.
- It never keeps an identity number. A column headed as one is not read at
  all, and every other cell has seven digits in a row replaced before it is
  kept.
- It never asks a model.

## 3. Follow one sheet through the code

The owner pastes six lines: headings, four caregivers the agency has (one
with "Night" where the roster says both), one new person, and one row whose
gender cell says "ok".

1. `POST /api/roster/sheet` calls `sheet.look`, which opens one transaction
   for the agency, reads everyone the agency has (`sheet.roster`) and the
   agency's areas (`sheet.facts_from`), and hands both to two functions with
   no database in them.
2. `sheet.read(text, facts)` decides the separator from the first line,
   matches each heading against lists that were written before the test
   sheet was opened, and reads each row cell by cell. The phone is brought
   to ten digits (`ten_digits`). "ok" is not a word for female or male that
   any list has, so that row is a problem and is out; the other rows go on.
   It returns a `Read`: rows, problems, columns not read, and every number
   the sheet holds.
3. `sheet.plan(read, roster)` looks each row's number up among the agency's
   people. A number nobody has is to add. A caregiver's number with a
   detail that differs is to change, with old and new. `None` in a row
   means "the sheet does not say" and changes nothing. Then it hashes the
   rows and every person it looked at: the fingerprint.
4. The owner reads the plan and sends the same text with the fingerprint to
   `POST /api/roster/sheet/save`. That is one owner action, so the limits on
   strangers apply.
5. `sheet.agreed` makes the plan again from the text and the roster as it is
   now. A different fingerprint is `Stale`: 409, nothing saved.
6. `sheet.save` goes through the people in the order of their numbers, each
   in a transaction of its own. For a change it takes that person's lock
   (`lock_person`), reads their row again and compares it with what the
   plan saw; if it has moved, the person is skipped and listed. For an add
   it looks for the ten digits, inserts with `ON CONFLICT DO NOTHING`, and
   gives the new caregiver what a seeded one has: a chat row, reliability
   0.5 and no urgent offers.
7. One last transaction records `roster.sheet_saved` with the three counts
   and the fingerprint.

## 4. Decisions, and why

### 4.1 Look first, then save, with nothing stored between

The second call sends the sheet again. There is no table of waiting plans,
so there is no migration, nothing to expire and nothing to clean up. The
cost is 200,000 characters sent twice. The alternative, storing the plan
under an id, would have needed a table, a lifetime and a rule for whose plan
it is.

### 4.2 The fingerprint is the plan's inputs, not its outputs

It hashes the rows that were read and every person the plan looked at, as
they were. Two plans can look the same and still have been made from
different rosters; hashing what went in refuses those too. It includes
anybody who is not a caregiver and whose number is in the sheet: a deliberate
break showed why (section 5, item 5).

### 4.3 One transaction for each person

A person's lock is their own row, and the lock order (the person, then the
shift, then the case) has no rule for holding two people. A sheet of eighty
in one transaction would hold eighty locks and every reply from those eighty
would wait for it. So a save can stop halfway, and saving again finishes it:
the new plan holds only what still differs.

### 4.4 Stale is decided twice

The fingerprint is checked before anything is saved. It cannot see a change
made a moment later, so each person's row is read again under their own
lock. The same shape as the offer limit and the owner's actions.

### 4.5 A number taken since is decided twice too

The database's rule is on the characters of a number, and the same ten
digits can be stored another way. So an add looks for the digits first. A
row that another transaction has not saved yet can be seen by no look, so
the insert is `ON CONFLICT DO NOTHING` and the database has the last word.

### 4.6 A sandbox's limit is looked at three times

At the look, at the save's own look, and for each add under the agency's row
locked `FOR NO KEY UPDATE`. Two sheets saved at the same moment cannot see
each other's plans; the lock is what makes them count one after the other.
`FOR UPDATE` would make every insert of a step, an offer or a message wait
for it, because each of those rows points at the agency's row.

### 4.7 `None` means "the sheet does not say"

A sheet without a gender column must not blank anybody's gender. Every
detail a row may hold is either a value or `None`, and `None` changes
nothing. The same rule keeps a new caregiver's step short: it holds what the
sheet said and nothing else.

### 4.8 An unknown gender or shift word is a problem, an unknown area a note

Gender and shift types decide who is offered a visit, so a word no list has
is never guessed: the row is refused. An area only lowers a rank, so a place
the agency does not serve leaves the pincode empty with a note.

### 4.9 A row wrongly read is worse than a row wrongly refused

A refused row costs the owner a minute. A wrong gender sends offers to the
wrong people. The reader errs toward refusing, and the score sheet counts
the two apart so that the choice can be seen.

### 4.10 The test sheet was written before the code, by someone else

A writer who never saw the code wrote 74 rows and a key. It was opened only
after `read` and its lists existed. A copy of the lists as they stood at
that moment is kept beside the sheet, and a test fails on any word added
since that is a heading or a cell of it. That is the only way a score on
that sheet stays worth reading.

### 4.11 A rule after a run reads a person as they were

Before this week nothing changed a caregiver in the middle of a run, so
every rule read `people` at the end. A sheet at noon made that wrong: an
offer sent in the morning to a woman a sheet then marked as a man was right
when it was sent. The `roster.person_changed` step holds old and new, so a
rule can take the changes back from now to the step it judges
(`simulator.as_it_was`), the way `rulebook.rules_at` does for the rules.

### 4.12 Sheets going out are guarded

A name somebody typed as `=1+1` would be run by a spreadsheet. A cell that
starts with `=`, `+`, `-`, `@` or an apostrophe goes out with an apostrophe
before it, and coming in exactly one guard is taken off, so what comes back
is what was stored.

## 5. What went wrong

1. **A check I wrote in the spec could not be written.** Check 491 said no
   heading or cell of the test sheet may be in the source. The sheet has a
   cell that says "F" and one that says "Day". Those were in the lists
   before the sheet existed, as they must be. What the check is for is "no
   word was added because of the sheet", so that is what is tested now: the
   lists were frozen before the sheet was opened, and a word added since
   may not be one of its cells.
2. **The sheet found two faults in the reader, and I mended them.** An
   identity number typed into the skills column was replaced, and then the
   replacement's own words were kept as a skill. And "(+91) ..." was
   refused, because the plus sign was looked for before the bracket was
   taken out, which is not what the spec says. Both are rules, not words;
   each got a failing test first. But after them the published tables are
   no longer a blind reading, so the blind score is kept in the report
   beside them, word for word. The sheet has been seen now: it can still
   catch a regression, and it can no longer say how the reader does on a
   sheet it has not met.
3. **Old rules called the product wrong, 101 times in 300.** The first
   small run with a sheet that changes people broke I4: "an offer went to
   someone of the wrong gender". The offer was from the morning and the
   sheet from noon. Six rules read a caregiver "now" (I4, I14, I15, I26,
   I27, I28). Each has a test that failed first, and a second test on the
   other side: with the rename put before the message by hand, the rule
   must still speak. Last week's lesson was "a new state is taken to every
   old rule that lists states". This week's is its sibling: **a change to a
   person is taken to every old rule that reads a person.**
4. **Five of my own tests were wrong the first time they ran.** One fixture
   asserted that no rule at all was broken in the middle of a search, where
   I3 rightly says a visit is still open. One test read "exactly one rule
   speaks" where a message that names a caregiver to a family breaks I14
   and I15 together. Three were slips in the test's own SQL, imports and
   arguments. Each was found because the test was run before it was trusted.
5. **33 of 173 breaks got past 293 tests.** What they were:
   - *A cell written a way no test wrote it* (nine): an apostrophe before a
     letter, a raised two in a phone number (the break made it a crash), ten
     digits that begin with 91, two pincodes in one cell, a pincode with a
     space, a pincode in Devanagari, a shift cell that says only "shift", a
     row shorter than the headings, a heading that names two columns.
   - *Which one, and in what order* (seven): a tie between commas and
     semicolons, an identity word in a heading that also names a known
     column, problems of two kinds, notes for two rows, the sheet's
     problems against the roster's, a column past Z, and the roster asked
     for from inside another agency's fence.
   - *The edge of a limit or of a day* (five): a sheet of exactly 200,000
     characters, a visit at the midnight after the last day, a visit at two
     in the morning on the agency's clock, a fingerprint of sixty-five
     characters, the simulated sheet saved at the start and not at noon.
   - *A state the product cannot reach by itself* (three): a sandbox already
     over its limit, a row refused for its name whose number is still in
     the sheet, a number that stops being a family's between the look and
     the save. The last is the one that mattered: with it the save would
     have added a caregiver the owner had been shown as a problem.
   - *The rest* (eight): the strength of the lock on the agency's row, a
     step holding empty keys, the agency's own pincodes, the areas it
     serves, the scorer calling a row right where the key has nothing, I14
     and I15 with nobody renamed, the columns not read when the sheet has a
     problem.
   - *And one that nothing can notice:* the rows `read` keeps are already in
     the sheet's order, so the sort after them does nothing. It stays, with
     a comment.
6. **The harness caught one of my breaks before it ran.** Every break's old
   text must match exactly once. One matched twice: the sheet's 409 and the
   rules' 409 are the same line. Without the assertion that break would have
   been made in the wrong endpoint and "noticed" by a test of the rulebook.

## 6. Honest weaknesses

- **On the writer's sheet the area is lost for 25 of 32 rows.** Its area
  heading joins two words the reader knows with a join word, and a heading
  is matched whole or by a part between slashes or brackets. The plan says
  which column it did not read, and an empty area changes nothing about
  anybody, but an owner with that sheet gets no areas until they rename one
  heading. I did not split headings at join words: that would be tuning the
  reader on the sheet that scores it.
- **Nine of 41 readable rows are refused,** mostly a shift said as hours or
  a language said as two. That is the side it is meant to err on, and it is
  still nine sentences for the owner to act on.
- **Seven rows are wrongly read,** none in a detail that decides an offer:
  four names kept with a stray character or the office's remark, three
  skills not split at a line break, a plus sign or a semicolon. One row
  nobody should use was used: a cell a spreadsheet had filled with its own
  error was read as a name.
- **It is one sheet by one writer.** The score says how the reader does on
  that sheet. It is not a rate for sheets.
- **No simulated save has ever skipped anybody.** 300 sheets, 0 skipped. A
  count that has only ever been nought is a path no run has taken: the three
  ways to be skipped rest on tests that put the state in place by hand and
  through the lock.
- **With several workers one rule's judgement is not exact.** A wave can
  read the roster just before a save and write its `offer.sent` step just
  after. I4 would judge that offer by the new details. Not seen in 300
  agencies with three workers.
- **A save can stop halfway,** by design. The timeline then has people's
  steps and no step for the sheet until it is saved again.
- **Nobody is ever removed and no number ever changes.** A caregiver with a
  new number is a new person, and the old one is listed as not in the sheet
  for ever.
- **Text only.** No Excel file, no live Google Sheet, no clients or visits
  from a sheet.
- **No screen,** so no owner of a real agency could use this yet.

## 7. Interview questions

1. You must let a user import a file that changes many rows. Why two calls,
   and how does the second know it is saving what the first showed? What
   would you hash? (The inputs: the rows read and every row looked at.)
2. Why not save an import of five hundred people in one transaction? What
   do you give up, and how do you make the half-done state harmless?
3. Two imports run at the same moment against a limit of sixty. Each checked
   the limit and each was under it. Where does the check have to be made,
   and which lock, and why not `FOR UPDATE`?
4. A unique index on a phone column did not stop the same number being
   stored twice. How? (It is on the characters. `+91 00412 00001` and
   `0041200001` are different strings.)
5. Your reader scores 6 of 41 "as the key says" on a test set, and one
   renamed heading would make it 31. Do you rename it? What is the set for
   after you have looked at it?
6. A check that runs after a simulation says an offer went to the wrong
   person. The offer was right when it was made. How do you make the check
   judge the past? (Keep old and new on the step that changed it, and take
   the changes back to the step being judged.)
7. A cell in a file you export starts with `=`. What can go wrong, and what
   do you do about the cells that already start with your guard?
8. Which is worse for this product, a row wrongly read or a row wrongly
   refused, and where in the code can you see that choice?
9. A deliberate break is noticed by no test. Give three different things
   that can mean.

## 8. Try it yourself

1. Start the app, make a sandbox, and take the roster out:
   `curl -c cookies.txt -X POST localhost:8765/api/sandbox`, then
   `curl -b cookies.txt localhost:8765/api/roster/caregivers.csv`.
2. Change one caregiver's shift in that text, add a row with a number
   nobody has, and send it to `POST /api/roster/sheet` as `{"text": ...}`.
   Read the plan. Send it again to `/api/roster/sheet/save` with the
   fingerprint, then once more: what does the second save record?
3. Run `uv run python scripts/score_sheet.py` and read
   `docs/results/roster-sheet.md` from the bottom up: first what was not
   changed and why, then the tables.
4. Read `sheet._column_of`. Write down what it returns for "Mobile /
   WhatsApp", for "Gender / Shift" and for "Area / Card ID", then find the
   three tests that say so.
5. In `tests/test_sheet_found.py`, read
   `test_the_fingerprint_changes_when_a_number_stops_being_somebody_elses`.
   Take the last two lines out of `looked_at` in `sheet.plan`, run the test,
   read the failure, and put them back.
6. In `sheet._add`, change `FOR NO KEY UPDATE` to `FOR UPDATE` and run
   `uv run pytest tests/test_sheet_found.py -k points_at_its_row`. What was
   the save waiting for?
7. Against a private database with the app stopped, run
   `uv run python scripts/run_simulation.py --sheet --runs 20`. Which of
   its counts could be nought without anything being wrong?

## 9. What comes next

- **Week 11:** the numbers (10,000 cancellations with duplicate and late
  messages, time to reply, cost per refilled shift, an API for a results
  page), then the Telegram bot.
- **The recordings,** one a day: the recruiter's two sets (check 209) first.
- **A screen for the sheet** joins the three already with the other session.
- **Nothing since the rulebook is deployed,** and this spec is not pushed.
  A deploy would run migrations 0014 and 0015 on the live database for the
  first time; checks 393 and 453 are made after it.
