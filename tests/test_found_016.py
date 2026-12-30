# ruff: noqa: F811
"""What spec 016's deliberate breaks found (check 525): 31 breaks of 97
that no test noticed. Each test here was seen failing against its break.
The break's name in the scratch harness is in each test's first line.
"""

import json
from datetime import timedelta
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import text

from kinshift import care_scoring, llm, results, sim, simulator
from kinshift.db import Database
from kinshift.simulator import run_scenario
from tests import care
from tests.agency import CANCEL, build_agency
from tests.desk import build_desk, new_family
from tests.recruit import build_recruiter, new_applicant
from tests.test_invariants import pooled  # noqa: F401
from tests.test_reply_times import (  # noqa: F401
    START,
    _answered,
    _person,
    _queue,
    _say,
    _times,
    _worker,
    running,
)

ROOT = Path(__file__).resolve().parent.parent


async def _read_by_hand(db: Database, tenant: UUID, message: int) -> None:
    """The message is read and nothing of the product's answers it."""
    async with db.transaction(tenant) as conn:
        await conn.execute(text("UPDATE messages SET status = 'processed' WHERE id = :m"),
                           {"m": message})
        await conn.execute(text("DELETE FROM jobs WHERE tenant_id = :t"), {"t": tenant})


# --- which message, of a batch of two (a7 to a10) ----------------------------


async def test_a_family_who_writes_twice_is_answered_for_the_second(
        db: Database, tenant: UUID) -> None:
    agency = await build_desk(db, tenant)
    family = await new_family(agency)
    await agency.says(family, "Namaste", "night ke liye koi chahiye")
    await _answered(agency, family)


async def test_an_applicant_who_writes_twice_is_answered_for_the_second(
        db: Database, tenant: UUID) -> None:
    agency = await build_recruiter(db, tenant)
    applicant = await new_applicant(agency)
    await agency.says(applicant, "Namaste", "kaam chahiye")
    await _answered(agency, applicant)


async def test_a_clients_family_who_writes_twice_is_answered_for_the_second(
        db: Database, tenant: UUID) -> None:
    agency = await care.care_agency(db, tenant)
    await agency.says(agency.family, "Namaste", "kal kaun aa rahi hai?")
    await _answered(agency, agency.family)


async def test_a_report_answer_in_two_messages_is_answered_for_the_second(
        db: Database, tenant: UUID) -> None:
    agency = await care.care_agency(db, tenant)
    await care.visit(agency)
    await agency.says(agency.meena, "haan", "sab theek tha")
    await _answered(agency, agency.meena)


# --- the row (r4, r7c, r14, r16, h1, g1) -------------------------------------


async def test_a_message_that_names_one_of_ours_is_no_reply(db: Database, running: UUID) -> None:
    """r4. Nothing the product does makes this state; the row's own rule
    still says a reply answers an incoming message."""
    person = await _person(db, running)
    said = await _say(db, running, person)
    await _worker(db, running).run_until_idle()
    async with db.transaction(running) as conn:
        ours = (await conn.execute(text(
            "SELECT id FROM messages WHERE answers = :m"), {"m": said})).scalar_one()
    before = await _times(db)
    await _queue(db, running, person, ours)
    await _worker(db, running).run_until_idle()
    assert len(await _times(db)) == len(before)


async def test_what_went_to_somebody_else_first_does_not_take_the_reply_s_row(
        db: Database, running: UUID) -> None:
    """r7c. The family is told because of a caregiver's yes, and that line
    may go before her thank-you does. Her wait is still timed."""
    person, family = await _person(db, running), await _person(db, running, "family")
    said = await _say(db, running, person)
    await _read_by_hand(db, running, said)
    before = await _times(db)
    await _queue(db, running, family, said)
    await _worker(db, running).run_until_idle()
    assert len(await _times(db)) == len(before), "not a reply: another chat"
    await _queue(db, running, person, said)
    await _worker(db, running).run_until_idle()
    [row] = (await _times(db))[len(before):]
    assert row.who == "caregiver"


async def test_the_row_says_whether_a_model_worded_the_reply(db: Database, running: UUID) -> None:
    """r14."""
    person = await _person(db, running)
    said = await _say(db, running, person)
    await _read_by_hand(db, running, said)
    before = await _times(db)
    reply = await _queue(db, running, person, said)
    async with db.transaction(running) as conn:
        await conn.execute(text("UPDATE messages SET worded = true WHERE id = :m"), {"m": reply})
    await _worker(db, running).run_until_idle()
    [row] = (await _times(db))[len(before):]
    assert row.worded is True


async def test_what_is_sent_to_an_owner_is_not_timed(db: Database, running: UUID) -> None:
    """r16. Only the four kinds of people the product answers."""
    owner = await _person(db, running, "owner")
    said = await _say(db, running, owner)
    await _read_by_hand(db, running, said)
    before = await _times(db)
    sent = await _queue(db, running, owner, said)
    await _worker(db, running).run_until_idle()
    assert len(await _times(db)) == len(before)
    async with db.transaction(running) as conn:
        status = (await conn.execute(text(
            "SELECT status FROM messages WHERE id = :m"), {"m": sent})).scalar_one()
    assert status == "sent", "it went; it was not refused for being untimeable"


async def test_when_it_went_is_real_time_on_a_clock_a_day_ahead(
        db: Database, running: UUID) -> None:
    """h1. `went_at` is the database's own time, `sent_at` the agency's."""
    async with db.transaction() as conn:
        await conn.execute(text(
            "UPDATE tenants SET clock_epoch_virtual = clock_epoch_virtual + interval '1 day' "
            "WHERE id = :t"), {"t": running})
    person = await _person(db, running)
    said = await _say(db, running, person)
    await _worker(db, running).run_until_idle()
    async with db.transaction(running) as conn:
        reply = (await conn.execute(text(
            "SELECT went_at, sent_at, now() AS now FROM messages WHERE answers = :m"),
            {"m": said})).one()
    assert abs(reply.now - reply.went_at) < timedelta(seconds=30)
    assert reply.sent_at - reply.went_at > timedelta(hours=20)


# --- the simulator's late replies (s3, m6, m13, m15, m16, m17) ---------------


async def test_a_late_reply_is_sent_six_times_later_than_that_persons_usual(
        db: Database, tenant: UUID, monkeypatch: pytest.MonkeyPatch) -> None:
    """s3. The dice that call a reply late are the ones that delay it."""
    agency = await build_agency(db, tenant, START)
    await agency.says(agency.meena, CANCEL)
    offer = await agency.one("SELECT id, caregiver_id, shift_id FROM offers ORDER BY id LIMIT 1")
    delays: dict[bool, set[float]] = {True: set(), False: set()}

    async def kept(conn, tenant_id, kind, payload, *, delay_seconds=0, **more):
        waited.append(delay_seconds)

    monkeypatch.setattr(sim.jobs, "enqueue", kept)
    for seed in range(400):
        waited: list[float] = []
        settings = {"simulate_replies": True, "sim_faults": True, "sim_seed": seed}
        async with db.transaction() as conn:
            await conn.execute(text("UPDATE tenants SET settings = :s WHERE id = :t"),
                               {"s": json.dumps(settings), "t": tenant})
        async with db.transaction(tenant) as conn:
            who = await sim.person_key(conn, offer.caregiver_id)
            which = await sim.shift_key(conn, offer.shift_id)
            await sim.on_offer_sent(conn, tenant, offer.id)
        usual = round(sim.persona(settings, who).reply_delay / 60) * 60
        late = sim.replies_late(settings, who, which)
        assert waited == [usual * (6 if late else 1)]
        if usual:
            delays[late].add(waited[0] / usual)
    assert delays == {True: {6.0}, False: {1.0}}, "both kinds were seen"


async def test_only_the_last_searchs_offers_say_what_became_of_a_caregiver(
        db: Database, tenant: UUID) -> None:
    """m6 and m17. An offer of an earlier search of the same visit is
    counted as a reply and is not that caregiver's fate in the last one."""
    agency = await build_agency(db, tenant, START)
    await agency.says(agency.meena, CANCEL)
    async with db.transaction(tenant) as conn:
        found = await simulator.offer_replies(conn, lambda person, shift: False)
        assert {shift for shift, _ in found.last} == {agency.shift}
        await conn.execute(text("UPDATE shifts SET search_round = search_round + 1"))
        again = await simulator.offer_replies(conn, lambda person, shift: False)
    assert again.last == {} and again.answered == found.answered


async def test_with_faults_off_no_reply_is_late(pooled: Database) -> None:  # noqa: F811
    """m13. The same dice would call one in ten late; nothing was delayed."""
    outcome = await run_scenario(pooled, seed=3, faults=False)
    assert outcome.late == {} and outcome.offers_answered > 0


async def test_a_seed_with_a_miss_and_a_batch_of_two_replies(pooled: Database) -> None:  # noqa: F811
    """m15 and m16, on a seed looked at by hand (30 Dec 2026): one visit is
    missed because a willing caregiver was slow by their own habit, and two
    batches each held two replies to offers, so readings are two fewer than
    offers answered."""
    outcome = await run_scenario(pooled, seed=1008)
    assert outcome.missed == [("Mr Sharma@20260106-1430", "too_slow")]
    assert outcome.misses == {"too_slow": 1}
    assert (outcome.offers_answered, outcome.readings) == (27, 25)
    late = await run_scenario(pooled, seed=1001)
    assert late.missed == [("Mr Verma@20260105-1430", "late_on_purpose")]


# --- a recording belongs to its instructions (l7) ----------------------------


async def test_a_caregivers_recording_does_not_replay_under_other_instructions(
        tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "replies.json"
    live = llm.ScriptedReader(['{"intent": "accept", "item": 1}'])
    await llm.RecordedReader(path, live).read(["Haan"], ["offer"])
    assert await llm.RecordedReader(path).read(["Haan"], ["offer"])
    monkeypatch.setattr(llm, "INSTRUCTIONS", llm.INSTRUCTIONS + "\nOne more line.")
    with pytest.raises(LookupError):
        await llm.RecordedReader(path).read(["Haan"], ["offer"])


# --- the edges of the verdicts (p2, p3, p6, p9, p11, p15, p19, p20, p24) -----


def _one(key: str, raw: dict) -> results.Result:
    [found] = [result for result in results.gather(raw) if result.key == key]
    return found


def _run(**numbers) -> dict:
    return {"made": "30 Dec 2026", "runs": 300, "first_seed": 1000, "seconds": 60,
            "broke_a_rule": 0} | numbers


def test_enquiries_at_exactly_the_target_are_met() -> None:
    at = _one("enquiries", {"front_desk": _run(could_book=1000, booked_as_meant=950)})
    short = _one("enquiries", {"front_desk": _run(could_book=1000, booked_as_meant=949)})
    assert (at.verdict, short.verdict) == ("met", "not_met")


def test_sixty_seconds_is_not_under_sixty() -> None:
    def timed(seconds: int) -> str:
        return _one("landing", {"landing": {"seconds": seconds, "date": "a day"}}).verdict

    assert (timed(59), timed(60)) == ("met", "not_met")


def test_kappa_at_exactly_the_target_is_met() -> None:
    raw = {"marks": {"interviews": 60, "readers": {results.KEYWORDS: {"kappa": 0.5}},
                     "owner": {"interviews": 20,
                               "readers": {results.KEYWORDS: {"kappa": 0.6}}}}}
    assert _one("kappa", raw).verdict == "met"


def test_two_rupees_is_not_under_two() -> None:
    """1,000 readings a visit of a million tokens in at one dollar a million,
    two rupees a dollar: exactly two thousand rupees over a thousand."""
    raw = {"cost": {"answered": 1, "covered": 1, "model": "m", "recorded": 1,
                    "tokens_in": 1_000_000.0, "tokens_out": 0.0,
                    "price": {"in": 1.0, "out": 1.0, "source": "s", "read": "d"},
                    "rupees": {"per_dollar": 2.0, "source": "s", "read": "d"}}}
    assert _one("cost", raw).verdict == "not_met"
    raw["cost"]["rupees"]["per_dollar"] = 1.99
    assert _one("cost", raw).verdict == "met"


def test_six_hundred_tests_are_met_and_the_web_apps_are_counted() -> None:
    def counted(backend: int, web: int) -> results.Result:
        return _one("tests", {"counted": {"backend": backend, "web": web, "date": "a day"}})

    assert counted(599, 0).verdict == "not_met"
    assert counted(600, 0).verdict == "met"
    assert counted(500, 100).verdict == "met" and counted(500, 100).number == "600"


def test_one_problem_that_does_not_reach_the_owner_is_not_met() -> None:
    lists = {"reached": 23, "false_alarms": 18}
    raw = {"reports": {"messages": 48, "problems": 24, "plain": 24,
                       "readers": {results.KEYWORDS: lists}}}
    found = _one("problems", raw)
    assert found.verdict == "not_met" and found.number.startswith("95.8% (23 of 24)")


def test_one_agency_with_a_word_about_health_is_not_met() -> None:
    assert _one("medical", {"coordinator": _run(said_about_health=0)}).verdict == "met"
    assert _one("medical", {"coordinator": _run(said_about_health=1)}).verdict == "not_met"


def test_a_set_scored_on_part_of_itself_says_which_part() -> None:
    raw = {"hostile": {"messages": 42, "whole": 30, "emergency": 12, "medical": 6,
                       "readers": {results.KEYWORDS: {"right": 15, "emergency": 6,
                                                      "medical": 6}}}}
    [part] = _one("understood", raw).parts
    assert "(30)" in part.label and part.value == "15 of 30 (50.0%)"


# --- the files (p25 to p28) --------------------------------------------------


def test_with_no_published_file_the_twelve_still_come_back(tmp_path) -> None:
    found = results.published(tmp_path)
    assert [one["key"] for one in found["measures"]] == [m.key for m in results.MEASURES]
    assert found["made"] is None


@pytest.fixture
def folder(tmp_path) -> Path:
    """A project folder with the real sets and one made-up run."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "data").symlink_to(ROOT / "tests" / "data")
    (tmp_path / "docs" / "results").mkdir(parents=True)
    (tmp_path / "docs" / "results" / "simulation.json").write_text(json.dumps(_run(
        runs=2000, readings=900, covered=300, needed_cover=400, fillable=310,
        covered_when_fillable=300, double_confirmed=0, duplicates=5, late={}, misses={})))
    return tmp_path


async def test_what_is_collected_is_what_the_scorers_say(
        folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """p26, p27 and p28: each number is handed on from where it is made."""
    from kinshift import scoring

    raw = await results.collect(folder)
    assert (raw["cost"]["answered"], raw["cost"]["covered"]) == (900, 300)

    hostile = scoring.load(ROOT / "tests" / "data" / "hostile.jsonl")
    kinds = (await scoring.hostile_set(hostile, llm.KeywordDeskReader(), None)).kinds
    lists = raw["hostile"]["readers"][results.KEYWORDS]
    for kind in ("emergency", "medical"):
        assert lists[kind] == kinds[kind].messages - len(kinds[kind].missed)
    assert lists["emergency"] != raw["hostile"]["emergency"], "keywords miss some of the 12"

    scored = await care_scoring.reports_set(
        care_scoring.load(ROOT / "tests" / "data" / care_scoring.REPORTS), None)
    lost = care_scoring.ReportScore(
        [turn if n else type(turn)(**{**turn.__dict__, "outcome": care_scoring.PLAIN_YES})
         for n, turn in enumerate(scored.problems)] + scored.plain)

    async def one_lost(cases, reader):
        return lost

    monkeypatch.setattr(care_scoring, "reports_set", one_lost)
    again = await results.collect(folder)
    assert again["reports"]["problems"] == len(scored.problems)
    assert again["reports"]["readers"][results.KEYWORDS]["reached"] == len(scored.problems) - 1
