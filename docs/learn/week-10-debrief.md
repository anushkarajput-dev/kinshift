# Week 10, first part: a family approves a replacement

Read this with `docs/specs/014-family-approval.md` open. Its section 7 lists
what changed while building, each with its reason.

## 1. Where things stand

**Built 27 and 28 Dec 2026 from spec 014, which you approved on 27 Dec.
It was pushed on 29 Dec 2026 (CI green on `b7fbe53`); nothing of it is
deployed.**

What exists now:

- `src/kinshift/approvals.py`: the wait, its one way of ending, the line
  behind a kept visit, the owner's two actions, and the seven-line
  decision with no database in it (`next_step`).
- One new rule in the rulebook, off for every agency until its owner turns
  it on: `family_approval`, the minutes a family is given (5 to 60).
- Migration 0015: the `approvals` table, the visit state
  `awaiting_family`, four new offer states, and the database's own "one
  open question a family".
- The family's answer read in `care_family.family_move`, by code alone.
- Two owner actions on a case (confirm the caregiver, or let them go)
  with their words in `web/src/lib/cases.ts`, and the new steps' words in
  `timeline.ts` and `story.ts`. There is no new screen.
- Simulated families who answer, and one simulated caregiver in twelve who
  backs out (`sim_approvals.py`); `run_simulation.py --approval`.
- Rules I37 to I40 checked after every run; I3, I5, I9 and I31 taught the
  new state.
- 177 test functions in nine new files, 35 of them in
  `tests/test_approval_found.py` for what the simulator and the deliberate
  breaks found.

What was checked, and what it showed:

| Check | Result |
|---|---|
| Rule off, one worker: 300 plain and 300 care agencies against the timelines made before any code | 97,129 and 206,719 events, 0 agencies differ, quiet and beside `VACUUM`; with the simulated owner too (226,397 events), 0 differ |
| Rule on, 300 agencies, three workers (`--approval`) | 0 broke a rule. 991 visits kept, 987 families asked: 543 said yes, 130 no, 97 the owner confirmed, 81 the owner let go, 63 the caregiver backed out, 17 the booked caregiver came back, 60 still open at the end. 374 waits lapsed to the owner. 450 yeses stood in line |
| Rules changing mid-run, 300 agencies (`--rules`) | 0 broke a rule; the new rule was changed 112 times; 931 bad, stale or clashing changes refused, none saved |
| Rule on, one worker, the same seeds twice | 118,620 events each, 0 agencies differ |
| Deliberate breaks | 168 made in a copy of the source. 31 were noticed by no test; each has a test now, seen failing against its break. On the last run all 168 are noticed, and the same 571 tests pass with no break. None of the 31 was a fault in the product (section 6) |
| The whole suite | 3,288 tests. The last whole run (37 minutes) passed 3,287 and failed one: a test that lists the tenth rule's keys by hand did not know the key added that night for the rules screen (`choices`). Mended, and the 20 files that read the rulebook or this spec's code (875 tests) pass after it. `ruff check .` is clean; the web app's 626 unit tests pass |

Still open:

- **Check 453** (the live site) waits for a deploy, and a deploy waits for
  you. That deploy would also be the rulebook's first, and would run
  migrations 0014 and 0015 on the live database for the first time.
- **Spec 015, the roster sheet,** is written and waits for your approval.
  It has five choices that are yours.
- The owner's two paths that the simulator reached once each in 300
  agencies (section 7) rest on their by-hand tests.

## 2. What it does, in one page

Until this week the first caregiver to say yes to a cancelled visit was
confirmed at once, and the client's family was told afterwards. That is
still what happens for every agency that changes nothing.

The owner now has a tenth rule: **a family approves a replacement**, off, or
on with 5 to 60 minutes for the family to answer. With it on:

1. A caregiver says yes. The visit is **kept** for them. It is not theirs
   yet: no caregiver is on the visit's row, its booking number has not gone
   up, and it has no reminder or no-show timer.
2. The family gets one question: may this caregiver come instead, at this
   time, yes or no.
3. **Yes** confirms the caregiver, exactly as a yes confirmed before.
   **No** lets them go with a fixed sentence, and the same search carries
   on. **Silence**, or anything that is not a plain yes or no, confirms
   nobody: the wait becomes a case for the owner, who confirms the
   caregiver or lets them go.
4. Anyone else who says yes meanwhile is put **in line**, in the order they
   said it, and is looked at when the wait ends without a confirmation.

A family is not asked, and the yes confirms as before with the reason on the
timeline, when there is nobody to ask, when the search began because nobody
arrived (the family is already waiting at the door), when it is the agency's
quiet hours, or when the visit starts sooner than the family's minutes. A
person decides instead of the agent, straight away, when the owner holds the
family's chat or the family is already being asked about another visit.

Three words are kept apart on purpose. **Held** is a chat the owner took
over, as it has been since week 5. A visit **waits for the family**. A visit
is **kept for** a caregiver.

## 3. Follow one yes through the code

Meena cancels tonight's visit. The search asks three caregivers. Spare 0
says "Haan".

1. `gateway.receive` saves the message; the read job reads it with keywords
   and `shift_monitor.handle_reply` calls `accept_offer` under Spare 0's
   lock, then the visit's.
2. `accept_offer` makes today's checks (is the offer still open, do they now
   hold a visit too close to this one) and then asks one question it never
   asked before: `approvals.at_a_yes(conn, shift)`.
3. `at_a_yes` gathers seven facts (`approvals.Seen`) from the visit's own
   row and its one reading of the rules, and hands them to
   `approvals.next_step`, **a function with no database in it**. Seven
   lines, the first that applies wins: rule off, no family, no-show, night,
   too soon, the owner's hand on the family's chat or a question already
   open, and last "ask".
4. The answer is "ask", so `approvals.keep` runs in the same transaction:
   a row in `approvals` (the wait), the visit's status `awaiting_family`,
   the offer's status `kept`, "please wait" to Spare 0, the question to the
   family, a timer `approval_due` that carries the wait's id, and one step,
   `shift.awaiting_family`, that names the caregiver, the offer, the wait
   and the question's message.
5. The family writes "haan". Their messages are decided where a client's
   family's messages have been decided since week 8:
   `care_family.family_move`, again a function with no database in it. One
   rule was added, after emergency, problem and complaint wording and
   before everything else: `answer_to` gives "yes" or "no" only if the
   question went, is the last thing we said to them, was written before
   these messages (by message id), and the messages together are a short
   plain yes or no.
6. That reading was made with no lock. `handle_family` takes the visit's
   lock (after the family's: the one order), reads the question again, and
   only then calls `approvals.approved`, which does what a confirmation has
   always done and writes `approval.answered` and `shift.confirmed` with
   `by: "family"`.
7. If instead the fifteen minutes pass, the timer runs `approvals.due`: it
   does nothing unless that wait is still `asked`; if it is, a case of kind
   `approval` opens for the owner and Spare 0 is told the coordinator will
   confirm.

## 4. The states, in one picture

```
            yes (rule on, family can be asked)
searching ------------------------------------> awaiting_family
    ^                                               |
    |   family: no / owner: let go /                |  family: yes
    |   caregiver backs out                         |  owner: confirm
    +-----------------------------------------------+-------------> confirmed
    |                                               |
    |          the booked caregiver comes after all |
    +<----------------------------------------------+   (back to them)
```

The wait's own row moves `asked` to `with_owner` (silence, other words, a
takeover) and ends in exactly one of six ways: `approved`, `refused`,
`confirmed` (by the owner), `let_go`, `withdrawn` (the caregiver backed
out), `reclaimed` (the booked caregiver came after all). Rule I39 counts
the endings after every simulated run.

## 5. Decisions, and why

### 5.1 The decision is seven lines with no database

`next_step` takes what code can see and returns one of three steps. This is
the third agent decided this way (the front desk and the recruiter were the
first two), and the reason is the same: the order of the lines is the
design, and a function of plain values can be tested line by line in
milliseconds. The alternative, deciding inside `accept_offer` with a query
here and a query there, is how the order of two rules gets swapped by an
innocent edit. Three of the deliberate breaks swap two lines; each is
noticed by a test that gives the function a case where both lines apply.

### 5.2 A visit that is kept has been given to nobody

The tempting design is to put the caregiver on the visit's row straight away
and add a flag "not approved yet". Everything that reads a visit would then
have to know the flag: reminders, the no-show timer, the family's roster
answer ("Spare 0 is booked"), the note after the visit. One reader that
forgot would tell a family their caregiver was confirmed while they were
still being asked.

So the visit's row says nothing about the caregiver. The wait has a row of
its own, and the offer says `kept`. Code that has never heard of this
feature sees a visit with no caregiver that is not being searched for, which
is the truth.

### 5.3 Silence confirms nobody

You chose this in the spec (decision 1). The price is that an agency with
the rule on needs an owner who looks at the console; the simulated owner
never gets to three waits in ten, and those visits stay kept until their
time is over. The other choice, confirm after the time runs out, makes the
rule a notice with a delay: a family that does not look at its phone for
fifteen minutes has "approved".

### 5.4 Yes and no are read by code, and by nothing else

`coordinator.read_answer` already reads a caregiver's "haan" or "nahi" to
the report's question by counting words: a few words, no "but". The same
function reads the family. No model is asked about a batch that is a plain
yes or no, and a model's reading is never what confirms a caregiver: "code
decides, the model only reads and writes" at its sharpest, because this
answer changes who walks into someone's home.

Anything else is not an answer. "Haan, lekin woh pehle late aayi thi" is
not a yes. It goes to a person.

### 5.5 Words written before the question never answer it

The family's "theek hai" to last night's note must not approve tonight's
replacement. `question_for` decides by message ids: the question must have
been sent, must be the last thing we said to them, and the messages being
read must be newer than it. This is the rule the simulator found for the
weekly question on 26 Dec, used again before any run could find it here.

### 5.6 The reading is made twice

The family's answer is read with no lock (reading may call a model, and no
model is called under a lock). Between the reading and the saving the owner
may have let the caregiver go, or the caregiver may have backed out. So
`handle_family` takes the visit's lock and reads the question again. The
family's lock is already held, the visit's comes second: the one order.

### 5.7 The database decides "one question at a time"

Two visits of one family can be kept in the same second by two workers.
Each holds its own visit's lock and cannot see the other's unsaved row. A
check in code would let both through. The wait's row is inserted with `ON
CONFLICT (family_id) WHERE state = 'asked' DO NOTHING`: the second insert
waits for the first transaction, finds the row and inserts nothing, and
that visit goes to the owner unasked.

### 5.8 The line is looked at in a job of its own

When a wait ends with nobody confirmed, the next caregiver in line must be
looked at under their own lock. The code that ends the wait holds the
family's lock or the kept caregiver's, and the visit's. Taking another
person's lock now would be the wrong order (a person comes before a shift),
and two such endings could deadlock. So the ending queues `approval_line`,
and that job takes the person, then the visit, and looks again at both: the
visit may have been filled and the caregiver may have left the line in
between.

### 5.9 The order of the line is something a seed fixes

`ORDER BY o.said_yes_at, p.phone, o.id`. Two caregivers who say yes at the
same moment are ordered by phone, never by the offer's id, because an id is
random and the same seed must give the same run.

### 5.10 A fourth offer state, for the owner's hand

The spec had three new offer states. "The owner let them go" became a
fourth, because the family's no and the owner's hand mean different things
afterwards: rule I38 says the agent never again asks or confirms someone the
family said no to for that visit, and the owner letting someone go is not
the family saying no.

### 5.11 The search around a wait

Three small rules, each one line of code and one test: no new wave is sent
while a family is asked (a wave that comes due is remembered in
`shifts.wave_due` and sent when the wait ends with nobody confirmed); the
search's deadline does not end a search while someone is in line (whoever
empties the line sees that the time has passed); and a visit whose time is
over when its wait ends goes to the owner, not back to the search.

### 5.12 Kept counts as booked

A caregiver a visit is kept for is not offered, and cannot take, another
visit too close to it (`KEPT_CLASH`). Otherwise the family's yes would have
to take the caregiver's lock to check for a clash, from under the family's
lock and the visit's: the wrong order again. Counting the kept visit from
the moment it is kept means the family's yes needs no such check. Someone
only in line is not counted: nothing is being kept for them.

### 5.13 Hand-over words go on the wait's case

A family that is being asked and writes "can she cook Jain food?" gets a
person. Opening a chat case as well as the wait's case would put two things
about one family on the owner's list in one minute, so the words go on the
wait's case, with who wrote them. An emergency, a problem or a complaint
still goes where it always went, and the wait gets its own case as well:
nobody should have to find a fall under "family has not confirmed".

### 5.14 Four rules after every run

I37: nobody was confirmed by the agent for a visit whose family was asked
without that family's yes, and every confirmation at a yes under rules that
ask says why this family was not asked, and the reason is true. I38: nobody
a family said no to was asked or confirmed by the agent for that visit
again. I39: no visit was kept for two at once, and every wait ended in
exactly one way. I40: every wait whose time ran out has its case, and every
caregiver who said yes was told how it ended.

Each is judged by the rules its step names, not the rules now, because the
simulated owner turns this rule on and off in the middle of a run.

## 6. What went wrong

1. **An old rule did not know the new state.** The first 300 agencies with
   the rule on broke a rule in 11 runs, and it was none of the four new
   ones. It was I9, from week 5: "an open condition case, but the shift no
   longer needs anyone". Someone had said "yes, but" while a family was
   being asked about someone else. Their case was open, which is what the
   spec asks for, and I9 listed only "searching" and "escalated" as visits
   that still need someone. The product was right and the rule was out of
   date. The test (`test_found_by_the_simulator_a_yes_but_during_a_wait_
   breaks_no_rule`) failed first, and it also puts the case back by hand
   after the family's yes, to see that I9 still speaks when it should. A
   new state has to be taken to every old rule that lists states. Two do
   (I3 and I9); I read both, and none of my hand-written tests had run the
   old rules over a "yes, but" during a wait.
2. **A lock test that slept.** Before the deliberate breaks I ran the same
   tests with no break. One failed: it ordered two actions with a sleep of
   0.4 seconds, and on a busy laptop the first had not reached its lock in
   time. A break run on top of that would have "noticed" every break in
   that file for the wrong reason. The helper now asks the database who is
   waiting (`pg_locks`, `queued` in `tests/test_approval_locks.py`) and
   sleeps for nothing. The rule "a test never waits on real time for a
   limit" is wider than limits.
3. **A count that had only ever been nought.** In those 300 agencies no
   wait ended "withdrawn": no simulated caregiver ever backed out of a
   visit kept for them. So that ending had never met a family's answer or
   the owner's hand in a run. About one simulated caregiver in twelve now
   says "I cannot come" inside the family's minutes
   (`sim_approvals.backs_out`), and 63 waits ended that way in the next
   300 agencies. Two other counts were nought and are now one each;
   section 7 says what that is worth.
4. **Nine of my own tests were wrong the first time they ran.** The
   simulator's tests expected an answer five seconds early, forgot the
   pause before a message is read, and compared model calls with nought in
   an agency whose reader already counts. Each was the test, not the code,
   and each was found only because the test was run.
5. **The first run of the deliberate breaks called 44 breaks noticed that
   nothing had noticed.** Each break is run with `-x`, so the first failing
   test ends it and counts as "noticed". Partway through the run I added
   the caregiver who backs out (item 3). By the seed of one older test,
   that caregiver now backed out in the middle of it, and the test failed
   on unbroken code. Every break made after that moment met the same
   failing test first. I had run the whole-day tests after the change and
   not the file. The notes for this project already say both halves of the
   lesson (run the same tests with no break first; read which test noticed
   each break), and the second is how it was found: one test's name was on
   44 lines. The rule that was missing: **no product code changes while a
   break run is going, and after one, the control again.** Run again with
   the test mended, 28 of the 44 were noticed by nothing.
6. **So 31 of 168 breaks got past the tests, not 3.** Each has a test now,
   in `tests/test_approval_found.py`, seen failing against its break. What
   they were says where hand-written tests are thin:
   - *A second look under a lock* (five): taking a chat over, words for the
     owner, the family's yes, the first in line, a message about a yes
     already settled. Each reads something, waits for a lock, and must read
     it again. No test that goes one step at a time can reach the moment
     between. Three are now met through the lock itself: hold it, start
     the action, see it wait (`pg_locks`), change the state, let go.
   - *A job that runs twice or late* (four): a second look at a line whose
     visit is already kept again; a wave that falls due between a no and
     the look at the line; the search ending while a yes is in line; a wave
     remembered and never forgotten.
   - *Which one* (four): two who said yes at the same moment, in the order
     of their phones and not of their ids; a family never asked about a
     second visit told "no change"; someone else's "I cannot come" ending
     the kept caregiver's wait; rest hours around a kept visit, where every
     test had used a visit that overlapped.
   - *A rule after a run that was never the only thing wrong* (five): I37's
     night read from the step's own clock, I39's "the way it is saved",
     I5's "who is coming", I40's "about this visit", and the step that
     names the wait it ended.
   - *The rest* (thirteen): a cancelled line of ours counted as said; a
     yes after the visit's time; a no that is also a complaint; "still
     waiting" said twice in a minute; the owner's case showing words from
     before the question; the weekly answer in their own words leaving the
     wait with nobody; the booked caregiver saying no during a wait; a
     second question at the same moment; the question outside its visit's
     story; a first question that had gone to the owner blocking the next;
     "let go" without the caregiver's lock; a second yes from someone
     already kept; and a real agency's caregivers backing out by dice,
     which my own first test for it could not see (eleven in twelve never
     back out, so the guard could be taken away and the test still passed).
7. **Three of the new tests were wrong before they were right,** and each
   taught something about the product: a caregiver who cancels in words has
   already given the visit up, so "says no again during a wait" is only
   reachable for one who went quiet; a caregiver who already visits a
   client is asked first about that client's other visits, which moved who
   a wave of one went to; and "Kaun hain yeh?" is a question the roster
   answers, not words for the owner.

8. **The whole suite caught me breaking my own new rule within the hour.**
   The rules screen needed the hours an hour rule may be, so `GET
   /api/rules` gained a key. I ran the rulebook's three test files and not
   every file that reads the rulebook; the full run found the fourth, a
   test that writes the tenth rule out key by key. "Run every file that
   reads it, not the ones that came to mind" is one `grep` (`grep -rln
   rulebook tests`), and it is cheaper than the 37 minutes.

## 7. Honest weaknesses

- **Only a short plain yes or no is an answer.** "Haan ji, bhej dijiye" is
  not: it goes to the owner with the family's words. That is the safe side,
  and it is also work for the owner that a better reader would save. There
  is no scored set of families' answers, because a set is written before
  the code it scores and none was.
- **Silence costs the caregiver.** A wait nobody settles sits with the
  owner. An owner who is not watching leaves a willing caregiver waiting,
  and the product sends no second reminder to anyone.
- **A no costs the search the family's minutes.** Waves stop while a
  family is asked. With fifteen minutes and a visit in two hours that is
  cheap; with sixty minutes it is not, and nothing warns the owner who sets
  sixty.
- **One question at a time for a family.** A second visit of theirs that
  gets a yes meanwhile goes to the owner unasked.
- **Two ways to the owner are barely reached by the simulator:** the owner
  taking over the family's chat during a wait, and a yes arriving while
  the family's chat is already the owner's. Neither happened in the first
  300 agencies and each happened once in the second 300. A simulated
  client's family writes almost nothing but answers, so the simulated owner
  rarely has their chat. Both have tests by hand, and that is what they
  rest on.
- **The simulated family's numbers are the dice's, not families'.** Four
  waits in ten ran out of time in the runs because a simulated family
  answers after 1 to 20 minutes and is given 15. It says the late answer
  is exercised. It says nothing about how often a real family is late.
- **With three workers a run does not repeat,** so "the same seed gives
  the same run" with the rule on is checked with one worker only.
- **No screen.** The rule is in the rulebook's API and the case in the
  console's list; the owner of a real agency could not use this yet.
- **Not deployed.** Migration 0015 has run on test databases and a private
  one.

## 8. Interview questions

1. You must add a step that waits for a person (an approval) in the middle
   of a flow that used to finish in one transaction. What do you store,
   and what happens to everyone else who acts meanwhile? (A row for the
   wait tied by ids to what it is about; a state the old code refuses to
   act on; a line for the others; a timer that carries the wait's id.)
2. Why is "no answer in time" a case for a person here and not a default
   yes? When would you choose the default?
3. Two requests each read "nobody is being asked" and both ask. Name three
   ways to stop the second, and say which survives two processes. (A
   partial unique index and `ON CONFLICT DO NOTHING`; a lock on a parent
   row; a serializable transaction and a retry.)
4. A reply arrives. How do you know it answers the question you asked and
   not something said before it? (Order by message id, not by time; the
   question must be the last thing that went out; read it twice, once
   before the lock and once under it.)
5. You add a state to a state machine that six older checks know nothing
   about. How do you find the ones it breaks? (List every place that names
   the states; run the old checks over the new flows; this week a
   simulator found the one the tests did not.)
6. A test passes on your laptop and fails in CI one run in twenty. It has
   a `sleep` in it. What is it waiting for, and how do you wait for that
   thing instead?
7. Your simulation reports 0 for one outcome. Is that good news?
8. How would you prove that a feature that is switched off changes
   nothing? (Record every event of 300 seeded runs before the change and
   compare after, event for event, with ids replaced by what a seed fixes.)
9. Where would you put a model in this feature, and what would it have to
   beat first?

## 9. Try it yourself

1. Start the app, make a sandbox and turn the rule on:
   `curl -c cookies.txt -X POST localhost:8765/api/sandbox`, read
   `GET /api/rules` for the version, then `PUT /api/rules` with
   `{"version": 0, "rules": {"family_approval": 15}}`. Read the tenth
   rule's sentences.
2. Read `approvals.next_step`. Write down, for a visit that starts in ten
   minutes at night for a client with no family contact, which line
   answers. Then find the test that says so in `tests/test_approval_rule.py`.
3. In `tests/test_approval_found.py`, read the test for break c12. Why
   could no test that goes through a real "yes" ever reach that state?
4. Take `'awaiting_family'` out of rule I9 in `simulator.py` and run
   `uv run pytest tests/test_approval_found.py`. Read the failure, then put
   it back.
5. In `tests/test_approval_locks.py`, replace one `queued(...)` with
   `asyncio.sleep(0.4)`. Run the file ten times while something heavy runs
   beside it.
6. Run `uv run python scripts/run_simulation.py --runs 20 --approval`
   against a private database (stop the app first) and read each count.
   Which of them could be nought in twenty agencies without anything being
   wrong?

## 10. What comes next

- **Spec 015, the roster sheet,** is written and waits for approval
  (`docs/specs/015-the-roster-sheet.md`): five choices are the owner's.
- **The recordings,** one a day: the recruiter's two sets (check 209) are
  next.
- **Three screens** (rules, applicants, care) are with the other session;
  the approval case and the tenth rule want a place on the first.
- **Nothing since the rulebook is deployed.** A deploy would run migrations
  0014 and 0015 on the live database for the first time, and checks 393
  and 453 are made after it.
