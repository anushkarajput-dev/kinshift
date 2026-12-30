# 016: The numbers

Status: **approved by the owner on 30 Dec 2026, as written, with the six choices in section 6 as recommended.**

The product plan has a table called "How success is measured": twelve
targets, each with how it would be measured. Its line for week 11 is one
sentence: "Every target in the measures table has a real number beside it."

Some of those numbers exist and are scattered over six files in
`docs/results/`. Some were measured once and written into a debrief. Three
cannot be measured at all with what the product keeps today. This spec puts
all twelve in one place, measures the three that are missing, and gives the
results page one endpoint to read. It builds no page.

Where each target stands on 30 Dec 2026:

| # | Measure | Target | Today |
|---|---|---|---|
| 1 | Time for a stranger to see a shift filled | under 60 s | 9.7 s, timed on the live site in week 4, in a debrief |
| 2 | Shifts filled, of those someone would have said yes to | 98% | 96.3% of 8,352, in `simulation.md` (24 Dec) |
| 3 | Two caregivers confirmed for one shift | 0, with duplicate and late messages | 0 of 2,000 agencies; duplicates are counted, late replies are not |
| 4 | Messages understood correctly | 92% of 500 | six sets, 289 messages or turns in all, each scored in its own file |
| 5 | Enquiries where every detail is captured | 95% | in `front-desk.md` and `front-desk-readers.md` |
| 6 | Emergencies passed to a person | 100% | in `front-desk-readers.md` |
| 7 | Medical advice given | 0 | rule I26 after every run, and the draft check |
| 8 | Problems in a check-in that reach the owner | 100% | 24 of 24, in `coordinator-readers.md` |
| 9 | Time to reply | 95% within 15 s | **never measured** |
| 10 | Recruiter's marks that match a person's | kappa 0.6 or more | 0.55 for keywords against the key; no person has marked yet |
| 11 | Model cost per refilled shift | under ₹2 | **never measured** |
| 12 | Automated tests | 600 or more | 3,616, counted by hand in a debrief |

Reading the code for this spec found five things the design has to respect:

- **Late replies are injected and never counted.** With faults on, one
  simulated reply in five is delivered twice and one in ten arrives six
  times later than that person's usual (`sim.py`). The report counts the
  duplicates (15,917 in the published run). It says nothing about the late
  ones, so "with late messages injected" cannot be shown from it.
- **No real time is kept for a reply.** A message's `sent_at` is the
  agency's clock, which runs sixty times fast in a sandbox and can be held
  back after a stop (spec 012). And nothing says which message a reply
  answers: a chat holds offers, reminders and answers in one line.
- **A model call's row is deleted with its sandbox.** `model_calls` is
  fenced by agency and goes when the sandbox's time is over, so the live
  site has no history to divide. A simulated message costs no call at all
  (it carries what it means), so the big run has no bill either. The
  recordings keep what a model answered and not how many tokens it took,
  and no price is written anywhere.
- **The sets are not what the plan promised.** It promised 500 messages
  written by volunteers and labelled by two people. There are 289 messages
  or turns in six sets, written by writers who never saw the code, with one
  key each.
- **The account of uncovered shifts is old.** `uncovered-shifts.md` is a
  sample of 300 agencies from 19 Dec, made before the agent asked anyone a
  second time and before "fillable" was counted on the last search.

## 1. What it does

One command gathers the twelve measures into one file, with the target, the
number, whether the target is met, how the number was made, the command
that makes it again, and what it does not show. A target that is not met
says so.

Three things are measured for the first time: how long a person waits for a
reply, in real seconds; what a refilled shift costs in model calls, at the
provider's list price; and what happens to a reply that arrives late.

The API gains one public endpoint that returns the file's measures and the
live reply times. The results page reads it and words nothing itself.

## 2. Rules it must never break

Rules R1 to R108 still apply. In addition:

- R109. Every number comes with the command that makes it again. A number
  from a long run also carries its date, its seeds and how long it took.
- R110. A target that is not met is published as not met. Nothing in this
  spec changes what the product decides in order to move a number.
- R111. A measure that was not made the way the plan promised says so in
  one sentence: what was promised, and what was done instead.
- R112. Measuring changes no decision. With the new stamps in place the
  300 plain and 300 care timelines are the same event for event as before.
- R113. A reply's time is real time and is the database's own (`now()`),
  never the agency's clock and never the app machine's clock.
- R114. A reply is tied to the message it answers by an id, never by being
  the next message in the chat.
- R115. The table of reply times holds no text and no id of a person, a
  chat, a message or an agency. It outlives the sandboxes it was made in.
- R116. A price is a lookup with its source and the day it was read. Cost
  is counted at the list price, also while the key is on a free plan.
- R117. The endpoint returns sentences and finished numbers. A page words
  no verdict, rounds nothing and formats no amount.
- R118. The published file is checked against the code by a test, for every
  number that code can make again in seconds.

## 3. Behaviour

### 3.1 The twelve measures (`results.py`, no database)

`results.MEASURES` is the plan's table as a value: for each measure its
key, its name, the plan's target in the plan's words, and how the plan said
it would be measured. `results.gather` takes what the runs and the scoring
functions produced and returns, for each measure:

- the number, as a number and as a sentence;
- a verdict, one of three: **met**, **not met**, or **not measured as
  promised** (R111), with the sentence that says why;
- how it was made, the command, and its caveats, each a sentence.

Where each number comes from:

| # | From |
|---|---|
| 1 | The browser test of the landing page, run against the live address. Its seconds are written into the file by hand with the date, because a browser cannot be run from a script here |
| 2, 3 | The 2,000 agencies (section 3.2) |
| 4 | Each reading set, scored by the functions that already score it (section 3.5) |
| 5, 6 | `desk_scoring` on the front desk's two sets, and the 300 simulated agencies with twelve families each |
| 7 | Rule I26 over the coordinator's 300 agencies, and the draft check's seventh rule on the recorded notes |
| 8 | `care_scoring` on the report set |
| 9 | The table of reply times (section 3.3) |
| 10 | `mark_scoring`: kappa against the key for keywords and for each recorded model, and against the owner's sheet once it is filled in |
| 11 | Section 3.4 |
| 12 | `pytest --collect-only` and the web app's test count, taken by the command |

A measure with more than one number (keywords and a model, or one number a
set) gives each as a part with its own label. No two sets are added into
one percentage: they ask different questions.

### 3.2 The large run

`run_simulation.py --runs 2000` is run again on today's code. The published
run is from 24 Dec and the shift monitor has since gained the rulebook, the
limit on offers and a family's approval (off in this run).

It gains four counts, all read from the timeline after the run, none of
them changing a run:

- late replies injected;
- of those, a yes that arrived after its visit had gone to someone else,
  and what that caregiver was told;
- a yes that arrived after its search had ended with nobody;
- a late no, or a late "yes, but".

"Two caregivers confirmed for one shift" is rule I1, checked on every one
of the 2,000. The row gives the three numbers beside it: visits that needed
cover, duplicates ignored, late replies that changed nothing.

"In the time limit" is the search's own time. A search lasts as long as the
agency's rules give it, so a visit that ended with a caregiver was covered
inside its limit. The row says this in a sentence and adds no second
definition.

The run also writes its numbers as numbers (`docs/results/simulation.json`,
beside the file people read), so `results.gather` reads no sentence.

**Every miss is explained.** `scripts/explain_misses.py` is brought up to
today's meaning of "fillable" and is run on all 2,000 agencies, not a
sample. Each visit that someone would have said yes to and that ended
without a caregiver goes in exactly one row:

1. the willing caregiver was asked and their yes came after the search
   ended, and the reply was one the simulator made late on purpose;
2. the same, and the reply was not late: the search was shorter than that
   person's usual time to answer;
3. the willing caregiver was never asked, with the reason the ranking
   gives (a clash, the limit on offers, quiet hours, not in a wave before
   the search ended);
4. anything else, listed by seed and visit so that it can be looked at.

The rows add up to the misses. The file keeps the account of 19 Dec below
the new one, as `simulation.md` keeps its earlier runs.

### 3.3 Time to reply

Two things are added to a message, and one table.

**Which message caused this one.** `messages.answers` is the id of the
incoming message that was being read when this one was queued. The five
places that save a turn (`shift_monitor`, `front_desk`, `recruiter`,
`coordinator`, `care_family`) each say, at the top of the transaction,
which message they are answering (`gateway.answering(conn, message_id)`:
the newest message of the batch). That sets a value for the transaction
only, the way `db.transaction` sets the agency, and the column's default
reads it. So every message queued in that transaction carries the id, to
whoever it goes, and no call of `queue_reply` changes. Outside such a
transaction the column is empty: an offer, a reminder and a timer's message
answer nothing.

**When it really went.** `messages.went_at` is set by the send job to the
database's `now()`, beside `sent_at`, which stays the agency's time.

**One row a reply.** When the send job sends a message whose `answers`
names a message in the same chat, and no earlier message with that
`answers` has gone in that chat, it writes one row to `reply_times` in the
same transaction: the real milliseconds from when the incoming message was
saved to now, who the person is (caregiver, family, enquirer, applicant),
the channel (typed on the web, or simulated), whether the reply was worded
by a model, and whether the app had a reading model set. Nothing else
(R115).

Not counted, each for its reason:

- a chat the owner has taken over, and the owner's own words: a person
  answered, not the product;
- a message that is given no reply (a thank-you; the earlier messages of a
  batch, which are answered together with its newest);
- an agency whose clock is set by hand. A test or a simulation moves such a
  clock, and real time there means nothing.

A message that waited through a stop of the app is counted with its whole
wait. The person did wait.

`reply_times` is a system table like `jobs`: no agency, no policy. Migration
0016 adds it and the two columns, and only adds.

The measure is the share of replies that went within 15 seconds, with the
median and the 95th percentile, over the last 30 days, for typed messages
and for simulated ones apart. Under 100 replies it says how many there are
and gives no percentage.

### 3.4 Cost per refilled shift

Three numbers are multiplied, and each is shown.

- **Calls for one refilled shift.** In the 2,000 agencies, every batch of a
  caregiver's replies about a visit that needed cover is one reading. The
  count is all such readings, also for searches that found nobody, divided
  by the visits that ended with a caregiver. The shift monitor sends fixed
  sentences only, so there are no wording calls.
- **Tokens for one call.** A recording keeps, from now on, the tokens in
  and out of each call beside its answer. The caregivers' 42 replies are
  recorded with the reading model (checks 130 and 131 have waited for this
  day), and the mean of those 42 is the number.
- **The price.** `llm.PRICES` holds, for each model the project uses, the
  provider's list price for a million tokens in and out, the address it
  was read from and the day; and one rate from dollars to rupees with its
  own source and day. A model with no line has no cost, and the measure
  says "not measured", never nought.

The sentence beside the number says that it is an estimate made of three
measured parts, that the key is on a free plan and no money was paid, and
that a real caregiver may write more than a simulated one.

### 3.5 Messages understood

No new set is made by this spec. The row is "not measured as promised" and
says: 500 messages by volunteers, each labelled by two people, were
promised; what exists is these sets, written by writers who never saw the
code, each with one key.

Its parts are the sets, each with how many messages it has and how they
were read by keywords and by each recorded model: the caregivers' replies
(42), the families' enquiries (61), the hostile messages (42), the report
answers (48), the clients' families (36) and the applicants' facts (60).
The first is the nearest to what the plan meant and is given first.

### 3.6 The file and the endpoint

`uv run python scripts/the_numbers.py` gathers and writes two files:
`docs/results/numbers.md` for a reader, and `src/kinshift/numbers.json`,
which goes into the image, because the image holds no `docs/` and no test
data. A test makes the gathering again and fails if either file differs,
for every number that needs no run (R118).

`GET /api/results` needs no sandbox. It returns the day the file was made,
the twelve measures as the file has them, and measure 9 made now from
`reply_times`. It is one small query, and the answer is kept for a minute,
so a stranger cannot make it work hard.

### 3.7 The page

The results page is the other session's, agreed with the owner there. Its
brief is written when this spec is built: what the endpoint returns, the
three verdicts as states to design, and what the page must not do (round,
colour a verdict the API did not give, hide a caveat).

## 4. Acceptance checks

Each is a test, seen failing before the code that passes it, unless it
says it is a run.

The measures, with no database:

496. `results.MEASURES` has the plan's twelve, in the plan's order, each
     with its target in the plan's words.
497. A number at or past its target is "met"; one short of it is "not
     met"; a measure made another way than promised is "not measured as
     promised" whatever its number, and its sentence names both ways.
498. A measure with no number yet says so and has no verdict of "met".
499. Two sets are never added into one percentage: a measure with parts
     has no number of its own.
500. `numbers.md` and `numbers.json` are what `scripts/the_numbers.py` writes
     today. Changing a set, a scoring function or a sentence without
     running it fails this test.

The large run:

501. A late reply is counted once, as exactly one of: confirmed, told the
     visit is filled, arrived after the search ended, a no, a "yes, but".
     A by-hand agency for each, where it is the only late reply.
502. A late yes for a visit already given to someone else confirms nobody
     and is told once that the visit is filled.
503. The counts read the timeline only: the same seeds with and without
     the counting give the same timelines.
504. `explain_misses` puts every miss in exactly one row and the rows add
     up to the misses. A by-hand agency for each of the four rows.
505. (A run.) 2,000 agencies on today's code: no rule broken, at least
     10,000 visits that needed cover, and the files written.

Time to reply:

506. A reply carries the id of the newest message of the batch it answers,
     for each of the five agents. A second agency's message is never named.
507. A message queued by a timer, an offer and a reminder carry no id.
508. A message to somebody else, queued while a caregiver's yes is being
     saved (the family told, the others told the visit is filled), carries
     that yes's id and is no reply: no row is written for it.
509. The send job writes one row for the first reply to a message and none
     for a second reply to the same message. Tested by putting two replies
     in place by hand and by sending the same job twice.
510. No row for a held chat, for the owner's own words, or for an agency
     whose clock is set by hand. Each with a case where it is the only
     reason.
511. The row's time is the database's `now()` less the message's own
     `created_at`: with the agency's clock moved a day on, the row still
     says milliseconds.
512. `reply_times` has no column that holds text or an id, and a search of
     it for a person's, a chat's, a message's or an agency's id finds
     nothing. The test names migration 0016.
513. A sandbox that is deleted leaves its rows in `reply_times`.
514. With 99 rows the measure gives a count and no percentage; with 100,
     of which 95 are within 15 seconds, it says 95% and "met"; with 94 it
     says "not met".
515. (A run.) The 300 plain and 300 care timelines are the same event for
     event as before migration 0016, quiet and beside `VACUUM`, with one
     worker.

Cost:

516. A new recording keeps tokens in and out for each call. A recording
     made before today, with none, still replays.
517. A model with no price gives "not measured", never nought.
518. The number is calls for one refilled shift, times mean tokens, times
     the price, and each of the three is in the answer. A by-hand run
     where the answer can be worked out on paper.
519. Readings for a search that found nobody are counted in the bill and
     not in the shifts.
520. (A recording day.) One live call first, then the caregivers' 42
     replies with the reading model, tokens kept. Checks 130 and 131 are
     made the same day.

The endpoint:

521. `GET /api/results` answers with no sandbox, returns the twelve in
     order, and every verdict and caveat is a sentence from the API.
522. Asked 50 times in a minute it asks the database once.
523. The answer holds no amount the page would have to format: every
     number comes with the words it is shown in.
524. The web app's list of step types and the backend's still agree (no
     new step is added by this spec; the test says so).

The whole:

525. Deliberate breaks in a copy of the source: each is noticed, or gets a
     test seen failing against it.
526. The whole suite, ruff and the web tests pass.

## 5. Out of scope

- The results page itself, and any other screen.
- Telegram. It is the second half of week 11 and gets spec 017.
- A new set of messages, volunteers, or a second labeller.
- Any change to what the product decides. If a number is short of its
  target, the debrief says what would move it, and that is a later spec.
- A deploy. On the live site the reply times start on the day migration
  0016 runs there, which is the day the owner asks for a deploy. Until
  then measure 9 has laptop sandboxes only, and says so.
- Cleaning old rows out of `reply_times`. A row is five small columns.

## 6. Decisions, and what was turned down

Six choices are the owner's. Each has my recommendation first.

1. **A target that is not met is published as not met, and nothing is
   tuned in this spec (yours).** Measure 2 stands at 96.3% against 98%,
   and keyword matching's kappa at 0.55 against 0.6. The plan itself calls
   its targets proposals. Turned down: mending the search first and
   publishing afterwards, which turns a measurement into a hunt for a
   number, and the misses are not yet explained on today's code.
2. **Reply times are kept for every sandbox, in a table with no text and
   no ids (yours).** The plan says "timed on every sandbox message", and a
   sandbox is gone in an hour, so the times have to live somewhere else.
   Turned down: timing a scripted run on the laptop only, which measures
   one quiet machine and not the site people use.
3. **No 500-message set now; the row says what the sets are (yours).** A
   blind set of 500 with two labellers is a week of your evenings as the
   second labeller, and check 208's sheet of 160 blanks is still open.
   Turned down: adding the sets into one percentage and calling it the
   promised number.
4. **Cost is three measured parts multiplied, at the list price (yours).**
   It needs one recording day of 42 calls. Turned down: a live run of some
   hundreds of refills with a model reading, which is days of the free
   plan's allowance for a number the multiplication gives; and dividing a
   real bill, which is nought on a free plan.
5. **The endpoint is public and needs no sandbox (yours).** A results page
   is the thing a stranger reads first. It returns published numbers and
   five-column rows that name nobody.
6. **The 2,000 are run again and the published file replaced, with the
   run of 24 Dec kept under "Earlier runs" (yours).** The code has changed
   since, and the late-reply counts do not exist for the old run.

Decided while writing, and why:

- **The id is set by the transaction, not passed by every caller.** About
  ten places call `queue_reply`, through functions that know nothing of the
  batch. Passing an id through all of them changes the signature of every
  decision for the sake of a stopwatch. The agency is already set this
  way, once a transaction.
- **Not "the next message in the chat".** A family that says thank you is
  answered by nobody, and the offer that reaches them two hours later
  would be timed as a reply of two hours.
- **Not two times added up.** Timing "read" and "sent" apart needs no id,
  but then only a bound can be given: if 97.5% are read within a and 97.5%
  are sent within b, at least 95% take under a + b. True, and weaker than
  the number the plan asked for.
- **One row for the first reply.** A turn may send two messages (an answer
  and a question). The person stopped waiting at the first.
- **Verdicts are three, not two.** "Met" beside a number made another way
  than promised would be the page's first dishonest line.

## 7. Amendments made while building

| # | What changed | Why |
|---|---|---|
| 1 | Check 507 is narrower: the first wave's offers carry the id of the cancellation that started the search. Only an offer from a later wave (a timer's) and a reminder carry none | The first wave is queued in the transaction that saves the cancellation, and that is what "queued while answering" means. No row is written for them: they go to other people's chats (check 508) |
| 2 | The coordinator says what it is answering after the shift monitor's part of a batch, not at the top | One chat, the shift first: the shift monitor's part has already said it, with the same id |
| 3 | The database refuses `answers` on an incoming message (`messages_only_ours_answer`), and `gateway.receive` writes it empty | A message received inside an answering transaction would otherwise take the default and "answer" another message |
| 4 | The script is `scripts/the_numbers.py` | A script called `numbers.py` hides Python's own `numbers` module from everything it imports, and the database driver then fails to load |
| 5 | There are four verdicts. The fourth is "Not measured yet" | Check 498 already said a measure with no number must say so; it needed a name the page can show |
| 6 | A late reply is one of six things, not five: the sixth is "anything else" and must stay nought in a run with no family asked to approve. "Told the visit is filled" is counted as "the offer had been withdrawn", which is also what a clash does | An offer can be `kept` or `in_line` since spec 014, and a count that has no row for the unexpected hides it |
| 7 | A miss goes in row 1 only if that is its whole story: every willing caregiver was asked and each one's yes was late on purpose. Row 3 does not give the ranking's reason; the script prints how many waves the last search sent and why the owner was told | "The simulator did it" is the row that excuses the product, so it is the hardest to get into. The ranking's reason for somebody it left out is not on the timeline, and adding a step for it is a change to every run (R112) |
| 8 | Each of the three runs that feed a measure writes its numbers beside its report (`simulation.json`, `front-desk.json`, `coordinator.json`), and `docs/results/by-hand.json` holds the walkthrough's seconds and the test counts | Measures 5 and 7 read the other two runs; one way of handing numbers on is simpler than two |
| 9 | Readings are counted from the timeline: a `conversation.read` step whose messages include a reply to an offer | The step already exists and is one per batch, so nothing new is recorded |
| 10 | The caregivers' recording is kept like every other recording (`replies-reader--<model>.json`, under the instructions and what was shown) | It was the one recording keyed on what was shown alone, so a change of instructions would have replayed old answers. No such file had been made yet |
| 11 | Measure 1 was timed through the app's own browser pane by the builder, not by the browser test | The installed Chrome still quits after 30 seconds (see CLAUDE.md). The caveat says who drove it |
| 12 | Measure 7's verdict is rule I26 over the coordinator's run, with the hostile set's medical questions and the note drafts as parts | "Advice given" is about what we send; whether a medical question is recognised is a different question, and the row says so |
| 13 | Check 520 was not made on 30 Dec: the day's allowance on the reading model went to the recruiter's recording (check 209, 61 calls). Measure 11 says "not measured yet" until it is | One recording a day. A number made of two measured parts and a guess is not the number |
| 14 | Provider pages disagreed about the price. The prices in `llm.PRICES` are the ones on each model's own page on 30 Dec 2026; a lower pair appears on an older page | R116: a price is a lookup with its source and day. The higher pair is the one a bill would use today |
| 16 | A late yes whose offer is now `cancelled` is counted as "confirmed" | Found by the 2,000 agencies: twelve late yeses were "anything else". Each had confirmed its caregiver, who later lost the visit by not confirming or not arriving, and that cancels an accepted offer. The test came first. The run was made again |
| 17 | Two breaks nothing can notice: the answering setting made the connection's instead of the transaction's (the driver resets a connection's settings when it goes back to the pool), and the minute's cache compared with "more than" instead of "at least" (the one instant of exactly sixty seconds) | Both stay as written; the first is still the right thing to say to the database |
| 15 | Not every test was seen failing for its own reason: the reply-time tests failed first as one missing module, and the endpoint's tests were written with the endpoint | Said plainly because the project's rule is test first. The deliberate breaks (check 525) are what shows whether those tests can fail |
