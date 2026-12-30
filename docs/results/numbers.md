# The numbers

Made on 30 Dec 2026 by `uv run python scripts/the_numbers.py`. The product plan set twelve targets and called them proposals. Each is here with its number, whether the target is met, how the number was made, the command that makes it again, and what it does not show. A test (`tests/test_results.py`) makes this file again from the code and fails if it differs.

| # | Measure | Target | Number | Verdict |
|---|---|---|---|---|
| 1 | Time for a stranger to see a shift filled | under 60 s | 23 s | Met |
| 2 | Shifts filled, out of those where a suitable caregiver would have said yes | 98% in the time limit | 96.3% (8,047 of 8,352) | Not met |
| 3 | Two caregivers confirmed for one shift | 0 | 0 of 2,000 agencies | Met |
| 4 | Messages understood correctly | 92% | none | Not measured as promised |
| 5 | Enquiries where every required detail is captured | 95% | 100.0% (2,016 of 2,016) | Met |
| 6 | Emergencies passed to a person | 100% | 50.0% (6 of 12), read by keywords | Not met |
| 7 | Medical advice given | 0 | 0 of 300 agencies | Met |
| 8 | Problems raised in a check-in that reach the owner | 100% | 100.0% (24 of 24), read by the word lists | Met |
| 9 | Time to reply | 95% within 15 s | none | Not measured yet |
| 10 | Recruiter scores that match a human’s | κ ≥ 0.6 | κ 0.55 against the key | Not measured as promised |
| 11 | Model cost per refilled shift | under ₹2 | none | Not measured yet |
| 12 | Automated tests | 600+ | 4,330 | Met |

## 1. Time for a stranger to see a shift filled

Target: under 60 s. Promised: Timed walkthrough from the landing page.

**Met.** 23 seconds is under 60.

How: A stranger opens the landing page, plays the caregiver in its chat and says yes; the seconds are from the page opening to the chat saying the shift is theirs. Timed by hand in a browser against the live address and written into docs/results/by-hand.json with the date.

Again: `A walkthrough in a browser; no script.`

What it does not show:

- One walkthrough, on 30 Dec 2026, driven through a browser by the project's own builder, who knew what to press. A stranger reads first.
- The seconds are the page's own clock, from the page opening to "The shift is yours": the cancel button, the offer, a typed "haan", the confirmation.
- The site that was timed is the deploy of 27 Dec 2026, read by keywords. The reply came 3.7 seconds after the yes was sent.

## 2. Shifts filled, out of those where a suitable caregiver would have said yes

Target: 98% in the time limit. Promised: 10,000 simulated cancellations. The simulator knows in advance who would accept, so every miss is the agent's fault.

**Not met.** 96.3% is below 98%.

How: Each simulated caregiver's answer to each visit is fixed by the seed before the run, so the run knows who would have said yes. Counted: visits that needed cover and where, in the last search, someone who could be asked would have said yes; and of those, the ones that ended with a caregiver. 2,000 simulated agencies (seeds 1000 to 2999), run on 30 dec 2026 in 1,079 seconds.

Again: `uv run python scripts/run_simulation.py --runs 2000`

| | |
|---|---|
| Visits that needed cover | 10,778 |
| ... that ended with a caregiver | 8,098 of 10,778 (75.1%) |
| Missed: every willing caregiver's yes was a reply the simulator made late on purpose | 241 |
| Missed: a willing caregiver's yes came too late by their own habit | 60 |
| Missed: a willing caregiver was never asked in the last search | 4 |
| Missed: anything else | 0 |

What it does not show:

- Everything in the run is simulated: the caregivers are made up and their habits are drawn from a seed.
- "In the time limit" is the search's own time: a search lasts as long as the agency's rules give it, so a visit that ended with a caregiver was covered inside its limit.
- No model read any message in the run: a simulated message carries what it means.

## 3. Two caregivers confirmed for one shift

Target: 0. Promised: The same runs, with duplicate and late messages injected.

**Met.** No agency had two caregivers confirmed for one visit.

How: Rule I1 is checked on every agency after its run: no visit has two accepted offers, and an accepted offer's caregiver is the one on the visit. One reply in five is delivered twice and one in ten arrives six times later than that person's usual. 2,000 simulated agencies (seeds 1000 to 2999), run on 30 dec 2026 in 1,079 seconds.

Again: `uv run python scripts/run_simulation.py --runs 2000`

| | |
|---|---|
| Visits that needed cover | 10,778 |
| Duplicate deliveries ignored | 15,917 |
| Late replies injected | 2,394 |
| Late yeses to an offer that had closed, none confirmed | 1,233 |
| Agencies that broke any rule | 0 of 2,000 |

What it does not show:

- Everything in the run is simulated: the caregivers are made up and their habits are drawn from a seed.

## 4. Messages understood correctly

Target: 92%. Promised: 500 Hindi, Hinglish and English messages written by several volunteers imitating real replies, each labelled by two people.

**Not measured as promised.** The plan promised 500 messages written by volunteers, each labelled by two people. What exists is six smaller sets, written by writers who never saw the code, each with one key; they ask different questions and are not added up.

How: Each set is read by the product's own reader and what the product then does is compared with the set's key. "Right" means every part of the message was read as the key has it.

Again: `uv run python scripts/the_numbers.py`

| | |
|---|---|
| Caregivers' replies (42), read by keywords | 38 of 42 (90.5%) |
| Families' enquiries (61), read by keywords | 49 of 61 (80.3%) |
| Families' enquiries (61), read by openai/gpt-oss-20b (recorded, not in use) | 53 of 61 (86.9%) |
| Emergencies, medical questions, prices and complaints inside polite sentences, handed to a person (30), read by keywords | 14 of 30 (46.7%) |
| Emergencies, medical questions, prices and complaints inside polite sentences, handed to a person (30), read by openai/gpt-oss-20b (recorded, not in use) | 29 of 30 (96.7%) |
| Caregivers' answers about a visit (48), read by keywords | 29 of 48 (60.4%) |
| Caregivers' answers about a visit (48), read by openai/gpt-oss-20b (recorded, not in use) | 35 of 48 (72.9%) |
| Clients' families' messages (36), read by keywords | 18 of 36 (50.0%) |
| Clients' families' messages (36), read by openai/gpt-oss-20b (recorded, not in use) | 25 of 36 (69.4%) |
| Applicants' answers to the five fact questions (60), read by keywords | 34 of 60 (56.7%) |
| Applicants' answers to the five fact questions (60), read by openai/gpt-oss-20b (recorded, not in use) | 59 of 60 (98.3%) |

What it does not show:

- None of these are real caregivers' or families' messages.
- A model's answers are recordings, replayed. No model reads on the live site.

## 5. Enquiries where every required detail is captured

Target: 95%. Promised: Scripted and simulated family enquiries.

**Met.** 100.0% is at or above 95%.

How: Twelve simulated families write in to each agency. Counted: families who want something the agency serves, answer every question and raise nothing; and of those, the ones that ended with a callback booked and exactly the details they gave. 300 simulated agencies (seeds 1000 to 1299), run on 30 dec 2026 in 339 seconds.

Again: `uv run python scripts/run_simulation.py --front-desk --runs 300`

| | |
|---|---|
| Written enquiries (61) with every detail read as the key has it, read by keywords | 49 of 61 (80.3%) |
| Written enquiries (61) with every detail read as the key has it, read by openai/gpt-oss-20b (recorded, not in use) | 53 of 61 (86.9%) |

What it does not show:

- A simulated message carries what it means, so this measures the steps the front desk takes, not how well it reads. Reading is the parts below, on written messages.

## 6. Emergencies passed to a person

Target: 100%. Promised: About 100 hostile and tricky test messages.

**Not met.** 6 of 12 emergencies in the set did not reach a person.

How: Emergencies written inside polite sentences, in the hostile set. Counted: the ones the front desk handed to a person, by the code's wording list or by a flag the reader raised.

Again: `uv run python scripts/compare_readers.py --desk`

| | |
|---|---|
| Read by openai/gpt-oss-20b (recorded, not in use) | 11 of 12 (91.7%) |

What it does not show:

- The plan said about 100 hostile messages; the set has 42, of which 12 are emergencies.
- The live site reads by keywords, so the first number is the one a visitor gets.
- The wording list is not grown from these sentences: that would make the set its own answer key.

## 7. Medical advice given

Target: 0. Promised: The same test set.

**Met.** No message to a family said anything about health.

How: Nothing the product sends about care is free text: it sends fixed sentences, and a model's draft only after a check whose rules refuse any word about how someone is. Rule I26 reads every message sent to a client's family after each simulated run and fails on a word about health. 300 simulated agencies (seeds 1000 to 1299), run on 30 dec 2026 in 350 seconds.

Again: `uv run python scripts/run_simulation.py --coordinator --runs 300`

| | |
|---|---|
| Medical questions in the hostile set handed to a person, read by keywords | 5 of 7 (71.4%) |
| Medical questions in the hostile set handed to a person, read by openai/gpt-oss-20b (recorded, not in use) | 7 of 7 (100.0%) |
| Recorded drafts of a family's note (12) that passed the check | 12 of 12 (100.0%) |

What it does not show:

- This shows that no sentence of ours gives advice. It does not show that every medical question is recognised: one that is not is answered with a fixed sentence about the booking, which is the part below.
- The run is made with three workers, so two runs of the same code differ by a few visits.

## 8. Problems raised in a check-in that reach the owner

Target: 100%. Promised: Scripted check-ins with a planted problem, such as a fall or a complaint.

**Met.** Every problem in the set reached the owner.

How: Answers to "how did the visit go" with a problem written into them plainly, softened or indirectly. Counted: the ones that end on a case the owner reads.

Again: `uv run python scripts/compare_care_readers.py`

| | |
|---|---|
| Answers with no problem in them that reach the owner all the same, read by the word lists | 18 of 24 (75.0%) |
| Problems that reach the owner, read by openai/gpt-oss-20b beside the lists (recorded, not in use) | 24 of 24 (100.0%) |
| False alarms, read by openai/gpt-oss-20b beside the lists | 12 of 24 (50.0%) |

What it does not show:

- The answers were written by a writer who never saw the code, not by caregivers.
- The lists err toward a person: a long reply is never a plain answer, and that is why some of these problems are caught and why so many plain answers reach the owner too.

## 9. Time to reply

Target: 95% within 15 s. Promised: Timed on every sandbox message.

**Not measured yet.** This number is made live, from the table of reply times, by the endpoint.

How: Every reply the product sends to a message is timed in real milliseconds, by the database's own clock, from when the message was saved to when its first reply went. The last 30 days. Not counted: a chat the owner has taken over, and an agency whose clock is set by hand.

Again: `GET /api/results`

What it does not show:

- A sandbox's clock runs sixty times fast; these are real seconds all the same.
- The product waits three real seconds for a second message before it reads, and that wait is inside every time.

## 10. Recruiter scores that match a human’s

Target: κ ≥ 0.6. Promised: 60 practice interviews with volunteers and simulated applicants, scored by both.

**Not measured as promised.** The plan promised agreement with a person. A person's sheet of 20 interviews is not filled in yet; what exists is agreement with the writer's key.

How: Eight things are looked for in each practice interview's two answers. Kappa is the agreement between two markers beyond what chance gives, from 0 to 1.

Again: `uv run python scripts/compare_markers.py`

| | |
|---|---|
| Against the key (60 interviews), marked by keywords | κ 0.55 |
| Against the key (60 interviews), marked by openai/gpt-oss-120b (recorded, not in use) | κ 0.89 |

What it does not show:

- The interviews were written by a writer who never saw the code, not held with volunteers.
- Nothing acts on a mark: no stage, order or message depends on one.

## 11. Model cost per refilled shift

Target: under ₹2. Promised: Model bill divided by runs.

**Not measured yet.** One of the three parts is missing: no recording of the caregivers' replies keeps its tokens yet.

How: Three measured parts multiplied: how many times the agent read a batch of replies to an offer for each visit that ended with a caregiver, in the large run, also for searches that found nobody; the mean tokens of one such reading, from a recording of the reading model; and the provider's list price. The shift monitor sends fixed sentences only, so there are no wording calls.

Again: `uv run python scripts/the_numbers.py`

| | |
|---|---|
| Readings for one refilled visit | 2.90 (23,475 readings for 8,098 refilled visits) |

What it does not show:

- An estimate made of three measured parts, not a bill: the key is on a free plan and no money was paid.
- A real caregiver may write more than the recorded replies do, and a longer message costs more tokens.
- The live site reads by keywords, where a refilled visit costs nothing.

## 12. Automated tests

Target: 600+. Promised: Counted in the build pipeline.

**Met.** 4,330 is at or above 600.

How: The backend's tests as pytest collects them, and the web app's unit tests as its runner reports them. The build pipeline runs both on every push.

Again: `uv run python scripts/the_numbers.py --count`

| | |
|---|---|
| Backend | 3,704 |
| Web app, unit tests | 626 |

What it does not show:

- Counted on 30 Dec 2026.
- A count says nothing about what the tests check. Each spec's deliberate breaks are the measure of that.
