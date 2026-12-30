"""Spec 016, section 3.6: `GET /api/results`. Checks 521 to 524."""

import json
import re
import time
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import text

from kinshift import reply_times, results
from kinshift.api import app as api
from kinshift.api.app import create_app
from kinshift.config import Settings
from kinshift.db import Database

ROOT = Path(__file__).resolve().parent.parent


def _client(db: Database) -> httpx.AsyncClient:
    app = create_app(db, Settings(inline_worker=False))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def _timed(db: Database, channel: str, each: list[int]) -> None:
    async with db.transaction() as conn:
        for milliseconds in each:
            await conn.execute(text(
                "INSERT INTO reply_times (who, channel, worded, model, milliseconds) "
                "VALUES ('caregiver', :c, false, false, :ms)"), {"c": channel, "ms": milliseconds})


async def test_the_twelve_in_order_with_no_sandbox(db: Database) -> None:
    """Check 521."""
    async with _client(db) as stranger:
        answer = await stranger.get("/api/results")
    assert answer.status_code == 200
    body = answer.json()
    assert [one["key"] for one in body["measures"]] == [m.key for m in results.MEASURES]
    assert [one["name"] for one in body["measures"]] == [m.name for m in results.MEASURES]
    assert body["made"] == results.published()["made"]
    assert body["verdicts"] == results.VERDICTS
    for one in body["measures"]:
        assert one["verdict_words"] == results.VERDICTS[one["verdict"]]
        for sentence in (one["verdict_because"], one["how"], *one["caveats"]):
            assert sentence and sentence[-1] in ".?", (one["key"], sentence)


async def _in_the_table(db: Database, channel: str) -> reply_times.Summary:
    async with db.transaction() as conn:
        rows = await conn.execute(text(
            "SELECT milliseconds FROM reply_times WHERE channel = :c"), {"c": channel})
        return reply_times.summary([row.milliseconds for row in rows])


async def test_the_reply_time_is_made_now_from_the_table(db: Database) -> None:
    """`reply_times` belongs to no agency, so other tests' rows are in it
    too: what is expected is worked out from the whole table."""
    await _timed(db, "web", [900] * 96 + [20_000] * 4)
    await _timed(db, "sim", [700] * 3)
    typed, simulated = await _in_the_table(db, "web"), await _in_the_table(db, "sim")
    assert typed.replies >= 100 and typed.replies != simulated.replies
    async with _client(db) as stranger:
        measures = (await stranger.get("/api/results")).json()["measures"]
    [live] = [one for one in measures if one["key"] == "reply_time"]
    [meant] = json.loads(json.dumps(
        results.as_json([results.reply_time(typed, simulated)])))["measures"]
    assert live == meant and live["verdict"] in ("met", "not_met")
    assert live["number"].endswith(f"of {typed.replies:,})")
    assert live["parts"][-1]["label"] == "From a simulated person"
    assert live["parts"][-1]["value"].startswith(f"{simulated.replies:,} replies")
    others = [one for one in measures if one["key"] != "reply_time"]
    assert others == [one for one in results.published()["measures"]
                      if one["key"] != "reply_time"]


async def test_fifty_askings_in_a_minute_ask_the_database_once(
        db: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    """Check 522. The minute is the clock the answer reads, moved by hand."""
    asked, moved = [], [0.0]
    measure = reply_times.measure

    async def counting(conn, channel, days=reply_times.DAYS):
        asked.append(channel)
        return await measure(conn, channel, days)

    monkeypatch.setattr(reply_times, "measure", counting)
    monkeypatch.setattr(
        api, "time", SimpleNamespace(monotonic=lambda: time.monotonic() + moved[0]))
    async with _client(db) as stranger:
        first = (await stranger.get("/api/results")).json()
        await _timed(db, "web", [900] * 100)
        for _ in range(49):
            assert (await stranger.get("/api/results")).json() == first
        assert asked == ["web", "sim"]
        moved[0] = 59.0
        await stranger.get("/api/results")
        assert asked == ["web", "sim"]
        moved[0] = 61.0
        later = (await stranger.get("/api/results")).json()
    assert asked == ["web", "sim", "web", "sim"] and later != first


async def test_no_number_is_left_for_a_page_to_format(db: Database) -> None:
    """Check 523: every value is a sentence, a finished number in words, or
    nothing. No bare number, and none inside a list or a part."""
    await _timed(db, "web", [900] * 100)
    async with _client(db) as stranger:
        body = (await stranger.get("/api/results")).json()

    def walk(value, where: str) -> None:
        assert not isinstance(value, bool | int | float), where
        if isinstance(value, dict):
            for key, inner in value.items():
                walk(inner, f"{where}.{key}")
        elif isinstance(value, list):
            for inner in value:
                walk(inner, where)

    walk(body, "results")


def test_this_spec_adds_no_step_to_the_timeline() -> None:
    """Check 524: the web app words every step the backend records, and the
    code this spec added records none."""
    for name in ("reply_times.py", "results.py"):
        assert "events.record" not in (ROOT / "src" / "kinshift" / name).read_text()
    source = "\n".join(path.read_text() for path in (ROOT / "src" / "kinshift").rglob("*.py"))
    recorded = set(re.findall(r'"((?:shift|offer|conversation|sandbox|roster|rules)\.[a-z_]+)"',
                              source))
    worded = (ROOT / "web" / "src" / "lib" / "timeline.ts").read_text()
    assert recorded and not {step for step in recorded if step not in worded}
