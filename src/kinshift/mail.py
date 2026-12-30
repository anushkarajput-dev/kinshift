"""Sending one plain mail (spec 017, section 3.7).

Three things can stand behind `send`. With no key nothing is sent, as with
no model key nothing is read by a model. On the laptop the mail can be
printed instead. With a key it goes to Azure Communication Services Email
over HTTPS, signed with the key as that service asks; the key is the
project owner's and is only ever in `.env` or on the machine.

A mail that fails is not tried again: whoever asked for it asks again.
"""

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime
from email.utils import format_datetime
from typing import Protocol
from urllib.parse import urlsplit

import httpx

from kinshift.config import Settings

API_VERSION = "2023-03-31"
LOCAL = {"localhost", "127.0.0.1", "::1"}


class Mailer(Protocol):
    # False for the one that sends nothing: then nothing is prepared either.
    sends: bool

    async def send(self, to: str, subject: str, body: str) -> None: ...


class NoMail:
    sends = False

    async def send(self, to: str, subject: str, body: str) -> None:
        return None


class PrintedMail:
    """For the laptop only: the mail is printed where the app was started."""

    sends = True

    async def send(self, to: str, subject: str, body: str) -> None:
        print(f"\n--- mail, not sent: {subject} ---\n{body}\n---\n", flush=True)


def signed(endpoint: str, key: str, sender: str, to: str, subject: str, body: str,
           date: str | None = None) -> httpx.Request:
    """The request the provider asks for: the date, the host and the hash of
    the body, signed with the decoded key."""
    host = urlsplit(endpoint).netloc
    path = f"/emails:send?api-version={API_VERSION}"
    content = json.dumps({
        "senderAddress": sender,
        "recipients": {"to": [{"address": to}]},
        "content": {"subject": subject, "plainText": body},
    }).encode()
    date = date or format_datetime(datetime.now(UTC), usegmt=True)
    digest = base64.b64encode(hashlib.sha256(content).digest()).decode()
    to_sign = f"POST\n{path}\n{date};{host};{digest}"
    signature = base64.b64encode(
        hmac.digest(base64.b64decode(key), to_sign.encode(), "sha256")).decode()
    return httpx.Request("POST", f"https://{host}{path}", content=content, headers={
        "Content-Type": "application/json",
        "x-ms-date": date,
        "x-ms-content-sha256": digest,
        "Authorization": ("HMAC-SHA256 SignedHeaders=x-ms-date;host;x-ms-content-sha256"
                          f"&Signature={signature}"),
    })


async def post(request: httpx.Request) -> None:
    """The one place a mail leaves this machine. Tests put a stand-in here."""
    async with httpx.AsyncClient(timeout=10) as client:
        (await client.send(request)).raise_for_status()


class AzureMail:
    sends = True

    def __init__(self, endpoint: str, key: str, sender: str) -> None:
        self.endpoint, self.key, self.sender = endpoint, key, sender

    async def send(self, to: str, subject: str, body: str) -> None:
        await post(signed(self.endpoint, self.key, self.sender, to, subject, body))


def is_local(site_url: str) -> bool:
    host = urlsplit(site_url).hostname or ""
    return host in LOCAL or host.endswith(".localhost")


def from_settings(settings: Settings) -> Mailer:
    if settings.mail_key and settings.mail_endpoint and settings.mail_from:
        return AzureMail(settings.mail_endpoint, settings.mail_key, settings.mail_from)
    if settings.mail_print and is_local(settings.site_url):
        return PrintedMail()
    return NoMail()
