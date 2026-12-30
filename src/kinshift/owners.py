"""Owners who sign in with an emailed link (spec 017).

No password anywhere. A link's token and a session's token are kept only as
SHA-256 hashes, as a sandbox's token is. `owners` is the one table that
holds an email address. Every time here is the database's real `now()`: a
link's minutes and a session's days are real time whatever an agency's
clock says.
"""

import re
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from kinshift.config import Settings
from kinshift.tenants import hash_token

LINK_SECONDS = 15 * 60
SESSION_DAYS = 30
# A session's "last seen" is moved at most this often.
SEEN_EVERY_SECONDS = 60 * 60
# Used and dead links are cleared away after this long.
LINKS_KEPT_SECONDS = 24 * 60 * 60

SUBJECT = "Your sign-in link for Kinshift"
SENT = ("If that address can sign in here, a link is on its way. "
        "It works for fifteen minutes.")
DEAD = "This link has been used or has expired. Ask for a new one."
FULL = ("No more agencies can be kept on this site at the moment. "
        "Your link still works for its fifteen minutes.")

_ADDRESS = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s.]+")
# One key for "an agency is being made for an owner", so the count is exact.
_MAKING = 7_017_001


class Full(Exception):
    """The site keeps no more agencies than its limit."""


@dataclass(frozen=True)
class Owner:
    id: UUID
    email: str
    tenant_id: UUID


def normal(email: str) -> str | None:
    """The address as it is kept and compared, or None if it is not one."""
    email = email.strip().lower()
    if len(email) > 254 or not _ADDRESS.fullmatch(email):
        return None
    return email


def allowed(settings: Settings) -> set[str]:
    """Who may sign in: the list the project's owner wrote on the machine."""
    return {found for part in settings.owner_emails.split(",")
            if (found := normal(part)) is not None}


def mail_text(site_url: str, token: str) -> str:
    """The token is after the '#', so it reaches no server log and no referrer."""
    return (
        "Open this link and press the button to sign in to Kinshift:\n\n"
        f"{site_url.rstrip('/')}/signin#{token}\n\n"
        "It works once, for fifteen minutes. If you did not ask for it, do nothing: "
        "nobody can sign in without this mail.\n"
    )


async def ask(conn: AsyncConnection, email: str) -> str:
    """A new link for a known address; every earlier one of theirs is ended.
    Returns the token, which is kept nowhere."""
    owner_id = (await conn.execute(text(
        "INSERT INTO owners (email) VALUES (:e) "
        "ON CONFLICT (email) DO UPDATE SET email = excluded.email RETURNING id"),
        {"e": email})).scalar_one()
    await conn.execute(text(
        "UPDATE signin_links SET ended_at = now() "
        "WHERE owner_id = :o AND used_at IS NULL AND ended_at IS NULL"), {"o": owner_id})
    token = secrets.token_urlsafe(32)
    await conn.execute(text(
        "INSERT INTO signin_links (owner_id, token_hash, expires_at) "
        "VALUES (:o, :h, now() + make_interval(secs => :s))"),
        {"o": owner_id, "h": hash_token(token), "s": LINK_SECONDS})
    return token


async def use(conn: AsyncConnection, token: str, *, most: int,
              make: Callable[[AsyncConnection], Awaitable[UUID]]) -> str | None:
    """Sign in with a link. Returns the new session's token, or None if the
    link is unknown, used, ended or too old. The link's row is locked first,
    so of two presses at one moment the second finds it used. The owner's
    agency is made here the first time, by `make`."""
    link = (await conn.execute(text(
        "SELECT l.id, l.owner_id, o.tenant_id, "
        "(l.used_at IS NULL AND l.ended_at IS NULL AND l.expires_at > now()) AS good "
        "FROM signin_links l JOIN owners o ON o.id = l.owner_id "
        "WHERE l.token_hash = :h FOR UPDATE OF l"), {"h": hash_token(token)})).first()
    if link is None or not link.good:
        return None
    if link.tenant_id is None:
        await conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _MAKING})
        kept = (await conn.execute(text(
            "SELECT count(*) FROM owners WHERE tenant_id IS NOT NULL"))).scalar_one()
        if kept >= most:
            raise Full(FULL)
        tenant_id = await make(conn)
        await conn.execute(text("UPDATE owners SET tenant_id = :t WHERE id = :o"),
                           {"t": tenant_id, "o": link.owner_id})
    await conn.execute(text("UPDATE signin_links SET used_at = now() WHERE id = :l"),
                       {"l": link.id})
    session = secrets.token_urlsafe(32)
    await conn.execute(text(
        "INSERT INTO owner_sessions (owner_id, token_hash) VALUES (:o, :h)"),
        {"o": link.owner_id, "h": hash_token(session)})
    return session


async def session(conn: AsyncConnection, token: str) -> Owner | None:
    """Whose session this is, unless it has not been seen for thirty days."""
    hashed = hash_token(token)
    await conn.execute(text(
        "UPDATE owner_sessions SET seen_at = now() WHERE token_hash = :h "
        "AND seen_at > now() - make_interval(days => :days) "
        "AND seen_at < now() - make_interval(secs => :every)"),
        {"h": hashed, "days": SESSION_DAYS, "every": SEEN_EVERY_SECONDS})
    row = (await conn.execute(text(
        "SELECT o.id, o.email, o.tenant_id FROM owner_sessions s "
        "JOIN owners o ON o.id = s.owner_id WHERE s.token_hash = :h "
        "AND s.seen_at > now() - make_interval(days => :days) "
        "AND o.tenant_id IS NOT NULL"), {"h": hashed, "days": SESSION_DAYS})).first()
    return Owner(row.id, row.email, row.tenant_id) if row else None


async def sign_out(conn: AsyncConnection, token: str) -> None:
    await conn.execute(text("DELETE FROM owner_sessions WHERE token_hash = :h"),
                       {"h": hash_token(token)})


async def forget(conn: AsyncConnection, owner: Owner) -> None:
    """The agency and everything in it, every session, every link, and the
    row that held the address."""
    await conn.execute(text("DELETE FROM tenants WHERE id = :t"), {"t": owner.tenant_id})
    await conn.execute(text("DELETE FROM owners WHERE id = :o"), {"o": owner.id})


async def tidy(conn: AsyncConnection) -> None:
    """Dead sessions and old links are cleared away when a worker starts."""
    await conn.execute(text(
        "DELETE FROM owner_sessions WHERE seen_at <= now() - make_interval(days => :days)"),
        {"days": SESSION_DAYS})
    await conn.execute(text(
        "DELETE FROM signin_links WHERE created_at <= now() - make_interval(secs => :s)"),
        {"s": LINKS_KEPT_SECONDS})
