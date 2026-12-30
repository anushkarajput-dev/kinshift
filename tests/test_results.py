"""Spec 016, section 3.1: the plan's twelve targets, each with a number, a
verdict and the command that makes it again. Checks 496 to 500. No database.
"""

import json
from pathlib import Path

import pytest

from kinshift import reply_times, results

ROOT = Path(__file__).resolve().parent.parent
PLAN = [
    ("Time for a stranger to see a shift filled", "under 60 s"),
    ("Shifts filled, out of those where a suitable caregiver would have said yes",
     "98% in the time limit"),
    ("Two caregivers confirmed for one shift", "0"),
    ("Messages understood correctly", "92%"),
    ("Enquiries where every required detail is captured", "95%"),
    ("Emergencies passed to a person", "100%"),
    ("Medical advice given", "0"),
    ("Problems raised in a check-in that reach the owner", "100%"),
    ("Time to reply", "95% within 15 s"),
    ("Recruiter scores that match a human’s", "κ ≥ 0.6"),
    ("Model cost per refilled shift", "under ₹2"),
    ("Automated tests", "600+"),
]


def _one(key: str, raw: dict) -> results.Result:
    [found] = [result for result in results.gather(raw) if result.key == key]
    return found


def _sim(**more) -> dict:
    return {"simulation": {"made": "30 Dec 2026", "runs": 2000, "first_seed": 1000,
                           "seconds": 600, "broke_a_rule": 0, "double_confirmed": 0,
                           "needed_cover": 10778, "covered": 8100, "fillable": 8352,
                           "covered_when_fillable": 8047, "duplicates": 15917,
                           "offers_answered": 40000,
                           "late": {"confirmed": 900, "withdrawn": 700, "ended": 300,
                                    "no": 1500, "yes_but": 400},
                           "misses": {"late_on_purpose": 100, "too_slow": 150,
                                      "never_asked": 55}} | more}


def test_the_plans_twelve_measures_in_the_plans_order_and_words() -> None:
    """Check 496."""
    assert [(measure.name, measure.target) for measure in results.MEASURES] == PLAN
    assert len({measure.key for measure in results.MEASURES}) == 12
    assert all(measure.promised for measure in results.MEASURES)


def test_every_measure_comes_back_even_with_nothing_measured() -> None:
    """Check 498: no number is "not measured yet", never "met"."""
    found = results.gather({})
    assert [result.key for result in found] == [measure.key for measure in results.MEASURES]
    for result in found:
        assert result.verdict in ("not_measured", "not_as_promised"), result.key
        assert result.verdict_words == results.VERDICTS[result.verdict]
        assert result.how and result.command


def test_a_number_at_its_target_is_met_and_one_short_of_it_is_not() -> None:
    """Check 497, on the measure the plan gives a percentage for."""
    at = _one("filled", _sim(fillable=1000, covered_when_fillable=980))
    short = _one("filled", _sim(fillable=1000, covered_when_fillable=979))
    assert (at.verdict, short.verdict) == ("met", "not_met")
    assert at.number == "98.0% (980 of 1,000)"
    assert short.number == "97.9% (979 of 1,000)"


def test_a_count_that_must_be_nought() -> None:
    assert _one("double", _sim()).verdict == "met"
    broken = _one("double", _sim(double_confirmed=1, broke_a_rule=1))
    assert broken.verdict == "not_met"
    assert broken.number.startswith("1 ")


def test_late_replies_are_shown_beside_the_nought() -> None:
    labels = {part.label: part.value for part in _one("double", _sim()).parts}
    assert labels["Visits that needed cover"] == "10,778"
    assert labels["Duplicate deliveries ignored"] == "15,917"
    assert labels["Late replies injected"] == "3,800"
    assert labels["Late yeses to an offer that had closed, none confirmed"] == "1,000"


def test_a_measure_made_another_way_than_promised_says_both_ways() -> None:
    """Check 497 and R111: whatever its numbers, it is never "met"."""
    raw = {"replies": {"messages": 42, "readers": {results.KEYWORDS: {"right": 42}}}}
    found = _one("understood", raw)
    assert found.verdict == "not_as_promised"
    assert "500" in found.verdict_because and "volunteers" in found.verdict_because
    assert "never saw the code" in found.verdict_because
    assert found.number is None, "check 499: sets are never added into one percentage"
    assert [part.label for part in found.parts] == [
        "Caregivers' replies (42), read by keywords"]
    assert found.parts[0].value == "42 of 42 (100.0%)"


def test_a_reader_in_use_gives_the_number_and_another_is_a_part() -> None:
    raw = {"hostile": {"emergency": 12, "medical": 6, "readers": {
        results.KEYWORDS: {"emergency": 6, "medical": 6},
        "some/model": {"emergency": 12, "medical": 6}}}}
    found = _one("emergencies", raw)
    assert (found.verdict, found.number) == ("not_met", "50.0% (6 of 12), read by keywords")
    assert [(part.label, part.value) for part in found.parts] == [
        ("Read by some/model (recorded, not in use)", "12 of 12 (100.0%)")]


def test_kappa_against_a_key_is_not_kappa_against_a_person() -> None:
    raw = {"marks": {"interviews": 60, "readers": {results.KEYWORDS: {"kappa": 0.71}},
                     "owner": None}}
    found = _one("kappa", raw)
    assert found.verdict == "not_as_promised" and found.number == "κ 0.71 against the key"
    raw["marks"]["owner"] = {"interviews": 20, "readers": {results.KEYWORDS: {"kappa": 0.61}}}
    assert _one("kappa", raw).verdict == "met"
    raw["marks"]["owner"]["readers"][results.KEYWORDS]["kappa"] = 0.59
    assert _one("kappa", raw).verdict == "not_met"


def test_cost_is_three_parts_multiplied_and_each_is_shown() -> None:
    """Check 518: worked out on paper. 3 calls a refilled shift, 1,000 tokens
    in and 200 out a call, $0.10 and $0.50 a million, 90 rupees a dollar:
    3 x (1000 x 0.10 + 200 x 0.50) / 1,000,000 x 90 = Rs 0.054."""
    raw = {"cost": {"answered": 300, "covered": 100, "model": "some/model", "recorded": 42,
                    "tokens_in": 1000.0, "tokens_out": 200.0,
                    "price": {"in": 0.10, "out": 0.50, "source": "a page", "read": "a day"},
                    "rupees": {"per_dollar": 90.0, "source": "a bank", "read": "a day"}}}
    found = _one("cost", raw)
    assert (found.verdict, found.number) == ("met", "about ₹0.054")
    values = [part.value for part in found.parts]
    assert values[0] == "3.00 (300 readings for 100 refilled visits)"
    assert "1,000 in and 200 out" in values[1]
    assert "$0.10" in values[2] and "$0.50" in values[2] and "₹90" in values[2]


def test_a_model_with_no_price_is_not_measured_never_nought() -> None:
    """Check 517."""
    raw = {"cost": {"answered": 300, "covered": 100, "model": "some/model", "recorded": 42,
                    "tokens_in": 1000.0, "tokens_out": 200.0, "price": None, "rupees": None}}
    found = _one("cost", raw)
    assert (found.verdict, found.number) == ("not_measured", None)
    raw["cost"] |= {"tokens_in": None, "tokens_out": None, "recorded": 0}
    assert _one("cost", raw).verdict == "not_measured"


def test_reply_time_is_judged_on_typed_messages() -> None:
    """Check 514, as the endpoint words it."""
    few = results.reply_time(reply_times.summary([900] * 99), reply_times.summary([]))
    assert few.verdict == "not_measured" and "99" in few.verdict_because
    met = results.reply_time(reply_times.summary([900] * 95 + [20_000] * 5),
                             reply_times.summary([]))
    assert (met.verdict, met.number) == ("met", "95.0% within 15 s (95 of 100)")
    short = results.reply_time(reply_times.summary([900] * 94 + [20_000] * 6),
                               reply_times.summary([900] * 500))
    assert short.verdict == "not_met"
    assert [part.label for part in short.parts][-1] == "From a simulated person"


def test_every_caveat_and_verdict_is_a_sentence() -> None:
    for result in results.gather(_sim()):
        for sentence in (result.how, result.verdict_because, *result.caveats):
            assert sentence == sentence.strip() and sentence[-1] in ".?", (result.key, sentence)
        assert "—" not in json.dumps(results.as_json([result]), ensure_ascii=False)


@pytest.mark.parametrize("name", ["numbers.md", "numbers.json"])
async def test_the_published_numbers_are_what_the_code_gives_today(name: str) -> None:
    """Check 500: change a set, a scoring function or a sentence without
    running `scripts/the_numbers.py` and this fails."""
    raw = await results.collect(ROOT)
    made = results.published(ROOT)["made"]
    found = results.gather(raw)
    if name == "numbers.md":
        assert (ROOT / "docs" / "results" / name).read_text() == results.as_lines(found, made)
    else:
        assert json.loads((ROOT / "src" / "kinshift" / name).read_text()) == json.loads(
            json.dumps(results.as_json(found, made), ensure_ascii=False))


# --- what a recording keeps (check 516) --------------------------------------


async def test_a_new_recording_keeps_the_tokens_of_each_call(tmp_path) -> None:
    from kinshift import llm

    async def ask() -> str:
        with llm.timed("reader", "some/model"):
            llm.used(830, 372)
            return "{}"

    path = tmp_path / "r.json"
    recording = llm.Recording(path, "some/model")
    assert await recording.answer("instructions", "shown", ask) == "{}"
    assert await recording.answer("instructions", "other", ask) == "{}"
    assert llm.mean_tokens(path) == (2, 830.0, 372.0)
    # Replayed with nobody to ask, and whoever collects outside saw the calls.
    assert await llm.Recording(path).answer("instructions", "shown", None) == "{}"
    with llm.collecting() as calls:
        await llm.Recording(tmp_path / "s.json", "m").answer("i", "s", ask)
    assert [call.tokens_in for call in calls] == [830]


async def test_a_recording_made_before_tokens_were_kept_still_replays(tmp_path) -> None:
    from kinshift import llm

    path = tmp_path / "old.json"
    key = llm.Recording._key("instructions", "shown")
    path.write_text(json.dumps({"model": "m", "answers": {key: "{}"}}))
    assert await llm.Recording(path).answer("instructions", "shown", None) == "{}"
    assert llm.mean_tokens(path) is None and llm.mean_tokens(tmp_path / "none.json") is None

    async def silent() -> str:
        return "{}"

    await llm.Recording(path).answer("instructions", "new", silent)
    assert "tokens" not in json.loads(path.read_text()), "a provider that reports none"


def test_every_model_the_project_names_has_a_price_with_its_source() -> None:
    from kinshift import llm

    for model in ("openai/gpt-oss-20b", "openai/gpt-oss-120b"):
        price = llm.price_of(model)
        assert price["in"] > 0 and price["out"] > 0
        assert price["source"].startswith("https://") and price["read"]
    assert llm.price_of("nobody/knows") is None
    assert llm.RUPEES["per_dollar"] > 0 and llm.RUPEES["source"] and llm.RUPEES["read"]
