# 012: A stop is not time passing

Status: **approved by the owner on 27 Dec 2026, as written, with the five
choices marked (yours) in section 6 as recommended. Built and deployed the
same day. Section 7 has what changed while building.**

A sandbox's clock runs sixty times faster than a real one, and it is worked
out from the wall clock. So it keeps running while the app is stopped. Ninety
real seconds stopped are ninety sandbox minutes in which nothing was read,
sent or decided. On 26 Dec 2026 a test moved a sandbox three hours at once and
all eight visits went wrong: each was opened for "no confirmation" and searched
for, the caregiver's "coming" and "arrived" were read together afterwards and
taken as "coming", no visit was checked in or ended, none got a report, and
nobody was told. Every deploy is such a stop. Week 8 is not deployed because
of it.

Three things cause it, and the third decides the fix.

1. **The clock runs while nothing does.** `tenant_now` for a sandbox is
   "where the clock started, plus the real time since, times sixty".
2. **On start, everything overdue runs at once, oldest-made first.** The
   confirmation deadline was made when the visit was scheduled. The
   caregiver's "coming" was made later, so it is read after the deadline it
   beat.
3. **A step that follows another is timed from when the first one ran.** The
   reminder runs late, so the caregiver's answer to it is due later still,
   after a deadline that is already overdue. No order of catching up can be
   right: an answer to a reminder cannot arrive before the reminder went.

So the fix is not a better order. It is that the time never passed.

## 1. What it does

While the app runs it leaves a mark in the database every second saying "I am
here". When it starts and finds the mark more than five seconds old, it knows
nothing was running for that long, and it holds every sandbox's clock back by
exactly that long. Each sandbox carries on from the moment it stopped: no
deadline has passed and no message is late. The sandbox's timeline says so in
one line.

One small repair comes with it: every person the seed makes gets their chat row
there and then, which removes a rare deadlock between two sends.

## 2. Rules it must never break

Rules R1 to R74 still apply. In addition:

- R75. A sandbox's clock passes time only while a worker is running. After a
  stop it carries on from where it stopped.
- R76. A clock is never put back behind its own newest timeline step, and
  never before its own start. Holding a clock never moves it forward.
- R77. A stop changes three things: clocks, what the stopped worker left
  half done, and sandboxes whose real time is already over, which are
  deleted. In an agency that is kept nothing else changes: no shift, offer,
  case, report, note or message is touched, and every timer keeps its time
  on the agency's clock.
- R78. One stop holds the clocks once, however many workers start after it.
- R79. A real agency's clock is the wall clock and is never held. A test's
  clock is moved only by the test.
- R80. Jobs are run by tests and by the simulator exactly as before: neither
  leaves a mark and neither holds a clock.

## 3. Behaviour

### 3.1 The heartbeat

A new table, `worker_heartbeat`, holds one row: when a worker was last seen,
by the database's own clock. It is a system table like `tenants` and `jobs`:
it belongs to no agency and has no policy.

- The app's worker (`Worker.run_forever`) renews the row once a second, from
  a task of its own. A job that takes eight seconds, such as a slow model,
  does not delay it.
- A worker that is asked to stop renews it one last time as it stops.
- If the row cannot be written, the worker logs it and carries on. A missed
  mark is never a reason to stop working.
- `run_once` and `run_until_idle`, which tests and the simulator use, write
  nothing.

Both ends of the measurement are the database's clock. The app's machine and
the database's machine are two computers on the live site, and their clocks
need not agree.

### 3.2 Starting after a silence

Before a worker takes its first job it does this, in one transaction that
locks the heartbeat row first:

1. The silence is the database's time now, less the time on the row.
2. **Five seconds or less:** the row is renewed. Nothing else happens.
3. **More than five seconds:** that was a stop. Then, in this order:
   - A sandbox whose real two hours are over is deleted, as its own timer
     would have done.
   - Every other fast clock is held: its starting point in real time is
     moved on by the silence, so the clock reads what it read at the last
     mark. If that would put it behind its own newest timeline step, it is
     held for less, so that it reads the time of that step (R76).
   - A job the stopped worker left marked as running can be taken again at
     once. Today it waits out the rest of a real minute, which is up to an
     hour of a sandbox's time with that person's chat unread.
   - Each sandbox whose clock was held gets one timeline step
     (`sandbox.resumed`): how many real seconds nothing ran, and that its
     clock waited. The app's log says the same, once, with the count of
     clocks held.
   - The row is renewed.

In numbers, for one clock: `held = the smaller of (the silence) and (the real
time since its newest step, as the clock itself counts it)`, and never less
than nothing.

What the sandbox's visitor can reach does not change: the cookie stops
working two real hours after the sandbox was made, stop or no stop.

### 3.3 What is not held

- **A real agency's clock.** It is the wall clock. After a stop, a real
  agency's overdue timers run at once, as today. Section 5 says what that
  leaves open.
- **A test's clock,** and anything the simulator runs.

### 3.4 A person's chat row

Today a person's chat row is made the first time anything is sent to them
(`gateway.conversation_for`). Two jobs that each send a first message to the
same two caregivers, in opposite order, each make one row and wait for the
other's: Postgres ends one of them and the job is tried again. Nothing is
lost, and the log shows it about once in several hundred simulated agencies.

- The seed gives every person it makes their chat row in the same
  transaction: the row `conversation_for` would have made, with the same
  key.
- `conversation_for` is not changed. For a seeded person it now finds a row
  and inserts nothing, so there is nothing to wait for.
- An applicant or an enquirer is not seeded. Nothing is sent to them before
  they write, and their first message makes their chat, as today.
- A visitor who writes as a seeded caregiver on the web gets a second,
  newer chat, and is answered there, as today.

### 3.5 The database

Migration 0013 makes `worker_heartbeat` with its one row, at the time of the
migration. Nothing else: an agency seeded before this keeps the old path for
its chats.

### 3.6 The first deploy

The deploy that brings this cannot protect the sandboxes alive during it: the
old app left no mark, so the new one cannot know how long it was stopped. I
count the sandboxes alive on the machine first (a count, nothing else is
printed) and deploy when it is none.

## 4. Acceptance checks

Each is a test, seen failing before the code that passes it.

The heartbeat:

327. While `run_forever` runs, the row's time is renewed about once a
     second.
328. It is renewed while a job is still running: a handler that is waiting
     does not delay it.
329. A worker asked to stop renews the row as it stops.
330. `run_once` and `run_until_idle` leave the row as it was.
331. A row that cannot be written is logged, and the next job still runs.

Starting after a silence:

332. After a silence of ninety seconds every fast clock reads what it read
     at the last mark, and the row is renewed.
333. After a silence of four seconds no clock changes and the row is
     renewed.
334. A clock on real time and a clock set by hand are not changed by a
     silence of any length.
335. A sandbox with a timeline step recorded after the last mark is held
     only back to that step. A sandbox made after the last mark is not put
     before its own start.
336. Two workers starting at the same moment hold the clocks once: the
     second waits for the first one's lock on the row and then finds no
     silence. The test holds the lock, starts the second, sees it has not
     finished, lets go, and sees it finish having changed nothing.
337. After a silence, a job marked as running is taken again at once. After
     no silence, a job marked as running is left to its minute.
338. After a silence, a sandbox whose real time is up is gone before any job
     is taken, and one with time left is still there.
339. After a silence, each sandbox whose clock was held has one
     `sandbox.resumed` step with the seconds, and one that was not held has
     none. The step has its words in `web/src/lib/timeline.ts`.
340. Nothing but clocks, jobs left running and expired sandboxes changes:
     every other row of a kept agency is the same before and after.

The bug of 26 Dec 2026:

341. A sandbox with eight visits about to start, their reminders sent, and a
     stop of ninety seconds put in place by hand (the clock where a stop
     would leave it, the mark ninety seconds old). The worker starts. No
     visit is opened for "no confirmation", every caregiver's "coming" is
     read before its deadline, every visit is checked in and ends, and each
     gets its report. Against today's code this test must fail with all
     eight opened.
342. The same stop with one message's read caught in flight: the message is
     read once after the start, and nothing is lost or said twice.
343. A timer due two minutes after the stop began runs two minutes of
     running time after the start, not at once. Tried with the note's wait
     and the family's line, which are week 8's.
344. The simulator's rules (I1 to I31) hold on the agency of check 341 after
     the stop.

Chat rows:

345. Every person the seed makes has one chat row when the seed's
     transaction ends, with the key `conversation_for` would have used.
346. For a seeded person `conversation_for` works in a transaction that may
     only read.
347. With one transaction having sent its first message to caregiver A and
     still open, another sends first messages to B and then to A and
     finishes without waiting. Against today's code it waits.
348. A visitor who writes as a seeded caregiver on the web is answered in
     the web chat, not in the seeded one.
349. Nine hundred agencies or more with three workers (the simulated owner
     among them) leave no "deadlock detected" in the database's log. It was
     about one in several hundred, and the runs of 26 Dec 2026 left eight,
     so a clean log supports check 347 and does not replace it.

Nothing else moved:

350. Three hundred plain agencies and three hundred with care on, one
     worker, give the same timelines event for event as before this spec,
     quiet and with `VACUUM` in a loop beside them. The "before" files are
     made before any code changes.
351. Deliberate breaks in a copy of the source. Each is noticed by a test,
     or gets a test that is seen failing against it.
352. The whole suite passes, and `ruff check .` is clean.

On the live site, after the deploy:

353. `/api/health` answers, the landing chat fills a shift, and a visit in a
     sandbox gets its report and its note.
354. With a sandbox of my own alive, I restart the app on the machine once
     (about ten seconds). That sandbox's timeline then has the
     `sandbox.resumed` step, and no visit was opened for "no confirmation".

## 5. Out of scope

- **A real agency after a stop.** Its clock cannot be held. Its overdue
  timers run at once, and a message that arrived during the stop is read
  after them. No real agency exists yet. This is decided with the first real
  channel, where a message sent during a stop arrives after it.
- **A busy worker in a fast sandbox.** The app has one worker. While it
  waits eight seconds for a slow model, eight sandbox minutes pass, and a
  reply due in that time can lose to a deadline due just after it. That is a
  cost of a fast clock, not of a stop. Choice 2 in section 6 is about it.
- Changing the order in which jobs are taken (choice 2).
- A second worker, or a second copy of the app.
- Showing the pause anywhere but the timeline.
- The rulebook (spec 013).

## 6. Decisions, and what was turned down

Five choices are the owner's. Each has my recommendation first.

1. **Hold the clock, do not catch up better (yours).** The other way is to
   let the time pass and run what is overdue in the order it came due, not
   the order it was made. It is a smaller change and needs no new table.
   It does not work: the third cause at the top of this spec is that a step
   which follows another is timed from when the first one ran, so after a
   stop the answer to a late reminder is due after a deadline that has
   already passed. Holding the clock makes all three causes disappear at
   once, because for the sandbox the stop did not happen.
2. **The order in which jobs are taken stays as it is (yours).** Jobs are
   taken oldest-made first. Taking them oldest-due first would help in one
   place, the busy worker of section 5. I recommend leaving it. Three rules
   of this project lean on the present order: messages to one person go out
   in the order they were queued, jobs due at the same moment run in the
   order they were made, and the simulator's "same seed, same run" was
   proved on that order. "Due" is also harder than it looks for a job with
   no time on it: the time it was made is the start of its transaction, and
   two transactions that waited on the same person's lock can start in one
   order and finish in the other. The gain is a few sandbox minutes in a
   sandbox that reads with a slow model, which the live site does not do
   today.
3. **The pause is said on the sandbox's timeline (yours).** One line: nothing
   ran for so many seconds and the clock waited. The other way is the app's
   log only. I recommend the timeline: it is this project's record of
   everything that happened to an agency, a visitor who saw the screen stop
   is owed the reason, and a test can read it.
4. **A sandbox whose real time is up is deleted at the start (yours).** On
   the laptop, after the app has been stopped for hours with sandboxes
   alive, every one of them would otherwise be played to the end of its
   held clock, up to two more real hours each, with nobody able to open it.
   The other way is to leave them to their own timers. That is less code
   and wastes the worker's time.
5. **The first deploy is made with no sandbox alive (yours).** Section 3.6.
   The other way is for the migration to guess when the old app stopped
   from the newest finished job. A quiet sandbox finishes no job for a
   minute at a time, so the guess can be a minute early, and its clock would
   step back by that much sandbox time in front of its visitor. Waiting for
   an empty site costs nothing.

Decided here, and why:

- **A mark every second, from its own task.** A mark written between jobs
  would be eight seconds old after a slow model, and a second worker
  starting then would take a busy worker for a stopped one.
- **Five seconds make a stop.** A deploy stops the app for ten seconds or
  more. Anything shorter is five sandbox minutes at most, which a sandbox
  already sees whenever its worker is busy.
- **Never behind the newest step.** The last mark can be up to a second
  older than the stop. Without this rule a step recorded in that second
  would be in the clock's future after the start, and "said once a minute"
  compares such times.
- **In `run_forever`, not in the app's start-up.** The mark means "a worker
  is taking jobs". An app with no worker of its own must not leave it.
- **Chat rows from the seed only, and no migration for them.** The plan
  said every person, wherever made. Reading the code showed the deadlock
  needs two jobs that each write first to the same two people, and only
  seeded caregivers and families are ever written to first. A second chat
  row made beside an applicant's own first message would have the same
  creation time as that message's chat, and "the newest chat" would then be
  a coin toss.
- **No "the app stops" fault in the simulator.** The plan had one. The
  simulator's agencies run on clocks that are set by hand, and such a clock
  passes no time by itself, so a stop there is nothing. Checks 341 to 344
  use a real sandbox clock instead.

## 7. Amendments made while building

| Where | What changed, and why |
|---|---|
| 3.2, the hold | **A clock that would be held for less than one real second is left alone and gets no step.** The mark is renewed once a second, so it is only that exact. Without this a sandbox made a moment before the start, with a step of its own a few milliseconds old, got a step saying "nothing ran for 90 seconds" for a hold of a few milliseconds. `heartbeat.LEAST_HOLD_SECONDS`. |
| 3.2, the hold | **A clock is never held back past its own start.** A fast clock made after the last mark (by a script or a test while no worker ran) would otherwise read less than the time it was made with. The hold is the smallest of three: the silence, the real time since the clock started, the real time since its newest step. |
| 3.2, the hold | **The hold stops one microsecond short of the newest step.** A step's time is turned into real time by dividing by sixty, which rounds to a microsecond; rounded the wrong way the clock read up to 59 millionths of a second less than a step it had already recorded, which is R76 broken by a hair. A test puts a step 29 millionths past a whole real second. |
| 3.2, order | **The start is tried again until it succeeds, and no job is taken before it has.** The spec said "before a worker takes its first job" and not what happens if the database is not ready at that moment. A worker that went on without it would do exactly what this spec is for. If the worker is asked to stop while it still cannot start, it stops. |
| 3.2, jobs left running | **They are made ready for every agency, not only for sandboxes.** The reason given was a sandbox's hour, but a real agency's caregiver waits the same real minute for nothing: no worker was running, so nobody holds the job. |
| 3.1 | **A mark in the future is no silence, and is put right.** After the database's own clock is set back the row can say a time that has not come yet. That holds no clock (a clock is never moved forward), and the start and every beat write the time now, so the next stop is still seen. Keeping the later of the two times was tried first and turned down: it would have hidden every stop until time caught up. |
| 3.2, the step | The step's time is the clock's reading at the last mark, which is the moment the clock waited at; its data is `stopped_seconds` (whole) and `held_seconds` (to a thousandth). A clock held back only as far as its newest step says both numbers, and they differ. |
| 3.2, the caller | `heartbeat.resume` reads each fast clock's steps with that agency set, because steps are fenced by agency. It sets no agency again before it returns, so whoever called is not left reading the last sandbox's rows. |
| Check 341 | The day is played by moving the sandbox's clock to each next timer in turn, never by one jump (the jump is the bug). The stop is put in place by hand: the mark set back ninety seconds and the clock's starting point with it, which is what ninety real seconds with no worker leave behind. Seen failing first: "8 of 8 visits were opened and searched for". |
| Check 344 | Rule I6 ("no job left unfinished") is for a run that is over. A sandbox in the middle of its week has hundreds of timers waiting, rightly. The test reads every other rule from `simulator.check` and looks at what I6 is for directly: no job failed, stuck as running, or overdue. |
| 3.4 | The rows are made in `seed.seed_demo_agency`, which `sandbox.create` and the simulator's `seed_scenario` both call. An applicant or an enquirer is made by their own first message, which makes their chat in the same transaction, so nothing was needed there. |
| Check 349 | The run was made twice on one private database: 900 agencies (seeds 1000 to 1899) with the simulated owner and three workers on the code before this spec, then the same 900 on the code after. Before: two deadlocks in the database's log, both two inserts of a chat row waiting on each other. After: none. No agency broke a rule in either run. Two in 900 is few, so the clean log supports check 347 and does not replace it. |
| Check 350 | 300 plain agencies (97,129 events) and 300 with care on (206,719 events), one worker, before and after, the after runs made quietly and again beside a `VACUUM` loop (83 of them): no agency differs in any of the four comparisons. The seed's new chat rows change no timeline because no step is recorded for them. |
| Check 351 | 43 breaks made in copies of the source, 40 noticed. The three that were not were one mistake: check 334's agencies (a real clock, a real clock with a scale, a clock set by hand) were a moment old, so the rule "never back past its own start" left them alone whatever the code did. The test now gives them an hour of history, and all three breaks are noticed. |
| Check 352 | The first whole run found one test, not code: the test for migration 0012 migrated to "the newest" and listed the tables it expected. It now stops at 0012, and 0013 has a test of its own (every row as it was, one mark, no fence on the table, the app's role can lock and write it, and it comes off cleanly). |
| 3.1 | The baseline run before the breaks found one thing in the code: keeping the later of two times for the mark meant a mark in the future stayed there (row above). |
| Check 353 | Made on 27 Dec 2026 after the deploy (CI green on `794fc14`, no sandbox alive on the machine, migrations 0011 to 0013 run for the first time). Health answered, the landing chat filled a shift in a browser, and in a sandbox made through the API eight visits ended, each with its report, its three answers and its note. |
| Check 354 | **A restart is not ten seconds.** `docker compose restart app` had the app back in under three, which is under the five that make a stop, so no clock was held and no step written. That is the design working, and it is not this check. The app was then stopped for ten seconds and started: "nothing ran for 13 seconds: 2 fast clocks held", one `sandbox.resumed` step on my sandbox (held 12.837 seconds, at 6:09 am its time, between the reminders and the confirmation deadline), and afterwards all eight of the morning's visits confirmed and checked in, none opened, no job failed. So the live site was down twice, about three seconds and about thirteen, where the check as written meant once. |
