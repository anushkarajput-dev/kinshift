"""What spec 017's deliberate breaks found (check 551): 10 breaks of 81
that no test noticed. Each test here was seen failing against its break.
The break's name in the scratch harness is in each test's first line.
"""

import logging

import httpx
import pytest
from sqlalchemy import text

from kinshift import tenants
from kinshift.api import app as api
from kinshift.api.app import create_app
from kinshift.config import Settings
from kinshift.db import Database
from tests.test_signin import Kept, Site, address, forget  # noqa: F401
from tests.test_stop_and_start import _start


async def test_the_limit_counts_owners_agencies_and_no_other(
        db: Database, forget) -> None:  # noqa: F811
    """o21. A tenant of kind 'agency' that is nobody's does not use a place."""
    email = address()
    forget.append(email)
    async with db.transaction() as conn:
        strays = [await tenants.create(conn, name="Nobody's", kind="agency") for _ in range(3)]
        there = (await conn.execute(text(
            "SELECT count(*) FROM owners WHERE tenant_id IS NOT NULL"))).scalar_one()
        agencies = (await conn.execute(text(
            "SELECT count(*) FROM tenants WHERE kind = 'agency'"))).scalar_one()
    assert agencies > there + 1
    try:
        site = Site(db, email, agencies_max=there + 1)
        async with site.signed_in(email) as browser:
            assert (await browser.get("/api/me")).status_code == 200
    finally:
        async with db.transaction() as conn:
            for stray in strays:
                await tenants.delete(conn, stray)


async def test_a_second_sign_in_makes_no_second_agency(db: Database, forget) -> None:  # noqa: F811
    """o22."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with site.signed_in(email):
        first = await site.agency(email)
        made = (await site.all("SELECT count(*) AS n FROM tenants WHERE kind = 'agency'"))[0].n
        async with site.signed_in(email):
            assert await site.agency(email) == first
            assert (await site.all(
                "SELECT count(*) AS n FROM tenants WHERE kind = 'agency'"))[0].n == made


async def test_a_start_keeps_a_live_session_and_a_link_of_today(
        db: Database, forget) -> None:  # noqa: F811
    """o35 and o37: a session seen two days ago and a link made 23 hours ago
    are not cleared away."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with site.signed_in(email) as browser:
        async with db.transaction() as conn:
            await conn.execute(text(
                "UPDATE owner_sessions s SET seen_at = now() - interval '2 days' "
                "FROM owners o WHERE o.id = s.owner_id AND o.email = :e"), {"e": email})
            await conn.execute(text(
                "UPDATE signin_links l SET created_at = now() - interval '23 hours' "
                "FROM owners o WHERE o.id = l.owner_id AND o.email = :e"), {"e": email})
        await _start(db)
        assert len(await site.sessions(email)) == 1 and len(await site.links(email)) == 1
        assert (await browser.get("/api/me")).status_code == 200


async def test_a_mail_that_fails_is_answered_the_same_and_logs_no_address(
        db: Database, forget, caplog: pytest.LogCaptureFixture) -> None:  # noqa: F811
    """a11."""
    email = address()
    forget.append(email)

    class Broken(Kept):
        async def send(self, to: str, subject: str, body: str) -> None:
            raise RuntimeError("the provider is down")

    app = create_app(db, Settings(inline_worker=False, owner_emails=email), mailer=Broken())
    with caplog.at_level(logging.DEBUG):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://test") as browser:
            asked = await browser.post("/api/signin", json={"email": email})
    assert asked.status_code == 202
    assert email.split("@")[0] not in caplog.text


@pytest.mark.parametrize("scheme", ["http", "https"])
async def test_the_session_cookie_is_closed_to_scripts_and_other_sites(
        db: Database, forget, scheme: str) -> None:  # noqa: F811
    """a14, a15, a23 and a24."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=site.app),
                                 base_url=f"{scheme}://test") as browser:
        await browser.post("/api/signin", json={"email": email})
        used = await browser.post("/api/signin/use", json={"token": site.mail.token()})
    cookie = used.headers["set-cookie"]
    assert cookie.startswith(api.OWNER_COOKIE + "=")
    parts = {part.strip().lower() for part in cookie.split(";")[1:]}
    assert {"httponly", "samesite=lax", "path=/", f"max-age={30 * 24 * 60 * 60}"} <= parts
    assert ("secure" in parts) is (scheme == "https")


async def test_a_kept_agencys_waits_are_real_seconds(db: Database, forget) -> None:  # noqa: F811
    """s4: nothing is stretched for a clock that runs at real speed."""
    email = address()
    forget.append(email)
    site = Site(db, email)
    async with site.signed_in(email):
        async with db.transaction() as conn:
            facts = await tenants.settings(conn, await site.agency(email))
    assert facts["debounce_seconds"] == site.settings.debounce_seconds
