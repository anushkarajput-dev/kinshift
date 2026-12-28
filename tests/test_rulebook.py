"""Spec 013, checks 355 to 360: the rulebook itself, with no database.

`rules_from` reads an agency's settings; `check` takes the rules and a change
and gives back the new rules, or every problem as a sentence.
"""

import pytest

from kinshift import front_desk, rulebook

ZONE = "Asia/Kolkata"
SET_UP = dict(front_desk.DEMO_FACTS)
RULES = rulebook.rules_from(SET_UP, ZONE)
AREAS = list(SET_UP["areas_served"])


def changed(change: dict, settings: dict | None = None):
    rules = rulebook.rules_from(SET_UP if settings is None else settings, ZONE)
    return rulebook.check(rules, change)


def test_check_355_with_nothing_set_the_rules_are_todays_constants() -> None:
    bare = rulebook.rules_from({}, ZONE)
    assert bare.version == 0
    assert bare.wave_sizes == (3, 5, 10)
    assert bare.wave_wait == 10
    assert (bare.search_time, bare.no_show_search_time) == (45, 30)
    assert (bare.quiet_from, bare.quiet_until) == (22, 6)
    assert bare.offer_limit is None
    assert dict(bare.rate_card) == {} and bare.areas == () and bare.area_list == ()
    # In seconds, they are the numbers the shift monitor has always used.
    assert (bare.wave_wait_seconds, bare.search_seconds, bare.no_show_search_seconds) == (
        600, 2700, 1800)
    # The rate card, the office hours and the areas are as the settings hold them.
    assert dict(RULES.rate_card) == {"day": 900, "night": 1000, "full": 1700}
    assert (RULES.opens, RULES.closes) == (9, 19)
    assert RULES.areas == tuple(AREAS) == RULES.area_list
    # The front desk reads the same settings and sees the same facts.
    facts = front_desk.facts_from(SET_UP, ZONE)
    assert (dict(facts.rate_card), facts.opens, facts.closes, facts.areas) == (
        dict(RULES.rate_card), RULES.opens, RULES.closes, RULES.areas)


def test_quiet_is_from_the_evening_hour_until_the_morning_one() -> None:
    assert [RULES.quiet(hour) for hour in (21, 22, 23, 0, 5, 6, 7)] == [
        False, True, True, True, True, False, False]


# Each rule's two ends, and one step outside each. A cross-check must not be
# what refuses: the waits here all leave the three default waves time to go.
ENDS = [
    ("wave_sizes", [1], [0], "Wave sizes"),
    ("wave_sizes", [20], [21], "Wave sizes"),
    ("wave_sizes", [1], [], "Wave sizes"),
    ("wave_wait", 2, 1, "Wait between waves"),
    ("search_time", 240, 241, "Search time"),
    ("no_show_search_time", 120, 121, "Search time after a no-show"),
    ("quiet_hours", {"from": 19}, {"from": 18}, "Quiet hours"),
    ("quiet_hours", {"from": 23}, {"from": 24}, "Quiet hours"),
    ("quiet_hours", {"until": 4}, {"until": 3}, "Quiet hours"),
    ("quiet_hours", {"until": 9}, {"until": 10}, "Quiet hours"),
    ("offer_limit", 1, 0, "Offers to one caregiver"),
    ("offer_limit", 20, 21, "Offers to one caregiver"),
    ("offer_limit", None, -1, "Offers to one caregiver"),
    ("rate_card", {"day": 100}, {"day": 99}, "Rate card"),
    ("rate_card", {"night": 20000}, {"night": 20001}, "Rate card"),
    ("rate_card", {"full": None}, {"full": 0}, "Rate card"),
    ("office_hours", {"opens": 6}, {"opens": 5}, "Office hours"),
    ("office_hours", {"opens": 12}, {"opens": 13}, "Office hours"),
    ("office_hours", {"closes": 13}, {"closes": 12}, "Office hours"),
    ("office_hours", {"closes": 22}, {"closes": 23}, "Office hours"),
]


@pytest.mark.parametrize(("rule", "good", "bad", "title"), ENDS)
def test_check_356_each_end_is_accepted_and_one_step_outside_is_refused(
        rule: str, good, bad, title: str) -> None:
    rules, problems = changed({rule: good})
    assert problems == [] and rules is not None
    rules, problems = changed({rule: bad})
    assert rules is None
    assert problems == [f"{title}: {rulebook.MAY_BE[rule]}."]


def test_check_356_the_waits_and_search_times_at_their_other_ends() -> None:
    # Five waves, and six. Two minutes apart, so that the waves have time to go.
    assert changed({"wave_sizes": [1, 1, 1, 1, 1], "wave_wait": 2})[1] == []
    assert changed({"wave_sizes": [1, 1, 1, 1, 1, 1], "wave_wait": 2})[1] == [
        "Wave sizes: " + rulebook.MAY_BE["wave_sizes"] + "."]
    # An hour between two waves, inside a search of four hours and two.
    assert changed({"wave_wait": 60, "search_time": 240, "no_show_search_time": 120,
                    "wave_sizes": [3, 5]})[1] == []
    assert changed({"wave_wait": 61})[1] == ["Wait between waves: " +
                                              rulebook.MAY_BE["wave_wait"] + "."]
    # Ten minutes of searching leaves room for one wave, or two a few minutes apart.
    assert changed({"search_time": 10, "wave_wait": 2})[1] == []
    assert changed({"search_time": 9})[1] == ["Search time: " +
                                              rulebook.MAY_BE["search_time"] + "."]
    assert changed({"no_show_search_time": 10, "wave_wait": 2})[1] == []
    assert changed({"no_show_search_time": 9})[1] == [
        "Search time after a no-show: " + rulebook.MAY_BE["no_show_search_time"] + "."]


def test_check_356_a_good_change_gives_the_new_rules_and_leaves_the_rest() -> None:
    rules, problems = changed({"wave_sizes": [2, 4], "quiet_hours": {"from": 20, "until": 7},
                               "offer_limit": 3, "rate_card": {"night": 1200, "full": None},
                               "office_hours": {"closes": 18}, "areas": {AREAS[0]: False}})
    assert problems == []
    assert rules.wave_sizes == (2, 4)
    assert (rules.quiet_from, rules.quiet_until) == (20, 7)
    assert rules.offer_limit == 3
    assert dict(rules.rate_card) == {"day": 900, "night": 1200}
    assert (rules.opens, rules.closes) == (9, 18)
    assert rules.areas == tuple(AREAS[1:]) and rules.area_list == tuple(AREAS)
    # What was not named is as it was, and `check` saves nothing: same version.
    assert (rules.wave_wait, rules.search_time, rules.no_show_search_time) == (10, 45, 30)
    assert rules.version == RULES.version
    # An area turned back on takes its old place in the agency's own order.
    again, problems = rulebook.check(rules, {"areas": {AREAS[0]: True}})
    assert problems == [] and again.areas == tuple(AREAS)


def test_check_357_waves_that_cannot_all_go_inside_the_search_time() -> None:
    # Five waves ten minutes apart take forty minutes: inside 45, not inside 30.
    rules, problems = changed({"wave_sizes": [1, 1, 1, 1, 1]})
    assert rules is None
    assert problems == [
        "Wave sizes and wait between waves: 5 waves 10 minutes apart take 40 minutes, "
        "which must be less than the search time after a no-show, 30 minutes."]
    # The same, with only the search time wrong.
    rules, problems = changed({"wave_sizes": [1, 1, 1, 1, 1], "no_show_search_time": 60,
                               "wave_wait": 12})
    assert rules is None
    assert problems == [
        "Wave sizes and wait between waves: 5 waves 12 minutes apart take 48 minutes, "
        "which must be less than the search time, 45 minutes."]
    # Exactly as long as the search is not shorter than it.
    assert changed({"wave_wait": 15})[1] == [
        "Wave sizes and wait between waves: 3 waves 15 minutes apart take 30 minutes, "
        "which must be less than the search time after a no-show, 30 minutes."]
    assert changed({"wave_wait": 14})[1] == []
    # A search time made too short for the waves there are is refused the same way.
    assert changed({"search_time": 20})[1] == [
        "Wave sizes and wait between waves: 3 waves 10 minutes apart take 20 minutes, "
        "which must be less than the search time, 20 minutes."]
    # One wave needs no wait at all.
    assert changed({"wave_sizes": [20], "wave_wait": 60})[1] == []


def test_check_357_an_office_that_closes_before_it_opens() -> None:
    # No change inside the ranges can do this: the office opens by noon and
    # closes from one. Only an agency that was set up with other hours can
    # reach it, by changing one end and not the other.
    set_up = SET_UP | {"office_hours": [7, 10]}
    rules, problems = changed({"office_hours": {"opens": 11}}, set_up)
    assert rules is None
    assert problems == ["Office hours: the office must open before it closes."]
    assert changed({"office_hours": {"opens": 8}}, set_up)[1] == []
    # An office that closes at the hour it opens is never open.
    assert changed({"office_hours": {"opens": 10}}, set_up)[1] == [
        "Office hours: the office must open before it closes."]
    assert changed({"office_hours": {"opens": 9}}, set_up)[1] == []
    # A rule that is not named is not judged: the odd hours do not stop
    # another rule from changing.
    assert changed({"wave_wait": 5}, SET_UP | {"office_hours": [10, 8]})[1] == []


def test_check_358_one_bad_part_spoils_the_change_and_every_bad_part_is_told() -> None:
    rules, problems = changed({"wave_wait": 5, "offer_limit": 2, "search_time": 5})
    assert rules is None and len(problems) == 1
    rules, problems = changed({"wave_wait": 0, "offer_limit": 99,
                               "quiet_hours": {"from": 12, "until": 6}, "search_time": 60})
    assert rules is None
    assert problems == [f"{rulebook.TITLES[rule]}: {rulebook.MAY_BE[rule]}."
                        for rule in ("wave_wait", "quiet_hours", "offer_limit")]


TYPED = "Robert'); DROP TABLE rules;--"
NOT_RULES = [
    {"wave_wait": 10.5},
    {"wave_wait": 10.0},
    {"wave_wait": "ten"},
    {"wave_wait": True},
    {"wave_wait": None},
    {"wave_wait": TYPED},
    {"wave_sizes": [3, 5, 10, 3, 5, 10]},
    {"wave_sizes": [3, "5"]},
    {"wave_sizes": [3, True]},
    {"wave_sizes": 3},
    {"wave_sizes": TYPED},
    {"offer_limit": 2.0},
    {"offer_limit": False},
    {"offer_limit": TYPED},
    {"quiet_hours": {"from": 22.5}},
    {"quiet_hours": {"start": 22}},
    {"quiet_hours": {TYPED: 22}},
    {"quiet_hours": [22, 6]},
    {"quiet_hours": {}},
    {"rate_card": {"day": "900"}},
    {"rate_card": {"day": 900.5}},
    {"rate_card": {"weekend": 900}},
    {"rate_card": {TYPED: 900}},
    {"rate_card": 900},
    {"office_hours": {"opens": "9"}},
    {"office_hours": {"opens": True}},
    {"areas": {AREAS[0]: "off"}},
    {"areas": {AREAS[0]: 0}},
    {"areas": [AREAS[0]]},
    {"areas": {}},
]


@pytest.mark.parametrize("change", NOT_RULES)
def test_check_359_what_is_not_a_number_or_a_choice_is_refused(change: dict) -> None:
    rules, problems = changed(change)
    assert rules is None
    (rule,) = change
    assert problems == [f"{rulebook.TITLES[rule]}: {rulebook.MAY_BE[rule]}."]
    assert TYPED not in " ".join(problems)


def test_check_359_a_rule_that_does_not_exist_is_refused_and_not_repeated() -> None:
    rules, problems = changed({TYPED: 1, "wave_wait": 5, "rest_hours": 2})
    assert rules is None
    assert problems == ["There is no such rule."]
    assert changed({})[1] == ["A change names at least one rule."]
    assert rulebook.check(RULES, [1, 2])[1] == ["A change names at least one rule."]


def test_check_360_an_area_not_on_the_list_and_every_area_off() -> None:
    sentence = f"Areas served: {rulebook.MAY_BE['areas']}."
    rules, problems = changed({"areas": {"Mars Colony": True}})
    assert rules is None and problems == [sentence]
    assert "Mars" not in sentence
    # Off for an area that is not there is refused too: it is not a choice.
    assert changed({"areas": {TYPED: False}})[1] == [sentence]
    assert changed({"areas": dict.fromkeys(AREAS, False)})[1] == [sentence]
    # All but one off is allowed.
    rules, problems = changed({"areas": dict.fromkeys(AREAS[1:], False)})
    assert problems == [] and rules.areas == (AREAS[0],)


def test_the_settings_a_change_leaves_read_back_as_the_same_rules() -> None:
    rules, _ = changed({"wave_sizes": [2, 4], "wave_wait": 5, "search_time": 30,
                        "no_show_search_time": 20, "quiet_hours": {"from": 20, "until": 7},
                        "offer_limit": 3, "rate_card": {"full": None},
                        "office_hours": {"opens": 10}, "areas": {AREAS[1]: False}})
    saved = SET_UP | rulebook.to_settings(rules)
    assert rulebook.rules_from(saved, ZONE) == rules
    # No limit is saved as no limit, not as nothing changed.
    none, _ = rulebook.check(rules, {"offer_limit": None})
    assert rulebook.rules_from(saved | rulebook.to_settings(none), ZONE).offer_limit is None


def test_every_rule_has_its_name_its_range_and_what_it_does() -> None:
    assert set(rulebook.TITLES) == set(rulebook.MAY_BE) == set(rulebook.DOES) == set(
        rulebook.NAMES)
    assert len(rulebook.NAMES) == 10  # the tenth is spec 014's
    assert rulebook.problems(RULES) == []
    values = rulebook.values(RULES)
    assert set(values) == set(rulebook.NAMES)
    assert values["wave_sizes"] == [3, 5, 10]
    assert values["quiet_hours"] == {"from": 22, "until": 6}
    assert values["rate_card"] == {"day": 900, "night": 1000, "full": 1700}
    assert values["areas"] == dict.fromkeys(AREAS, True)
    shown = rulebook.shown(RULES)
    assert shown["wave_sizes"] == "3, then 5, then 10"
    assert shown["wave_wait"] == "10 minutes"
    assert shown["quiet_hours"] == "10 pm to 6 am"
    assert shown["offer_limit"] == "No limit"
    assert shown["office_hours"] == "9 am to 7 pm"
    assert shown["rate_card"] == ("Day, 12 hours: ₹900 a day; Night, 12 hours: ₹1,000 a day; "
                                  "24 hours: ₹1,700 a day")


def test_the_history_rebuilds_the_rules_of_any_version() -> None:
    one, _ = rulebook.check(RULES, {"wave_wait": 5})
    step_one = {"version": 1, "changes": rulebook.changes(RULES, one)}
    two, _ = rulebook.check(one, {"wave_wait": 8, "offer_limit": 2})
    step_two = {"version": 2, "changes": rulebook.changes(one, two)}
    now = rulebook.rules_from(SET_UP | rulebook.to_settings(two) | {"rules_version": 2}, ZONE)
    history = [step_two, step_one]  # newest first, as the API lists it
    assert step_one["changes"] == {"wave_wait": {"old": 10, "new": 5}}
    assert step_two["changes"] == {"wave_wait": {"old": 5, "new": 8},
                                   "offer_limit": {"old": None, "new": 2}}
    at = [rulebook.rules_at(now, history, version) for version in (0, 1, 2)]
    assert [(r.version, r.wave_wait, r.offer_limit) for r in at] == [
        (0, 10, None), (1, 5, None), (2, 8, 2)]
    assert at[0] == RULES and at[2] == now
    assert rulebook.changes(now, now) == {}
    with pytest.raises(ValueError):
        rulebook.rules_at(now, history, 3)


# --- the hours an hour rule may be (spec 013, section 7) ----------------------------------


@pytest.mark.parametrize(("name", "part"), [
    ("quiet_hours", "from"), ("quiet_hours", "until"),
    ("office_hours", "opens"), ("office_hours", "closes")])
def test_the_hours_offered_for_a_rule_are_exactly_the_hours_the_check_accepts(
        name: str, part: str) -> None:
    """The list a screen offers and the check that judges a change are one
    range read twice. Every hour of the day is tried: on the list it is
    saved, off the list it is refused."""
    offered = rulebook.choices(name)[part]
    hours = [hour["value"] for hour in offered]
    assert hours == sorted(hours) and len(hours) == len(set(hours)) and hours

    for hour in range(-1, 25):
        new, problems = rulebook.check(RULES, {name: {part: hour}})
        if hour in hours:
            assert problems == [], hour
            assert rulebook.values(new)[name][part] == hour
        else:
            assert new is None and problems == [f"{rulebook.TITLES[name]}: "
                                                f"{rulebook.MAY_BE[name]}."], hour
    for hour in offered:
        assert hour["words"] == rulebook.hour_words(hour["value"])
        assert set(hour) == {"value", "words"}


def test_a_rule_that_is_not_an_hour_offers_no_list() -> None:
    hourly = {"quiet_hours": ["from", "until"], "office_hours": ["opens", "closes"]}
    for name in rulebook.NAMES:
        offered = rulebook.choices(name)
        if name in hourly:
            assert list(offered) == hourly[name]
            # The parts offered are the parts the rule's own value has.
            assert list(offered) == list(rulebook.values(RULES)[name])
        else:
            assert offered is None, name
