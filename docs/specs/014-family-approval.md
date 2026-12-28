# 014: A family approves a replacement

Status: **approved by the owner on 27 Dec 2026, as written, with the six
choices marked (yours) in section 6 as recommended.**

Today the first caregiver to say yes to a visit is confirmed at that moment,
and the client's family is told afterwards who is coming
(`shift_monitor.accept_offer`). The product plan promised the owner one more
rule: "whether a family must approve a replacement". Spec 013 left it out
because it changes the oldest rule in the product. "Confirm exactly one"
becomes "keep the visit for one, ask, then confirm".

Reading the code for this spec found one thing that is not changed here: the
family is told about a replacement at whatever hour the yes arrives, at night
too. Quiet hours bind who is asked in a wave, the family's line after a
problem, the note and the weekly question, and nothing else. That stays as it
is; see choice 3.

A word about words. "Held" already means a chat the owner has taken over
(`gateway.held`). So this spec never says a visit is held. A visit **waits
for the family**, and it is **kept** for the caregiver who said yes.

## 1. What it does

The owner can turn on one more rule: a family approves a replacement, and how
many minutes the family is given. With it on, a caregiver's yes does not
confirm her. The visit is kept for her, the family is asked one question that
names her and the time, and a plain yes confirms her. A plain no lets her go
and the search carries on. No answer in time is never a yes: it becomes a
case for the owner. An agency that leaves the rule off behaves exactly as it
does today.

There is no screen. The rule appears in the rulebook's API, the new case on
the console's own list of cases, and the new steps on the timeline.

## 2. Rules it must never break

Rules R1 to R89 still apply. In addition:

- R90. An agency with the rule off behaves as it did before this spec, step
  for step and message for message. Every agency has it off until its owner
  turns it on.
- R91. With the rule on, the agent confirms nobody for a visit whose family
  was asked until that family has said yes. Silence is never a yes, and
  neither is anything but a plain yes.
- R92. A visit is kept for one caregiver at a time, and never two are
  confirmed. The database refuses a second.
- R93. A family's answer is a short plain yes or no, written after the
  question went, while that question is the last thing we said to them.
  Words written before it was asked never answer it. Code alone reads it:
  no model is asked.
- R94. Emergency, problem and complaint wording from a family is caught
  first, as today, question or no question.
- R95. A caregiver a family said no to is not asked or confirmed by the
  agent for that visit again. She is told no reason and none of the family's
  words. The no is for that visit only: it marks nobody for any other.
- R96. A family is asked about one replacement at a time, and each question
  once. There is no reminder and no second asking.
- R97. Everyone who said yes is told how it ended, once: confirmed, not this
  time, or filled by someone else.
- R98. Every wait for a family ends in exactly one way, and one the family
  did not settle in its time is a case for the owner.
- R99. A caregiver a visit is kept for is treated as booked for it: the
  agent neither offers nor gives her another visit that overlaps it or is
  inside her rest hours.

## 3. Behaviour

### 3.1 The rule

One more rule in the rulebook, the tenth, after "Areas served":

| Name | Title | May be | With nothing changed |
|---|---|---|---|
| `family_approval` | A family approves a replacement | off, or the family is given 5 to 60 minutes to answer | Off |

It is checked, saved, versioned and listed like the other nine
(`rulebook.check`, one `rules.changed` step, `GET` and `PUT /api/rules`).
The minutes are on the agency's clock. **A change takes effect from the next
caregiver who says yes. A family already asked keeps its time.** Turning the
rule off does not confirm anyone who is being waited for.

### 3.2 When a family is asked, and when it is not

A caregiver's yes to an offer of the agent's is looked at under her lock and
then the visit's, as today: the visit is still being searched for, her offer
is still open, she has taken nothing too close to it. If that fails she is
told what she is told today. If it holds, the rules read with the visit
decide the next step, and the first line that applies wins:

1. The rule is off: she is confirmed, as today.
2. The client has no family on record: she is confirmed, as today.
3. The search began because the booked caregiver did not arrive: she is
   confirmed, as today. The family is already waiting at the door.
4. It is quiet hours: she is confirmed, as today.
5. The minutes the family would be given do not all fit before the visit
   starts: she is confirmed, as today.
6. The owner has taken over the family's chat, or the family is already
   being asked about another visit: the visit is kept for her and goes
   straight to the owner (3.5). The family is asked nothing.
7. Otherwise the visit is kept for her and the family is asked.

For lines 2 to 5 the step that confirms her says the family was not asked
and which line was why. With the rule off the step is as it is today.

The owner's own decisions never ask a family: putting someone on a visit by
hand, accepting a "yes, but", and a booked caregiver who turns up and gets
her visit back. The owner is a person and can ring the family.

### 3.3 Keeping the visit

In one transaction, under her lock and the visit's:

- The visit's state becomes "waiting for the family". It has no caregiver on
  its row, its booking number does not go up, and it gets none of the timers
  of a confirmed visit.
- Her offer becomes "kept".
- One row records the wait: the visit, her offer, the family, when it was
  asked and when its time is up. The database allows one unsettled row for a
  visit and one question waiting for an answer for a family.
- She is told a fixed sentence: thank you, we are checking with the family,
  you will hear within so many minutes.
- The family is asked a fixed sentence that names her, the client and the
  time, and says to reply yes or no. The row names that message by its id.
- One timer is set for when the time is up. It carries the row's id and does
  nothing if the wait has ended.
- One step, `shift.awaiting_family`, with her, the offer, the time it is due
  and the rules it read.

Every other offer for the visit stays open.

### 3.4 The family's answer

A client's family's messages are decided where they are today, in
`care_family.family_move`. One rule is added, straight after emergency,
problem and complaint wording and before everything else:

> The question about a replacement went, it is the last thing we said to
> them, these messages were written after it went, and together they are a
> plain yes or a plain no.

"Plain" is what it is for a caregiver's report: `coordinator.read_answer`, a
few words, no "but". No model is asked about such a batch.

**Yes.** Under the family's lock, then the visit's, the wait is looked at
again. If it still stands, she is confirmed as `accept_offer` confirms
today: caregiver on the visit, booking number up, timers set, `shift.confirmed`
with "The family said yes" and the reason she was asked. She is told
"confirmed". Every other open or waiting yes is told the visit is filled. The
family gets one line back: thank you, she is confirmed for that time. If the
wait had gone to the owner and its case is still open, the case is closed as
answered by the family.

**No.** The wait ends. Her offer becomes "the family said no". She is told a
fixed sentence: the family has asked for someone else this time, thank you
for saying yes. The family is told we are arranging someone else and will
tell them. The search carries on (3.7).

**Anything else** is not an answer. It is decided by today's rules as if no
question were open. If those rules give the words to a person (an emergency,
a problem, a complaint, a hand-over), the wait goes to the owner at once
(3.5) with those words on its case. If they answer from the roster or it is
a thank-you, the wait stays as it is.

A yes or no that arrives when the question is not the last thing we said to
them (a note or the weekly question went since) is not read as an answer.
Straight after the weekly question "theek hai" is the week's answer, as today.

### 3.5 No answer in time, and the owner

When the timer finds the wait still unanswered:

- The wait is now with the owner. A case of a new kind, "approval", is
  opened for the visit and her offer, with the reason in a sentence.
- She is told one line: we are still waiting to hear from the family, the
  coordinator will confirm with you.
- The family is sent nothing more.
- One step, `approval.lapsed`.

The same case is opened at once, without a timer, for line 6 of 3.2, for a
family's other words (3.4), and when the owner takes over the family's chat
while a question is open.

The owner has two actions on the case, both checked twice (`owner.allowed`
for the screen, again under the locks):

- **Confirm**: she is confirmed as when the owner puts someone on a visit by
  hand, and the family is told who is coming. Not offered once the visit's
  time is over.
- **Let go**: the wait ends, she is told "not this time", the search carries
  on (3.7).

Until the owner acts, a plain yes or no from the family to a question that
went still counts, and closes the case.

### 3.6 Others who say yes meanwhile

While a visit waits for a family, a yes from someone else with an open offer
does not get "already filled". Her offer becomes "in line", in the order the
yeses came, and she is told one fixed sentence: someone said yes just before
you, we are confirming with the family, we will tell you either way.

- If the kept caregiver is confirmed, everyone in line and everyone still
  thinking is told the visit is filled, in a named order.
- If the wait ends without a confirmation, each yes in line is looked at
  again in its own transaction, under that caregiver's lock and then the
  visit's, in the order of the line. The first who can still take it gets
  what 3.2 gives a fresh yes: the visit kept and the family asked about her,
  or a confirmation. The others stay in line and are told nothing twice.
- A caregiver in line who then says no is out of the line. A "yes, but"
  opens its case for the owner as today; while the visit waits for a family
  the owner cannot accept it, only turn it down, and is told why.

### 3.7 The search around a wait

- No new wave is sent while a visit waits for a family. A wave that falls
  due in that time is remembered, not lost.
- The search's deadline does not hand the visit to the owner while it waits
  for a family.
- When a wait ends without a confirmation the visit is being searched for
  again, in the same search. In order: anyone in line is looked at (3.6). If
  nobody in line takes it and the search's time ran out during the wait, the
  visit goes to the owner as it does at the deadline, and the reason says
  both. Otherwise a wave that fell due is sent now and the wait before the
  next starts now; and if nobody is left to ask and nobody is thinking, it
  goes to the owner as it does today.
- The caregiver the family said no to is not chosen for a later wave of that
  visit. In the owner's list for assigning by hand she stands under "The
  agent would not ask them" with the reason. The owner may still assign her.

### 3.8 What else ends a wait

- **She backs out.** The wait ends, the family is told one line (she can no
  longer come, we are arranging someone else, no need to answer), the search
  carries on.
- **The booked caregiver turns up** before anyone is confirmed, after a
  search that began because she had not confirmed. The visit is hers again,
  as today. The kept caregiver and everyone in line are told it is no longer
  needed, and the family is told one line: no change after all, their usual
  caregiver is coming.
- Each of these closes the approval case if one is open.

A wait that has gone to the owner stays with the owner past the visit's
start. Nothing confirms anyone by itself.

### 3.9 Booked while kept

A caregiver a visit is kept for counts as booked for it wherever a clash is
looked for: who may be asked in a wave, a yes to another visit, the owner's
list. If she says yes to a visit too close to the kept one she is told so in
a sentence of its own, since the kept visit is not hers yet. A caregiver who
is only in line is not counted as booked.

### 3.10 The API, and words for the web app

- `GET /api/rules` lists the tenth rule with its value, range, what it does
  and when a change takes effect. `PUT /api/rules` checks and saves it.
- `/api/cases` lists approval cases with their two actions. A case in full
  shows who the visit is kept for, the question and when it went, when its
  time was up, and what the family wrote since, whole.
- `POST /api/cases/{id}/confirm` and `POST /api/cases/{id}/let-go`.
- `/api/shifts` gives a waiting visit's state and who it is kept for.
- The words for the new steps go into `web/src/lib/timeline.ts`, for the two
  actions into `web/src/lib/cases.ts`, and for the new state where the web
  app words a visit's state, in the same commit. Nothing else under `web/`
  is touched. A screen is the other session's.

### 3.11 The simulator

- A simulated family has a habit for this question, fixed by its phone and
  the visit's start: most say yes, some say no, some never answer, a few
  write something else. Its messages carry what they mean.
- The simulated owner acts on an approval case: confirm or let go, by its
  own dice.
- The simulated owner who changes rules (`sim_rules.py`) turns this rule on
  and off like the others, with bad values among them.
- `run_simulation.py --approval` turns the rule on for every agency from the
  start, with the simulated owner on and three workers. It prints its counts
  and writes no file.
- Four rules are checked after every run, each judged by the rules its step
  names:
  - I37. Nobody was confirmed by the agent for a visit whose family was
    asked, without that family's yes or the owner's confirmation.
  - I38. Nobody a family said no to was asked or confirmed by the agent for
    that visit afterwards.
  - I39. No visit was ever kept for two at once, and every wait ended in
    exactly one way or is still open with its visit waiting.
  - I40. Every wait whose time ran out has its case, and every caregiver who
    said yes was told how it ended.

## 4. Acceptance checks

Each is a test, seen failing before the code that passes it.

The rule, with no database:

394. With nothing set the rule is off. 5 and 60 minutes are accepted; 4, 61,
     a fraction, a word and `true` are refused in a sentence that names the
     rule and what it may be.
395. `GET /api/rules` lists ten rules, the tenth with its sentences, and its
     "takes effect" sentence says a family already asked keeps its time.
396. The decision of 3.2 is a function with no database in it. Each of its
     seven lines has a case where it is the only line that applies, and the
     order is tested: quiet hours and too little time together give line 4.

When a family is asked:

397. Rule on, a caregiver says yes: the visit waits for the family with no
     caregiver on its row and its booking number unchanged, her offer is
     kept, she is told to wait and for how long, the family is asked one
     question that names her and the time, and one timer is set.
398. Rule off, the same yes gives the same steps and messages as before this
     spec, with no new key in any step.
399. No family on record, a search after a no-show, quiet hours and a visit
     that starts too soon each confirm her at once, and the step says the
     family was not asked and why. Each has its own case.
400. The owner assigning by hand and the owner accepting a "yes, but" ask no
     family, rule on.
401. A second visit of the same family gets a yes while the first question
     is open: the second is kept and goes to the owner with no second
     question. The test agency has two visits and two families.
402. The family's chat is with the owner: the visit is kept, a case is
     opened, the family is sent nothing.
403. The rule is turned off while a family is being asked: nobody is
     confirmed by that, and the family's yes still confirms.

Yes and no:

404. "haan" confirms her: caregiver on the visit, booking number up by one,
     the timers of a confirmed visit set, she is told "confirmed", the
     family is thanked and told the time, and every other open offer is told
     the visit is filled.
405. "nahi" lets her go: she is told the fixed sentence and nothing the
     family wrote, the family is told we are arranging someone else, and the
     visit is being searched for again in the same search.
406. She is not chosen for the next wave of that visit, and is chosen for
     another visit of another client the same day.
407. In the owner's list for assigning by hand she stands under "The agent
     would not ask them" with the reason, and the owner can still assign her.
408. A yes from the family after the owner let her go changes nothing and
     confirms nobody.
409. Two messages from the family, a yes and then a no in one batch, are not
     a plain answer.
410. The same yes delivered twice confirms once and thanks once.

Reading the answer:

411. A yes written before the question went answers nothing. Put in place by
     hand: the family's message has the lower id.
412. A yes written after the weekly question went, with the approval
     question older, is the week's answer and confirms nobody. And the other
     way round.
413. A yes while the question is queued and has not gone answers nothing.
414. "haan, par woh pichhli baar late aayi thi" is not an answer: it reaches
     the owner whole on the approval's case, and nobody is confirmed.
415. Emergency wording and problem wording from the family during a wait go
     where they go today, and the wait goes to the owner at once.
416. "kaun aa rahi hai?" during a wait is answered from the roster as a
     visit with nobody yet, and the wait stays open.
417. With a care model set, a plain yes or no to the question is never given
     to it, and a longer reply is read as it is today. A scripted model that
     fails if asked.

Silence, and the owner:

418. With no answer, at the minute the time is up: a case of kind "approval"
     is open with its reason, she is told the coordinator will confirm, the
     family is sent nothing, and nobody is confirmed.
419. The timer of a wait that ended does nothing. Put in place by hand: an
     answered wait and its timer still in the queue.
420. The owner confirms: she is on the visit, the family is told who is
     coming, the case is closed. The owner lets go: she is told, the search
     carries on, the case is closed.
421. Each action is refused in a sentence if the wait has ended since the
     screen was drawn, and changes nothing.
422. After the visit's time is over the case offers "let go" only.
423. A late yes from the family, with the case open and the owner not yet
     acted, confirms her and closes the case.

Others meanwhile:

424. A second caregiver says yes during a wait: she is in line and is told
     so, once. She is not told "filled".
425. The family says yes: the one in line and the one still thinking are
     both told the visit is filled, in the order their phones give.
426. The family says no with two in line: the first in line is kept and the
     family is asked about her, the second stays in line and is told nothing
     more. The test has three caregivers who said yes.
427. The first in line has taken another visit too close since: she is told
     so, and the second is the one kept.
428. A caregiver in line says no: she is out of the line. A "yes, but"
     during a wait opens its case, and "accept" on it is not offered and is
     refused in a sentence.

What else ends a wait:

429. The kept caregiver says she cannot come: the wait ends, the family is
     told once, the search carries on, and a yes from the family afterwards
     confirms nobody.
430. The booked caregiver turns up during a wait after a search for no
     confirmation: the visit is hers, the kept caregiver and the line are
     told, the family is told their usual caregiver is coming.
431. Each of 429 and 430 closes an open approval case.

The search around a wait:

432. A wave that falls due during a wait sends no offer. When the family
     says no it is sent then, and the next wave's wait is counted from then.
433. The search's deadline passes during a wait: the visit does not go to
     the owner. When the family says no and nobody is in line, it does, and
     the reason says both.
434. The deadline passed, the family says no, one is in line: she is looked
     at first, and the visit goes to the owner only if she cannot take it.
435. A family's no with nobody left to ask and nobody thinking sends the
     visit to the owner as today.

Booked while kept:

436. A caregiver a visit is kept for is not chosen for a wave of a visit
     that overlaps it, and her yes to an offer she already had for such a
     visit is refused in the sentence about the kept visit.
437. A caregiver who is only in line is still chosen for other visits.

Locks and the database:

438. The family's yes waits on the visit's lock: with the lock held, the
     visit still has no caregiver and "confirmed" is not queued; let go, and
     both are done.
439. The owner's confirm and the family's no at the same moment: exactly one
     takes effect and the other is refused or does nothing. Both orders.
440. The database refuses a second unsettled wait for one visit and a second
     open question for one family, and migration 0015's test names 0015.
441. Another agency can read none of it.

The API and the web app's words:

442. An approval case in full shows who the visit is kept for, the question,
     when it went, when its time was up and the family's messages since,
     whole; its actions are the two of 3.5.
443. `/api/shifts` shows a waiting visit and who it is kept for.
444. Every new step type and both actions have their words in the web app's
     files, and the web tests that read the backend pass.

The simulator:

445. Each of I37 to I40 has a by-hand case in which it is the only rule that
     speaks, made where it can be by the product's own code with one guard
     taken away.
446. The same seed gives the same simulated family the same habit, and the
     habit does not depend on a database id.
447. A simulated family's answer costs no model call, key or no key.

Runs:

448. 300 plain and 300 care agencies with the rule off give the same
     timelines event for event as before this spec, with one worker, run
     quietly and beside a `VACUUM` loop.
449. 300 agencies with the rule on from the start (`--approval`) break no
     rule. The printed counts are not all of one kind: some yeses, some
     noes, some lapses, some not asked for each of the four reasons.
450. 300 agencies with rules changing (`--rules`), this rule among them,
     break no rule.
451. With one worker and the rule on, the same seed gives the same timelines
     twice.
452. The whole suite, `ruff` and the web tests pass.

After a deploy the owner asks for:

453. In a sandbox of my own: the rule is turned on through the API, a visit
     is cancelled, a caregiver says yes, the family's question is on the
     timeline, a yes written as the family confirms her.

## 5. Out of scope

- **A screen** for the rule or for the approval case. The other session's,
  agreed with the owner first.
- **A reason for a no.** The family is not asked why, and nothing they write
  is shown to the caregiver.
- **A standing no.** "Never send her again" is the owner's to hear and to
  act on by hand; a list of who a client will not have is its own spec.
- **Choosing between two caregivers.** The family is asked about one at a
  time, in the order they said yes.
- **A reminder to the family,** and a second asking.
- **Approval for the owner's own decisions,** and for a booked caregiver who
  gets her visit back.
- **Quiet hours for telling a family who is coming.** As today.
- **Different rules for different clients.** One rule for the agency.
- **A model reading the answer.** The two care sets have no such messages,
  and a set is written before the code that it scores.

## 6. Decisions, and what was turned down

Six choices are the owner's. Each has my recommendation first.

1. **No answer in time goes to the owner; the agent never confirms over
   silence (yours).** Turned down: confirming when the time is up. A rule
   called "a family approves" that confirms without the family is the old
   behaviour with a delay, and the one thing the family was promised did not
   happen. The price: an owner who is not watching leaves a willing
   caregiver waiting.
2. **Too little time to ask means she is confirmed as today (yours).** "Too
   little" is exact: the family's minutes do not all fit before the visit
   starts. Turned down: asking anyway with less time, which makes the wait a
   number nobody set, and handing every late replacement to the owner, which
   is the hour the owner is least free.
3. **In quiet hours she is confirmed as today, and the family is told as
   today (yours).** A question at 2 am is worse than a line at 2 am, and a
   night visit cannot wait for six. Turned down: keeping the visit until the
   morning. The price: the rule does not bind at night, and the step says
   so each time. Whether a family should be told at night at all is today's
   behaviour and is not changed here.
4. **After a no-show the family is not asked (yours).** They have already
   been told she has not arrived and are waiting. Turned down: asking the
   same way, which adds the family's minutes to an uncovered visit that has
   already started.
5. **The owner's own decisions ask no family (yours).** Assigning by hand
   and accepting a "yes, but" are a person deciding, and that person can
   ring the family. Turned down: asking then too, which would make the
   owner's "confirm" not confirm.
6. **One question at a time for a family; a second replacement goes to the
   owner (yours).** With two questions open, "haan" answers which? Turned
   down: reading the caregiver's name out of the reply, which is reading
   free text for a decision that puts a person in a home, and holding the
   second question back until the first is answered, which can use up all
   its time.

Decided while writing, not the owner's unless they disagree:

7. **A new state for the visit, not a flag beside "being searched for".**
   Nearly twenty lines of the code ask whether a visit is being searched
   for, and most do something only if it is. With a new state every one of them does
   nothing until it is taught; with a flag every one of them carries on
   until it is taught. The first fails toward a person, the second toward a
   second confirmation.
8. **A wait is its own row, tied by ids** to the visit, the offer, the
   family and the question's message. "The family was asked and said yes"
   is then a fact about rows, not about two things that happened at about
   the same time.
9. **Yes and no are read by the lists a report's answer is read by, and no
   model is asked.** A model that reads "haan" wrong confirms a stranger
   into a home. Anything that is not a few plain words goes to a person,
   which is the side to err on. The price: "yes please, thank you so much,
   that is fine" reaches the owner, not the roster.
10. **The answer's rule comes before the roster's.** "haan, kab aayegi?"
    is a yes with a question. Read as a roster question it would be told
    "we are arranging someone" while the caregiver waits. Read as a yes, the
    line that confirms her gives the time.
11. **The kept caregiver counts as booked, so the family's yes needs no
    lock on her.** The family's answer holds the family's lock and the
    visit's. Taking hers too would be a second person's lock after a
    visit's, against the one order. Because a kept visit already counts
    against her wherever a clash is looked for, nothing she does meanwhile
    can leave her with two.
12. **A yes in line is looked at again by its own job,** under that
    caregiver's lock and then the visit's. The family's no cannot take her
    lock in the right order. With three workers two such jobs can run at
    once; each looks again under the visit's lock, so one is kept and the
    other is back in line.
13. **Waves stop during a wait.** Asking ten more people about a visit that
    is probably taken spends their attention and, with a limit on offers,
    their day's count. The price: after a no the search has lost the
    family's minutes.
14. **A late answer still counts while the owner has not acted.** The
    family did what was asked. Throwing it away would have the owner ring
    them to hear the same word.

## 7. Amendments made while building

| Where | What changed, and why |
|---|---|
| 3.5, the owner's "let go" | **An offer has a fourth new state, `let_go`.** The spec named three (`kept`, `in_line`, `refused`). The owner letting a caregiver go is not the family's no: rule I38 must not treat it as one, and the owner may confirm her for the same visit later. So the offer says which of the two it was. |
| 3.3, the row | **The wait's row is made before its question, and the question's id is set after.** The spec had the row carry the id of the question from the start. Two visits of one family can be kept at the same moment by two workers, and "one question open per family" is the database's to decide: the row is inserted with `ON CONFLICT (family_id) WHERE state = 'asked' DO NOTHING`, and only the one that got in sends a question. The check that a wait in state `asked` has a question was relaxed to allow that moment, inside one transaction. A second visit of the same family goes straight to the owner, as 3.2 says. |
| 3.6 | Two columns the spec did not list: `offers.said_yes_at` (the order of the line; a seed fixes it, where the offer's id does not) and `shifts.wave_due` (a wave that came due during a wait). |
| 3.6 | **The line is looked at in a job of its own** (`approval_line`). The spec had the next in line taken "when the wait ends". The wait ends under the family's lock or the owner's hand; the next caregiver's lock comes before the visit's in the one lock order, and it cannot be taken while the visit's is held. So the ending queues a job, and the job takes the person, then the visit, and looks again at both. |
| 3.4, "anything else" | **Hand-over words go on the wait's own case, not on a chat case.** The spec said the wait goes to the owner "with those words on its case". A hand-over would otherwise open a second case about the same family in the same minute. An emergency, a problem or a complaint still goes where it goes today, and the wait gets its case as well: those are about care, and the owner must not have to find them under "family has not confirmed". The step that tells the owner (`owner.notified`) is still written, so I31 finds every word. A note on an approval case says who wrote it (`by`), because the case is about the caregiver and the words are the family's. |
| 3.6 | **A caregiver whose yes is kept or in line can still be answered.** The router lists that yes as an item of theirs ("your yes (waiting for the family)", "your yes (in line behind someone else)"). A cancel about it backs them out; anything else gets "we are still waiting", once a minute. With keywords, a plain yes with only such an item and no offer open is read as about it. |
| 3.7 | "The deadline does not end a search while someone is in line" is one line in `deadline_timer`. When the line empties with the deadline passed, the search ends then, with a reason that says the family was asked. |
| 3.9 | A visit kept for a caregiver counts as theirs for clashes, with its own sentence (`clashes_with_kept_shift`): "you are waiting to hear about another visit at that time" is not "you are booked". |
| 3.8, a reclaim | **The step that gives a visit back names the wait it ended** (`approval_id` on `shift.reclaimed`), only when there was one. I39 counts how each wait ended from the steps, and a reclaim was the one ending with no id to count by. With the rule off the step is as it was, key for key. |
| 3.4, the thank-you | The family's "thank you, she is confirmed" is written into the visit's story (its step carries the visit's id). Rule I5, from week 2, wants a family told who is coming after every confirmation, and for a family's own yes that sentence is the telling. I5 now accepts it by its reason, and leaves out a client with nobody on record, who has nobody to tell. |
| 3.10 | A case in the API has an `approval` part (empty for other kinds): the wait's state and why it is the owner's, who the visit is kept for, the family, the question, when it went and when it was due, and what the family wrote since. `/api/shifts` says who a visit is kept for. Two routes: `POST /api/cases/{id}/confirm` and `/let-go`. |
| 3.10, words | Everything the product says is written for any caregiver: "them" and "they", never "her". The spec's own examples say "she"; the sentences do not. |
| 3.11, habits | A simulated family says yes 60 times in 100, no 15, something else 7, and never answers 18. It answers between 1 and 20 minutes after the question, in whole minutes: with 15 given, some answers arrive after the time is up (decision 14 is then met), and whole minutes put an answer at the very moment a timer or the owner acts. A second question about the same visit has dice of its own. |
| 3.11, `--approval` | One client in every such agency has no family on record (the last by name), so that "not asked: no family" happens. Without it that count was nought in every run, and a count that has only ever been nought has not been tested. |
| 3.11, I40 | "Was told how it ended" looks from one minute before the ending step. "Filled" and "no longer needed" are said once a minute, so the telling can be the same sentence a moment earlier; and inside one transaction the message can be queued a moment before the step is written. A message counts from when it is queued: if the owner holds that chat it is not sent, and the owner is the one talking to them. |
| 3.11, I31 | A family's yes or no is one more thing a message can end as, and a note on an approval case counts as their words reaching the owner. |
| 3.6, and rule I9 of spec 004 | **Found by the simulator, 28 Dec 2026: rule I9 did not know a visit can wait for a family.** In 11 of 300 agencies with the rule on, someone had said "yes, but" while a family was being asked about someone else. The case for that "yes, but" was open, as 3.6 asks, and I9 ("no open case is about something already settled") listed only "searching" and "escalated" as visits that still need someone. The product was right and the rule was out of date: a visit that waits for a family has been given to nobody. I9 now lists the third state. The test (`test_found_by_the_simulator_a_yes_but_during_a_wait_breaks_no_rule`) was seen failing first, and it also puts a case back by hand after the family's yes to see that I9 still speaks then. A new state has to be taken to every old rule that lists states; the two that do (I3 and I9) were read again. I3 is left as it is: a visit still waiting at the end of a run is not "left searching", it has a timer or the owner's case, which is what I40 checks. |
| 3.11, habits | One simulated caregiver in twelve backs out of a visit kept for them, 1 to 12 minutes after it was kept (`sim_approvals.backs_out`, a job of its own). Without it "withdrawn" was nought in every run, so the path of R98's first line had never been taken by a simulated agency. Only with simulated families on: a real agency's caregivers, and a sandbox's, never back out by dice. |
| Checks, the deliberate breaks | 168 breaks were made in a copy of the source. 31 were noticed by no test, and each has a test now in `tests/test_approval_found.py`, seen failing against its break. None was a fault in the product: every one was a guard that could be taken out unnoticed. Five were a second look under a lock, four a job that runs twice or late, four "which one", five a rule after a run that was never the only thing wrong. The first run had said 3, not 31: a test that was failing for its own reason stood in front of 44 breaks (the debrief, section 6). |
