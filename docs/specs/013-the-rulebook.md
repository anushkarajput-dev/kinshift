# 013: The rulebook

Status: **approved by the owner on 27 Dec 2026, as written, with the five
choices marked (yours) in section 6 as recommended.**

Every agency runs on the same rules today, and they are not the agency's. How
many caregivers are asked at once, how long to wait for them, how long to keep
searching and when the night starts are constants in the code
(`shift_monitor.WAVE_SIZES`, `WAVE_WAIT_SECONDS`, `SEARCH_SECONDS`,
`NO_SHOW_SEARCH_SECONDS`, `QUIET_FROM_HOUR`). The rate card, the office hours
and the areas served are in the agency's settings, but nothing can change them
after the agency is made, nothing checks them, and no change is recorded. One
rule the product plan promises does not exist at all: a limit on how many
offers one caregiver gets in a day.

Reading the code for this spec found one thing already wrong. The sentence a
visitor sees when the weekly question cannot be asked at night says "between
9 pm and 6 am" (`care_weekly.AT_NIGHT`). The rule it describes is 10 pm. A
sentence that states a rule has to read the rule, and after this spec it does.

## 1. What it does

The owner gets a rulebook: the sizes of the waves, the wait between them, how
long a search may run, the quiet hours, the rate card, the office hours, the
areas served, and a new limit on offers to one caregiver. Each rule has a
range that code checks, each change is a line on the timeline with the old and
the new value, and each decision the agents make uses the rules as they stood
at that moment. An agency that changes nothing behaves exactly as it does
today.

There is an API and no screen. The screen is the other session's, agreed with
the owner first.

## 2. Rules it must never break

Rules R1 to R80 still apply. In addition:

- R81. An agency that has changed no rule behaves as it did before this spec,
  step for step and message for message.
- R82. A rule is only ever a value that code has checked: inside its own
  range, and consistent with the other rules. A change that fails is refused
  in a sentence and nothing of it is saved, not even the parts that were fine.
- R83. Every change is one step on the timeline with each rule's old value,
  its new value and the time, saved in the same transaction as the change.
- R84. A change never silently overwrites a change its maker has not seen.
- R85. A decision uses the rules as they stood when it was made, all of them
  from one reading. A timer already set keeps its time, an offer already sent
  stands, a price already told is not told again.
- R86. No caregiver is sent more offers in any 24 hours than the limit in
  force when each was sent. The owner putting someone on a shift by hand is
  not an offer.
- R87. Nothing typed is a rule. Every rule is a number, or a choice from a
  list that code already holds. So no words of the person changing a rule can
  reach a caregiver, a family or a model's instructions.
- R88. An agency can neither read nor change another agency's rules.
- R89. No model reads, writes or is asked about a rule, and a rule is never a
  reason for a model call.

## 3. Behaviour

### 3.1 The rules

| Rule | What it does | With nothing changed | May be |
|---|---|---|---|
| Wave sizes | How many caregivers are asked in the first wave, the second, and so on | 3, 5, 10 | one to five waves, each 1 to 20 |
| Wait between waves | How long a wave is given before the next is asked | 10 minutes | 2 to 60 minutes |
| Search time | How long a search runs before the shift goes to the owner | 45 minutes | 10 to 240 minutes |
| Search time after a no-show | The same, when the caregiver did not arrive | 30 minutes | 10 to 120 minutes |
| Quiet hours | From when until when a family is not written to, and a caregiver is asked only if they agreed to night-time offers | 10 pm to 6 am | from 7 pm to 11 pm, until 4 am to 9 am, on the hour |
| Offers to one caregiver | The most offers one caregiver is sent in any 24 hours | no limit | no limit, or 1 to 20 |
| Rate card | Rupees a day for day, night and full-day care | as the agency was set up | for each: no line, or 100 to 20,000 whole rupees |
| Office hours | When a callback can be booked | as set up | opens 6 am to 12 pm, closes 1 pm to 10 pm, on the hour |
| Areas served | Which of the agency's areas the front desk says yes to | as set up | each area on its list on or off, at least one on |

Times are on the agency's own clock. Ten minutes is ten minutes for the
agency, which is ten seconds in a sandbox. The three settings a sandbox keeps
in real seconds so a visitor is not kept waiting (the family's line, the
note's wait, the callback's notice) are not rules and stay as they are.

Rules are also checked against each other:

- Every wave must have time to go: (the number of waves, less one) times the
  wait must be shorter than the search time, and shorter than the search time
  after a no-show.
- The office must open before it closes.

### 3.2 Reading the rules

`rulebook.rules_from(settings, timezone)` is a function with no database in
it, as `front_desk.facts_from` is. It returns one frozen `Rules`. Where a
setting is missing it gives today's constant, which is how R81 holds.

A decision reads the agency's settings once and takes every rule it needs
from that one reading. The version it read goes into the step it records, if
the rules have ever been changed. An agency whose rules were never changed
records nothing extra, so its timeline is the same to the letter.

### 3.3 Changing a rule

A change names one or more rules, their new values, and the version of the
rulebook its maker last saw.

1. `rulebook.check(rules, change)` is pure. It returns the new rules, or
   every problem as a sentence: the rule's name, what it may be, and what
   else it clashes with. All problems, not the first.
2. The save locks the agency's own row and nothing else, reads the rules,
   refuses if the version is not the one the change carries, checks again,
   and saves.
3. In the same transaction it records one step, `rules.changed`: for each
   rule that changed, its old and its new value, and the new version. The
   version goes up by one.
4. A change that changes nothing saves nothing: no step, the same version.

The rules are kept in the agency's settings, where the rate card already is.
There is no new table and no migration: the history is the timeline's own
`rules.changed` steps, and `rulebook.rules_at(history, version)` rebuilds the
rules of any version from them.

The save takes no person, shift or case lock, and nothing that holds one of
those ever locks the agency's row for the rules. So the rulebook adds nothing
to the one lock order.

### 3.4 When a change takes effect

| Rule | From when |
|---|---|
| Wave sizes | The next wave sent. A wave already sent stands. If the list is now shorter than the waves already sent, no more are sent and the search ends as it does after a last wave |
| Wait between waves | The wait set after the next wave. The timer already running keeps its time |
| Search time, both | The next search started. A search under way keeps its deadline |
| Quiet hours | The next decision. A note or a family's line already moved to the morning keeps the time it was moved to |
| Offers to one caregiver | The next wave chosen. Offers already sent stand, and count |
| Rate card | The next price told. A family already told a price keeps it: the enquiry holds what it was told |
| Office hours | The next callback times offered. A callback already booked stands |
| Areas served | The next enquiry read |

### 3.5 The limit on offers

- **Where it is decided.** When a wave is chosen, a caregiver who has been
  sent the limit of offers in the last 24 hours is left out, like someone
  who does not work that kind of shift, and the next person takes the place.
  It is a hard rule in `ranking.excluded`, which stays a function with no
  database in it: it is given the number.
- **What counts.** An offer whose message went. One that was withdrawn or
  ran out before they answered still counts: it reached them. The owner
  assigning someone by hand does not count and is not stopped by the limit.
- **What the owner sees.** In the list for assigning by hand such a caregiver
  stands under "The agent would not ask them", with the reason and the number.
- **Checked again where sends are in a line.** Two searches can choose the
  same caregiver at the same moment, and neither can see the other's unsaved
  offer. The send job, which runs one at a time for each person, counts again
  before an offer goes. One that would be over the limit is withdrawn unsent,
  with a step that says why, and its search carries on as it does when an
  offer closes: on to the next wave, or to the owner if nobody is left. This
  is the rule "say it once" already follows.
- A simulated caregiver answers only an offer that reached them.

### 3.6 Quiet hours

One pair of hours, read by everything that reads the constant today: who may
be asked in a wave, the family's line, the note after a visit, the weekly
question, and "ask now". A sentence that names the hours is given them
(`AT_NIGHT` says 10 pm with nothing changed, not 9).

### 3.7 The API

- `GET /api/rules`: the version, and for each rule its value, its value with
  nothing changed, what it may be, and one sentence saying what it does. The
  rate card's lines come formatted, as everywhere: a screen formats no amount.
- `PUT /api/rules`: the version and the rules to change. It answers with the
  new rulebook, or 409 and a sentence if the version is old, or 422 and every
  problem.
- `GET /api/rules/history`: the changes, newest first.

Whoever holds an agency's cookie is its owner, as for every owner's action
today. A sandbox's visitor is its owner and may change its rules: they are
numbers and choices inside ranges (R87), they reach nobody else's agency
(R88), and a change counts toward the limit a sandbox's owner actions
already have (200 in a sandbox's life).

`web/src/lib/timeline.ts` gets the words for the two new steps in the same
commit. Nothing else under `web/` is touched.

### 3.8 The simulator

A simulated owner changes rules in the middle of a run: its dice are keyed on
the seed and the day, it uses the same function the API uses, and some of its
changes are bad on purpose and must be refused. Five rules are checked after
every run:

- I32. No wave is larger than the size in force when it was sent, and no
  search has more waves than the list in force.
- I33. No caregiver was sent more offers in any 24 hours than the limit in
  force when the last of them was sent.
- I34. Nothing that quiet hours forbid was decided inside the quiet hours in
  force: an offer to someone who has not agreed to night-time offers, a
  note, a family's line, a weekly question.
- I35. The history adds up. Each change's old value is what the change before
  it left, versions go up by one, and the rules now are what the history
  rebuilds.
- I36. Every value in every version is inside its range and passes the
  cross-checks: no change got in unchecked.

I11 (a price told is the rate card's) and I13 (a callback is inside office
hours) are judged by the rules in force when the price was told or the
callback offered, not by today's.

## 4. Acceptance checks

Each is a test, seen failing before the code that passes it.

The rulebook itself, with no database:

355. With nothing set, `rules_from` gives 3, 5, 10; ten minutes; 45 and 30
     minutes; 10 pm to 6 am; no limit; and the rate card, office hours and
     areas as the settings hold them.
356. For every rule: the value at each end of its range is accepted, and one
     step outside each end is refused in a sentence that names the rule and
     what it may be.
357. Waves that cannot all go inside the search time are refused, and the
     sentence gives the numbers. The same for the search time after a
     no-show, and for an office that closes before it opens. Each has a case
     where it is the only thing wrong.
358. A change with one bad part and two good ones saves nothing, and a change
     with three bad parts is told all three.
359. A fraction, a word, a yes-or-no where a number is wanted, a list that is
     too long and a rule that does not exist are refused. The refusal repeats
     nothing of what was sent but the rule's name.
360. An area that is not on the agency's list is refused, and so is turning
     every area off.

Saving:

361. A good change is saved, the version goes up by one, and one
     `rules.changed` step holds each changed rule's old and new value. Made
     to fail after the save, neither the change nor the step is there.
362. A change that changes nothing saves nothing and records no step.
363. A change carrying an old version is refused in a sentence and saves
     nothing.
364. The save waits on the agency's row: held in one transaction, the save
     has not finished; let go, it finishes, and it has judged the version it
     found then. Of two changes carrying the same version, one is saved.
365. A save finishes while another transaction holds a person, a shift and a
     case of that agency, and a wave is sent while a save is held open.
366. The history lists every change newest first, and the rules of each
     version rebuilt from it are the rules `GET` returned at that version.

What a change does, and when:

367. With no rule changed, 300 plain agencies and 300 with care on give the
     same timelines event for event as before this spec, quietly and with
     `VACUUM` in a loop, and the published simulation files are the same
     number for number.
368. Wave sizes changed in the middle of a search: the wave already sent
     stands and the next wave has the new size. Made shorter than the waves
     already sent, no more waves go and the search ends as after a last wave.
369. The wait changed in the middle of a search: the timer already set runs
     at its old time, and the wave after it waits the new time.
370. The search time changed in the middle of a search: that search keeps its
     deadline and the next search has the new one. The same after a no-show.
371. Quiet hours changed to 8 pm to 7 am: at 8:30 pm a caregiver who has not
     agreed to night-time offers is not asked, and at 7:59 pm they are. Each
     of the five readers has one case at an hour that is quiet only under the
     changed rule and one at an hour that is quiet only under the old one.
372. A note moved to the morning waits for the hour in force when it was
     moved, whatever the rule is changed to afterwards.
373. The sentence about night names the hours in force, and with nothing
     changed it says 10 pm.
374. After the rate card changes, a new family is told the new price and a
     family already told keeps theirs. A line taken off the card means a
     hand-over for those hours. The console's facts show the card in force.
375. Callback times offered are inside the office hours in force. A callback
     already booked stands.
376. A family from an area that was turned off is answered as a family from
     an area never served is today.

The limit on offers:

377. With a limit of two, a caregiver sent two offers in the last 24 hours is
     not chosen and the next person takes the place. A minute after the first
     of the two is 24 hours old, they are chosen again.
378. The owner's list for assigning by hand puts that caregiver under "The
     agent would not ask them" with the reason and the number. The owner can
     still assign them, and the assignment is not counted.
379. An offer withdrawn before they answered counts. An offer that never went
     does not.
380. Two offers for one caregiver, one short of the limit, saved by two
     searches at once (put in place by hand, not by timing): one goes, the
     other is withdrawn unsent with its step, no simulated answer comes for
     it, and its search goes on to the next wave. Where it was the last
     person who could be asked, the shift goes to the owner.
381. The limit lowered below what a caregiver has already been sent today:
     nothing sent is taken back, and nothing more goes until they are under.
382. With two agencies and two caregivers, an offer in one agency or to the
     other caregiver is never counted.

The API:

383. `GET /api/rules` gives the version and each rule's value, its value
     with nothing changed, what it may be and its sentence. `PUT` changes
     only what it names. `GET /api/rules/history` lists the changes.
384. Another agency's cookie reads and changes only its own rules, and no
     cookie gets nothing.
385. An old version is answered 409 with a sentence, a bad change 422 with
     every problem, and neither saves anything.
386. A change of rules counts as one owner action, and a sandbox that has
     used its owner actions up is refused, in the sentence the other actions
     use. A refused change counts for nothing.
387. `web/src/lib/timeline.ts` has words for `rules.changed` and for an offer
     withdrawn unsent.

The simulator:

388. Simulated owners change rules in the middle of 300 runs with three
     workers, some of the changes bad on purpose. No run breaks a rule, every
     bad change is refused, and at least one good change of every rule is
     made somewhere in the 300.
389. Each of I32 to I36 has a case, put in place by hand, where it is the
     only rule broken, and a second agency, caregiver or version where "which
     one" could go wrong.
390. I11 and I13 pass a price told and a callback offered before a change,
     and fail one that fits neither the rules then nor the rules now.

Nothing else moved:

391. Deliberate breaks in a copy of the source. Each is noticed by a test,
     or gets a test that is seen failing against it.
392. The whole suite passes, `ruff check .` is clean, and the web unit tests
     pass on what is committed.

On the live site, after a deploy the owner asks for:

393. In a sandbox of my own, the wave sizes are changed through the API, a
     shift is cancelled, and the timeline shows the change and a first wave
     of the new size.

## 5. Out of scope

- **A screen.** The other session's, agreed with the owner first. I will
  write its brief when the API is settled.
- **A family approving a replacement.** It changes "confirm exactly one": a
  yes would be held until the family answers. Its own spec.
- **Typing a new area.** See choice 3.
- **The times around a visit**: the reminder two hours before, the
  confirmation an hour before, fifteen minutes for a no-show, eight hours of
  rest, forty-five minutes of travel. They stay constants. Rest is a safety
  rule and should not be an agency's to lower without more thought.
- **How caregivers are ranked.** The four weights stay in `ranking.py`.
- **The recruiter's checklist and questions, the coordinator's questions and
  word lists.** A recording belongs to its prompt, and the lists' growth is
  its own decision.
- **Rules that differ by client or by day of the week,** and a rule set for a
  future date.
- **Who changed a rule.** There is no sign-in: the step says the owner did.
- **Undo.** The history shows the old value, and changing it back is a change.

## 6. Decisions, and what was turned down

Five choices are the owner's. Each has my recommendation first.

1. **The limit counts any 24 hours, not a calendar day (yours).** With a
   calendar day a caregiver could be asked five times at 11:50 pm and five
   more at 12:10 am. "Not more than five in any 24 hours" has no such edge
   and is as easy to say. The price: the owner cannot think "it starts
   afresh every morning".
2. **No limit unless the owner sets one, and every offer that reached them
   counts (yours).** A limit by default would change every agency's
   behaviour and every published number, against R81. Counting only offers
   still unanswered would let a caregiver who says no quickly be asked
   without end, which is what the limit is for.
3. **Areas are switched on and off from the agency's own list; a new area is
   not typed (yours).** A typed area is a stranger's words in a sandbox, and
   the areas go into what a model is told about the agency. Letting them be
   typed needs its own check and belongs with sign-in. Turned down too:
   leaving areas out altogether, because switching one off is a real thing an
   owner does and is safe.
4. **One pair of quiet hours for caregivers and families (yours).** That is
   what the code has today, under one name. Two pairs would be two more
   rules to explain and nobody has asked for the difference.
5. **A change in the middle of a search takes effect from the next wave
   (yours).** Turned down: starting the search again under the new rules,
   which asks people twice, and waiting for the next search, which makes the
   owner watch a search go wrong after they have fixed the rule.

Decided while writing, not the owner's unless they disagree:

6. **No new table.** The history is the timeline. A table would hold the
   same facts twice, and the timeline is already what every rule check reads.
   The price: a sandbox's history goes with the sandbox, which is right.
7. **The version a decision read is recorded in its step, not worked out
   from times.** With three workers a decision can read the rules, a change
   can be saved, and the decision's step can be saved after the change's.
   Judged by time or by order the decision would look wrong when it was
   right. The same lesson as "two steps are tied together by an id".
8. **Quiet hours are not read again when a message is sent.** The send job
   does not know which messages quiet hours bind: an answer to a caregiver
   who has just written at night must go. What is decided at 9:59 pm goes at
   10:00 pm, as it does today.
9. **The limit is checked twice because it cannot be locked.** Counting
   under a lock would need a lock on each caregiver before the shift's, and a
   wave is often sent by a transaction that already holds the shift (a
   cancellation starts the search and sends the first wave in one step).
   That is the wrong order, and a wave for ten people would take ten locks.
   The send line is already one at a time for each person.
10. **Minutes, not seconds, and whole hours.** An owner thinks in minutes.
    Nothing here needs finer, and a range of whole numbers is easy to check
    and to show.

## 7. Amendments made while building

| Where | What changed, and why |
|---|---|
| 3.3, "no migration" | **There is a migration after all: 0014 adds `offers.message_id`.** The spec said there would be no new table and no migration, and that holds for the rulebook itself: the rules are in the agency's settings and the history is the timeline's own steps. The limit is what needed it. "An offer whose message went" has to tie an offer to its message, and the only tie there was is that both were saved at the same moment. This project's own rule is that two steps are tied by an id, never by a time. So an offer now names the message that carries it (a column that may be empty, an index on the rows where it is not, and the message's deletion empties it). The migration only adds; its test migrates a database with offers in it to 0013, then to 0014, and finds every other column of every row as it was. **An offer made before the migration names no message and is not counted.** On the live site that is every offer made before the deploy, and it matters only to an agency that sets a limit within 24 hours of it. |
| 3.3 | `rulebook.rules_at(now, history, version)` takes the rules now as well. A rule that was never changed is in no step, so the history alone cannot say what it is; each version is rebuilt by taking changes back from the rules now, newest first. |
| 3.1 | The areas are kept as two settings: `areas_served`, the areas that are on (the key the front desk and the recruiter already read, so neither changed), and `areas_all`, every area the agency has had, which is what a change may turn on. An agency made before this spec has only the first, and its list is then the areas it serves. |
| 3.1 | The rules are kept in minutes and hours (`wave_wait_minutes`, `search_minutes`, `no_show_search_minutes`, `quiet_hours`, `offer_limit`, `rules_version`), flat in the agency's settings beside the front desk's three. A setting that is missing gives the old constant. |
| 3.3, the lock | **The save locks the agency's row as an ordinary update does (`FOR NO KEY UPDATE`), not `FOR UPDATE`.** Every row an agency owns points at its row, and Postgres takes a share of that row's key for each insert of a step, an offer or a message. `FOR UPDATE` would make every such insert wait for an open save, and the save wait for every open transaction of the agency: with it check 365 fails (a deliberate break put it back, and that test noticed). Two saves still wait on each other, which is what check 364 is for. |
| 3.2, the stamp | A step carries `{"rules": version}` only once the owner has changed something (version 1 and up). With nothing changed there is no such key, which is how R81 holds to the letter: the 600 timelines of check 367 compare each step's data too. |
| 3.2, the stamp | **A step whose decision depends on the time of day also carries `decided_at`, the moment it read the clock**, again only from version 1. A step's own time is when it was written. With three workers a clock set by hand can move between the reading and the writing, and I34 would then judge a note decided at 9:59 pm by the 10:00 pm on its step. It was added before any run showed it, for that reason. This is "two steps are tied by an id, never by having the same time" met from another side: a rule that reads a time must be given the time that was read. |
| 3.4, wave sizes | "Made shorter than the waves already sent, the search ends as it does after a last wave" needed one line: a wave timer set under the longer list finds no wave to send, and now does what a last wave's closing offers do (`_escalate_if_exhausted`). Without it a search whose every offer had closed sat with nobody thinking and no owner until its deadline. |
| 3.4, office hours | **A time offered before the hours changed can still be taken.** The spec covered a callback already booked. A family holding two offered times was offered them under the hours then; refusing the one they choose would be taking back what the agency said. I13 judges a callback by the hours of the step that offered it to that family. |
| 3.5, the window | The 24 hours are counted from when the offer was made (`offers.created_at`), the same moment its message is queued. "Reached them" is the offer's own message with status `sent`; a wave also counts one still `queued`, because that message is about to go and the wave that is choosing cannot wait to see. The send job counts the other offers whose message is `sent`. |
| 3.5, the send job | An agency with no limit takes no extra lock in the send job: the rules are read without a lock first, and only an agency that has a limit goes on to lock the shift and count. So every agency that has changed nothing sends exactly as before. With a limit, the send job takes the shift's lock while holding the person's, which is the one order. |
| 3.5, the step | The step for an offer withdrawn unsent is `offer.not_sent` ("Not sent: they have been sent 2 offers in the last 24 hours, and the limit is 2"), the message is cancelled with its own step, and if nobody else can be asked the shift goes to the owner with the reason "The last person who could be asked is at the limit on offers". |
| 3.5, the simulated reply | A simulated caregiver answers no offer whose message was cancelled, whatever cancelled it (the limit, a chat the owner holds, "say it once"). The spec asked for it for the limit only. It is the same fact in all three: nothing reached them. Check 367 is the evidence that this changed no timeline. |
| 3.6 | The note's stored state is still called `six` (`visit_notes.waiting_for`) whatever the hour is: it is a name in a table, not a time. What a person reads says the hour ("the note waits until seven"). A note or a line moved to the morning is recognised as moved before the hours are read again, which is what keeps its time when the night is afterwards made shorter. |
| 3.6 | The sentence about night did say 9 pm with the constant at 10. It is now made from the rule, so with nothing changed it says 10 pm, and one older test's expectation changed with it (`tests/test_care_notes_api.py`). |
| 3.7 | Not a change, a gap seen while writing the screen's brief: **the API says what each rule does and what it may be, as this spec asked, and not when a change takes effect.** That was in section 3.4's table only. **Added the same evening, after the commit:** each rule now comes with a `takes_effect` sentence made from that table (`rulebook.TAKES_EFFECT`), with the API's test seen failing first. A screen that wants to say it gets the sentence from the API first, since a page words nothing itself. |
| 3.7 | A problem never repeats what was sent, not even a rule's name that does not exist: "There is no such rule." The body's `version` must be a whole number as JSON has them; "1" in quotes is refused before the rulebook is asked. |
| 3.7 | A change of the rules is counted where the sandbox's owner actions are counted (`console.actions_used`), not added to `owner.ACTIONS`: that list is what the case screen's buttons are checked against, and a rules change is no button on a case. |
| 3.2, the front desk | The front desk's three stamped steps are the price told, the times offered and a "not served" close. The facts it decides with carry the version (`front_desk.Facts.version`), so the function that decides still has no database in it. |
| 3.8, the owner | The simulated owner who changes rules is its own module (`sim_rules.py`) and its own job, four changes a day at moments the seed fixes, about three in ten bad on purpose (twenty kinds) and one in ten sent with an old version. It is turned on by `run_scenario(rules=True)` and `run_simulation.py --rules`, which runs it with the simulated owner, twelve families and care all on, three workers, and only prints. |
| 3.8, I33 | Judged by the largest limit from the version the wave read to the version in force when the message went. The send job may have read either (a save can be written and not yet committed while a send runs), so fewer than the largest was allowed by neither. A test puts exactly that in place by hand. |
| 3.8, I34 | What was moved to the morning goes then, whatever the hours were changed to afterwards, so I34 leaves out a note or a line that has a "moved" step of its own. |
| 3.8, I35 | "Each change's old value is what the change before it left" cannot be checked from the old values: every version is rebuilt by taking changes back, so a change's old value is what the version before it holds by construction. What can disagree is its new value with what the next change found, and that is what the rule reads. A step that names a version that never was is I35 too. |
| 3.8, I36 | Judged for the rules a change touched, as that version holds them. A rule nobody changed is not judged: an agency set up before there was a rulebook may sit outside a range (a test agency with no office hours has an office that opens and closes at midnight), and the check of an office that closes before it opens can only be reached by such an agency, since the two ranges do not meet. |
| Check 390 | **Stricter than written.** The check says "fail one that fits neither the rules then nor the rules now". A price's step must fit the rules it names: the card now does not excuse a price told by rules that did not have it. What an enquiry holds, and an amount in a message, may be from any version's card, because neither says which version it was told by; the step is where that is checked. |
| Order of work | The limit's code was written before its tests, against this spec's own rule. The tests were then run against a copy of the code as it was and seen failing (11 of the 15 there were that afternoon; run again at the end against the code of the last commit, all 16 fail), which is weaker than writing them first: a test written to fit the code can share its mistake. The deliberate breaks are the second look. |
| Check 367 | **Held for the timelines and for three of the four published files; the fourth cannot be held to it.** 300 plain agencies (97,129 events) and 300 with care on (206,719 events), one worker, are the same event for event as the files made before any code changed, run quietly and run beside 187 `VACUUM`s. The four published simulation files were made again: the plain 2,000, the front desk's 300 and the recruiter's 300 line for line (date and seconds apart). The coordinator's 300 differ by a few on 38 lines, and a control run of the code as it was at the last commit, on the same database, differs on 37: with three workers that file never repeats (CLAUDE.md, 26 Dec 2026), so it is no evidence either way and the one-worker timelines are. The check should not have asked for that file number for number. |
| Check 388 | **Held.** 300 agencies with the simulated owner, twelve families, care and three workers (`run_simulation.py --rules`) broke no rule; each of the nine rules was changed between 115 and 156 times; 710 bad changes, 202 stale ones and 21 that clashed were refused and none was saved. Six seeds of the same run are in the tests, and so is the alarm itself: a change meant to be refused that is saved is written down and found. |
| 3.5, in a run | In those 300 agencies 171 offers brought a caregiver exactly to the limit in force and none went past it, all by the wave's own count: the send job's check withdrew nothing. The race it guards is put in place by hand in the tests (two searches that choose the same person in one moment) and has not been produced by a run. `offers_to_the_limit` was added to what a run measures so that this can be read. |
| 3.7 | **Added 28 Dec 2026, asked for by the rules screen:** a rule whose parts are hours (`quiet_hours`, `office_hours`) comes with `choices`: for each part, every hour it may be, in order, each with its words (`{"value": 19, "words": "7 pm"}`). Every other rule has `choices: null`. The page may not format an hour or know a range, so without the list it had nothing to fill a picker with. The list and the check read one table (`rulebook.HOUR_PARTS`): a test tries every hour of the day against both, and three deliberate breaks (a list one hour short, a check wider than the list, an hour with no words) were each noticed. The sentence for what office hours may be said "to noon" beside a list that says "12 pm"; it says "12 pm" now, as every other hour the API words does. |
| Check 391 | 119 deliberate breaks in a copy of the source, 113 noticed. Not noticed, and given a test seen failing against the break: the send job counting without the shift's lock (the test that waited on the lock passed, because what was left waiting was a later step; it now asserts that the message has not gone); an office that closes at the hour it opens; the cancelled message's reason; I33 judged by the limit the wave read alone; a refusal written down as the wrong kind. Not noticed by anything, and left with a comment: the early way out of `over_the_limit` for an offer already answered, which the statement after it makes redundant. |
| Check 392 | **Held.** 3,005 tests pass in one run (32 minutes, with the simulations running beside it), `ruff check .` is clean, and the web test that reads the backend's step types passes with the four new lines. Made on the working files, which are what the commit of 27 Dec 2026 holds; CI runs them again on a push. |
| Check 393 | Not made: it is on the live site, after a deploy the owner asks for. |
