# Week 9, first part: a stop is not time passing

Read this with `docs/specs/012-a-stop-is-not-time-passing.md` open. Its
section 7 lists what changed while building, each with its reason. The second
part of the week is the rulebook (spec 013), and it will get its own debrief.

## 1. Where things stand

| Piece | State |
|---|---|
| A mark the running worker leaves once a second (`worker_heartbeat`, one row, migration 0013; `heartbeat.beat`) | Built test-first |
| What a worker does when it starts and finds the mark old (`heartbeat.resume`): delete the sandboxes whose real time is over, hold every other fast clock, make the jobs left "running" ready, one `sandbox.resumed` step for each clock held | Built test-first |
| The beat and the start, in `Worker.run_forever` only | Built. `run_once` and `run_until_idle` leave no mark and hold no clock |
| Every seeded person has their chat row (`seed.py`) | Built. The rare deadlock in `gateway.conversation_for` is gone |
| Words for the new step in `web/src/lib/timeline.ts` | One line |
| The care coordinator's two sets, recorded with a model (check 326 of spec 011) | Recorded on 27 Dec 2026: 60 readings, 12 notes. The model earned its place. Nothing reads with it yet |
| Committed and pushed | Yes, 27 Dec 2026: `64ed527` (the recordings) and `794fc14` (spec 012) |
| Deployed | See section 2 |

**Checked on 27 Dec 2026:**

| Check | Result |
|---|---|
| Backend tests | 2,800 pass in one run of 28 minutes. The run before it had one failure, in the test for migration 0012, and the fix was to the test (section 6, item 4) |
| Lint | Clean |
| The bug itself (check 341) | Before the fix: "8 of 8 visits were opened and searched for". After: none |
| Same seed, same run (check 350) | 300 plain agencies (97,129 events) and 300 with care on (206,719 events), before and after, the after runs made quietly and again beside 83 `VACUUM`s: no agency differs |
| The deadlock (check 349) | 900 agencies with a simulated owner and three workers on one private database. Old code: two deadlocks, both two inserts of a chat row. New code, the same 900: none |
| Deliberate breaks (check 351) | 43 made, 40 noticed. The three that were not were one test (section 6, item 2) |
| Web test that reads the backend's step types | Passes with the new line |

## 2. On the live site

Deployed on 27 Dec 2026 with `./scripts/deploy.sh`, after CI was green on
`794fc14` and with no sandbox alive on the machine (a count, made twice).
Migrations 0011, 0012 and 0013 ran on the live database for the first time.
The same deploy put the redesigned web app live: the other session had
committed and pushed it to `main` that afternoon, and a deploy takes the
newest image.

| Check | Result |
|---|---|
| `/api/health` | Answers, worker running, 23 seconds after the deploy began |
| The landing chat (check 353) | In a browser: "Cancel the next shift", an offer arrives on the drawn phone in Hindi, one tap on "yes", and "The shift is yours" with the line the family was told |
| A visit's report and note (check 353) | A sandbox made through the API at 3:47 pm its time. Its eight day visits ended at 8 pm, each got a report, 24 answers from the simulated caregivers and a note to the family within ten sandbox minutes |
| A plain restart | `docker compose restart app` had the app back in under three seconds. That is under five, so it was not a stop: no clock held, no step. Right, and not what check 354 asks for |
| A stop of ten seconds (check 354) | The app stopped, ten seconds, started. Its log: "nothing ran for 13 seconds: 2 fast clocks held, 0 expired sandboxes deleted, 0 jobs left running made ready". My sandbox's timeline has one `sandbox.resumed` step at 6:09 am its time, held for 12.837 seconds. The stop fell inside the hour between the 6 am reminders and the 7 am deadline, which is the hour the bug lived in |
| The morning after the stop | All eight 8 am visits confirmed and checked in. No visit opened for any reason. Sixteen visits completed in all, sixteen reports, sixteen notes, no job failed |

The live site still reads by keywords and sends fixed sentences. No key and
no model setting is on the machine.

## 3. The bug, in one morning

A sandbox's clock is worked out, not counted: "where the clock started, plus
the real time since then, times sixty". Nobody has to tick it. That is also
its weakness: it goes on while nothing is running.

Take a sandbox at 5:55 in the morning, with eight visits at 8:00, and stop the
app for ninety seconds. Ninety seconds are ninety sandbox minutes, so the
sandbox wakes at 7:25. In that time three things were due for each visit: the
reminder at 6:00, the caregiver's "coming" about ten minutes after it, and the
deadline for confirming at 7:00. The worker now does them all at once, in the
order they were made:

1. The reminder goes, late.
2. The deadline was made when the visit was scheduled, long before any
   answer. It runs, finds nobody confirmed, opens the visit and starts
   looking for someone else.
3. The caregiver's "coming" is read after that. It is an answer to a visit
   that has just been taken away from her.

It gets worse from there. Her "arrived" comes in the same catch-up and is read
together with "coming" as one batch, the arrival is lost, and the no-show
timer has already run and found nobody booked. No visit is checked in, none
ends, none gets a report and nobody is told.

The spec names three causes, and the third decides the fix. The clock runs
while nothing does. Everything overdue runs at once, oldest-made first. And a
step that follows another is timed from when the first one ran: the reminder
ran late, so the answer to it is due later still, after a deadline that is
already overdue. **No order of catching up can be right,** because an answer
to a reminder cannot arrive before the reminder went. So the fix is not a
cleverer order. It is that the time never passed.

## 4. Follow one stop through the code

1. While the app runs, `Worker._beat` writes `seen_at = now()` to the one row
   of `worker_heartbeat` once a second. It is a task of its own, so a job
   that waits eight seconds for a model does not delay it.
2. The app is stopped. `run_forever` finishes the job it is on, then `_beat`
   writes one last mark and ends. If the app is killed instead, the last mark
   is at most a second old.
3. Ninety seconds later the new app starts. Before `run_forever` takes any
   job it calls `Worker.start`, which opens one transaction and calls
   `heartbeat.resume`.
4. `resume` locks the row (`SELECT ... FOR UPDATE`), then reads how old the
   mark is. Ninety seconds is more than five, so this was a stop.
5. It deletes every sandbox whose two real hours are over.
6. For every other fast clock it works out how long to hold it: the silence,
   but never back past the clock's newest step, and never back past its own
   start. It moves the clock's starting point in real time forward by that
   much (`clock_epoch_real`). The clock now reads what it read at the last
   mark.
7. It records `sandbox.resumed` on that sandbox's timeline: nothing ran for
   90 seconds, and this clock waited.
8. It makes every job the stopped worker left marked "running" ready to take.
9. It writes the mark again and commits. Only now is the first job taken.

For the sandbox it is 5:55 and one second. The reminder is not due for five
minutes.

## 5. Decisions, and why

### 5.1 Hold the clock, do not catch up better

The other way was to let the time pass and run what is overdue in the order
it came due. It is less code and needs no table. It cannot work, for the
reason in section 3: the answer to a late reminder is due after a deadline
that has already passed, whatever order is chosen.

When a bug has three causes, look for the one change that makes all three
irrelevant before fixing them one by one.

### 5.2 A heartbeat, because a stopped program cannot say it has stopped

The worker cannot write "I am stopping now" when it is killed, when the
machine loses power or when a deploy replaces its container. What it can do is
say "I am here" often, so that silence means something. This is how a load
balancer decides a server is down, and how a job queue decides a worker has
died (`locked_until` in this project's own `jobs` table is the same idea for
one job).

### 5.3 The mark has its own task

Written between jobs, the mark would be eight seconds old whenever a job
waited eight seconds for a slow model, and a second worker starting at that
moment would take a busy worker for a stopped one and hold every clock for
nothing. A mark that means "the worker is alive" must not depend on the worker
being idle.

### 5.4 Every time is the database's

On the live site the app is on one machine and the database on another, and
their clocks need not agree. If the mark were written with the app's clock and
judged with the database's, a difference of six seconds would look like a stop
on every start. `now()` in SQL is used throughout, and no Python clock is read
anywhere in `heartbeat.py`.

### 5.5 Five seconds

A deploy stops the app for ten seconds or more. Anything under five seconds is
at most five sandbox minutes, which a sandbox already sees whenever its one
worker is busy. The number is a constant with its reason beside it, not a
setting.

### 5.6 Never behind the newest step, never before the start, never under a second

The last mark can be up to a second older than the stop itself. A step
recorded in that second would be in the clock's future if the clock were held
for the whole silence, and "said once a minute" compares such times. So a
clock is held only back to its newest step.

Two more limits were found while writing the tests, and are in the spec's
section 7. A clock made after the last mark must not be put before the time it
was made with. And a clock that would be held for under one real second is
left alone: the mark is only exact to a second, and without this a sandbox
made a moment before the start got a step saying "nothing ran for 90 seconds"
for a hold of four milliseconds.

### 5.7 One microsecond

A step's time is turned into real time by dividing by sixty, and Postgres
keeps times to a millionth of a second, so the division rounds. Rounded the
wrong way, a held clock read up to 59 millionths of a second less than a step
it had already recorded. That is "never behind its newest step" broken by a
hair, and a hair is enough for `<`. The hold stops one microsecond short. The
test puts a step 29 millionths past a whole real second, where the old
arithmetic rounds down.

### 5.8 One transaction, and the row is locked first

Two workers starting together must hold the clocks once, not twice. The first
locks the row; the second waits on it, and when it gets the row the mark is
fresh, so it sees no silence and does nothing. There is a test that holds the
first transaction open, sees the second one waiting, lets go and sees it
change nothing. That is the project's rule: a lock that is taken gets a test
that waits on it.

### 5.9 The start is tried again, and no job runs before it

The spec said "before a worker takes its first job" and not what happens when
the database is not ready at that moment. A worker that shrugged and carried
on would do exactly what this spec exists to prevent. So `run_forever` tries
again until it succeeds or is asked to stop.

### 5.10 Only the app's worker leaves a mark

`run_once` and `run_until_idle` are how tests and the simulator run jobs. If
they left a mark or held clocks, a test that ran slowly could change another
test's clock. So the beat and the start live in `run_forever` and nowhere
else, and a test checks that running jobs by hand leaves the row untouched.

### 5.11 The deadlock, and why the fix is in the seed

Two jobs each send a first message to the same two caregivers, in opposite
order. Each inserts a chat row for its first person and then waits for the
other's row to be committed. Postgres notices the circle and ends one of them.
Nothing was lost, because the job is tried again, but it is a failure waiting
to matter.

The plan said "give every person their chat row when they are made". Reading
the code changed that: only seeded caregivers and families are ever written to
first. An applicant or a new family writes in first, and that first message
makes their chat in the same transaction. A second row for them would have had
the same creation time as the first, and "the person's newest chat" would have
become a coin toss. So the seed makes the rows and nothing else changed.

### 5.12 Why the simulator did not get an "app stops" fault

The plan had one. The simulator's agencies run on clocks that are set by hand,
and such a clock passes no time by itself, so a stop there is nothing. The
checks use a real sandbox clock instead.

## 6. What went wrong

1. **A step was misnamed in a test.** Check 342 counted `shift.confirmed`
   steps and expected eight. A caregiver confirming a reminder records
   `shift.attendance_confirmed`; `shift.confirmed` is for an accepted offer.
   Found by reading the code before the test was first run, not by the test.
2. **Three deliberate breaks got past one test.** "A real clock is never
   held" was tested with agencies made a moment before. A clock that young is
   left alone by another rule (never back past its own start), so the test
   passed whatever the code did to real clocks. The test now gives its
   agencies an hour of history. This is the old lesson "two things wrong at
   once test only the first" from the other side: a test that X is never done
   to Y must put Y where X would be done.
3. **Keeping the later of two times hid a case.** The mark was first written
   as "the later of what is there and now", so that two beats could never
   move it back. A test added later for something else showed what that
   costs: after the database's clock is set back, a mark in the future stays
   there, and every stop until time catches up goes unseen. The mark is now
   plainly "now".
4. **The whole suite found a test, not code, again.** The test for migration
   0012 migrated a database "to the newest" and then listed the tables it
   expected. It failed the day 0013 was written. It now stops at 0012, and
   0013 has its own test.
5. **Rule I6 does not fit a day in progress.** The simulator's rule "no job
   was left unfinished" is for a run that is over. Check 344 runs the rules
   on a sandbox in the middle of its week, with hundreds of timers rightly
   waiting, so it reads every other rule and looks at what I6 is for directly:
   nothing failed, stuck or overdue.
6. **An insert that named one value twice.** The seed's new statement used
   the person's id once as an id and once as text. asyncpg wants one type for
   one parameter and refused. The text is now its own parameter.
7. **The first count on the live machine failed.** It also read the
   migrations' own table, which belongs to the owner role, and the app's role
   may not read it. The count now asks whether the new table exists instead.

## 7. Honest weaknesses

- **A real agency after a stop is not fixed.** Its clock is the wall clock and
  cannot be held. Its overdue timers still run at once, before a message that
  arrived during the stop is read. No real agency exists yet; it is decided
  with the first real channel.
- **A busy worker is not a stop.** While the one worker waits eight seconds
  for a slow model, eight sandbox minutes pass, and a reply can lose to a
  deadline due just after it. Nothing here helps with that.
- **Moving a sandbox's clock by hours in a test still gets visits wrong.**
  Nothing holds a clock that a test moved. Move it to its next timer.
- **The mark is only exact to a second,** so a sandbox can lose up to one
  real second, a sandbox minute, at each stop.
- **A killed app can leave a job half done.** The job is made ready at once
  and run again. That is safe only because every job here is written to be
  run twice; this spec added no new proof of that.
- **The first deploy could not protect anybody.** The old app left no mark.
  It was made with no sandbox alive.
- **An agency seeded before the fix keeps the old path** for its chats, and
  with it the rare deadlock.
- **Two deadlocks in 900 agencies is few.** The clean run after the fix
  supports the test that waits on the lock; it does not replace it.

## 8. Interview questions

1. *Your demo environment runs on a clock sixty times faster than real time.
   What happens to it during a deploy?* Say what the clock is computed from,
   what is overdue when the app comes back, and why the order of catching up
   cannot be fixed.
2. *How does a system know that a process has died?* A heartbeat and a
   timeout. Then: who writes it, how often, whose clock judges it, and what
   happens when two readers notice at once.
3. *Why not write "I am stopping" on shutdown?* Because the cases that matter
   are the ones where the process does not get to run its shutdown.
4. *Two workers start at the same moment after an outage. How do you make
   the recovery happen once?* One row, locked first; the second waits and then
   finds the work done.
5. *You compare two timestamps that should be equal and they differ by 29
   microseconds. Where do you look?* A division or a multiplication between
   two units of time, and the precision of the column.
6. *What is a deadlock, and how did you remove one without adding a lock?*
   Two transactions each holding what the other needs. Here: make the rows
   beforehand, so neither has anything to insert.
7. *How do you know a test would notice the bug it is for?* Break the code on
   purpose, in a copy, and see the test fail. Then say what the three misses
   taught.
8. *What would you do differently for a real customer, whose clock you
   cannot hold?*

## 9. Try it yourself

1. In `tests/test_a_stop_before_the_visits.py`, change the stop from ninety
   seconds to four. Which assertion fails, and why is that right?
2. In `heartbeat.py`, change `STOP_SECONDS` to 0 in a copy of the source and
   run `tests/test_stop_and_start.py` against the copy. Read which tests
   notice.
3. Write down, without looking, the three numbers a clock's hold is the
   smallest of. Then read `_HOLD`.
4. Start the app on the laptop with a sandbox open, stop it for half a
   minute, start it again and find the `sandbox.resumed` line on the sandbox
   screen. What time does the line carry, and why that time?
5. Explain to someone why `run_until_idle` must not hold a clock.

## 10. What comes next

Spec 013, the rulebook, is written and waits for approval: the owner's own
wave sizes, waits, search times, quiet hours, rate card, office hours and
areas, and a new limit on offers to one caregiver, with an API and no screen.
The recordings go on, one a day: the recruiter's sets next.
