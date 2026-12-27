# Week 9, second part: the rulebook

Read this with `docs/specs/013-the-rulebook.md` open. Its section 7 lists
what changed while building, each with its reason. The first part of the week
(a stop of the app is not time passing) is in `week-9-debrief.md`.

## 1. Where things stand

| Piece | State |
|---|---|
| The rules as one checked value (`rulebook.py`): reading them, checking a change, the history, saving | Built test-first |
| The shift monitor reads them: wave sizes, the wait, both search times, who may be asked at night | Built test-first. The six constants are gone |
| Quiet hours for the family's line, the note, the weekly question and "ask now" | Built test-first |
| The front desk's price, times and areas under a rulebook that can change | Built test-first. Its facts were already settings; what is new is that they move |
| A limit on offers to one caregiver in any 24 hours | Built. Its tests were written after its code (section 6, item 1) |
| Migration 0014: an offer names the message that carries it | New, and the spec said there would be none (section 5.8) |
| `GET /api/rules`, `PUT /api/rules`, `GET /api/rules/history` | Built test-first. No screen |
| A simulated owner who changes rules in the middle of a run (`sim_rules.py`), rules I32 to I36, and I11 and I13 judged by the rules in force | Built |
| Words for four new steps in `web/src/lib/timeline.ts` | Four lines |
| Committed, pushed, deployed | Committed on 27 Dec 2026. **Not pushed, not deployed** |

**Checked on 27 Dec 2026:**

| Check | Result |
|---|---|
| Backend tests | 3,005 pass in one run of 32 minutes (made while the simulations ran beside it; 2,800 before this spec) |
| Lint | Clean |
| An agency that changed no rule behaves as before (check 367) | 300 plain agencies (97,129 events) and 300 with care on (206,719 events), one worker, compared event for event with the files made before any code changed, once quietly and once beside 187 `VACUUM`s: no agency differs in any of the four comparisons |
| The published simulation files, made again on the new code | The 2,000 plain agencies (648,176 events), the front desk's 300 and the recruiter's 300 come out line for line; only the date and the seconds differ. The coordinator's 300 differ by a few on 38 lines, and that is the machine: the same run on the code as it was at the last commit differed on 37. With three workers a run does not repeat, so the exact evidence for care is the row above. Check 367 asked for all four files number for number; for this one it cannot be had |
| Rules changing in the middle of a run (check 388) | 300 agencies with a simulated owner, twelve families, care and three workers: none broke a rule. Every one of the nine rules was changed (115 to 156 times each). Refused: 710 changes that were bad on purpose, 202 sent with an old version, 21 good in themselves that clashed with another rule. Bad changes saved: none |
| The limit in those runs | 171 offers brought a caregiver exactly to the limit in force, and none went past it. The send job's second look withdrew none (section 7) |
| Deliberate breaks (check 391) | 119 made, 113 noticed. Five of the six that were not have a test now, and nothing can notice the sixth (section 6, item 9) |
| Web test that reads the backend's step types | Passes with the four new lines |

## 2. What the owner can change

| Rule | With nothing changed | May be | Takes effect |
|---|---|---|---|
| Wave sizes | 3, then 5, then 10 | One to five waves, each of 1 to 20 | The next wave sent |
| Wait between waves | 10 minutes | 2 to 60 | The wait set after the next wave |
| Search time | 45 minutes | 10 to 240 | The next search started |
| Search time after a no-show | 30 minutes | 10 to 120 | The next search started |
| Quiet hours | 10 pm to 6 am | From 7 pm to 11 pm, until 4 am to 9 am | The next decision |
| Offers to one caregiver | No limit | No limit, or 1 to 20 in any 24 hours | The next wave chosen |
| Rate card | The agency's own | ₹100 to ₹20,000 a line; a line can be taken off | The next price told |
| Office hours | The agency's own | Opens 6 am to noon, closes 1 pm to 10 pm | The next times offered |
| Areas served | The agency's own | Each area on or off; at least one on | The next enquiry read |

Two rules are judged against each other: the waves must all fit inside the
search time (three waves ten minutes apart need twenty minutes, which must be
less than both search times), and the office must open before it closes.

Minutes are the agency's own minutes. In a sandbox, where an hour passes in a
minute, a wait of ten minutes is ten real seconds, as it always was.

## 3. Follow one change through the code

The owner of a sandbox sends `PUT /api/rules` with
`{"version": 0, "rules": {"wave_sizes": [1, 2], "offer_limit": 2}}`.

1. **The API** (`api/app.py`) checks only that the body has a whole-number
   version and something called rules. It judges nothing else. It asks
   whether this sandbox still has owner actions left, in the same sentence
   every other action uses.
2. **`rulebook.save`** locks the agency's row, reads the rules as they are
   now, and compares versions. The owner read version 0 and the rules are at
   version 0, so it goes on. Had someone else saved in between, it would
   stop here: 409, "The rules have changed since you looked."
3. **`rulebook.check`**, which has no database in it, takes the rules now
   and the change and returns either the new rules or every problem as a
   sentence. Each rule named is judged against its range; then the rules are
   judged against each other. Two waves ten minutes apart need ten minutes,
   which is less than 45 and less than 30, so it passes.
4. Back in `save`: the new values are written into the agency's settings,
   the version becomes 1, and one `rules.changed` step is recorded with each
   changed rule's old value, new value and both as a person reads them. All
   in the one transaction. The API answers with the whole rulebook again.
5. **Nothing else happens.** No timer is moved, no offer is withdrawn, no
   message is sent. A search already under way has its deadline and its next
   wave's timer, and keeps both.
6. **The next wave** (`shift_monitor.send_wave`) locks its shift, and the
   shift's row comes with the agency's settings, so it reads the rules in
   the same statement. It asks two people where it would have asked five,
   leaves out anyone already sent two offers in the last 24 hours, and its
   `offer.sent` steps carry `"rules": 1`.
7. **After the run**, `simulator.check` reads the history, rebuilds the
   rules at every version, and judges each stamped step by the version it
   names.

## 4. The limit, in one picture

Two shifts open at the same moment. Both searches rank the same caregivers,
and Meena, who knows the client, is first for both. The limit is one.

| Moment | Search A | Search B |
|---|---|---|
| 1 | Counts Meena's offers: none. Saves an offer and queues its message | Counts Meena's offers: none (A's is not committed yet). Saves an offer and queues its message |
| 2 | Both commit | |
| 3 | The send job for A's message takes Meena's lock, counts her offers that went: none. Sends | Waits for Meena's lock |
| 4 | | Takes the lock, counts her offers that went: one. The limit is one. The offer is withdrawn unsent, with a step that says why; the message is cancelled; the search goes on to its next wave |

The wave's own count cannot see the other transaction's unsaved offer. This
is the same shape as "say it once", and it has the same answer: decide again
where one person's sends are in a line.

## 5. Decisions, and why

### 5.1 The rules stay in the agency's settings

The front desk's rate card, office hours and areas were already there, read
by `front_desk.facts_from`. The other choice was a table of rule versions,
one row a version. That gives history for free, and it was turned down
because the timeline already is the history: every other thing that happens
to an agency is a step, and a rules change belongs beside the wave it
changed. A second place to look would be a second thing to keep right.

What it costs: the rules at an old version are not stored anywhere. They are
rebuilt by taking changes back from the rules now, newest first
(`rulebook.rules_at`). That is a few lines, and rule I35 checks after every
run that the rebuilding adds up.

### 5.2 One function checks a change, and it has no database

`rulebook.check(rules, change)` returns the new rules or a list of
sentences. It is the fourth "decide in a function with no database" in this
project, after the front desk, the recruiter and the coordinator, and for the
same reason: sixty-two tests run it in a fraction of a second with no
Postgres, including every end of every range.

Three choices inside it:

- **All or nothing.** One bad part and two good ones save nothing. The other
  choice, "saved the parts that were fine", leaves the owner with rules they
  did not ask for and have to read again to understand.
- **Every problem at once.** A screen can show three red fields in one go.
- **A problem repeats nothing that was sent.** The body of a request is a
  stranger's words. "Wait between waves: a whole number of minutes from 2 to
  60." says which rule and what it may be, and not what was typed.

`True` is a whole number in Python, and `10.0` equals 10. Neither is a
number anyone typed into a minutes box, so the check asks for the type
exactly (`type(value) is int`).

### 5.3 A version number, and 409

Two tabs open on the rules. One changes the wait; the other, still showing
the old wait, changes the rate card and sends everything it shows. With
"the last save wins" the first change is gone and nobody is told.

Each save carries the version its maker read. If the rules have moved on, it
is refused whole with a sentence. This is the usual answer (it is called
optimistic locking: nobody holds anything while they look, and the clash is
found at the save). The other answer is to hold a lock while someone edits,
which needs a way to let go when they close the laptop.

### 5.4 Which lock the save takes

The save must stop a second save from reading the same version. So it locks
the agency's row. The lock everyone reaches for is `SELECT ... FOR UPDATE`,
and with it check 365 fails: a save waits for every open transaction of the
agency, and each of them for the save (a deliberate break put it back, and
that test noticed).

The reason is foreign keys. Every step, offer and message has a
`tenant_id` that points at the agency's row, and when one is inserted
Postgres takes a small lock on that row to be sure it is not deleted
meanwhile (`FOR KEY SHARE`). `FOR UPDATE` is the lock a delete takes, and it
conflicts with that. `FOR NO KEY UPDATE` is the lock an ordinary update
takes: it says "I will change this row but not its key". It conflicts with
another save and with nothing an insert does.

Worth remembering beyond this project: `FOR UPDATE` on a parent row blocks
inserts into every child table.

### 5.5 A decision reads the rules once; a timer keeps its time

The alternative is to re-plan when a rule changes: find every running
search, move its deadline, move its next wave. That is a second writer of
timers, and this project's timers each belong to one booking and are set in
one place. It also has no right answer: if the wait goes from ten minutes to
five and six have passed, is the wave late?

So a change touches nothing that exists. Each decision reads the rules when
it is made (one reading for the whole decision, never two), and a timer set
under the old wait runs at its old time. The owner who shortens the wait
sees the old wait once more. That is written in the spec's table. It is not
yet in what the API tells a screen (section 7).

One case needed a line of code: a list made shorter than the waves already
sent. The timer for wave three arrives and there is no wave three. It now
does what a last wave's last "no" does: if nobody is still thinking, the
shift goes to the owner.

### 5.6 With nothing changed, nothing is different, to the letter

R81 says an agency that has changed no rule behaves as before. "Behaves" was
checked the hard way: 300 plain agencies and 300 with care on, every step of
every timeline compared with the files made before any code changed,
including each step's data.

That is why a step says which rules it read only from version 1. A
`"rules": 0` on every step would be harmless, and would also make every
timeline differ from the morning's, so the comparison that catches a real
difference could no longer be made.

### 5.7 Any 24 hours, not a calendar day

"Two offers a day" with a calendar day lets someone be asked at 11:50 pm and
again at 12:10 am. The limit counts back 24 hours from now.

What counts is an offer that reached them: its message went. One they never
answered still counts (it reached them); one whose message was cancelled does
not. The owner assigning someone by hand is not counted and not stopped:
the limit is on what the agent does unasked.

### 5.8 The migration the spec said there would not be

"An offer whose message went" needs to know which message is an offer's.
There was no tie between the two rows except that they were saved in the
same transaction, at the same moment. This project learned in week 6 that
two steps are tied by an id, never by a time (a clock set by hand can move
between two statements). So `offers` got a `message_id`.

The spec said "no new table and no migration", and I had written that
believing the limit could be counted from what was there. It is in section 7
as the first amendment. An offer made before the migration names no message
and is not counted, which on the live site means: a limit set within a day of
the deploy undercounts for that day.

### 5.9 One pair of quiet hours, five readers

The constant was read in four files, and one sentence had its own copy of
the hour, which was wrong (it said 9 pm; the rule was 10). Now all five ask
`rules.quiet(hour)`, and the sentence is made from the rule.

"Moved to the morning keeps its time" took care. A note decided at 3:30 am
is moved to six. If the owner then makes the night end at four, the note's
half-hour timer runs at four, finds it is no longer quiet, and would send.
So the note asks first whether it is already waiting for the morning, and
only then what the hour is.

### 5.10 A rule checked after a run is judged by the rules then

I11 said "a price told is the rate card's". With a card that can change,
a price told yesterday is not today's. Each stamped step names its version;
the check rebuilds that version and judges by it.

A step that depends on the time of day also says when it read the clock
(`decided_at`). A step's own time is when it was written, and with several
workers a clock set by hand can move between the two.

### 5.11 An owner who gets it wrong on purpose

The simulated owner tries about three bad changes in ten, of twenty kinds
(out of range, the wrong type, an unknown rule, an unknown area, nothing at
all, a good part carried with a bad one, two good parts that do not fit each
other), and one in ten with an old version. Every one must be refused. If
one is saved, the owner writes it down and I36 finds it.

That alarm never rings in a correct product, so a run can never show that it
works. It has a test of its own that calls a good change bad.

### 5.12 An API that describes itself, and no screen

`GET /api/rules` gives, for each rule, its value, its value with nothing
changed, the value as a person reads it, what it may be, and a sentence
saying what it does. A screen built on it
formats nothing and decides nothing, which is the web app's own rule. The
screen is the other session's, and is agreed with the owner first.

## 6. What went wrong

1. **The limit's code came before its tests.** The rule here is test first.
   I wrote `over_the_limit` and the wave's count in one go, then the fifteen
   tests, and then ran them against a copy of the code as it was to see them
   fail (eleven of the fifteen did that afternoon; against the code of the
   last commit, run again at the end, all sixteen fail). That is weaker: a
   test written to fit code can share its mistake.
2. **Three assertions that asserted nothing.** While drafting the limit's
   tests I left three lines ending `or True`. They were found on a read
   through, not by anything failing, which is the trouble with them.
3. **The spec said no migration** (section 5.8).
4. **Two things wrong at once, again.** My first by-hand case for I33 put a
   third offer to Meena into a wave of one. I33 found it, and so did I32
   ("a wave is larger than the size in force"). The case now gives the offer
   a shift of its own. Every by-hand case in `tests/test_rules_checked.py`
   asserts that exactly one of the five rules speaks.
5. **A rule that did another rule's work.** I36 first made each change again
   and compared the result with the next version. A setting changed with no
   step then broke I35 and I36 together. I36 now asks one thing: is every
   value a change touched inside its range.
6. **Half a rule that could never be true.** I35 compared each change's old
   value with the version before it. But the version before it is built from
   that old value. A deliberate break of that half would have been noticed by
   nothing, so it is gone, with a comment saying why.
7. **I33 said the same thing three times.** Three offers made at the same
   moment were each "the third". It now counts in the order the offers went,
   and names a caregiver once.
8. **A test that set a time the clock did not have.** `build_agency` is given
   the time its agency starts at, and does not move the clock there. A test
   that wanted night was not at night, and failed for a reason that had
   nothing to do with the rule it was about. It moves the clock now.
9. **Six deliberate breaks got past the tests** (119 made, 113 noticed).
   Five have a test now, each seen failing against its break:
   - *The send job counting without the shift's lock.* This one is worth
     reading twice. I had written a test that holds the lock, starts the
     send, and sees that it "has not finished". With the lock taken out of
     the code the test still passed: the send went at once, and it was
     something else (the second offer's hand-over to its next wave) that was
     left waiting on the lock. "Has not finished" does not say which thing
     is waiting. The test now also says what must not have happened yet: the
     first message has not gone.
   - *An office that closes at the hour it opens.* The test had "closes
     before it opens" and not "at the same hour".
   - *The cancelled message's reason.* No test read it.
   - *I33 judged by the rules the wave read alone.* No case had the limit
     raised between choosing someone and sending to them.
   - *A refusal written down as the wrong kind.* The run's counts ("so many
     bad changes refused") were only ever compared with a minimum.

   The sixth nothing can notice: an early way out of `over_the_limit` for an
   offer already answered. The statement after it withdraws only an offer
   still waiting, so the line changes nothing but the work done. It stays,
   with a comment that says so.

## 7. Honest weaknesses

- **Nobody can use it without `curl`.** There is no screen. The API is
  complete and describes itself; a visitor to a sandbox cannot find it.
- **The API does not say when a change takes effect.** Each rule has a
  sentence for what it does and one for what it may be. "From the next
  wave" is in the spec's table only, and it is the first thing an owner
  will ask.
- **Not deployed, and check 393 (on the live site) is not done.**
- **The send job's second look never fired in a simulated run.** In 300
  agencies with rules changing, 171 offers brought a caregiver to
  the limit in force and the wave's own count kept every one of them inside
  it; the send job withdrew none. The race it guards is real and is tested
  by putting it in place by hand, but no run has produced it.
- **A limit can leave a shift unfilled, and nothing warns the owner.** With a
  limit of one and a busy morning, the agent runs out of people it may ask
  and hands the shift over. The reason is on the timeline. There is no
  "this limit would have stopped 40 offers last week" before the owner saves.
- **Offers made before migration 0014 are not counted.**
- **I33 is lenient by design**: it allows the larger of two limits when a
  change and a send overlap.
- **An amount in a message may be from any version's card.** Only the
  price's own step is held to the version it names.
- **The rules are one set for the whole agency.** Not per client, not per
  kind of shift, not per weekday. Quiet hours cannot be turned off, only
  moved inside their ranges.
- **No undo.** The history shows every old value; putting one back is a new
  change the owner makes by hand.
- **The owner who shortens a wait sees the old wait once more** (section
  5.5). It is the simple rule and it will surprise someone.
- **A family approving a replacement is still not built.** It was in the
  product plan beside these rules and gets its own spec.

## 8. Interview questions

1. Two people edit the same settings in two tabs. What can go wrong, and
   what are your options? (Lost update; a version number checked at the
   save, a lock held while editing, or merging field by field. Why the
   first is usual.)
2. You lock a parent row with `SELECT ... FOR UPDATE` and inserts into its
   child tables hang. Why, and what do you use instead?
3. A rule changes while work is in progress. When does the change take
   effect? Argue for "the next decision" against "re-plan everything now".
4. You need a limit of N things per person per day, and two workers can
   each decide to send one at the same moment. Where do you enforce it?
5. Why "any 24 hours" instead of "a calendar day"?
6. Your history is a list of changes, each with an old and a new value. How
   do you get the settings as they were at version 3? What must you have
   besides the list?
7. How do you prove that a refactor changed no behaviour, when the code
   reads a setting where it used to read a constant?
8. A check runs after every simulated day and has never failed. What does
   that tell you? What would you do before trusting it?
9. Why should a validation error not repeat what the user sent?
10. In Python, why is `isinstance(value, int)` the wrong test for "a whole
    number someone typed"?
11. The spec said "no migration" and the build needed one. What do you do
    with the spec?

## 9. Try it yourself

1. Start the app, make a sandbox and read its rules:
   `curl -c cookies.txt -X POST localhost:8765/api/sandbox`, then
   `curl -b cookies.txt localhost:8765/api/rules`. Find the `does` sentence
   for the wait between waves.
2. Send a change with a wait of 1 and a search time of 500. Read both
   problems. Then send a good wait with the bad search time and check that
   the wait was not saved.
3. Save a change, then send another with the old version. Read the 409.
4. In `tests/test_rulebook.py`, find the test for check 357 and work out by
   hand why three waves twenty minutes apart are refused for a search after
   a no-show.
5. In `rulebook.save`, change `FOR NO KEY UPDATE` to `FOR UPDATE` and run
   `uv run pytest tests/test_rules_saved.py`. Read which test waits, and
   put it back.
6. In `tests/test_rules_offer_limit.py`, read `at_once`. Why does it not
   depend on timing?
7. Run `uv run python scripts/run_simulation.py --rules --runs 30` against
   the dev database (stop the app first) and read the counts.
8. In `simulator.check_rules`, break I34 so that it forgets what was moved
   to the morning, and find the test that notices.

## 10. What comes next

- Your word on a push and a deploy. The deploy runs
  migration 0014 on the live database, which only adds a column.
- The rules screen: I have the brief for the other session; it is agreed
  with you first.
- The recordings, one a day: the recruiter's sets next (check 209).
- A family approving a replacement: its own spec.

## 11. The brief for the rules screen

For the session that owns `web/`, to be sent when you have agreed the screen
with it. Nothing here is built.

**What the API gives** (all three need the sandbox's cookie, like the
console):

- `GET /api/rules` answers `{"version": 3, "rules": [...]}`, nine rules in a
  fixed order. Each is `{"name", "title", "value", "unchanged", "shown",
  "may_be", "does"}`: `title` is the label, `shown` is the value as a person
  reads it ("3, then 5, then 10", "10 pm to 6 am", "No limit", the rate
  card's lines already formatted), `may_be` is the hint under the field, and
  `does` is a sentence on what the rule does. It does not say when a change
  takes effect: if the screen is to say that, the sentence is added to the
  API first. `value` and `unchanged` are the same shape a change is sent
  in, so a form can be filled from `value` and "back to how it was" from
  `unchanged`.
- `PUT /api/rules` takes `{"version": 3, "rules": {...}}` with only the
  rules being changed, and for a rule with parts only the parts being
  changed: `{"quiet_hours": {"from": 21}}`, `{"rate_card": {"night": 1100,
  "full": null}}` (null takes a line off), `{"areas": {"Sector 21": false}}`,
  `{"offer_limit": null}` (no limit). It answers with the whole rulebook as
  `GET` does.
- `GET /api/rules/history` answers the changes newest first, each
  `{"version", "at", "reason", "changes": {name: {"old", "new", "was",
  "now"}}}`. `was` and `now` are the words to show.

**The four answers a save can get:**

| Status | Body | What the screen does |
|---|---|---|
| 200 | The rulebook | Shows it. The version has gone up by one, or not at all if nothing differed |
| 409 | `{"detail": "The rules have changed since you looked. ..."}` | Shows the sentence, reads the rules again, keeps what the owner typed beside the new values |
| 422 | `{"detail": ["Wait between waves: a whole number of minutes from 2 to 60.", ...]}` | Shows every sentence. Each starts with a rule's `title`, so it can sit under that field. Nothing was saved, the good parts included |
| 429 | `{"detail": "This sandbox has reached its limit of owner actions. ..."}` | Shows the sentence |

**What the screen must not do:** format an amount or an hour itself, check a
range itself, or say when a change takes effect in its own words. The API's
sentences are the only ones. The timeline already has the words for a rules
change and for an offer withdrawn at the limit (`web/src/lib/timeline.ts`).

**States to design:** the rules as read; one rule being edited; a save under
way; saved; the three refusals above; the history, empty and with entries;
and a rule that differs from `unchanged`, which is worth a quiet mark.
