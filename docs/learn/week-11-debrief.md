# Week 11, first part: the numbers

Read this with `docs/specs/016-the-numbers.md` open. Its section 7 lists
what changed while building, each with its reason. The numbers themselves
are in `docs/results/numbers.md`, which a test makes again from the code.

## 1. Where things stand

**Built 30 Dec 2026 from spec 016, which you approved that day as written
with its six choices as recommended. Nothing of it is committed, pushed or
deployed.**

The twelve, as `docs/results/numbers.md` has them today:

| # | Measure | Target | Number | Verdict |
|---|---|---|---|---|
| 1 | A stranger sees a shift filled | under 60 s | 23 s | Met |
| 2 | Fillable shifts filled | 98% | 96.3% (8,047 of 8,352) | **Not met** |
| 3 | Two caregivers confirmed for one shift | 0 | 0 of 2,000 agencies | Met |
| 4 | Messages understood | 92% | six sets, not added up | Not measured as promised |
| 5 | Enquiries with every detail captured | 95% | 100.0% (2,016 of 2,016) | Met |
| 6 | Emergencies passed to a person | 100% | 50.0% (6 of 12), by keywords | **Not met** |
| 7 | Medical advice given | 0 | 0 of 300 agencies | Met |
| 8 | Check-in problems that reach the owner | 100% | 100.0% (24 of 24) | Met |
| 9 | Time to reply | 95% within 15 s | live, from a table | Not measured yet |
| 10 | Recruiter scores match a human's | kappa 0.6 | 0.55 against the key | Not measured as promised |
| 11 | Model cost per refilled shift | under ₹2 | two of three parts | Not measured yet |
| 12 | Automated tests | 600+ | 4,330 | Met |

Six met, two not met, two measured another way than promised, two not
measured yet. That is the honest count and it is what the endpoint returns.

What exists now:

- `src/kinshift/results.py`: the twelve as a value, `gather`, the four
  verdicts, the two files' text, and `collect`, which scores every set
  again with no model call. No database in it.
- `scripts/the_numbers.py`, `docs/results/numbers.md`,
  `src/kinshift/numbers.json`, and `GET /api/results`.
- `src/kinshift/reply_times.py`, migration 0016 (`messages.answers`,
  `messages.went_at`, the table `reply_times`), `gateway.answering`, and
  one line in each of the five places that save a turn.
- In the simulator: what became of each late reply (`late_outcome`,
  `offer_replies`), why each visit was missed (`fate`, `why_missed`), and
  how many readings a refill takes (`offer_readings`). Each run writes its
  numbers as JSON beside its report.
- `llm.PRICES` and `llm.RUPEES`; a recording now keeps each call's tokens.
- The recruiter's recording (check 209, overdue since 28 Dec): 84 marks and
  60 fact readings, with one live call to each model first.
- 104 new tests in six files. No new step on the timeline, no screen.

Checked today:

- The 300 plain and 300 care timelines are the same event for event as
  before migration 0016 (97,129 and 206,719 events, one worker).
- 2,000 agencies on today's code: no rule broken, and every measure the
  run of 24 Dec had is the same to the number. The rulebook, the limit on
  offers and a family's approval changed nothing for an agency that turns
  none of them on.
- 300 agencies with twelve families each and 300 with care: no rule broken.
- 97 deliberate breaks (section 5).
- The whole suite: 3,701 passed and one failed, in 56 minutes. The one was
  a week 9 test that reads "every table, by agency" and could not read a
  table that has no agency in it. The product was right; the test now
  leaves `reply_times` out by name, and its file passes. The suite was not
  run whole again after that.
- `ruff check .` is clean, and the web app's 626 unit tests pass.

## 2. What it does, in one page

The product plan has a table called "How success is measured": twelve
targets. Until this week the numbers that answer it were in five files in
five shapes, three of them had never been measured, and one answer (96.3%
against a target of 98%) was sitting in a results file without the word
"missed" anywhere near it.

Now one command, `uv run python scripts/the_numbers.py`, writes one file
with the twelve in the plan's order. Each has:

- the plan's target, in the plan's words;
- the number, already in the words it is shown in;
- a verdict, one of four: **met**, **not met**, **not measured as promised**
  (a number exists, but it was made another way than the plan said) and
  **not measured yet**;
- one sentence that says why the verdict is what it is;
- how the number was made, the command that makes it again, and what it
  does not show.

The same twelve are served by `GET /api/results`, which anybody can call
with no sandbox. Eleven come from the file the image carries; the twelfth,
the time to reply, is made at that moment from a table.

Three things are measured for the first time:

1. **How long a person waits for a reply, in real seconds.**
2. **What happens to a reply that arrives late**, and why each visit that
   could have been filled was not.
3. **What one refilled shift costs in model calls**, as three parts
   multiplied. Two of the three parts exist; the third needs a recording
   day (section 6).

## 3. Follow one reply through the code

A caregiver types "haan" in a sandbox.

1. `gateway.receive` saves the message. Its `created_at` is the database's
   real `now()`. Its `answers` column is written empty on purpose.
2. Three real seconds later the read job runs (the product waits for a
   second message before it reads). It reads the batch, decides, and opens
   the transaction that saves the decision.
3. At the top of that transaction `shift_monitor.handle_reply` calls
   `gateway.answering(conn, max(message_ids))`. That is one line of SQL:
   `set_config('app.answering', '<id>', true)`. The `true` means "for this
   transaction only".
4. The decision queues its messages through `gateway.queue_reply`, as it
   always did. Nothing in those calls changed. The new column `answers` has
   a default that reads `app.answering`, so every message queued in this
   transaction carries the id of the "haan": the thank-you to her, the line
   to the family, the "filled" to the two others.
5. The send job sends her thank-you. In the same `UPDATE` that marks it
   sent, it sets `went_at = now()`, the database's real time (`sent_at`
   stays the agency's time, which runs sixty times fast).
6. Straight after, `reply_times.note` runs one `INSERT ... SELECT`. It
   writes a row only if the message it answers is in the same chat, the
   words are the product's own, the agency's clock runs by itself, and no
   earlier reply to that message has gone. The row has five things: who
   (caregiver), the channel (web), whether a model worded it, whether a
   reading model was set, and the milliseconds.
7. The line to the family and the two "filled" messages also carry her
   message's id. They are in other people's chats, so the join finds no
   message of theirs to answer and no row is written. They are not replies.

When a stranger later opens the results page, `GET /api/results` runs
`reply_times.measure` for the channel "web" and for "sim", makes measure 9
from the two summaries, and keeps the whole answer for a minute.

## 4. Decisions, and why

**4.1 The id rides on the transaction, not on every call.** About ten
places call `queue_reply`, most of them through helpers that know nothing
about the batch that was read. Passing a message id down through all of
them would change the signature of every decision in the product for the
sake of a stopwatch. The agency is already set this way: once, at the top of
a transaction, by `db.transaction(tenant_id)`. Alternative turned down:
"the reply is the next message in the chat". A family that says thank you is
answered by nobody, and the offer that reaches them two hours later would
be timed as a two-hour reply.

**4.2 Real time comes from the database, not the app.** On the live site the
app and the database are two machines with two clocks. Both ends of the
subtraction (`created_at` and `now()`) are the database's.

**4.3 The table keeps nothing that names anybody.** A sandbox is deleted
after an hour, and its messages with it, so the times have to live outside
the sandbox. A table that outlives the agency it was made in must not be a
way back to it: no text, no id of a person, a chat, a message or an agency.
A test reads the column names and fails if one is added.

**4.4 One row for the first reply.** A turn can send two messages (an
answer and a question). The person stopped waiting at the first.

**4.5 Four verdicts.** The spec said three. Building it showed a fourth was
already implied: a measure with no number yet. "Not measured as promised" is
the one that matters. Kappa against the writer's own key is 0.55 for
keywords and 0.89 for the model, and the plan asked for agreement with a
*person*. Showing "met" or "not met" beside either would be the page's first
dishonest line, so the verdict says what was promised and what was done
instead, and the number is still shown.

**4.6 Sets are never added up.** Six sets, 289 messages. Adding them into
one "messages understood" percentage would produce a number near the
target that means nothing: the sets ask different questions (is this a yes;
is every detail of an enquiry read; does a problem reach a person).

**4.7 "The simulator did it" is the hardest row to get into.** Each missed
visit goes in exactly one of four rows. The first row (every willing
caregiver's yes was a reply the simulator made late on purpose) is the one
that excuses the product. So a miss goes there only if that is the whole
story: one willing caregiver who was slow by their own habit, or who was
never asked, moves the miss to a row that is the product's.

**4.8 Cost is a multiplication, not a bill.** The key is on a free plan, so
the bill is nought, and nought is not the cost. Three parts, each measured
and each shown: readings for one refilled visit (from the 2,000 agencies,
counting searches that found nobody in the bill and not in the visits),
mean tokens of one reading (from a recording), the list price (a lookup
with its address and the day it was read).

**4.9 The endpoint returns words.** Every value in the answer is a sentence
or a finished number in words; a test walks the whole answer and fails on a
bare number. A page that rounds, or colours a verdict, has started deciding.

**4.10 Nothing was tuned.** Measure 2 is short of its target and the misses
are now explained. Mending the search in the same spec that measures it
would turn a measurement into a hunt for a number. What would move it is in
section 6, and is a later spec if you want it.

## 5. What went wrong

**5.1 Twelve late yeses were "anything else".** I had written that the
sixth row "must stay nought", and the first run of 2,000 put twelve in it.
Each was a late yes that *did* confirm its caregiver, who then failed to
confirm or to arrive; losing a visit cancels the accepted offer, and I had
no line for "cancelled". The product was right, the count was wrong. A row
for the unexpected is what found it: had those twelve been folded into
"confirmed or not", nobody would have looked. Test first, then the fix,
then the 2,000 again.

**5.2 The script could not import the database driver.** I named it
`scripts/numbers.py`. Python puts a script's own folder first when it looks
for modules, so `import numbers` inside the standard library found my file.
The error was six frames deep in `decimal`. It is `the_numbers.py` now, and
the rule is in `CLAUDE.md`.

**5.3 A test passed alone and failed beside the others.** The endpoint's
test put 100 rows in `reply_times` and expected "96 of 100". The table
belongs to no agency, so the reply-time tests' rows were in it too: "97 of
101". It was the break harness's control run that caught it, before any
break was made. The test now works out what it expects from the whole
table.

**5.4 I did not see every test fail first.** The reply-time tests were
written before their code but failed only as one missing module, and the
endpoint's tests were written with the endpoint. The project's rule is that
a test is seen failing for its own reason. The breaks were the repair: 31
of 97 were noticed by nothing.

**5.5 What the 31 were.** Four were "which message of a batch": every
agent's test sent one message, so the newest and the oldest were the same
one. That is "which one" again, the fourth spec in a row. Nine were the
exact edge of a target (60 seconds, 95%, kappa 0.6, two rupees, 600
tests). Four were numbers handed from a scorer into the file with nothing
checking the hand-over. Five were in the row's SQL: a state only a by-hand
case can make. Two nothing can notice (spec, amendment 17).

**5.6 Two prices for one model.** The provider's pages disagree. The first
search gave me both pairs with no way to tell which was current, so I had
each model's own page read: $0.17 and $0.36 a million for the reading
model. Had I taken the first number I saw, the cost would have been half.

## 6. Honest weaknesses

- **Measure 2 is not met: 96.3% against 98%.** Of the 305 misses, 241 are
  wholly the simulator's own late replies (a yes that arrives after the
  search has ended), 60 are a caregiver whose usual time to answer is
  longer than the search, and 4 were never asked. So about four misses in
  five are the test's deliberate cruelty, and one in five is a search that
  ends before a slow, willing person answers. What would move it: a late
  yes to an ended search could reopen it instead of being told "no longer
  needed" (270 such yeses in this run). That changes what the product
  decides, so it is a spec of its own, not a tweak here.
- **Measure 6 is not met, and has not been since week 6.** Keywords catch 6
  of 12 polite emergencies; the recorded model catches 11. The live site
  reads by keywords. This is your open decision from the week 6 debrief:
  grow the list from a published list of warning signs, or put the key on
  the machine.
- **Measure 9 has no data.** The table exists on the laptop and on test
  databases. On the live site it starts on the day migration 0016 runs,
  which is the day you ask for a deploy.
- **Measure 11 has two parts of three.** 2.90 readings for one refilled
  visit, and a price. The tokens need the caregivers' 42 replies recorded,
  and today's allowance on that model went to the recruiter's recording.
- **Measure 1 is one walkthrough, by me, through a browser tool.** 23
  seconds, of which the product's part after the yes was 3.7.
- **Measure 5's 100% is about steps.** A simulated family's message
  carries what it means. On written enquiries, keywords read every detail
  right in 49 of 61 and the model in 53.
- **Measure 12 counts tests, not what they check.**
- **The page does not exist.** The endpoint does; the brief is section 10.
- **The 2,000 were not run beside `VACUUM` this time**, and the reply-time
  rows from a real sandbox have only been looked at through tests.

## 7. Interview questions

1. *How do you measure response time in a system where the clock is
   simulated?* Two clocks. The agency's clock decides what the product
   does; the database's real `now()` times how long a person waited. Say
   why both ends of the subtraction come from the same machine.
2. *How did you attach "which message is this a reply to" without touching
   every function that sends?* A transaction-local setting and a column
   default. Then say what it costs: the link is invisible at the call site,
   so there is a test for each of the five places and a database constraint
   that an incoming message can never carry it.
3. *Your target was 98% and you got less. What did you do?* Published it as
   not met, explained every miss in one of four rows, and did not change
   the product in the same piece of work. Be ready to say what the rows
   showed.
4. *What is wrong with "accuracy: 92%" on a test set you wrote yourself?*
   Who wrote it, who labelled it, what it was promised to be. Describe the
   "not measured as promised" verdict.
5. *Why is kappa better than percent agreement?* Two markers who both say
   "no" nine times in ten agree 82% of the time by chance alone. Kappa is
   the agreement beyond that.
6. *How would you estimate the model cost of a feature before you have a
   bill?* Calls per unit of work, tokens per call, price per token; measure
   each, show each, and say which one is the weakest.
7. *A test passed alone and failed in the suite. Why?* The table it read
   belongs to no tenant, so every other test's rows were in it.
8. *What stops a stranger from making your public results endpoint
   expensive?* It reads one small table twice and keeps the answer for a
   minute; the test moves the clock the cache reads, it does not sleep.

## 8. Try it yourself

1. Run `uv run python scripts/the_numbers.py` and read
   `docs/results/numbers.md` top to bottom. For each "not met", say out
   loud what you would tell an interviewer.
2. In `results.py`, change the 98 in `_filled` to 95 and run
   `uv run pytest tests/test_results.py`. Two tests fail: one about the
   boundary, one that says the published file no longer matches the code.
   Put it back.
3. Start the app (`./scripts/dev-db.sh start`, then the `uvicorn` line in
   `CLAUDE.md`), open a sandbox, answer an offer, and then run
   `curl -s localhost:8765/api/results | python3 -m json.tool | less`.
   Find measure 9 and your own reply in its count.
4. Run `uv run python scripts/explain_misses.py --runs 50`. Pick one
   "whole story" and find that agency's seed in the output of
   `run_simulation.py --runs 50`.
5. Read `tests/test_reply_times.py` and find the test that would fail if
   the time were taken from the agency's clock. Then find the one that
   would fail if a message to the family were counted as a reply.

## 9. What comes next

- Yours: whether to commit; the deploy (it would run migrations 0014,
  0015 and 0016 on the live database for the first time, and start measure
  9); the marking sheet (check 208), which is the only way measure 10 gets
  a verdict; whether `KINSHIFT_LLM_MARKER_MODEL` is set, now that the model
  has earned it (kappa 0.89 against 0.55, 21 wrong "found" on the hostile
  answers against 64).
- Mine, on another day: the caregivers' 42 replies recorded with tokens
  (check 520, with checks 130 and 131), which completes measure 11.
- Then spec 017: Telegram.

## 10. Brief for the results page (the other session's, once you agree it)

**What it reads.** `GET /api/results`, no sandbox, no sign-in. It returns
`made` (the day the file was written), `verdicts` (the four keys with their
words) and `measures`, twelve in order. Each measure has: `key`, `name`,
`target`, `promised`, `number` (words, or null), `verdict` (one of `met`,
`not_met`, `not_as_promised`, `not_measured`), `verdict_words`,
`verdict_because`, `how`, `command`, `caveats` (sentences) and `parts`
(pairs of `label` and `value`, both words).

**States to design.** The four verdicts. A measure with no number. A
measure with parts and no number of its own (measure 4). Measure 9 before
it has 100 replies (a count, no percentage). The endpoint failing.

**What the page must not do.** Round or reformat any value. Colour or word
a verdict the API did not give. Hide a caveat behind a hover, or show a
number without its verdict. Add the parts up. Put "met" measures first: the
order is the plan's. Say anything about a model being in use: the API's
sentences already say what reads on the live site.
