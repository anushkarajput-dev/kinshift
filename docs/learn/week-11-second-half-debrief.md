# Week 11, second part: sign-in for owners (spec 017)

Built 30 Dec 2026, the day you asked for it ahead of Telegram.

## 1. Where things stand

An owner on your list types their address, gets one link by mail, presses
one button, and that browser is signed in for thirty days. They have one
agency that is kept. The sandbox is as it was.

What exists now:

- `src/kinshift/owners.py`: the address check, the list, asking for a link,
  using one, a session, signing out, forgetting an owner, clearing up.
- `src/kinshift/mail.py`: one `send`, and three things behind it (nothing,
  the terminal, Azure's mail service).
- Migration 0017: `owners`, `signin_links`, `owner_sessions`.
- Four endpoints: `POST /api/signin`, `POST /api/signin/use`,
  `POST /api/signout`, `DELETE /api/owner`. `GET /api/me` says
  `signed_in` and, signed in, `email`.
- `sandbox.keep`: the kept agency, on real time, seeded with the demo week.
- One new step, `agency.created`.
- 31 new tests in three files.

**It cannot send a mail yet.** That needs your Azure mail resource and three
lines you add yourself (section 8). Until then the live site answers "a
link is on its way" and does nothing, and on the laptop the link is printed.

Checked that day:

- The whole suite: 3,735 passed in 37 minutes, the tests for what the
  breaks found among them.
- The 300 plain and 300 care timelines are the same event for event as
  before (97,129 and 206,719 events, one worker).
- 81 deliberate breaks (section 4.2), control clean before and after.
- `ruff check .` is clean; the web app's 626 unit tests pass.

## 2. Follow one sign-in through the code

1. `POST /api/signin` with an address. `owners.normal` trims it and puts it
   in lower case, or says it is not an address (422).
2. Two limits are counted, in memory: ten an hour for the visitor, three an
   hour for the address. Over either: the same answer, nothing done.
3. Not on the list, or no mailer: the same answer, nothing done.
4. `owners.ask`, one transaction: the owner's row (made the first time),
   earlier links ended, a new link saved as a hash. The token comes back to
   the request and is kept nowhere.
5. The answer goes. Then a background task sends the mail. The link is
   `<site>/signin#<token>`.
6. The page reads the token from after the `#` and, at a press, sends
   `POST /api/signin/use`.
7. `owners.use`, one transaction: the link's row is locked. Used, ended or
   too old: 410. Otherwise, if this owner has no agency, one lock for
   "making an agency", the count against the limit, and `sandbox.keep`.
   The link is marked used and a session saved as a hash.
8. The cookie `kinshift_owner` is set. From then on `current_tenant` finds
   the owner's session first and returns their agency; every other endpoint
   is unchanged.

## 3. Decisions, and why

**3.1 A link, not a password.** A password is a secret we would have to
store well for ever, and people reuse theirs. With a link the only secret
that lasts is the owner's mailbox, which is not ours. The price: sign-in is
as available as their mail, and as slow.

**3.2 Hashes, not tokens.** If the database leaked, a table of tokens would
be a table of open doors. A SHA-256 of 32 random bytes cannot be turned
back. A plain hash is right here and wrong for passwords: a password is
short and guessable, so it needs a slow hash; a random token has nothing to
guess.

**3.3 The token is after the `#`.** A browser never sends the part of an
address after `#` to a server. So the token is in no access log, no proxy's
log and no "referrer" a later page is sent. Alternative: `?token=`, which
is in all three.

**3.4 A button, not a `GET`.** Mail scanners and link previews open every
link in a mail. If opening signed you in, the scanner would use the link
before you did. Opening changes nothing; only the press does.

**3.5 One answer for every address.** If "unknown address" were said, the
form would tell anyone whether a person has an account. The limits are
counted before the list is read for the same reason, and the mail is sent
after the answer so the time taken says nothing.

**3.6 The mail is not a job.** Everything else this product sends goes
through the job queue. A job's payload is a row in a table, and the token
must be in no table. So the mail is sent by a task of the request that
holds the token in memory. If the process dies the owner asks again.

**3.7 A list of addresses, not open sign-up.** A public form that mails any
address typed into it sends strangers mail in your name. The list bounds
that to people you chose.

**3.8 The owner's cookie wins.** `current_tenant` was already the one place
a request finds its agency, so sign-in changed that one function and no
endpoint. This is why "tenant data goes through one door" was worth
keeping for eleven weeks.

**3.9 Real time for the kept agency.** A real agency lives in real time and
Telegram chats will too.

**3.10 The count is exact.** Two first sign-ins at once could both see 19
of 20. An advisory lock (a lock on a number, not on a row) makes "count,
then make" one at a time.

## 4. What went wrong

**4.1 The same test failed for the same reason as in spec 016.** A week 9
test reads "every table, by agency" and could not read a table that has no
agency. I had mended it for `reply_times` hours earlier, by name, and did
not think of the three tables I was about to add. A list of exceptions by
name is a list somebody must remember.

**4.2 Ten breaks of 81 were noticed by nothing.** Four were the cookie's
own attributes: HttpOnly (a script cannot read it), SameSite (another site
cannot send it), Secure, and its thirty days. I had tested that a cookie
was set and never read what it said. Two were the clearing up: a break
that cleared sessions after 30 hours instead of 30 days passed, because the
test's session was already dead by both. That is "a test of 'X is not done
to Y' puts Y where X would be done" again. One was the limit counting
every agency instead of owners' agencies; one a second sign-in quietly
making a second agency; one a failed mail writing the address to the log;
one the kept agency's waits stretched sixty times.

**4.3 The tests failed first only as a missing module.** As in spec 016.
The breaks are what stand in for seeing each one fail.

**4.4 A test opened a browser twice.** Mine, not the product's: a helper
used a client and the test then entered it again.

## 5. Honest weaknesses

- **No mail has been sent.** `mail.signed` is tested against the provider's
  published signing rules, not against the provider. Check 552 is the first
  real one, and it is yours.
- **A kept agency has the sandbox's caps for life:** 60 model calls, 300
  typed messages, 200 owner actions. Fine for a demo, wrong for a real
  agency. Not designed; found while building (amendment 8).
- **After seven days a kept agency has no new visits.** Nothing makes a
  schedule.
- **Anyone who can read the owner's mail can sign in.** That is what an
  emailed link means.
- **The limits are in memory,** so a restart forgets them and two processes
  would each count their own.
- **There is no page.** A link from a real mail lands on a 404 until the
  other session builds `/signin`.
- **A stolen session cookie works until it is thirty days idle.** There is
  no "sign out everywhere" short of deleting the account.

## 6. Interview questions

1. Why is a link's token hashed with plain SHA-256 when a password must
   never be?
2. Why does opening the link not sign you in?
3. What does the part of an address after `#` buy here?
4. Why is the mail not sent by the job queue, when every other message is?
5. How would someone find out whether an address has an account, and what
   stops each way?
6. Two people sign in for the first time at the same moment with one place
   left. What happens?
7. What changes if the site ran as two processes?

## 7. Try it yourself

1. In `.env`: `KINSHIFT_OWNER_EMAILS=you@example.com` and
   `KINSHIFT_MAIL_PRINT=1`. Start the app. In another terminal:
   `curl -i -X POST localhost:8765/api/signin -H 'content-type: application/json' -d '{"email":"you@example.com"}'`
   and read the link where the app is running.
2. Use it: `curl -i -c jar -X POST localhost:8765/api/signin/use -H 'content-type: application/json' -d '{"token":"<the part after #>"}'`,
   then `curl -b jar localhost:8765/api/me`.
3. Use the same token again and read the answer.
4. In `owners.use`, take out `FOR UPDATE OF l` and run
   `uv run pytest tests/test_signin.py -k two_presses`.

## 8. What comes next

**Yours, to send a real mail (spec 017, choice 6.3):**

1. In the Azure portal, in the resource group `kinshift`: create an "Email
   Communication Service", add its free Azure-managed domain, then create a
   "Communication Service" and connect that domain to it.
2. On the machine, in `/opt/kinshift/.env`, and in `.env` on the laptop if
   you want it there, add these lines yourself:
   `KINSHIFT_MAIL_ENDPOINT` (the Communication Service's endpoint),
   `KINSHIFT_MAIL_KEY` (its key), `KINSHIFT_MAIL_FROM` (the
   `DoNotReply@...` address of the domain), `KINSHIFT_OWNER_EMAILS` (who
   may sign in), and `KINSHIFT_SITE_URL` (the live address).
3. A deploy, when you ask for one. It would run migrations 0014 to 0017 on
   the live database for the first time.

Then spec 018: Telegram.

## 9. Brief for the sign-in pages (the other session's, once you agree them)

**What they call.**

- `POST /api/signin` with `{"email": "..."}`. 202 and `{"message": "..."}`
  for every address; 422 with `detail` when it is not an address.
- `POST /api/signin/use` with `{"token": "..."}`, the part of the page's
  address after `#`. 200 and the cookie; 410 with `detail` for a link that
  is used, ended or old; 503 with `detail` when the site keeps no more
  agencies.
- `POST /api/signout`. Always 200.
- `DELETE /api/owner`. 200, or 401 when not signed in.
- `GET /api/me` has `signed_in` and, signed in, `email`.

**States to design.** The address field; "check your mail" (the API's own
sentence); a link landed on, with one button; the two refusals; signed in,
with the address and "Sign out"; deleting the account, with what it
removes said first.

**What the pages must not do.** Send the token anywhere but that one
`POST`, or put it in a query string. Sign in when the page opens: only at
the press. Say whether an address is known. Word a refusal the API did not
give. Keep the token after it is used (clear the `#`).
