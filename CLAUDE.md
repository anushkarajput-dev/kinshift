# Kinshift: notes for working in this repo

Kinshift is a personal portfolio project: an AI operations desk for home-care
agencies in India (shift monitor, front desk, recruiter, care coordinator),
built one agent at a time over about 12 weeks. The full plan (PRD, HLD, build
plan) is a private page: https://claude.ai/artifact/FrxDbq1xtUUkzhpukft2Su

## Commands

- `uv sync` installs everything.
- `./scripts/dev-db.sh start|stop|reset` runs a private Postgres in `.pgdata` on port 54329.
- `uv run pytest` runs the tests against their own throwaway Postgres.
- `uv run ruff check .` lints.
- `uv run uvicorn kinshift.api.main:app --reload --port 8765` serves the API.
  Set `KINSHIFT_WEB_DIR=web/out` for it to serve the built web app too.
- In `web/`: `npm run build` builds the static site into `web/out`, `npm test`
  runs the unit tests, `npm run lint` lints, and `npm run e2e` runs the browser
  tests (it starts the API itself; needs the dev database and a build).
- `node review.mjs`, `node states.mjs`, `node console.mjs` and
  `node enquiries.mjs` in `web/` write review screenshots to `.review/` (app
  running on 8765).
- `KINSHIFT_WEB_DIR=web/out uv run uvicorn --app-dir scripts review_app:app --port 8767`
  runs the app with a stand-in for the model (keywords counted as a model, and
  a writer that gets drafts wrong on purpose), so every state of a worded
  reply can be seen with no key. `node model.mjs` in `web/` takes its
  screenshots. Never deployed.
- `docker build -t kinshift:local .` builds the one image that is deployed.
- `./scripts/deploy.sh` puts the newest published image on the live machine
  (after CI is green on `main`); `./scripts/azure-create.sh` made the machine
  and database and is safe to re-run. `docs/deploy.md` has the rest.
- Live: https://kinshift.indiasouthcentral.cloudapp.azure.com
- `uv run python scripts/compare_readers.py` scores the readers on the sample
  replies. With `--desk` it scores readers and the writer on the front desk's
  two sets and writes `docs/results/front-desk-readers.md`; a test checks that
  file against the code, so run it again after changing a reader, the sets or
  the report's wording. With a key it asks the model once and records the
  answers under `tests/data/recordings/`.
- `uv run python scripts/compare_markers.py` scores what marks an applicant's
  two situation answers, and what reads their five facts, on three sets
  (`tests/data/practice_interviews.jsonl`, `hostile_answers.jsonl`,
  `applicant_facts.jsonl`) and writes `docs/results/recruiter-marks.md`; a
  test checks that file against the code, so run it again after changing the
  marker, the keyword lists, a set or the report's wording. `--sheet` writes
  the owner's marking sheet (never over one with answers in it). With a key,
  `--record --one` makes one call to each model and `--record` records what
  is missing (84 marking calls, 60 reading calls; `--only marks` or
  `--only facts` for one of the two).
- `uv run python scripts/compare_care_readers.py` scores how the care
  coordinator reads a report answer and a client's family's message on two
  sets (`tests/data/care_reports.jsonl`, `care_family.jsonl`) and writes
  `docs/results/coordinator-readers.md`; a test checks that file against the
  code, so run it again after changing a word list, a rule of the
  coordinator's, a set or the report's wording. Nothing in it calls a model
  unless `--record` is given, whatever `.env` holds. With a key,
  `--record --one` makes one call to each model and `--record` records what
  is missing (at most 84 readings and 12 notes; `--only readings` or
  `--only notes` for one of the two).
- `uv run python scripts/run_simulation.py --runs 300` runs simulated agencies
  against the dev database and writes `docs/results/simulation.md`. Add
  `--owner` for a simulated owner and three workers; that prints its counts and
  leaves the file alone. Add `--front-desk` for twelve simulated families an
  agency; that writes `docs/results/front-desk.md` and leaves `simulation.md`
  alone. Add `--recruiter` for ten simulated applicants an agency; that writes
  `docs/results/recruiter.md` and leaves the other two alone (with `--owner`
  it only prints). Add `--coordinator` for a report after every visit, a
  note to the family after it, the weekly question (a week is one day
  there), the clients' families writing in and a simulated owner for care
  cases only; that writes `docs/results/coordinator.md` and leaves the other
  three alone (with `--owner`, `--front-desk` or `--recruiter` it only
  prints). Its lines about visits and reports are one run's numbers: with
  three workers two runs of the same code differ by a few. Add `--rules` for
  a simulated owner who changes the rules in the middle of every run, some
  of the changes bad on purpose, with the simulated owner, twelve families
  and care all on and three workers; that only prints, and writes no file. A plain run with fewer than 2000 runs overwrites the published
  2000-run file: put it back afterwards. **Stop the app first:** its worker takes any agency's
  jobs, so a running app sharing the database can end a simulated day early.
  When the app that is running belongs to another session, do not stop it:
  start a second Postgres somewhere else (the same four commands as
  `dev-db.sh`, another folder and port), run the migrations there with
  `KINSHIFT_MIGRATIONS_URL`, and point the script at it with
  `KINSHIFT_DATABASE_URL`. Copy the published result files aside first
  and copy them back after.
- `uv run python scripts/timelines.py run --out a.jsonl` plays 300 plain
  agencies with one worker and writes each one's timeline, with every id
  replaced by what a seed fixes (`--care` for reports, notes and the weekly
  question on; `--no-notes` with it for reports alone). `... compare
  a.jsonl b.jsonl` compares two such files event for event; `--moments`
  ignores the order inside one moment and `--shifts` compares each shift's
  own steps. It writes nothing under `docs/`. Same warning about a running
  app as `run_simulation.py`. `run --sheet same` has a simulated owner save
  the roster's own sheet again at noon of the first day, `--sheet changes`
  one that changes two caregivers and adds four; `compare --but TYPE`
  leaves steps of one type out of both files and says how many it left out.
- `uv run python scripts/score_sheet.py` scores the roster sheet's reader on
  the writer's messy sheet (`tests/data/roster_sheet.csv`, key in
  `roster_sheet_key.jsonl`) and writes `docs/results/roster-sheet.md`; a
  test checks that file against the code, so run it again after changing
  the reader, a word list or the report's wording. No model, no database.
- `uv run python scripts/the_numbers.py` gathers the plan's twelve targets
  and writes `docs/results/numbers.md` and `src/kinshift/numbers.json` (the
  image holds no `docs/`; `GET /api/results` returns the second). It scores
  every set again, by keywords and by each recording, and calls no model; a
  test checks both files against the code, so run it again after changing a
  set, a scoring function, a recording, a run's JSON or a sentence of
  `results.py`. `--count` first counts the backend's tests and runs the web
  app's (a minute) into `docs/results/by-hand.json`, which also holds the
  landing page's walkthrough, timed by hand. The long runs are not made by
  it: the plain run, `--front-desk` and `--coordinator` each write a `.json`
  beside their report, and that is what it reads.
- `uv run python scripts/explain_misses.py --runs 300` plays the same plain
  agencies and prints, for every visit someone would have said yes to that
  ended with nobody, which of four rows it goes in and what the timeline
  says about it. It only prints.
- `uv run python scripts/run_simulation.py --sheet --runs 300` has a
  simulated owner save a sheet at noon of every run (two changed, four
  added); it only prints, and writes no file. With `--coordinator --owner`
  it runs with care and the simulated owner too.

## Rules the design depends on

- **Code decides, the model only reads and writes.** Model output is a filled-in
  form (intent, which item, or "unclear"). Never let model output change state
  directly.
- **Never call a model while holding a database transaction or lock.** Call it
  first, then open the transaction, lock, re-check that nothing changed, and save.
- **Tenant data goes through `db.transaction(tenant_id)`.** That sets the tenant
  for row-level security. `tenants` and `jobs` are system tables with no
  policies; every other table must get the `tenant_isolation` policy in its migration.
- **State change, event and outgoing message in one transaction.** Use
  `events.record` and `gateway.queue_reply` inside the transaction that made the
  decision. Never send a message directly from a decision.
- **Time comes from the tenant clock** (`clock.now`, or `tenant_now(tenant_id)`
  in SQL), never from `datetime.now()` or bare `now()`, except for worker
  bookkeeping such as `locked_until`.
- **Durations given in real seconds are stretched for scaled clocks** before they
  are stored (see `sandbox.create`).
- **One lock order: the person, then the shift, then the case**
  (`locks.py`). Anything a caregiver or the owner does about a shift takes
  `lock_person` before `lock_shift`, and a case row last, so one person's
  actions happen one at a time and cannot deadlock.
- **What the owner may do is checked twice.** `owner.allowed` lists a case's
  actions for the screen; that is a courtesy. Each action checks again under
  the locks and refuses, in a sentence, if the case has moved on.
- **A timer belongs to one booking.** A shift counts its bookings
  (`shifts.booking`); a reminder or no-show timer carries that number and does
  nothing if the shift has been booked again since.
- **"Say it once" is decided where sends are in a line.** The check made while
  deciding cannot see another transaction's unsaved message, so the send job
  (one at a time per person) checks again.
- **The simulator only sends messages.** It never changes a shift, an offer or
  a timer; its dice are keyed on phone numbers and shift times, never on
  database ids, so a seed gives the same run every time.
- **A bug the simulator finds becomes a failing test first**, named
  `test_found_by_the_simulator_...`, and a row in the spec's amendments table.
- **A query that makes jobs for many rows names its order.** Jobs due at the
  same moment run in the order they were made. Without an `ORDER BY` that
  is the order the rows sit in the table, and Postgres moves rows when it
  reuses space, so the same seed gave two answers on a busy machine (found
  24 Dec 2026). Order by what a seed fixes (a start time, a phone), and by
  the id only last (`shift_monitor._IN_ONE_ORDER`). The same goes for a
  query that tells many people something at once: messages queued at the
  same moment go out in the order they were queued, and an `UPDATE ...
  RETURNING` hands rows back in the order they sit (`_close_other_offers`,
  from week 2, found 25 Dec 2026).
- **"The same seed gives the same run" is checked on timelines, not
  totals, and with the database's clean-up running.** Before the fix any
  two runs differed in the order of same-moment events in about 25 of 300
  agencies while every total agreed. Run the 300 once quietly and once
  with `VACUUM` in a loop beside them, and compare every agency's events
  in order. **Compare whose chat each message is for, too.** The first
  comparison read each event's type, time and reason, and two people told
  the same thing at the same moment in the other order looked the same to
  it; reading the chat as well found 91 of 300 agencies differing. Ids
  differ between runs, so replace them by what a seed fixes (a phone, a
  client and a start time) before comparing. `scripts/timelines.py` does
  both; the two earlier comparisons were written in a scratch folder and
  lost, which is how the second came to be stricter than the first.
- **The front desk decides in a function with no database in it.**
  `front_desk.next_move` takes the enquiry, the checked form, the agency's
  facts and the time, and returns one move. The first rule that applies wins,
  so the order of the rules is the design; change it only with a test.
- **A price is a lookup, never a sum or a guess.** The rate card is in the
  agency's settings. No line for the hours asked means a hand-over. A screen
  shows the API's own line and formats no amount itself.
- **Emergency wording is caught by code before any reader is asked**
  (`front_desk.sounds_like_emergency`), and it errs toward a person. After a
  hand-over the front desk asks that person nothing more.
- **Two steps are tied together by an id, never by having the same time.**
  With several workers a hand-set clock can move between two steps of one
  transaction. A hand-over names its case (`case_id`).
- **A simulated message carries what it means** (`messages.sim`), so a
  simulated family costs no model call. A batch with a typed message in it is
  always read by a reader.
- **The recruiter decides in a function with no database in it too.**
  `recruiter.next_move` takes the application, the checked form, the agency's
  facts and what code can see of the batch (which messages, how many words,
  whether a number was taken out), and returns one move. A "what would you do
  if" answer is the applicant's own words: no reader is asked, and a form
  never answers one.
- **The recruiter tells an applicant no decision, and only the owner's action
  shortlists or closes** (`owner.shortlist`, `owner.close_application`). The
  owner's decision sends nothing: the owner says it in their own words.
- **A mark is the applicant's own words, or it is not a mark.** `marks.check`
  keeps a "found" only with a quote it has found, word for word and as whole
  words, in one message of that answer, and saves the words as the applicant
  wrote them. Keyword matching goes through the same check as a model.
- **Nothing acts on a mark.** No stage, message, order or filter depends on
  one, and there is no total and no rank. The simulator measures it: the
  applications must end number for number as they did before marks existed.
- **A model marks only when it has earned it.** `KINSHIFT_LLM_MARKER_MODEL`
  is its own setting and a key alone turns nothing on. It is set only if the
  model beats keyword matching's kappa against the key and gives no more
  wrong "found" on the hostile answers (`mark_scoring.may_mark`).
- **The test and the instructions have different writers.** The three sets
  were written by writers who never saw the code; a model's instructions are
  written by someone who has not read the set that scores them. A sentence
  from a set is never added to a keyword list or to instructions.
- **An applicant's identity number is never stored.** `gateway.receive`
  replaces seven or more digits in a row, or a PAN-shaped code, before the
  message is saved (`applications.without_id_numbers`), for applicants only.
  A phone number or a pay range typed as one long number is lost too; that is
  the side to err on.
- **No question is asked more than twice, and no saved answer is changed.**
  After the second asking the answer is saved as "not answered" and the
  interview goes on, so every interview reaches a person. An answer, or a
  question given up on, is never overwritten by a later message.
- **A read can be stale.** With two of one person's batches read at the same
  moment, the open question may have changed by the time the second is
  saved. What the messages hold is still saved, but nothing is asked again
  or given up on because of them (`stale` in `recruiter.next_move`).
- **A search for a stored number must not be able to match an id or a time.**
  A random id has seven digits in a row about four times in ten, and a time
  has its fraction of a second. Rule I16 skips keys ending `_id`, `_ids` and
  `_at`, id-shaped and time-shaped strings and plain numbers
  (`simulator.holds_id_number`); a test searches for eight digits or more.
  `jobs` and `tenants` are not fenced by agency, so a search of "every table"
  sees every other test's rows.
- **The coordinator decides in two functions with no database in them.**
  `coordinator.next_move` takes a report, the reading of one batch, the
  agency's facts and what code can see of the batch; `care_family.family_move`
  takes a client's family's messages and the next visit. The first rule that
  applies wins, as at the front desk.
- **A report's problem is the caregiver's own messages, whole.** No summary,
  no category and no severity is written by code. Rule I23 finds every such
  message on a care case for that visit, character for character.
- **Problem wording is caught by code before anything is read**
  (`coordinator.sounds_like_problem`), and it beats the order of turns: with
  an offer waiting, "woh gir gaye" is still the coordinator's. The list errs
  toward a person ("dard nahi tha" is caught). Its headings come from a
  published source cited in spec 010; no sentence from a set is added to it.
- **One chat, the shift first.** With an offer, a reminder or a shift just
  taken away waiting, a reply is the shift monitor's and the report's
  question stands (`coordinator.split`). Known weakness: a typed "haan"
  meant for the report then accepts the offer.
- **After a problem is raised the report asks nothing more.** What the
  caregiver writes next is added to the same case.
- **The family's line belongs to the case.** Its timer carries the case's id
  and sends nothing if the owner closed the case first; "once" is the case's
  own column (`family_told_at`), checked under the locks. Nothing the product
  sends a client's family says anything about health (rule I26, which reads
  the shift monitor's sentences to a family too).
- **An answer from the roster is read under the visit's lock.** "Meena is
  booked" must not be written to the timeline after her cancellation. Rule
  I27 reads who was booked at that point from the shift's own steps.
- **Nothing acts on a report but the case it opens.** The check is each
  shift's own steps with reports on and off, same seeds, in order. A
  simulated caregiver puts a report answer off while anything of theirs is
  unread, so a report message never moves the moment a shift reply is read.
- **A note belongs to one booking and is decided once.** The job that
  decides it carries the report's id (`care_notes.decide`), and "once" is
  the note's own row, which the database refuses twice
  (`visit_notes_one_per_booking`). While a care case of the visit is open
  the note is held; "spoken to the family" on any care case of that visit
  means no note; in quiet hours it waits for six, by one timer. The owner's
  action on a care case queues the note's job and sends nothing itself.
  Rule I28 reads it after every run.
- **A timer that sets the next timer carries its own time.** The weekly
  question's timer carries its week and when it was due, and sets next
  week's from that, never from when it ran. Before it looks for an open
  care case it locks the client's visits of the week (after the person: the
  one order), because a care case opens under its visit's lock.
- **Words written before a question was asked never answer it.** Both go by
  message id (`care_weekly.open_for`, `newest`): a timer can come due in the
  pause before a message is read (found by the simulator, 26 Dec 2026). And
  only a message of ours that went counts as the last thing we said.
- **In the family's function rule 7 comes before rule 8.** Straight after the
  weekly question "theek hai" is its answer, not a thank-you. A thank-you is
  decided by code alone and is never given to a model: it is the one rule by
  which a family's words reach nobody.
- **A care model reads only when it has earned it.**
  `KINSHIFT_LLM_CARE_MODEL` is its own setting and a key alone turns nothing
  on. It is set only if `care_scoring.may_read` says yes on the two sets: no
  more problems lost than the lists, fewer false alarms, no more wrong
  roster answers, thank-yous or "fine"s, at least as many roster questions
  answered. What is scored is what the product does with a message, never
  the model's own answer.
- **Where code and a model disagree, the reading that sends more to a person
  wins** (`coordinator.combine`). A model never makes a reply over twelve
  words, or one with a "but" in it, a plain answer, and the twelve are
  counted on the report's part of a batch. A model is not asked about what
  a list caught, a simulated message, a held chat, a reply that is only the
  shift monitor's, or a report with no question open.
- **The note's writer sees no name.** Its brief has a blank for each name and
  code puts the names in (`drafts.note_brief`, `drafts.filled`); a note
  whose names could be mistaken for each other or for a blank keeps its
  fixed sentence. The check's seventh rule: no word about how anyone is, and
  "as usual" only together with "told us", only when the caregiver said so.
- **A set is opened last.** The two care sets were written before the code
  and opened only after the lists and the instructions existed. A test
  searches every sentence of both sets in the source.
- **With three workers a run does not repeat.** Who goes first at one moment
  is the machine's, not the seed's: two runs of the same code differed in 32
  of 300 agencies (26 Dec 2026). A comparison that must be exact (notes on
  against off, quiet against `VACUUM`) is made with one worker. Two runs
  that agree to the number may be one run read twice: look at the seconds.
- **Two things wrong at once test only the first.** A draft with no "as
  usual" and no "told us" never reaches the second rule, and a "but" in a
  six-word reply is hidden by the length. Give each rule a case where it is
  the only thing wrong. A guard against a race is tested by putting the
  state the race leaves in place by hand (spec 011's breaks found all three).
- **A lock that is taken gets a test that waits on it.** Hold the lock in one
  transaction, start the action, see that it has not finished, let go, see
  that it finishes. Three locks in spec 010 had no such test until a
  deliberate break could not be noticed by anything.
- **A test for a bug is run before the fix, and must fail.** The first test
  for the order bug of 25 Dec moved the rows in two ways that cancelled out
  and passed against the broken code.
- **A model's words are sent only after code has checked them.** The writer is
  given a brief of checked facts and the fixed sentence, never what a person
  typed. `drafts.check` runs six rules in order; a draft that breaks one is
  dropped, never tried again, and the fixed sentence goes. Hand-overs and
  emergencies are never worded. The shift monitor sends fixed sentences only.
- **Wording happens in the send job, before any lock.** The fixed sentence is
  already saved with its brief, so a writer that is slow, down or wrong costs
  nothing but the wording. "Say it once" compares fixed sentences, not wordings.
- **What code can see for certain, code decides.** Which script a family
  wrote in is checked by code (Devanagari is Hindi; Latin letters never are),
  whatever the reader says. A number a reader writes in quotes ("3") is still
  that number. Both were found by the first live call: a model can be right
  and still not fit the form.
- **Every model call is counted twice and recorded once.** `spend.Budget.take`
  counts it against the sandbox's cap and the site's daily cap, or against
  neither; `model_calls` keeps what it cost and has no column for text.
- **No test can reach a model.** `tests/conftest.py` empties the model
  settings, because `Settings()` reads `.env`, where the owner's key is. A
  test that wants a model passes a scripted one. It also puts a stand-in
  where a provider's client is made (`llm.client_for`) and fails any test
  that asked it, because a test that passes a made-up key of its own gets
  past the empty settings.
- **A recording belongs to its prompt.** Recorded model answers are found by
  the instructions plus what the model was shown. Change a prompt and the
  recordings must be made again with a key; they never replay silently.
- **A stop is not time passing.** A running worker renews one row once a
  second (`worker_heartbeat`, `heartbeat.py`), from a task of its own so a
  slow job does not delay it. A worker that starts and finds the row more
  than five seconds old does this before it takes any job, in one
  transaction that locks the row: deletes the sandboxes whose real time is
  over, holds every other fast clock back by the silence (never past its
  newest step, never past its own start, never for under a second), makes
  the jobs left "running" ready, and records one `sandbox.resumed` step per
  clock held. A start that fails is tried again; no job is taken first.
- **Only the app's worker leaves a mark.** `Worker.run_forever` beats and
  starts like this; `run_once` and `run_until_idle` do neither, so a test or
  a simulation can never hold a clock. Every time in it is the database's
  own (`now()`), because on the live site the app and the database are two
  machines. A real clock and a clock set by hand are never held.
- **A seeded person has their chat row from the seed** (`('sim', their id)`,
  the row `gateway.conversation_for` would make). Someone who writes in
  first (an applicant, a new family) gets theirs with that first message.
- **A test that "X is never done to Y" puts Y where X would be done.** Three
  deliberate breaks (a real clock held, a clock set by hand held) got past a
  test whose agencies were a moment old, and so were left alone by another
  rule. This is "two things wrong at once" from the other side.
- **A migration's test names its migration, never "head".** The test for
  0012 migrated to the newest and failed the day 0013 was written.
- **The owner's rules are read once for a decision, and a change touches
  nothing that exists** (`rulebook.py`, spec 013). A shift's row comes with
  its agency's rules (`shift.rules`), so a wave takes its size, who may be
  asked and the next wait from one reading. A wave already sent, a timer
  already set, a deadline, a price told, a time offered, a callback booked
  and a note or line moved to the morning all stand. No constant for a
  wave, a wait, a search time or a quiet hour is left in the code: read
  `rules`.
- **A change of the rules is checked whole by a function with no database
  in it** (`rulebook.check`), and one bad part saves nothing. A problem is a
  sentence that names the rule and what it may be, and repeats nothing that
  was sent. A whole number is `type(value) is int`: `True` and `10.0` are
  not numbers anyone typed.
- **The save locks the agency's row `FOR NO KEY UPDATE`, never `FOR
  UPDATE`.** Every row an agency owns points at that row, so `FOR UPDATE`
  makes every insert of a step, an offer or a message wait for the save.
  A save carries the version its maker read and is refused if the rules
  have moved on.
- **A step says which rules it read only from version 1**
  (`Rules.stamp`), and a step that depends on the time of day also says
  when it read the clock (`stamp_at`, `decided_at`). With nothing changed
  no step has either key, which is what lets a timeline be compared with
  one made before the rulebook existed.
- **A limit on what one person is sent is decided twice, and an offer is
  tied to its message by an id** (`offers.message_id`, migration 0014). The
  wave counts offers whose message is queued or sent; the send job, holding
  the person's lock and then the shift's, counts the others that went, and
  withdraws an offer that would be over (`shift_monitor.over_the_limit`).
  An agency with no limit takes no lock there. The window is any 24 hours
  from when the offer was made, never a calendar day.
- **A rule checked after a run is judged by the rules its step names**
  (`simulator.rules_by_version`, `rulebook.rules_at`), never by the rules
  now. Each version is rebuilt by taking changes back from the rules now,
  so a comparison with a change's old value can never fail: compare its new
  value with what the next change found.
- **A test that waits on a lock says what has not happened yet.** "The
  action has not finished" passed with the lock taken out of
  `over_the_limit`: the send had gone, and something after it was what
  waited. Assert the state the lock protects (the message is still queued),
  then let go (spec 013, break m18).
- **A by-hand case says that exactly one rule speaks.** The first by-hand
  case for I33 put a second offer into a wave of one and broke I32 as well
  (`tests/test_rules_checked.py`, `broken`). And where it can, the broken
  state is made by the product's own code with one guard taken away
  (`never_quiet`), so the step types and keys a rule reads are the ones the
  product writes: a rule that reads a name nothing writes passes for ever.
- **A visit that waits for a family has been given to nobody** (spec 014,
  `approvals.py`). Its status is `awaiting_family`, no caregiver is on its
  row, its booking number has not gone up and it has no reminder or no-show
  timer. The caregiver's offer is `kept`; kept counts as booked when the
  agent looks for a clash (`clashes_with_kept_shift`). With the rule off
  (every agency until its owner turns it on) nothing of this runs: the
  check is the 300 plain and 300 care timelines, event for event.
- **Silence is never a yes, and neither is anything but a short plain yes.**
  A wait ends in exactly one way (`approvals._end`); one the family did not
  settle in its time is a case for the owner. The decision at a yes is
  seven lines with no database (`approvals.next_step`).
- **A family's answer is read by code alone, and twice.** It counts only if
  it was written after the question went (by message id) while the
  question is the last thing we said to them; it is read before the lock
  and again under it. Emergency, problem and complaint wording still win.
- **"One question at a time for a family" is the database's.** The wait's
  row is made before the question, with `ON CONFLICT (family_id) WHERE
  state = 'asked' DO NOTHING`; the one that loses goes to the owner as
  `already_asked` and asks nothing. Two yeses read at the same moment
  cannot see each other, so code alone could not keep it.
- **The line behind a kept visit is looked at in a job of its own**
  (`approval_line`), each caregiver under their own lock and then the
  visit's, in the order they said yes. The transaction that ended the wait
  holds one person's lock and takes no second.
- **A new state is taken to every old rule that lists states.** Rule I9,
  from week 5, called a "yes, but" given during a wait a case about
  something settled (found by the simulator, 28 Dec 2026, 11 of 300
  agencies; the product was right). I3 and I9 are the two that list visit
  states.
- **A lock test waits on what `pg_locks` shows, never on a sleep**
  (`queued` in `tests/test_approval_locks.py`). A sleep of 0.4 seconds
  failed on unbroken code on a busy laptop, in the control run before the
  breaks, where every later "noticed" in that file would have been false.
- **A count the simulator has only ever given as nought is a path no run
  has taken.** No simulated caregiver backed out of a kept visit until one
  in twelve was made to (`sim_approvals.backs_out`). Reached once each in
  300 agencies, so resting on their by-hand tests: the owner taking over a
  family's chat during a wait, and a yes arriving while that chat is
  already the owner's.
- **No product code changes while a break run is going, and after one,
  the control again.** A simulated habit added in the middle of spec 014's
  break run (the caregiver who backs out) made one older test fail on
  unbroken code, by its seed; with `-x` that test then "noticed" 44 breaks,
  and 28 of them were noticed by nothing. One test's name on 44 lines is
  how it was found. After changing what a simulated person does, run every
  test file that turns the simulation on, not the ones that came to mind.
- **A test of "this never happens by chance" picks the seed by which it
  would.** Eleven simulated caregivers in twelve never back out, so "nobody
  backs out with the habit off" passed with the guard taken away
  (`backing_out(agency, True, simulated=False)` in
  `tests/test_approval_found.py`).
- **After changing what an API returns, `grep -rln` the tests for the
  module, and run every file it names.** The `choices` key was run against
  the rulebook's three files; a fourth (`test_approval_rule.py`) writes a
  rule out key by key and failed in the whole run 37 minutes later.
- **A second look under a lock is tested through the lock.** Hold it, start
  the action, wait until `pg_locks` shows it waiting, change the state in
  the holder, let go (`behind_the_visits_lock`). Five such looks in spec
  014 could each be taken out without a test noticing.
- **A sheet is read and planned by two functions with no database in
  them** (`sheet.read`, `sheet.plan`, spec 015), and looking saves nothing.
  The second call carries the sheet again with the plan's fingerprint;
  nothing is stored between the two. The fingerprint is the plan's inputs
  (the rows read, every caregiver, and anybody else whose number is in the
  sheet), never its outputs.
- **A person is their ten digits, and a stored number is never rewritten**
  (`sheet.ten_digits`): the simulator's dice are keyed on phones. The
  database's unique rule is on the characters of a number, so "is this
  number taken" looks for the digits first and then inserts with `ON
  CONFLICT DO NOTHING`. Rule I41 reads it after every run.
- **A sheet is saved one person to a transaction,** in the order of their
  numbers, each change under that person's lock with their row read again
  (`sheet.save`). It never holds two people's locks, so a save can stop
  halfway and saving again finishes it. A sheet never removes anybody and
  never touches a visit, an offer, a timer or a message.
- **`None` in a sheet's row is "the sheet does not say"** and changes
  nothing about anybody. An unknown word for gender or shift refuses the
  row; an unknown area is a note. An identity column is not read at all,
  and an identity word anywhere in a heading wins over a known word in it.
- **A change to a person is taken to every old rule that reads a person.**
  A rule checked after a run reads a caregiver as they were at the step it
  judges (`simulator.roster_changes`, `as_it_was`, `names_had`): the step
  `roster.person_changed` holds old and new. With the rules reading people
  "now", 101 of 300 agencies with a sheet at noon "broke" I4, I26 or I27
  and the product was right in each (29 Dec 2026). Exact only with one
  worker: a wave can read the roster just before a save and write its
  `offer.sent` step just after.
- **A set that has been opened and mended against is no longer blind.**
  The roster sheet found two faults in the reader's rules; both were
  mended, test first, and the blind score is kept word for word in the
  report (`sheet_scoring.FIRST_READING`). A heading or a cell of the sheet
  is never the fix.
- **"No sentence of the set is in the source" cannot be asked of a set of
  cells.** A sheet has a cell that says "F". Freeze the word lists before
  the set is opened (`tests/data/roster_sheet_lists.json`) and fail on any
  word added since that is in the set.
- **Each break's old text must match exactly once.** The sheet's 409 and
  the rules' 409 are the same line; without the assertion that break would
  have been made in the wrong endpoint and "noticed".
- **A reply is tied to its message by an id the transaction carries**
  (`gateway.answering`, spec 016). The five places that save a turn say
  which message they are answering, once; the `answers` column's default
  reads it, so no caller of `queue_reply` changed. An offer of a later wave,
  a reminder and a timer's message answer nothing. Never "the next message
  in the chat".
- **A reply's time is the database's real `now()`,** never the agency's
  clock (`messages.went_at` beside `sent_at`). `reply_times` is a system
  table like `jobs`: five small columns, no text, no id of anybody, no
  policy, and it outlives the sandbox. No row for a held chat, the owner's
  own words, or an agency whose clock is set by hand.
- **A number is published with its verdict, and a target that is not met
  says so** (`results.py`). Four verdicts: met, not met, not measured as
  promised (made another way than the plan said, whatever the number), not
  measured yet. Two sets are never added into one percentage. Nothing is
  tuned to move a number in the spec that measures it.
- **A price is a lookup with its source and the day it was read**
  (`llm.PRICES`, `llm.RUPEES`). A model with no line has no cost: "not
  measured", never nought.
- **A table that belongs to no agency is shared by every test.** A test of
  `reply_times` works out what it expects from the whole table, or writes
  on a channel nothing else writes. The endpoint's test passed alone and
  failed beside the reply-time tests (found by the break run's control,
  30 Dec 2026).
- **A script is never named after one of Python's own modules.**
  `scripts/numbers.py` hid `numbers` from everything it imported and the
  database driver would not load.
- **A secret that signs somebody in is kept only as its hash, and is in no
  job.** A link's token and a session's token are SHA-256 hashes in their
  tables (`owners.py`, spec 017). A job's payload is a row, so the sign-in
  mail is sent by a task of the request that holds the token in memory.
- **An email address is in one table** (`owners`): never in an event, a
  job, a log line or anything a model is shown.
- **"Send me a link" answers the same for every address,** and its limits
  are counted before the list of owners is read. A link is used by a
  `POST`, never by being opened.
- **A request finds its agency in one function** (`current_tenant`): an
  owner's session first, then a sandbox's cookie.
- **A system table is left out, by name, of the week 9 test that reads
  every table by agency** (`_rows` in `tests/test_stop_and_start.py`). It
  failed for `reply_times` and again, hours later, for the owners' three.
- **A test that a cookie is set reads what the cookie says.** HttpOnly,
  SameSite, Secure and its age could each be taken away unnoticed.
- **Demo and test data is invented.** No real names with phone numbers, no data
  from any employer, and no real customer conversations.

## How work is done here (asked for by the owner, 13 Dec 2026)

- **Spec first.** Write the spec in `docs/specs/NNN-name.md` (format in
  `docs/specs/README.md`) and get it approved before writing code.
- **Test first.** Turn each acceptance check into a failing test, show it
  failing, then write the code. Do not add behaviour without a failing test.
- **Teach while building.** The owner wants to learn from this project, not
  read about it afterwards. Explain each decision and its alternatives as it is
  made, and end every week with a debrief in `docs/learn/` like
  `week-1-debrief.md`: what was built, every decision and why, what went wrong,
  honest weaknesses, interview questions, and exercises.

## Design

Read `DESIGN.md` before any UI work and follow it exactly. Use only its tokens:
no raw hex, no off-scale spacing, no Tailwind colour classes. One primary button
per screen. Real words and real states, never placeholder text or invented
numbers. Build one slice, screenshot it at 390 and 1440 wide into `.review/`,
read the screenshots and critique them against `DESIGN.md` before going on. If a
design mistake repeats, add the rule that prevents it to `DESIGN.md`.

## Web app

- `web/AGENTS.md`: this Next.js is newer than most examples; read the bundled
  docs in `web/node_modules/next/dist/docs/` before using an API.
- The pages decide nothing. They show what the API returns and send what the
  visitor did; anything that looks like a decision belongs in Python.
- Limits on strangers are kept in memory, so they are right only with one process.
- Dialogs are the Radix primitives (`radix-ui`) wrapped in `Dialog.tsx` with
  this app's tokens. shadcn's installer is not run.
- A chat scrolls inside its own box (`useNewestInView`), never with
  `scrollIntoView`, which also moves the page.

## Conventions

- SQL is written by hand with `sqlalchemy.text`. asyncpg runs one statement per
  call, so migrations list statements one by one.
- Tests use a real Postgres and connect as the app role, like the application.
- Tests are named for the behaviour they protect.
- The product that inspired this one is never named in code, docs or commits.
- Chat only: no AI phone calls.

## Where things stand

- **Week 1, done:** schema, per-tenant clock, job queue, event log, outbox,
  gateway, demo agency, sandbox, API and a plain test page.
- **Week 2, done (spec 001):** the shift monitor refills a cancelled shift:
  router, reader and interpreter, ranking, offers in waves, confirm exactly one,
  escalation, simulated replies, and a demo button on the test page.
- **With no `KINSHIFT_LLM_API_KEY`** the sandbox reads messages by keywords
  (`RuleBasedReader` for caregivers, `KeywordDeskReader` for the front desk)
  and sends fixed sentences. The key is the owner's personal one, never an
  employer's. **It is in `.env` on the laptop since 23 Dec 2026, so the app
  and every script that builds `Settings()` there now call the model:** pass
  `KINSHIFT_LLM_API_KEY= KINSHIFT_LLM_MODEL=` to anything that should not.
- **Week 3, done (spec 002, and section 6 of spec 001):** six holes in week 2
  fixed; reminders, confirmation, check-in, no-show and check-out; simulated
  caregivers with fixed habits; a scenario runner and eight rules checked after
  every run (`simulator.py`, `tests/test_invariants.py`); a no-show button on the
  test page.
- **Week 4, done and live (spec 003):** the web app in `web/` (Next.js static
  export served by the API): a landing page where the visitor plays the
  caregiver in a live chat, and a sandbox screen. Limits on strangers, a
  Dockerfile and CI. Deployed 22 Dec 2026 on the owner's Azure for Students
  credit: one small machine in India South Central (app + Caddy in Docker) and
  Azure's managed Postgres, in the resource group `kinshift`. The free hours
  end 12 months after the subscription started. The old test page is gone.
- **Deploy access** is the SSH key `~/.ssh/kinshift_azure` on the owner's
  laptop. Database passwords exist only in `/opt/kinshift/.env` on the machine;
  never print that file.
- **Known problem on this laptop:** the installed Chrome quits 30 seconds after
  the browser tests start it, so any run over 30 seconds fails. Cause unknown.
  The fix is `npx playwright install chromium` and dropping `channel: "chrome"`
  from `web/playwright.config.ts`, once the owner approves the download.
- **Fixed 27 Dec 2026 (spec 012): a stop of the app is no longer time
  passing in a sandbox.** Until then a sandbox's clock kept running while
  the app was stopped, and a stop of ninety seconds (ninety sandbox minutes)
  opened all eight of a morning's visits for "no confirmation", lost every
  arrival and told nobody: an overdue deadline ran before the message that
  beat it was read. Every deploy was such a stop. Now see the rule "A stop
  is not time passing" above. What is still true: **moving a sandbox's clock
  hours at once by hand is not a stop** and still gets visits wrong, because
  nothing holds a clock that a test moved. In a test, move a sandbox's clock
  to its next timer (`_play` in `tests/test_a_stop_before_the_visits.py`),
  or a few minutes at a time.
- **Week 5, done, pushed and deployed 25 Dec 2026 (spec 004):** cases (one
  thing waiting for the owner), the owner's actions (assign, search again,
  close unfilled, accept or turn down a "yes, but"), taking over a chat and
  handing it back, asking again people who never got to answer, the "fillable"
  measure fixed, a simulated owner, and the `/console` screen. Migrations 0004
  to 0006 are new: the deploy runs them. `docs/learn/week-5-debrief.md` has
  the decisions and the weaknesses.
- **Week 6, first half, done, pushed and deployed 25 Dec 2026 (spec 005):** the
  front desk with fixed sentences. A stranger writes in and becomes an
  enquirer with one open enquiry; a reader fills a form (keywords without a
  key), code checks it, `next_move` decides, and the turn is saved under the
  person's lock. Price from the rate card, two callback times, one booked;
  hand-overs open a chat case. The owner closes an enquiry as won or lost.
  Simulated families, rules I11 to I14, `/enquiries`, "Write as a new family"
  on `/sandbox`. Migration 0007 is new. The decisions made while building are
  in section 6 of the spec.
- **Week 6, second half, done, pushed and deployed 25 Dec 2026 (spec 006,
  approved 23 Dec 2026):** a model reader for the front
  desk, a writer that words four kinds of reply from a brief, the check on
  each draft, wording in the send job, the caps, `model_calls`, rule I15, the
  two scored sets, `/api/reading`, and the page wording. Migration 0008 is
  new. Section 7 of the spec has the decisions made while building;
  `docs/learn/week-6-debrief.md` has the rest.
- **First live calls, 23 Dec 2026, on the laptop only.** The owner's key is
  from Groq; `openai/gpt-oss-20b` reads and `openai/gpt-oss-120b` words
  (`README.md`, "Using a model"; reasons in spec 006, section 7). Both scored
  sets are recorded under `tests/data/recordings/` (95 readings, 8 drafts) and
  the model's scores are in `docs/results/front-desk-readers.md` beside the
  keywords'. The debrief, sections 2 and 5.18 to 5.21, has what it showed.
- **Weeks 5 to 7 went live on 25 Dec 2026** (`./scripts/deploy.sh`, after CI
  was green on `1c77c5e`). Migrations 0004 to 0010 ran on the live database
  for the first time. Checked in a browser the same day: the landing chat
  fills a shift, a new family is told the night rate, `/console` and
  `/enquiries` load, `/api/applications` answers. The live site reads by
  keywords: the key lines are not on the machine. The redesign in `web/`
  is not in that deploy; it is still uncommitted in the other session.
- **A new step the backend records needs its words in
  `web/src/lib/timeline.ts` in the same commit.** CI's web job reads the
  backend's event types and failed on 25 Dec 2026 for three of week 7's.
  The same goes for an action `owner.allowed` can list and
  `web/src/lib/cases.ts`. Its test does not look for `application.` steps.
- **Week 8, first half, built 25 and 26 Dec 2026, pushed 27 Dec 2026, not
  deployed (spec 010, approved 25 Dec 2026):** the care coordinator's report after a visit.
  `coordinator.py` (reading an answer by counting words, the problem list,
  `next_move`, whose turn it is in one chat), `reports.py`,
  `care_family.py` (the family's one line, and a client's family answered
  from the roster), `sim_reports.py`, migration 0011, rules I22 to I27,
  `run_simulation.py --coordinator`, `docs/results/coordinator.md`. No model
  is called anywhere in it and there is no screen. Section 7 of the spec has
  what changed while building; `docs/learn/week-8-debrief.md` has the rest.
- **Week 8, second half, built 26 Dec 2026, pushed 27 Dec 2026, not deployed
  (spec 011, approved 26 Dec 2026):** the note a family gets after a visit (`care_notes.py`,
  migration 0012, `shifts.left_by`), the weekly question (`care_weekly.py`),
  a family's reply to it and a thank-you that opens nothing (rules 7 and 8
  of `care_family.family_move`), simulated families who thank us and
  answer, rules I28 to I31, two scored sets, `care_scoring.py`,
  `scripts/compare_care_readers.py`, `docs/results/coordinator-readers.md`,
  a model that reads beside the lists (`llm.ModelCareReader`,
  `care_reading.py`) and a writer for the note (`drafts.note_brief`, a
  seventh rule in `drafts.check`). The API returns a report's note and the
  weekly questions; there is no screen. Section 7 of the spec has what
  changed while building; `docs/learn/week-8-second-half-debrief.md` has
  the rest. Migrations 0011 and 0012 have run only on test databases and a
  private one.
- **The care sets were recorded on 27 Dec 2026 (check 326) and
  `openai/gpt-oss-20b` may read.** 60 readings and 12 drafts are under
  `tests/data/recordings/`, not committed yet. On the two sets it lost no
  problem, raised 12 false alarms against the lists' 18, lost none of the
  11 complaints or weekly problems to a roster answer against the lists'
  2, and all 12 note drafts passed the check. `KINSHIFT_LLM_CARE_MODEL` is
  still empty, so nothing reads with it: the line in `.env`, and on the
  live machine, is the owner's. Still to record: the recruiter's sets
  (check 209), the front desk's again (checks 148 and 149), and the
  caregivers' 42 replies with checks 130 and 131. One a day: each model
  allows 100 calls a day.
- **The word lists' first reading scores (26 Dec 2026, no model,
  `docs/results/coordinator-readers.md`).** All 24 written problems reach
  the owner, 11 of them only because the reply was too long to be a plain
  answer. 18 of the 24 answers with no problem in them reach the owner too
  (none tells a family anything). 18 of 36 family messages end as the key
  says, and 2 of 11 complaints or weekly problems are answered from the
  roster, so that nobody reads them (f17, f32). Not fixed: their sentences
  are never the fix. The simulated run's 100% is still about steps; do not
  quote it as a reading score.
- **Week 8's commit took only this session's lines of
  `web/src/lib/timeline.ts`** (GitHub's file plus the words for the new
  steps, staged with `git update-index --cacheinfo`, the working file
  untouched). The working file still differs from the commit in two ways
  that are the other session's to settle: its `longDate` lines, and the old
  `timeOf`. GitHub's `timeOf` ends in `.toLowerCase()` (commit `9af92bf`,
  made outside this folder); committing the working file whole would undo
  that.
- **Decided by the owner, 27 Dec 2026, for week 10:** a family approving a
  replacement (spec 014, approved that day as written), then the roster sheet as a pasted CSV (spec 015, approved 29 Dec 2026 as
  written and built that day). Telegram, voice notes and sign-in for owners all stay in the plan:
  the numbers and Telegram in week 11, voice notes, sign-in, the write-up
  and the video in week 12; if it slips, sign-in goes first, then voice
  notes. Briefs for three screens (rules, applicants, care) were sent to the
  other session that day; each screen is agreed with the owner there. The
  rulebook is still not deployed. The plan is
  `~/.claude/plans/week-2-yes-plan-wiggly-lark.md`.
- **Week 10, first part, built 27 and 28 Dec 2026, pushed 29 Dec, not
  deployed (spec 014, approved 27 Dec 2026):** a family approves a
  replacement. `approvals.py`, the tenth rule (`family_approval`, off or 5
  to 60 minutes), migration 0015, the family's answer in
  `care_family.family_move`, the owner's two actions (`owner.confirm_kept`,
  `owner.let_go`) with their words in `web/src/lib/cases.ts`, simulated
  families and a caregiver who backs out (`sim_approvals.py`), rules I37 to
  I40, `run_simulation.py --approval`. No screen. Section 7 of the spec has
  what changed while building; `docs/learn/week-10-debrief.md` has the
  rest. **Deploy only when the owner asks:** it would be the rulebook's
  first deploy too, and would run migrations 0014 and 0015 on the live
  database for the first time. Check 453 is made after it.
- **Checked 28 Dec 2026 (spec 014):** 3,288 tests (the last whole
  run passed 3,287 and one test was mended after it; the 20 files that read
  the rulebook or the approval code, 875 tests, pass since);
  with the rule off the 300 plain and 300 care
  timelines are the same event for event as before (97,129 and 206,719
  events), quiet and beside `VACUUM`; 300 agencies with the rule on broke
  no rule (991 visits kept, 987 families asked, 543 yes, 130 no, 374 waits
  lapsed to the owner, 63 caregivers backed out); 300 with rules changing
  broke none; one worker and the same seeds twice gave the same 118,620
  events.
- **Deliberate breaks, spec 014:** 168 made, 137 noticed, 31 not (each has
  a test now in `tests/test_approval_found.py`, seen failing against its
  break; on the last run all 168 are noticed). None was a fault in the
  product. Five were a second look under a lock, four a job that runs
  twice or late, four "which one", five a rule after a run that was never
  the only thing wrong. The first run said 3, not 31 (the rule "No product
  code changes while a break run is going", above).
- **The break harness for spec 014 was in a scratch folder** and will not
  outlive it. What is worth keeping is its shape: a list of `(name, file,
  old text, new text)`, each asserted to match once, a fresh copy of
  `src/kinshift` per break, `PYTHONPATH` on the copy's parent, `-x`, the
  files that see the module first, a log of which test noticed, and a
  control with no break before and after.
- **Week 10, second part, built and pushed 29 Dec 2026, not deployed
  (spec 015, approved that day):** the roster sheet. `sheet.py`
  (`read`, `plan`, `look`, `agreed`, `save`, `apply`, the two sheets going
  out), four endpoints under `/api/roster`, four `roster.*` steps with
  their words in `web/src/lib/timeline.ts`, `sheet_scoring.py`,
  `scripts/score_sheet.py`, `docs/results/roster-sheet.md`, `sim_sheet.py`,
  rule I41, and I4, I14, I15, I26, I27 and I28 reading a caregiver as they
  were. No migration and no screen. Section 7 of the spec has what changed
  while building; `docs/learn/week-10-second-half-debrief.md` has the rest.
- **The writer's sheet, scored 29 Dec 2026:** of 41 rows a careful person
  reads, 6 as the key, 19 with a detail left empty, 7 wrongly read, 9
  refused; 22 of the 23 rows nobody should use are refused. **Open, the
  owner's decision:** its area heading joins two known words with a join
  word, so the column is not read and 25 of 32 rows lose their area. Do
  not split headings at join words because of this sheet: grow the reader
  from elsewhere and score it on a sheet written afterwards.
- **Deliberate breaks, spec 015:** 173 made, 140 noticed, 33 not. 32 have
  a test in `tests/test_sheet_found.py`, seen failing against its break;
  one nothing can notice (the sort at the end of `sheet.read`; it stays,
  with a comment). None was a fault in the product. Nine were a cell
  written a way no test wrote it, seven "which one, in what order", five
  the edge of a limit or a day. The one that mattered: a number that stops
  being a family's between the look and the save was not in the
  fingerprint.
- **The rules screen (`/rules`) was committed from this session on
  29 Dec 2026, at the owner's word,** with the other session's other
  uncommitted web files and `DESIGN.md`: the web app's 626 unit tests,
  lint and the type check passed first; the build and the browser tests
  were not run here. It is the other session's work and stays its to
  change. Pushed that day; CI, which builds it and runs the browser
  tests, was green on `b7fbe53`. Not deployed.
- **Checked 29 Dec 2026 (spec 015):** 3,616 tests pass in one whole run
  (35 minutes), `ruff check .` is clean and the web app's 626 unit tests
  pass. The roster's own sheet saved again at noon: the 300 plain
  timelines are the same event for event apart from the 300 save steps
  (97,129 events compared, one worker). A sheet that changes two and adds
  four at noon: 0 of 300 agencies broke a rule with one worker (108,011
  events, the same seeds twice the same event for event) and 0 of 300
  with care, the simulated owner and three workers (238,997 events).
- **The break harness for spec 015 was in a scratch folder too.** Its
  shape is the one written down for spec 014, plus two things: the test
  file for what breaks found goes just before the file that checks a
  published results file (so a behaviour test fails first), and a break
  that is not first to be noticed by its own test is made again in a
  fresh copy and run against that test alone.
- **No simulated save has ever skipped anybody** (300 sheets, 0 skipped).
  The three ways to be skipped (changed since, number taken, sandbox full)
  rest on tests that put the state in place by hand and through the lock.
- **Week 11, first part, built 30 Dec 2026, not committed, not deployed
  (spec 016, approved that day as written):** the numbers. `results.py`
  (the plan's twelve targets, four verdicts, `gather`, `collect`),
  `scripts/the_numbers.py`, `docs/results/numbers.md`,
  `src/kinshift/numbers.json`, `GET /api/results`, `reply_times.py` with
  migration 0016 (`messages.answers`, `messages.went_at`, the table
  `reply_times`), `gateway.answering`, late replies and misses counted in
  `simulator.py`, `llm.PRICES` and `llm.RUPEES`, tokens kept in a
  recording. No new step and no screen: the brief for a results page is
  section 10 of `docs/learn/week-11-debrief.md`, the other session's once
  the owner agrees it. Section 7 of the spec has what changed while
  building. Telegram is spec 017.
- **The twelve on 30 Dec 2026:** six met (landing 23 s, no double
  confirmation in 2,000 agencies, enquiries 2,016 of 2,016, no word about
  health in 300 agencies, 24 of 24 problems reach the owner, 4,330 tests),
  two not met (fillable shifts filled 96.3% against 98%; emergencies
  passed on by keywords 6 of 12), two not measured as promised (messages
  understood: six sets, never added up; kappa 0.55 is against the key, not
  the owner), two not measured yet (reply time starts on the live site
  with migration 0016; cost has 2.90 readings a refilled visit and a
  price, and no tokens until the caregivers' 42 replies are recorded,
  check 520).
- **Why the 305 fillable visits were missed (2,000 agencies):** 241 wholly
  the simulator's late replies, 60 a caregiver whose usual time to answer
  is longer than the search, 4 never asked. 270 late yeses came after a
  search had ended with nobody. Reopening a search for such a yes would
  move measure 2, and is a spec of its own: do not tune it inside 016.
- **The recruiter's sets were recorded on 30 Dec 2026 (check 209).**
  `openai/gpt-oss-120b` marks with kappa 0.89 against the key (keywords
  0.55) and 21 wrong "found" on the hostile answers (keywords 64), so
  `may_mark` says yes; `KINSHIFT_LLM_MARKER_MODEL` is still empty and is
  the owner's line. `openai/gpt-oss-20b` read every fact right in 59 of 60
  turns (keywords 34). The two recording files are not committed yet.
- **Deliberate breaks, spec 016:** 99 made; of the first 97, 66 were
  noticed and 31 not. 29 have a test in `tests/test_found_016.py`, seen
  failing against its break; two nothing can notice (the answering
  setting made the connection's: the driver resets it; the cache's exact
  sixtieth second). None was a fault in the product. Four were "which
  message of a batch", nine the exact edge of a target. The fault that
  was found came from the 2,000 agencies, not a break: a late yes whose
  offer was later `cancelled` was counted as "anything else".
- **The 2,000 agencies take 18 to 20 minutes now** (612 s on 24 Dec), on
  a laptop running other things; every measure of the 24 Dec run came out
  the same to the number.
- **Week 11, second part, built 30 Dec 2026, not committed, not deployed
  (spec 017, approved that day; asked for ahead of Telegram, which is now
  spec 018):** sign-in for owners by an emailed link. `owners.py`,
  `mail.py`, migration 0017 (`owners`, `signin_links`, `owner_sessions`),
  four endpoints (`/api/signin`, `/api/signin/use`, `/api/signout`,
  `DELETE /api/owner`), `sandbox.keep` (a kept agency on real time),
  the step `agency.created`. No page: the brief is section 9 of
  `docs/learn/week-11-second-half-debrief.md`. Section 7 of the spec has
  what changed while building.
- **No mail has ever been sent.** The owner makes the Azure mail resource
  and adds the `KINSHIFT_MAIL_*`, `KINSHIFT_OWNER_EMAILS` and
  `KINSHIFT_SITE_URL` lines themselves (debrief, section 8). Check 552 is
  after a deploy the owner asks for. On the laptop `KINSHIFT_MAIL_PRINT=1`
  prints the link.
- **A kept agency has the sandbox's three caps for life** (60 model calls,
  300 typed messages, 200 owner actions) and no new visits after its
  seeded week. Both are known and not fixed.
- **Deliberate breaks, spec 017:** 81 made, 71 noticed, 10 not; each has a
  test in `tests/test_found_017.py`, seen failing against its break. None
  was a fault in the product.
- **"Held" means a chat the owner has taken over** (`gateway.held`, a
  message's status). Spec 014 never says a visit is held: a visit waits for
  the family and is kept for a caregiver. Keep the two words apart in code.
- **Decided by the owner, 27 Dec 2026, for week 9:** week 8 is deployed only
  after a stop of the app no longer counts as time passing in a sandbox
  (spec 012, done); then the rulebook (spec 013): the owner's own rules for waves,
  waits, quiet hours, the rate card and a daily limit on offers, with an API
  and no screen. This session runs the recordings, one a day, one live call
  first. A family approving a replacement gets its own spec later. This
  folder commits as `anushkarajput-dev` since that day, and `origin` is the
  renamed account's address.
- **Week 9, first part, built 27 Dec 2026 (spec 012, approved that day):**
  `heartbeat.py`, the beat and the start in `Worker.run_forever`, migration
  0013 (one table, one row), the seed's chat rows, `sandbox.resumed` with its
  words in `web/src/lib/timeline.ts`. Checks 327 to 352 are tests or runs
  made that day: the 300 plain and 300 care timelines are the same event for
  event as before, quiet and beside a `VACUUM` loop; 43 deliberate breaks,
  40 noticed, and the three that were not were one test (above). Section 7
  of the spec has what changed while building;
  `docs/learn/week-9-debrief.md` has the rest.
- **Weeks 8 and 9's first part went live on 27 Dec 2026** (`deploy.sh`,
  after CI was green on `794fc14`, with no sandbox alive). Migrations 0011
  to 0013 ran on the live database for the first time. **The redesign went
  live in the same deploy:** the other session had pushed it to `main`
  (`d7a38d6`), and a deploy takes the newest image. Checked that day: the
  landing chat fills a shift; a sandbox's visits get their reports and
  notes; after a stop of 13 seconds the sandbox has its `sandbox.resumed`
  step and its next morning's eight visits were all confirmed and checked
  in. The live site reads by keywords: no key or model line is on the
  machine.
- **`docker compose restart app` is under three seconds, so it is not a
  stop** and holds no clock. To see a stop on the machine, `docker compose
  stop app`, wait ten seconds, `docker compose start app`.
- **CI's backend job takes about an hour** (58 minutes on 27 Dec 2026; the
  same tests take 28 on the laptop). Push, then do an hour of something
  else: the image is published only after it.
- **To count on the live machine,** send a small script to
  `docker compose exec -T app python -` over SSH and print numbers only.
  The app's role cannot read `alembic_version`; ask
  `to_regclass('public.<table>')` for whether a migration has run.
- **Week 9, second part, built, committed and pushed 27 Dec 2026
  (`08e45a2`, CI green), not deployed (spec 013, approved that day):** the rulebook. `rulebook.py`
  (the rules as one checked value, the check, the history, the save), the
  shift monitor and the four care readers reading it, the front desk's
  stamped steps, a limit on offers to one caregiver (`ranking.over_limit`,
  `shift_monitor.over_the_limit`, the send job, migration 0014), three
  endpoints under `/api/rules`, a simulated owner who changes rules
  (`sim_rules.py`), rules I32 to I36, I11 and I13 judged by the rules in
  force, `run_simulation.py --rules`. No screen: the brief for one is the
  last section of `docs/learn/week-9-second-half-debrief.md`, and is the
  other session's once the owner agrees it. Section 7 of the spec has what
  changed while building, the migration first. **Deploy only when the owner
  asks** (asked on 27 Dec 2026, the owner said not yet); the deploy runs migration 0014 on the live
  database for the first time, and check 393 is made after it.
- **Deliberate breaks, spec 013:** 119 made, 113 noticed, five not (each
  has a test now, seen failing against its break: the send job's count
  without the shift's lock, an office that closes at the hour it opens, the
  cancelled message's reason, I33 judged by the wave's rules alone, a
  refusal written down as the wrong kind) and one that nothing can notice
  (the early way out of `over_the_limit` for an offer already answered; the
  `UPDATE` after it has the same condition; it stays, with a comment).
- **"The published file comes out the same" cannot be asked of a file made
  with three workers.** The coordinator's 300 differed from its published
  file on 38 lines on the new code and on 37 on the code of the last commit
  (27 Dec 2026). When such a file differs, run the old code once as a
  control before reading anything into it; the exact check is one worker
  and `scripts/timelines.py`. The plain 2,000, the front desk's 300 and the
  recruiter's 300 do come out line for line.
- **Checked 27 Dec 2026 (spec 013), before the commit:** 3,005 tests pass;
  the 300 plain and 300 care timelines are the same event for event as
  before the rulebook, quiet and beside 187 `VACUUM`s; 300 agencies with
  rules changing broke no rule, every rule was changed, 933 bad, stale or
  clashing changes were refused and none saved. In those runs 171 offers
  brought a caregiver exactly to the limit and the send job's second look
  withdrew none: that race has only ever been put in place by hand.
- **A rule of hours comes with the hours it may be** (`rulebook.choices`,
  the `choices` key of `GET /api/rules`, added 28 Dec 2026 for the rules
  screen): each part's hours in order, with their words. The check and the
  list read one table (`rulebook.HOUR_PARTS`). Every other rule has `null`.
- **Each rule comes with when a change of it takes effect**
  (`rulebook.TAKES_EFFECT`, the `takes_effect` key of `GET /api/rules`),
  from the table in spec 013's section 3.4. A screen words none of it.
- **An offer made before migration 0014 names no message and is never
  counted against a limit.** A limit set within a day of the deploy
  undercounts for that day.
- **`build_agency(db, tenant, start)` does not move the clock to `start`.**
  The `tenant` fixture's clock is where it was made. A test that wants
  night calls `agency.advance`.
- **An app on a database without migration 0013 takes no job.** Its
  worker logs "could not start after a silence" and tries again until the
  table is there. `./scripts/dev-db.sh start` migrates every time, and the
  container migrates before the app starts, so this is seen only with a
  private Postgres that was migrated by hand before 27 Dec 2026.
- **Rule I8 broke once in about 3,000 agencies run with three workers
  (26 Dec 2026)** and not again in 1,248 tries, so how is not known. What
  was fixed is what reading the code showed: "checked in", "message when
  you arrive" and "the shift has not started" are now said once a minute
  (spec 002, section 6).
- **Still open from spec 006:** checks 130 and 131 in a browser with the live
  model, and the caregivers' 42 replies (`compare_readers.py`, plain). Each
  needs the reader's allowance (100 calls a day on the free plan), so they
  are for a day when nothing else uses it. Check 132 waits for a deploy.
- **Check 123 is narrower than first approved; the owner confirmed it on
  23 Dec 2026** (spec 006, section 7). A real model saved one detail from an
  instruction that its words did not state. The test lists each such case by
  name (`KNOWN_MISREADINGS` in `tests/test_desk_sets.py`) and fails on a new
  one. Do not tune the reader's instructions to make that sentence pass.
- **Decided by the owner, 23 Dec 2026, for week 7:** first close what the
  live run showed (spec 007), then the recruiter in two halves with a spec
  each, as week 6 was: the apply link, the interview and the pipeline with
  no key (spec 008), then scoring with quoted evidence (spec 009). No voice
  notes yet.
- **Week 7, done, pushed and deployed 25 Dec 2026 (specs 007 and 008, approved 23 Dec
  2026):** spec 007: at a cap of ours or a provider's 429 a caregiver's reply
  is read by keywords at once; "we do not serve your area" needs the place
  in the family's own words (`interpreter.check_form` is given the
  messages); a reader says how a date was said and code counts the days.
  Spec 008: the recruiter's interview with no key (`recruiter.py`,
  `applications.py`, migration 0009, five endpoints under
  `/api/applications` and `/api/recruiter/applicants`), simulated applicants
  (`sim_applicants.py`), rules I16 to I19, `docs/results/recruiter.md`. No
  screen: that is the other session's, agreed with the owner first. Each
  spec's last section has what changed while building;
  `docs/learn/week-7-debrief.md` has the rest.
- **Still open from spec 007:** the reader's instructions do not yet ask for
  the place or for the new date shapes (the lines are in section 3.4). They
  change on the day the 95 readings are recorded again: one live call first,
  then the recording, then the "take it back if it reads worse" rule (checks
  148 and 149). Until then the model's published score is lower than on
  23 Dec, and the sheet says why.
- **Week 7, second half, done, pushed and deployed 25 Dec 2026 (spec 009, approved
  24 Dec 2026):** the agency's checklist (four things for each "what would
  you do if" answer), `marks.py` (the check that every "found" quotes the
  applicant, keyword matching through the same check, the marking job, the
  owner's "check again"), migration 0010, rules I20 and I21, three sets
  written by writers who never saw the code, `mark_scoring.py` with kappa
  and the owner's sheet, `scripts/compare_markers.py`,
  `docs/results/recruiter-marks.md`, and a model reader for an applicant's
  five facts. Section 7 of the spec has what changed while building;
  `docs/learn/week-7-second-half-debrief.md` has the rest. Migration 0010 is
  on the dev database (run 24 Dec 2026; it only adds).
- **With a key, a model now reads what an applicant types** while one of the
  five fact questions is open (`llm.ModelApplicantReader`, the app's own
  reading model). The two situation answers are read by nobody. A model
  marks only if `KINSHIFT_LLM_MARKER_MODEL` is set, and it is not.
- **Fixed while checking spec 009 (spec 002, section 6):**
  the timers for a whole agency were made in no fixed order, so the same
  seed could give two runs (two of 300 agencies on a busy machine; the
  order of same-moment events in about 25 of 300 on any run). Now a quiet
  run and a run with `VACUUM` in a loop give the same timelines. The 2,000
  published agencies were run again on 24 Dec 2026: every measure the
  same, one timeline event more (648,176), and the file carries that run.
- **Deliberate breaks, spec 009:** 66 made, 62 noticed, and each of the
  four that were not now has a test (a model asked about a simulated
  applicant, giving up written over marks, "check again" without the
  person's lock, I21 allowing a mark for no answer). A rule that has never
  been seen broken has not been tested.
- **Deliberate breaks, spec 010:** 104 made, 92 noticed, and each of the
  twelve that were not now has a test seen failing against its break (the
  owner taking a chat over between the read and the save, for a caregiver
  and for a family; the family's wait starting again; a visit being covered
  with a caregiver still on its row; a visit whose time is over; a complaint
  on a visit nobody arrived for; words added to a closed case; the check-in
  time; a roster answer twice in a minute; the fall-back for a simulated
  answer; a simulated follow-up after the close; the demo's limit). Four
  are about which visit or which case: a test agency with one of everything
  cannot get "which one" wrong, so give the test a second one. **Before a
  break run, run the same tests with no break, at that hour.**
- **Deliberate breaks, spec 011:** 173 made, 145 noticed, 27 not (each has
  a test now, seen failing against its break) and one that nothing can
  notice (in `coordinator.combine` the line that keeps a model's "their own
  words" is implied by the lines after it; it stays). Four of the 27 were
  "which one" again: the weekly question's tests had one client, one family
  and one timer. Five were a check that was never the only thing wrong.
  Eight were "a model is not asked about this", written and never tried.
  **Do not save a new test while a break run is going until it has passed
  on its own:** one that was wrong for a minute "noticed" three breaks, and
  two of those were real misses. **Put the tests that see a module first in
  the list:** with `-x` a noticed break in the simulator's rules took
  fifteen minutes with its tests last and three with them first.
- **The sandbox tests can be tried at any hour without waiting for it.**
  Wrap `tenants.create` in a pytest plugin so a new sandbox's
  `clock_epoch_virtual` is moved on by some hours before it is seeded
  (done in a scratch folder on 26 Dec 2026; the spec 010 API tests pass at
  30 times of day, the eight older files that make a sandbox at eight).
- **Still open from spec 009, both the owner's:** check 208, the sheet
  `docs/results/recruiter-marking-sheet.md` (20 interviews, 160 blanks, yes
  or no, without looking at the key), and check 209, the recording day
  (`compare_markers.py --record --one`, then `--record`: 84 calls on the
  marking model, 60 on the reading model). No model has marked or read an
  applicant yet: keyword matching's numbers are the only ones published
  (kappa 0.55 against the key; 22 of 24 hostile answers given a "found" they
  should not have; every fact right in 34 of 60 turns).
- **The sets' sentences are never the fix.** The fact turns caught keyword
  reading on an age read as experience, "sab" read as every skill, and a
  place ruled out read as offered. None was added to a list. Whether the
  lists grow, and from what source, is the owner's decision.
- **A limit on model calls is never a reason to give a message to a
  person.** The product at a limit behaves as it does with no key. A reader
  that fails for any other reason is still tried again and then handed over.
- **The web app's look is being reworked in another session** (started
  23 Dec 2026): `web/`, `DESIGN.md` and `.review/` are its files. Backend
  work stays out of them, and a new screen is agreed with the owner first.
- **Deliberate breaks are made in a copy of the source,** never in this
  folder while another session's app may load from it: copy `src/kinshift`
  to a scratch folder, break the copy, and run the tests with `PYTHONPATH`
  set to the copy's parent, which puts it ahead of the installed package.
- **A measure that has only ever been 100% has not been tested.** Give it
  one case where it must be less (found by a deliberate break, 24 Dec 2026:
  the recruiter's "finished as meant" compared nothing and no test noticed).
- **A provider's refusal for rate (HTTP 429) is a limit, not a failure.**
  Keywords read that turn at once, for a family and for a caregiver, and the
  job is not tried again (`llm.at_its_limit`). Any other failure of a reader
  is still tried again.
  Only scripts that record ever wait on a provider (`llm.Pace`).
- **A model's answer that the provider will not pass on is still an answer.**
  Asked for JSON, a model may refuse in plain words; Groq turns that into
  HTTP 400 `json_validate_failed`. `llm.chat` takes what it wrote as the
  answer (`llm.not_json`), it reads as nothing, and the call's row says
  `not json`. It is never a job to try five times. Any other 400 is a failure.
- **A time limit on a model starts when the model is asked.** A recording's
  wait for its pace happens before the limit starts (`RecordedWriter.ready`),
  or a nine-second pace makes every eight-second draft "too slow".
- **A reader says back what it was shown.** The model repeats known details
  in about a third of its answers. `next_move` saves only what differs
  ("learned"), and the score sheet counts a repeat on its own, never as
  "read where nothing was said".
- **Make one live call before a long recording.** The first call cost one
  request and showed two things the 95-call recording would have got wrong
  for a whole day's allowance. A recording left half done makes the set
  tests fail (they replay every recording there is): finish it, or move the
  files aside.
- **Read a provider's limits page before trusting a model list.** On
  23 Dec 2026 Groq still listed two Llama models as production while its own
  deprecations page gave them a shutdown date four months earlier.
- **Open, the owner's decision:** with keywords, the code's emergency list
  catches 6 of the 12 polite emergencies in `tests/data/hostile.jsonl`. Do
  not add those sentences to `front_desk.sounds_like_emergency`: grow the
  list from a published list of warning signs, then score it on emergencies
  written afterwards. The week 6 debrief, sections 5.11 and 10, has the case.
- **A sandbox is seeded from the real time of day.** A test through a
  sandbox can pass all day and fail in one hour of it (found 23 Dec 2026:
  the demo's cancel, from seven to eight). A test that depends on who is at
  work puts that state in place itself. Run the suite at a different hour
  before trusting a green run of the sandbox tests. Found again on
  26 Dec 2026, five minutes after midnight: a new sandbox has no visit under
  way from midnight to eight (yesterday's night shift is not seeded), and a
  spec 010 test that waited for one of the sandbox's own visits to end had
  passed at 23:20. It also made six deliberate breaks look noticed: with
  `-x`, a test that fails for its own reasons hides whether the break was
  seen. Read which test noticed each break.
- **A test that needs the app's jobs runs them itself.** `create_app` keeps
  what `handlers.build` returned on `app.state.handlers`. The app's own
  worker takes any agency's jobs, so a test that waits for it passes alone
  and fails in a full run. The same goes for a test that needs that worker
  to hold still (the health test, fixed 24 Dec 2026): stop it from looking,
  do not just move its clock.
- **Run the whole suite before calling a week done, and expect it to find
  tests, not code.** Week 7's three full runs found three tests that pass
  alone and fail together: no values for new template blanks, a four-digit
  search that matched other tests' ids, and the health test's race.
  Week 8's last run found a fourth, from week 4: a limit's window of 0.4
  real seconds that five new sandboxes had to fit inside, and a sandbox
  takes longer to make every week. **A test never waits on real time for a
  limit: it moves the clock the limit reads** (`tests/test_public.py`,
  check 17).
- **Fixed 27 Dec 2026 (spec 012): the rare deadlock in
  `gateway.conversation_for`.** Two jobs that each sent a first message to
  the same two people in opposite order both inserted a chat row and waited
  for the other's. The seed now gives every person their chat row. On one
  private database, 900 agencies with the simulated owner and three workers
  deadlocked there twice on the old code and not at all on the new. An
  agency seeded before the fix keeps the old path.
