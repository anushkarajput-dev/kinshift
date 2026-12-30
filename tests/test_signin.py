"""Spec 017: owners sign in with an emailed link (checks 530 to 548).

Through the HTTP API, with a mailer that keeps what it was given. Every
address is made up for one test, because `owners` belongs to no agency and
is shared by every test.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text

from kinshift import mail, owners, tenants
from kinshift.api import app as api
from kinshift.api.app import create_app
from kinshift.config import Settings
from kinshift.db import Database
from tests.test_stop_and_start import _start

SENTENCE = "If that address can sign in here"


class Kept:
    """A mailer that sends nothing and keeps everything."""

    sends = True

    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    async def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))

    def token(self, which: int = -1) -> str:
        return self.sent[which][2].split("/signin#")[1].split()[0]


def address() -> str:
    return f"owner-{uuid4().hex[:12]}@example.com"


class Site:
    def __init__(self, db: Database, *known: str, **settings) -> None:
        self.db, self.mail = db, Kept()
        self.settings = Settings(inline_worker=False, debounce_seconds=0.05,
                                 owner_emails=",".join(known), **settings)
        self.app = create_app(db, self.settings, mailer=self.mail)

    def browser(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                 base_url="http://test")

    @asynccontextmanager
    async def signed_in(self, email: str) -> AsyncIterator[httpx.AsyncClient]:
        async with self.browser() as browser:
            asked = await browser.post("/api/signin", json={"email": email})
            assert asked.status_code == 202
            used = await browser.post("/api/signin/use", json={"token": self.mail.token()})
            assert used.status_code == 200, used.text
            yield browser

    async def all(self, sql: str, **params) -> list:
        async with self.db.transaction() as conn:
            return (await conn.execute(text(sql), params)).all()

    async def links(self, email: str) -> list:
        return await self.all(
            "SELECT l.* FROM signin_links l JOIN owners o ON o.id = l.owner_id "
            "WHERE o.email = :e ORDER BY l.id", e=email)

    async def sessions(self, email: str) -> list:
        return await self.all(
            "SELECT s.* FROM owner_sessions s JOIN owners o ON o.id = s.owner_id "
            "WHERE o.email = :e ORDER BY s.id", e=email)

    async def agency(self, email: str) -> UUID | None:
        rows = await self.all("SELECT tenant_id FROM owners WHERE email = :e", e=email)
        return rows[0].tenant_id if rows else None


@pytest.fixture
async def forget(db: Database):
    """Kept agencies do not expire: a test removes the ones it made."""
    made: list[str] = []
    yield made
    async with db.transaction() as conn:
        for email in made:
            await conn.execute(text(
                "DELETE FROM tenants WHERE id IN (SELECT tenant_id FROM owners "
                "WHERE email = :e)"), {"e": email})
            await conn.execute(text("DELETE FROM owners WHERE email = :e"), {"e": email})


# --- asking for a link (checks 530 to 532, 547) -------------------------------


async def test_a_known_address_gets_one_link_and_one_mail(db: Database, forget) -> None:
    """Check 530."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with site.browser() as browser:
        asked = await browser.post("/api/signin", json={"email": f"  {email.upper()} "})
    assert asked.status_code == 202 and SENTENCE in asked.json()["message"]
    [(to, subject, body)] = site.mail.sent
    assert to == email and "Kinshift" in subject
    assert body.count("/signin#") == 1 and "fifteen minutes" in body
    [link] = await site.links(email)
    token = site.mail.token()
    assert len(token) >= 40 and link.token_hash == tenants.hash_token(token)
    assert token not in str(tuple(link))
    assert link.used_at is None and link.ended_at is None
    assert 890 < (link.expires_at - link.created_at).total_seconds() < 910
    assert await site.agency(email) is None, "no agency until the link is used"


async def test_an_unknown_address_gets_the_same_answer_and_nothing_else(
        db: Database, forget) -> None:
    """Check 531."""
    known, unknown = address(), address()
    forget.append(known)
    site = Site(db, known)
    async with site.browser() as browser:
        yes = await browser.post("/api/signin", json={"email": known})
        no = await browser.post("/api/signin", json={"email": unknown})
    assert (no.status_code, no.json()) == (yes.status_code, yes.json())
    assert [to for to, _, _ in site.mail.sent] == [known]
    assert await site.all("SELECT 1 FROM owners WHERE email = :e", e=unknown) == []


async def test_what_is_not_an_address_is_refused(db: Database) -> None:
    site = Site(db)
    async with site.browser() as browser:
        for bad in ("", "nobody", "a b@example.com", "a@b", "x" * 300 + "@example.com"):
            assert (await browser.post("/api/signin", json={"email": bad})).status_code == 422
    assert site.mail.sent == []


async def test_the_limits_answer_the_same_and_send_nothing(
        db: Database, forget, monkeypatch: pytest.MonkeyPatch) -> None:
    """Check 532: three an hour for one address, ten an hour from one
    visitor, on a clock this test moves."""
    moved = [0.0]
    monkeypatch.setattr(
        api, "time", SimpleNamespace(monotonic=lambda: time.monotonic() + moved[0]))
    email, others = address(), [address() for _ in range(12)]
    forget.extend([email, *others])
    site = Site(db, email, *others, trust_proxy=True)
    async with site.browser() as browser:
        async def ask(who: str, visitor: str) -> httpx.Response:
            return await browser.post("/api/signin", json={"email": who},
                                      headers={"x-forwarded-for": visitor})

        answers = [await ask(email, f"203.0.113.{n}") for n in range(4)]
        assert {(a.status_code, a.text) for a in answers} == {(202, answers[0].text)}
        assert len(site.mail.sent) == 3, "the fourth for one address sent nothing"
        assert len(await site.links(email)) == 3
        for other in others[:11]:
            assert (await ask(other, "198.51.100.9")).status_code == 202
        assert len(site.mail.sent) == 3 + 10, "the eleventh from one visitor sent nothing"
        moved[0] = 3601
        assert (await ask(email, "203.0.113.1")).status_code == 202
        assert (await ask(others[11], "198.51.100.9")).status_code == 202
        assert len(site.mail.sent) == 15


async def test_with_no_mail_key_nothing_is_sent_and_the_answer_is_the_same(
        db: Database, forget) -> None:
    """Check 547."""
    email = address()
    forget.append(email)
    settings = Settings(inline_worker=False, owner_emails=email)
    assert isinstance(mail.from_settings(settings), mail.NoMail)
    app = create_app(db, settings)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test") as browser:
        asked = await browser.post("/api/signin", json={"email": email})
    assert asked.status_code == 202 and SENTENCE in asked.json()["message"]
    async with db.transaction() as conn:
        assert (await conn.execute(text(
            "SELECT count(*) FROM owners WHERE email = :e"), {"e": email})).scalar_one() == 0


def test_the_printer_is_only_for_a_local_site(capsys: pytest.CaptureFixture) -> None:
    """Check 547."""
    local = Settings(mail_print=True, site_url="http://localhost:8765")
    assert isinstance(mail.from_settings(local), mail.PrintedMail)
    for site in ("https://kinshift.example.com", "http://localhost.example.com",
                 "https://127.0.0.1.example.com"):
        assert isinstance(mail.from_settings(Settings(mail_print=True, site_url=site)),
                          mail.NoMail)
    # A real key wins over the printer.
    real = Settings(mail_print=True, site_url="http://localhost:8765", mail_key="a2V5",
                    mail_endpoint="https://mail.example.com", mail_from="no-reply@example.com")
    assert isinstance(mail.from_settings(real), mail.AzureMail)


async def test_no_test_can_reach_the_mail_provider() -> None:
    """Check 548: the stand-in fails the call and remembers it."""
    from tests.conftest import NoMailProvider

    sender = mail.AzureMail("https://mail.example.com", "a2V5", "no-reply@example.com")
    with pytest.raises(AssertionError, match="real mail"):
        await sender.send("someone@example.com", "Subject", "Text")
    assert NoMailProvider.reached, "and the fixture would fail this test for it"
    NoMailProvider.reached.clear()
    assert Settings().mail_key == "" and Settings().owner_emails == ""


def test_the_mail_request_is_signed_as_the_provider_asks() -> None:
    """The date, the body's hash and the host are signed with the decoded key."""
    import base64
    import hashlib
    import hmac as hmac_lib

    request = mail.signed("https://mail.example.com/", "c2VjcmV0", "no-reply@example.com",
                          "a@example.com", "Hello", "Text", date="Wed, 30 Dec 2026 10:00:00 GMT")
    assert request.url == f"https://mail.example.com/emails:send?api-version={mail.API_VERSION}"
    digest = base64.b64encode(hashlib.sha256(request.content).digest()).decode()
    assert request.headers["x-ms-content-sha256"] == digest
    to_sign = (f"POST\n/emails:send?api-version={mail.API_VERSION}\n"
               f"Wed, 30 Dec 2026 10:00:00 GMT;mail.example.com;{digest}")
    signature = base64.b64encode(hmac_lib.digest(b"secret", to_sign.encode(), "sha256")).decode()
    assert request.headers["Authorization"] == (
        f"HMAC-SHA256 SignedHeaders=x-ms-date;host;x-ms-content-sha256&Signature={signature}")
    assert b'"plainText": "Text"' in request.content and b"a@example.com" in request.content


# --- using a link (checks 533 to 538) -----------------------------------------


async def test_a_link_signs_in_once(db: Database, forget) -> None:
    """Checks 533 and 538."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with site.signed_in(email) as browser:
        me = (await browser.get("/api/me")).json()
        assert me["signed_in"] is True and me["email"] == email
        kept = await site.agency(email)
        assert me["tenant_id"] == str(kept)
        cookie = browser.cookies.get(api.OWNER_COOKIE)
        [session] = await site.sessions(email)
        assert session.token_hash == tenants.hash_token(cookie)
        row = (await site.all(
            "SELECT kind, expires_at, clock_mode, access_token_hash FROM tenants "
            "WHERE id = :t", t=kept))[0]
        assert tuple(row) == ("agency", None, "real", None)
        assert (await browser.get("/api/shifts")).json(), "seeded with the demo week"
    async with site.browser() as other:
        again = await other.post("/api/signin/use", json={"token": site.mail.token()})
        assert again.status_code == 410 and "used or has expired" in again.json()["detail"]
        assert api.OWNER_COOKIE not in other.cookies
    assert len(await site.sessions(email)) == 1


async def test_a_second_browser_opens_the_same_agency(db: Database, forget) -> None:
    """Check 538."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with site.signed_in(email) as one, site.signed_in(email) as two:
        first, second = (await one.get("/api/me")).json(), (await two.get("/api/me")).json()
        assert first["tenant_id"] == second["tenant_id"]
        assert one.cookies.get(api.OWNER_COOKIE) != two.cookies.get(api.OWNER_COOKIE)
    assert len(await site.all("SELECT 1 FROM tenants WHERE id = :t",
                              t=await site.agency(email))) == 1


async def test_a_link_is_dead_after_fifteen_real_minutes(db: Database, forget) -> None:
    """Check 534."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with site.browser() as browser:
        await browser.post("/api/signin", json={"email": email})
        async with db.transaction() as conn:
            await conn.execute(text(
                "UPDATE signin_links SET created_at = created_at - interval '15 minutes 1 second',"
                " expires_at = expires_at - interval '15 minutes 1 second' "
                "WHERE token_hash = :h"), {"h": tenants.hash_token(site.mail.token())})
        late = await browser.post("/api/signin/use", json={"token": site.mail.token()})
        assert late.status_code == 410
        # A minute short of fifteen still works.
        await browser.post("/api/signin", json={"email": email})
        async with db.transaction() as conn:
            await conn.execute(text(
                "UPDATE signin_links SET expires_at = expires_at - interval '14 minutes' "
                "WHERE token_hash = :h"), {"h": tenants.hash_token(site.mail.token())})
        assert (await browser.post("/api/signin/use",
                                   json={"token": site.mail.token()})).status_code == 200


async def test_asking_again_ends_the_earlier_link(db: Database, forget) -> None:
    """Check 535."""
    email, other = address(), address()
    forget.extend([email, other])
    site = Site(db, email, other)
    async with site.browser() as browser:
        await browser.post("/api/signin", json={"email": email})
        await browser.post("/api/signin", json={"email": other})
        await browser.post("/api/signin", json={"email": email})
        old, theirs, new = (site.mail.token(n) for n in range(3))
        assert (await browser.post("/api/signin/use", json={"token": old})).status_code == 410
        assert (await browser.post("/api/signin/use", json={"token": new})).status_code == 200
    async with site.browser() as browser:
        # Somebody else's link was not ended by it.
        assert (await browser.post("/api/signin/use", json={"token": theirs})).status_code == 200


async def test_only_a_post_with_a_token_signs_in(db: Database, forget) -> None:
    """Check 536."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with site.browser() as browser:
        await browser.post("/api/signin", json={"email": email})
        token = site.mail.token()
        opened = await browser.get("/api/signin/use", params={"token": token})
        assert opened.status_code in (404, 405)
        assert (await browser.get("/signin")).status_code in (200, 404)
        assert (await browser.post("/api/signin/use", json={})).status_code == 422
        assert (await browser.post("/api/signin/use", json={"token": ""})).status_code == 422
        assert (await browser.post("/api/signin/use",
                                   json={"token": "x" * 43})).status_code == 410
        [link] = await site.links(email)
        assert link.used_at is None and await site.sessions(email) == []
        assert (await browser.post("/api/signin/use", json={"token": token})).status_code == 200


async def test_two_presses_at_one_moment_make_one_session(db: Database, forget) -> None:
    """Check 537, through the link's row lock: the press waits, the holder
    uses the link, and the press then finds it used."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    holder = Database(str(db.engine.url.render_as_string(hide_password=False)), pooled=False)
    async with site.browser() as browser:
        await browser.post("/api/signin", json={"email": email})
        token = site.mail.token()
        async with holder.transaction() as held:
            await held.execute(text(
                "SELECT 1 FROM signin_links WHERE token_hash = :h FOR UPDATE"),
                {"h": tenants.hash_token(token)})
            press = asyncio.create_task(
                browser.post("/api/signin/use", json={"token": token}))
            for _ in range(400):
                waiting = (await site.all(
                    "SELECT count(*) AS n FROM pg_locks WHERE NOT granted"))[0].n
                if waiting:
                    break
                assert not press.done(), "it finished without waiting"
                await asyncio.sleep(0.05)
            assert waiting and await site.sessions(email) == [], "nothing yet"
            await held.execute(text(
                "UPDATE signin_links SET used_at = now() WHERE token_hash = :h"),
                {"h": tenants.hash_token(token)})
        assert (await press).status_code == 410
    assert await site.sessions(email) == [] and await site.agency(email) is None
    await holder.dispose()


# --- which agency (checks 539 to 541, 545) ------------------------------------


async def test_the_owners_cookie_wins_and_no_cookie_is_refused(db: Database, forget) -> None:
    """Check 540."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with site.browser() as browser:
        assert (await browser.get("/api/me")).status_code == 401
        sandbox = (await browser.post("/api/sandbox")).json()["tenant_id"]
        me = (await browser.get("/api/me")).json()
        assert me["tenant_id"] == sandbox and me["signed_in"] is False and "email" not in me
        await browser.post("/api/signin", json={"email": email})
        await browser.post("/api/signin/use", json={"token": site.mail.token()})
        kept = str(await site.agency(email))
        assert kept != sandbox
        assert (await browser.get("/api/me")).json()["tenant_id"] == kept
        for path in ("/api/shifts", "/api/cases", "/api/rules", "/api/timeline",
                     "/api/people", "/api/enquiries", "/api/applications"):
            assert (await browser.get(path)).status_code == 200, path
        steps = [step["type"] for step in (await browser.get("/api/timeline")).json()]
        assert "agency.created" in steps and "sandbox.created" not in steps
        # Asking for a sandbox while signed in makes nothing.
        before = (await site.all("SELECT count(*) AS n FROM tenants"))[0].n
        again = await browser.post("/api/sandbox")
        assert again.status_code == 200 and again.json()["tenant_id"] == kept
        assert (await site.all("SELECT count(*) AS n FROM tenants"))[0].n == before
        # Signed out, the sandbox's cookie is what is left.
        assert (await browser.post("/api/signout")).status_code == 200
        assert (await browser.get("/api/me")).json()["tenant_id"] == sandbox


async def test_one_owner_cannot_read_anothers_agency(db: Database, forget) -> None:
    """Check 541."""
    one, two = address(), address()
    forget.extend([one, two])
    site = Site(db, one, two)
    async with site.signed_in(one) as first, site.signed_in(two) as second:
        assert await site.agency(one) != await site.agency(two)
        mine = (await first.get("/api/people")).json()[0]["id"]
        theirs = {person["id"] for person in (await second.get("/api/people")).json()}
        assert mine not in theirs
        shift = (await first.get("/api/shifts")).json()[0]["id"]
        assert shift not in {s["id"] for s in (await second.get("/api/shifts")).json()}
        said = await second.post("/api/chat/messages", json={
            "person_id": mine, "text": "hello", "client_message_id": uuid4().hex})
        assert said.status_code == 404


async def test_a_kept_agency_outlives_the_workers_start_and_a_dead_sandbox_does_not(
        db: Database, forget) -> None:
    """Check 539."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with site.signed_in(email), site.browser() as stranger:
        kept = await site.agency(email)
        sandbox = (await stranger.post("/api/sandbox")).json()["tenant_id"]
        async with db.transaction() as conn:
            await conn.execute(text(
                "UPDATE tenants SET created_at = now() - interval '400 days' WHERE id = :t"),
                {"t": kept})
            await conn.execute(text(
                "UPDATE tenants SET expires_at = now() - interval '1 second' WHERE id = :t"),
                {"t": sandbox})
            await conn.execute(text(
                "UPDATE worker_heartbeat SET seen_at = now() - interval '90 seconds'"))
        assert (await _start(db)).stopped
        left = {str(row.id) for row in await site.all(
            "SELECT id FROM tenants WHERE id IN (:a, :b)", a=kept, b=sandbox)}
        assert left == {str(kept)}


async def test_past_the_most_agencies_a_first_sign_in_is_refused(db: Database, forget) -> None:
    """Check 545: the count is of owners' agencies, with the limit set to
    what is there now plus one."""
    one, two = address(), address()
    forget.extend([one, two])
    there = (await Site(db).all(
        "SELECT count(*) AS n FROM owners WHERE tenant_id IS NOT NULL"))[0].n
    site = Site(db, one, two, agencies_max=there + 1)
    async with site.signed_in(one) as first, site.browser() as browser:
        await browser.post("/api/signin", json={"email": two})
        token = site.mail.token()
        full = await browser.post("/api/signin/use", json={"token": token})
        assert full.status_code == 503 and "agencies" in full.json()["detail"]
        assert api.OWNER_COOKIE not in browser.cookies
        assert await site.sessions(two) == [] and await site.agency(two) is None
        [link] = await site.links(two)
        assert link.used_at is None, "the link is still good when there is room"
        assert (await first.delete("/api/owner")).status_code == 200
        assert (await browser.post("/api/signin/use", json={"token": token})).status_code == 200


# --- leaving (checks 542 to 544) ----------------------------------------------


async def test_signing_out_ends_the_session_in_the_database(db: Database, forget) -> None:
    """Check 542."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with site.signed_in(email) as one, site.signed_in(email) as two:
        cookie = one.cookies.get(api.OWNER_COOKIE)
        assert (await one.post("/api/signout")).status_code == 200
        assert api.OWNER_COOKIE not in one.cookies
        assert len(await site.sessions(email)) == 1
        one.cookies.set(api.OWNER_COOKIE, cookie)  # a copy somebody kept
        assert (await one.get("/api/me")).status_code == 401
        assert (await two.get("/api/me")).status_code == 200
        # Signing out twice, or with no session, is not an error.
        assert (await one.post("/api/signout")).status_code == 200


async def test_a_session_not_seen_for_thirty_days_is_dead(db: Database, forget) -> None:
    """Check 543. Being seen moves the mark, at most once an hour."""
    email = address()
    forget.append(email)
    site = Site(db, email)

    async def seen(ago: str) -> None:
        async with db.transaction() as conn:
            await conn.execute(text(
                f"UPDATE owner_sessions s SET seen_at = now() - interval '{ago}' "
                "FROM owners o WHERE o.id = s.owner_id AND o.email = :e"), {"e": email})

    async with site.signed_in(email) as browser:
        await seen("30 minutes")
        assert (await browser.get("/api/me")).status_code == 200
        [session] = await site.sessions(email)
        assert (session.created_at - session.seen_at).total_seconds() > 1700, "not moved yet"
        await seen("29 days 23 hours")
        assert (await browser.get("/api/me")).status_code == 200
        [session] = await site.sessions(email)
        assert (session.seen_at - session.created_at).total_seconds() > -5, "moved to now"
        await seen("30 days 1 minute")
        assert (await browser.get("/api/me")).status_code == 401
        assert len(await site.sessions(email)) == 1
        # The worker's start clears dead sessions and day-old links away.
        async with db.transaction() as conn:
            await conn.execute(text(
                "UPDATE signin_links l SET created_at = now() - interval '25 hours' "
                "FROM owners o WHERE o.id = l.owner_id AND o.email = :e"), {"e": email})
        await _start(db)
        assert await site.sessions(email) == [] and await site.links(email) == []
        assert await site.agency(email) is not None, "the agency is kept"


async def test_deleting_the_account_leaves_nothing_of_it(db: Database, forget) -> None:
    """Check 544."""
    email, other = address(), address()
    forget.extend([email, other])
    site = Site(db, email, other)
    async with site.signed_in(email) as browser, site.signed_in(other) as stays:
        gone, kept = await site.agency(email), await site.agency(other)
        await browser.post("/api/signin", json={"email": email})  # a link left unused
        assert (await stays.delete("/api/nothing")).status_code in (404, 405)
        assert (await browser.delete("/api/owner")).status_code == 200
        assert api.OWNER_COOKIE not in browser.cookies
        assert (await browser.get("/api/me")).status_code == 401
        assert await site.all("SELECT 1 FROM owners WHERE email = :e", e=email) == []
        tables = [row[0] for row in await site.all(
            "SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' "
            "AND column_name = 'tenant_id' ORDER BY 1")]
        async with db.transaction(gone) as conn:
            for table in tables:
                left = (await conn.execute(text(
                    f"SELECT count(*) FROM {table} WHERE tenant_id = :t"),
                    {"t": gone})).scalar_one()
                assert left == 0, table
        assert await site.all("SELECT 1 FROM tenants WHERE id = :t", t=gone) == []
        # The other owner is untouched.
        assert (await stays.get("/api/me")).json()["tenant_id"] == str(kept)
        assert len(await site.sessions(other)) == 1
        assert (await stays.get("/api/shifts")).json()
    async with site.browser() as stranger:
        assert (await stranger.delete("/api/owner")).status_code == 401
        sandbox = (await stranger.post("/api/sandbox")).json()["tenant_id"]
        assert (await stranger.delete("/api/owner")).status_code == 401, "a sandbox has no owner"
        assert await site.all("SELECT 1 FROM tenants WHERE id = :t", t=sandbox)


# --- where an address is kept (check 546) -------------------------------------


async def test_an_address_is_in_one_table_and_no_log(
        db: Database, forget, caplog: pytest.LogCaptureFixture) -> None:
    """Check 546."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    part = email.split("@")[0]
    with caplog.at_level(logging.DEBUG):
        async with site.signed_in(email) as browser:
            await browser.get("/api/me")
            await browser.post("/api/signout")
        kept = await site.agency(email)
        tables = [row[0] for row in await site.all(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
            "AND table_type = 'BASE TABLE' AND table_name NOT IN ('owners', 'alembic_version') "
            "ORDER BY 1")]
        assert {"tenants", "jobs", "events", "signin_links", "owner_sessions"} <= set(tables)
        async with db.transaction(kept) as conn:
            for table in tables:
                found = (await conn.execute(text(
                    f"SELECT count(*) FROM {table} r WHERE to_jsonb(r)::text ILIKE :p"),
                    {"p": f"%{part}%"})).scalar_one()
                assert found == 0, table
    assert part not in caplog.text


def test_an_address_is_compared_trimmed_and_in_lower_case() -> None:
    assert owners.normal("  Asha@Example.COM ") == "asha@example.com"
    for bad in ("", "nobody", "a@b", "a b@example.com", "a@@example.com", "@example.com",
                "a@example.com\nBcc: x@example.com", "x" * 250 + "@example.com"):
        assert owners.normal(bad) is None, bad
    settings = Settings(owner_emails=" Asha@Example.com , ,b@example.com,not-one")
    assert owners.allowed(settings) == {"asha@example.com", "b@example.com"}
