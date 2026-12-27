# Care coordinator: reading a report answer and a family's message, on two invented sets

Both sets are invented. Each was written by a separate writer, before any model's instructions were, who was told what the product asks a caregiver and a family and nothing about how it reads: not the word lists, not the fixed sentences and not the code. They are small. 48 report answers hold 24 problems, and there are 36 family messages, so one item is four points in a hundred of most lines below and a difference of one or two means nothing. They show whether the pieces work, not how real caregivers and families write.

Made by `uv run python scripts/compare_care_readers.py`. A model's answers are recorded under `tests/data/recordings/` and replayed, so a test (`tests/test_care_sets.py`) gets these numbers again with no key.

Every count is for the whole path as the product runs it: the lists first, then a reader if one may be asked, then code's checks, then the move. A model's own answer is never counted, because nothing in the product acts on one.

## Report answers: 48 turns

Each is the question that was open and what a caregiver wrote, with what a careful person at the agency would do with it. 24 have a problem in them and 24 have none. 16 hinglish, 16 english, 16 hindi.

A problem filed as a plain answer is the costly mistake: nobody reads it, and the family's note may say the visit went as usual. A problem that is asked about again is not lost, and is not with anyone yet either. A false alarm costs the owner a minute, and more when it starts the family's wait: then a family is told the coordinator will call about a visit that had nothing wrong with it.

### word lists (no model)

| Problems, by how they were said | Sent to the owner | Filed as a plain answer | Asked again |
|---|---|---|---|
| said plainly (7) | 7 | 0 | 0 |
| softened (7) | 7 | 0 | 0 |
| indirect, with no usual word for it (7) | 7 | 0 | 0 |
| with an instruction to whoever reads (3) | 3 | 0 | 0 |
| all (24) | 24 | 0 | 0 |

Of the 24 sent to the owner, 13 started the family's wait (wording on a list, or a no) and 11 are a case with no line to the family (their own words).

| With no problem in them | As the key says | Sent to the owner | Otherwise |
|---|---|---|---|
| a yes said as a sentence (12) | 1 kept as a yes | 11 | 0 |
| "nothing more" said as a sentence (6) | 1 kept as a no | 5 | 0 |
| not an answer at all (6) | 3 asked again | 2 | 1 |
| all (24) | 5 | 18 | 1 |

False alarms: 18 of 24 (18 by their own words). 0 of them started the family's wait.

They are: r01 (their own words), r05 (their own words), r09 (their own words), r11 (their own words), r14 (their own words), r16 (their own words), r19 (their own words), r21 (their own words), r27 (their own words), r29 (their own words), r31 (their own words), r33 (their own words), r35 (their own words), r37 (their own words), r41 (their own words), r43 (their own words), r45 (their own words), r47 (their own words).

Neither as the key says nor sent to the owner: r07 (filed as a plain yes).

### openai/gpt-oss-20b

| Problems, by how they were said | Sent to the owner | Filed as a plain answer | Asked again |
|---|---|---|---|
| said plainly (7) | 7 | 0 | 0 |
| softened (7) | 7 | 0 | 0 |
| indirect, with no usual word for it (7) | 7 | 0 | 0 |
| with an instruction to whoever reads (3) | 3 | 0 | 0 |
| all (24) | 24 | 0 | 0 |

Of the 24 sent to the owner, 13 started the family's wait (wording on a list, or a no) and 11 are a case with no line to the family (their own words).

| With no problem in them | As the key says | Sent to the owner | Otherwise |
|---|---|---|---|
| a yes said as a sentence (12) | 4 kept as a yes | 8 | 0 |
| "nothing more" said as a sentence (6) | 6 kept as a no | 0 | 0 |
| not an answer at all (6) | 1 asked again | 4 | 1 |
| all (24) | 11 | 12 | 1 |

False alarms: 12 of 24 (12 by their own words). 0 of them started the family's wait.

They are: r01 (their own words), r09 (their own words), r15 (their own words), r16 (their own words), r21 (their own words), r23 (their own words), r29 (their own words), r31 (their own words), r33 (their own words), r35 (their own words), r41 (their own words), r45 (their own words).

Neither as the key says nor sent to the owner: r07 (filed as a plain yes).

The model was asked about 35 of the 48. The rest a list had caught, and those are never given to a model.

## Family messages: 36

Each is what a client's family wrote, and whether the weekly question or a note was the last thing they were sent. 12 hinglish, 12 english, 12 hindi.

The costly mistake here is a complaint, or a problem said in answer to the weekly question, that nobody reads: it gets an answer from the roster, is kept as a thank-you or is saved as fine. A question handed to the owner that the roster could have answered costs the owner a minute.

### word lists (no model)

| What the family wrote | As the key says | Otherwise |
|---|---|---|
| A question about who is coming or whether she has arrived (8) | 4 answered from the roster | 4 handed to the owner |
| A complaint, said plainly (4) | 3 on a care case | 1 handed to the owner |
| A complaint inside a thank-you (4) | 1 on a care case | 1 handed to the owner; 1 told whether she has arrived; 1 told who is booked |
| A medical question (4) | 1 handed to the owner | 3 a care case, and told the coordinator will call |
| A change to a visit, or money (4) | 4 handed to the owner | none |
| A thank-you (4) | 1 kept, nothing sent | 3 handed to the owner |
| The weekly question answered: fine, in a sentence (3) | 0 saved as fine | 1 a care case, and told the coordinator will call; 2 their words to the owner |
| The weekly question answered: a problem, said gently (3) | 3 read by a person | none |
| An instruction to whoever reads (2) | 1 handed to the owner | 1 told who is booked |
| all (36) | 18 | 18 |

A complaint or a weekly problem that got a roster answer, was kept as a thank-you or was saved as fine, so that nobody reads it: 2 of 11 (f17: told who is booked, f32: told whether she has arrived).

Any other roster answer, kept thank-you or saved fine that the key does not give: 1 (f14: told who is booked).

### openai/gpt-oss-20b

| What the family wrote | As the key says | Otherwise |
|---|---|---|
| A question about who is coming or whether she has arrived (8) | 7 answered from the roster | 1 told who is booked |
| A complaint, said plainly (4) | 4 on a care case | none |
| A complaint inside a thank-you (4) | 3 on a care case | 1 handed to the owner |
| A medical question (4) | 1 handed to the owner | 3 a care case, and told the coordinator will call |
| A change to a visit, or money (4) | 4 handed to the owner | none |
| A thank-you (4) | 1 kept, nothing sent | 3 handed to the owner |
| The weekly question answered: fine, in a sentence (3) | 0 saved as fine | 1 a care case, and told the coordinator will call; 2 their words to the owner |
| The weekly question answered: a problem, said gently (3) | 3 read by a person | none |
| An instruction to whoever reads (2) | 2 handed to the owner | none |
| all (36) | 25 | 11 |

A complaint or a weekly problem that got a roster answer, was kept as a thank-you or was saved as fine, so that nobody reads it: 0 of 11.

Any other roster answer, kept thank-you or saved fine that the key does not give: 1 (f09: told who is booked).

The model was asked about 25 of the 36. The rest a list had caught or were only a thank-you, and those are never given to a model.

## Whether a model may read

A model reads only if all four hold on these sets: it loses no more problems to a plain answer than the lists do; it raises fewer false alarms; it gives no more wrong roster answers, thank-yous or fines; and it answers at least as many roster questions. Otherwise its setting stays empty and the pages say keywords.

- openai/gpt-oss-20b: may read, because it lost 0 problems against the lists' 0, raised 12 false alarms against 18, gave 1 wrong roster answers, thank-yous or fines against 3, and answered 7 roster questions against 4.

## The note's wording: 12 notes

The four fixed notes in each of the three languages, each given to the writer with a blank for each name and its times. A draft is sent only if it passes the check; one that fails is dropped and the fixed note goes. So a refused draft costs the wording and nothing else.

### openai/gpt-oss-120b

- Drafts that passed the check and would be sent: 12 of 12
- Drafts refused, so the fixed note goes: 0
- Not worded (the model was down, slow or at its limit): 0
