# 017: Sign-in for owners

Status: **approved by the owner on 30 Dec 2026, as written, with the five choices in section 6 as recommended.**

The plan's line is: "Owners sign in with an emailed link. A sandbox visitor
gets an anonymous session." and, in the stack table, "No passwords to
store." The second half exists since week 4. This spec builds the first.

Why now, before Telegram: today every agency is a sandbox that is deleted
after two hours, and whoever holds its cookie is its owner. A Telegram chat
has to be tied to an agency that is still there tomorrow, and to an owner
who can come back to it from another browser. Sign-in is what gives the
product an agency that is kept.

## 1. What it does

An owner types their email address. If that address is one the site knows,
it is sent one link. Opening the link and pressing one button signs that
browser in for thirty days. A signed-in owner has one agency that is kept:
their rules, their roster and their timeline are there when they come back.
The sandbox is unchanged: a stranger still needs no account.

## 2. Rules it must never break

- **No password is stored, asked for or accepted anywhere.**
- **No secret is stored as itself.** A link's token and a session's token
  are kept only as SHA-256 hashes, as a sandbox's token already is
  (`tenants.hash_token`). The token is 32 random bytes from `secrets`.
- **A link works once, for fifteen minutes, and only the newest one.**
  Asking for a new link ends every earlier link of that address.
- **A link is used by a button, never by being opened.** Mail scanners
  open every link in a message. `GET` on a link changes nothing; only a
  `POST` signs in.
- **The answer to "send me a link" is the same for every address.** Known,
  unknown, over its limit, mail failing: one sentence, one status, and the
  mail is sent after the answer so the time taken says nothing either.
- **An email address is in exactly one table** (`owners`). It is never in
  an event, a job's payload that outlives the job, a log line, `reply_times`
  or `model_calls`, and no model is ever shown one.
- **A session opens one agency, the owner's own.** Every existing endpoint
  goes on finding its agency through one function (`current_tenant`), which
  now reads two cookies. Tenant data still goes through
  `db.transaction(tenant_id)`; nothing about row-level security changes.
- **Signing out ends the session in the database,** not only in the browser.
- **Times here are the database's real `now()`.** A link's fifteen minutes
  and a session's thirty days are real time whatever the agency's clock
  says (the same exception as `locked_until` and `went_at`).
- **With no mail key the product sends no mail and sign-in is off,** as
  reading is by keywords with no model key. On the laptop the link is
  printed to the terminal instead; that printer can never be the live one.
- **The sandbox does not change.** The 300 plain and 300 care timelines are
  the same event for event as before the migration.

## 3. Behaviour

### 3.1 Who may sign in

Addresses come from one setting, `KINSHIFT_OWNER_EMAILS`, a comma-separated
list the project's owner writes on the machine (choice 6.1). An address is
compared trimmed and in lower case. Nothing on the site adds an address.

### 3.2 Asking for a link: `POST /api/signin`

Body: `{"email": "..."}`. Always answers 202 with the same sentence ("If
that address can sign in here, a link is on its way. It works for fifteen
minutes."), except for a body that is not an email address at all (422) and
for an address or a visitor over the limit below, which get the same 202.

- Limits, kept in memory like the other limits on strangers: three links an
  hour for one address, ten requests an hour from one visitor.
- For a known address, in one transaction: the owner's row is made if this
  is their first time, earlier unused links of theirs are ended, and a new
  link row is saved (hash, made at, ends at). No job is queued: a job's
  payload is a row in a table, and the token must be in none. After the
  transaction commits, a background task of the request sends the mail,
  holding the token in memory only. If the process dies first the link is
  never sent and the owner asks again.
- The mail is a fixed text in English with one link,
  `https://<site>/signin#<token>`. The token is in the fragment, so it is
  in no server log and no referrer.

### 3.3 Using a link

- `POST /api/signin/use` with `{"token": "..."}`. Under a row lock on the
  link: if it is unused, not ended and inside its fifteen minutes, it is
  marked used, a session row is made and the cookie `kinshift_owner` is set
  (HttpOnly, SameSite=Lax, Secure on https, thirty days). Anything else:
  410 with one sentence ("This link has been used or has expired. Ask for a
  new one."), the same for every reason.
- Two presses at the same moment make one session: the second waits on the
  lock and finds the link used.
- The first time an owner signs in, their agency is made (3.4) in the same
  request, before the answer.

### 3.4 The kept agency

One per owner, `tenants.kind = 'agency'`, no `expires_at`, never deleted by
the worker's start. It is seeded as a sandbox is, with invented people only,
and its clock is real time (choice 6.2). At most
`KINSHIFT_AGENCIES_MAX` (20) kept agencies exist; past that a first sign-in
is refused in a sentence and no session is made.

### 3.5 Which agency a request is for

`current_tenant` reads the owner's cookie first, then the sandbox's. A
signed-in owner who opens `/sandbox` therefore sees their kept agency.
`GET /api/me` gains `"signed_in": true|false` and, signed in, `"email"`.
`POST /api/sandbox` with an owner's session answers 200 with the kept
agency and makes nothing.

### 3.6 Leaving

- `POST /api/signout`: the session row is deleted and the cookie cleared.
  Other browsers' sessions stay.
- `DELETE /api/owner`: the agency and everything in it, every session,
  every link and the owner's row are deleted in one transaction. The
  address stays in the setting, so they can start again empty.
- Each use of a session moves its `seen_at` at most once an hour. A session
  not seen for thirty days is dead, and the worker's start deletes dead
  sessions and links older than a day.

### 3.7 Mail

`mail.py` has one small interface, `send(to, subject, text)`, and three
things behind it: `NoMail` (no key: nothing is sent, sign-in answers 202 and
does nothing), `PrintedMail` (the laptop: prints the link; refused unless
`KINSHIFT_MAIL_PRINT=1` and the site address is a local one) and one
provider called over HTTPS with `httpx` (choice 6.3). A provider that fails
is not tried again: the owner asks again. No test can send mail: the test
settings empty the mail key as they empty the model's, and a stand-in
fails any test that reaches the real client.

### 3.8 The page

`/signin` (the address field, "check your mail", the button a link lands
on, the two refusals) and a signed-in mark with "Sign out" are the other
session's, agreed with the owner first. The brief goes in the debrief.

## 4. Acceptance checks

| # | Check |
|---|---|
| 530 | A known address asking for a link gets 202, one link row and one mail; the row holds a hash and no token |
| 531 | An unknown address gets the same status and the same body, and no row, no owner and no mail |
| 532 | The fourth request in an hour for one address, and the eleventh from one visitor, answer the same 202 and send nothing |
| 533 | A link signs in once; the second use is 410 |
| 534 | A link older than fifteen real minutes is 410, on an agency whose clock is set a day ahead too |
| 535 | Asking again ends the earlier link: the old one is 410, the new one works |
| 536 | `GET` on the link's address, and `POST /api/signin/use` with no token, change nothing |
| 537 | Two uses at the same moment make one session (a test that holds the link's row lock and waits on `pg_locks`) |
| 538 | The first sign-in makes one kept agency with no `expires_at`; the second sign-in, from another browser, opens the same one |
| 539 | A kept agency is not deleted by the worker's start, however old; an expired sandbox beside it still is |
| 540 | With the owner's cookie every existing endpoint answers for the kept agency; with both cookies the owner's wins; with neither, 401 as today |
| 541 | An owner cannot read another owner's agency: two owners, each asks for the other's case by id, 404 |
| 542 | Sign-out deletes the session row; the old cookie is 401; another browser's session still works |
| 543 | A session not seen for thirty days is 401 and is deleted at the worker's next start |
| 544 | `DELETE /api/owner` leaves no row of that agency in any table, no session, no link and no owner row; another owner's rows are untouched |
| 545 | The twenty-first agency is refused in a sentence and no session is made |
| 546 | A search of every table but `owners`, and of every event, job and log line a sign-in writes, finds no email address |
| 547 | With no mail key nothing is sent and the answer is the same 202; `PrintedMail` is refused on a site address that is not local |
| 548 | No test can reach the mail provider (the stand-in fails one that tries) |
| 549 | The migration's own test, named for 0017: three system tables, no policy, as `tenants` |
| 550 | The 300 plain and 300 care timelines are the same event for event as before, one worker |
| 551 | Deliberate breaks in a copy of the source; each is noticed or gets a test seen failing against it; control before and after |
| 552 | After a deploy the owner asks for: one real sign-in on the live site, by the owner, with their own address |

## 5. Out of scope

- Passwords, "sign in with" another company's account, and two-step codes.
- Signing up without being on the list, and teams: one owner, one agency.
- A kept agency's visits after its seeded week. Nothing in the product
  makes a schedule yet; the roster sheet adds people, not visits.
- Moving a sandbox's contents into a kept agency.
- The pages (3.8), Telegram (now spec 018) and voice notes.
- Changing an address. Delete and start again.

## 6. Choices that are the owner's

**6.1 Who may sign in.** *Recommended: a list of addresses in a setting.*
The site is public and a form that mails any address typed into it is a
way to send strangers mail in the project's name. A list bounds that to
people you chose, and a reviewer you invite can still try it. Turned down:
open sign-up (needs abuse limits, a bounce policy and a privacy page before
it is honest).

**6.2 The kept agency's clock.** *Recommended: real time, seeded with the
demo week of invented people.* A real agency lives in real time, and
Telegram chats with real phones will too. Its weakness is said in section
5: after seven days it has no new visits. Turned down: a fast clock (a week
is over in three hours, and then it is an agency in the past for ever); an
empty agency (nothing to look at until scheduling exists).

**6.3 Who carries the mail.** This one needs an account of yours and a key
you put in `.env` and on the machine yourself; I never see it. *Recommended:
Azure Communication Services Email,* because it is on the credit you
already have and needs no new company. Second choice: Resend's free plan
(simpler to set up, one more account). Everything else in the spec is built
and tested without either, behind `mail.py`; only check 552 needs it.

**6.4 How long things last.** *Recommended: link fifteen minutes, session
thirty days, twenty agencies.*

**6.5 Deleting an account.** *Recommended: in this spec* (3.6). A product
that keeps an address should be able to forget it.

## 7. Amendments made while building

| # | What changed | Why |
|---|---|---|
| 1 | Past the most agencies the answer is 503, and the link is left unused | The owner did nothing wrong and the link is still theirs for its fifteen minutes; when a place is free the same link works (check 545 tries it) |
| 2 | With no mail key, asking for a link makes no owner row and no link | A link nobody can receive is a secret with no use. The answer is the same 202 |
| 3 | The two limits are counted before the address is looked up | So a known and an unknown address use a visitor's ten in the same way, and the count says nothing about who is known |
| 4 | `GET` on `/api/signin/use` is 404, not 405 | The app's last route answers every `GET` it does not know. Nothing changes either way, which is what check 536 asks |
| 5 | Dead sessions and old links are cleared at every start of a worker, not only after a stop | The clearing is two deletes; tying it to "was there a silence" bought nothing |
| 6 | A new step, `agency.created`, with its words in `web/src/lib/timeline.ts` | A kept agency's first step said "sandbox" otherwise |
| 7 | `sandbox.create` and the new `sandbox.keep` share one list of facts (`_facts`) and one seeding (`_fill`) | Two copies of nineteen settings would have drifted. The 300 plain and 300 care timelines do not pass through either |
| 8 | A kept agency has the sandbox's three caps for its whole life: 60 model calls, 300 typed messages, 200 owner actions | Not designed, found while building: the caps are read from the site's settings, whatever the agency's kind. Left as it is and written in the debrief as a weakness; a cap by the day is its own small spec |
| 9 | `httpx` is a declared dependency | It was installed only because the model client needs it |
| 10 | The mail service's API version is `2023-03-31` | Its page lists that and a newer one as supported and marks neither; the older is the one long in use |
| 11 | A week 9 test that reads "every table, by agency" leaves the three new tables out by name | The same finding as `reply_times` in spec 016: a system table has no agency to read it by |
| 12 | Deliberate breaks: 81 made, 71 noticed, 10 not; each of the 10 has a test in `tests/test_found_017.py`, seen failing against its break | Four were the cookie's own attributes (HttpOnly, SameSite, Secure, its thirty days), which no test had read |
