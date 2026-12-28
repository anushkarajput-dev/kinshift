"""Spec 014, checks 394 to 396: the tenth rule, and the decision made when a
caregiver says yes, both with no database.

`rulebook.check` judges the rule like the other nine. `approvals.next_step`
takes what code can see at the moment of a yes and gives one step; the first
line that applies wins, so the order of the lines is the design.
"""

import pytest

from kinshift import approvals, front_desk, rulebook

ZONE = "Asia/Kolkata"
SET_UP = dict(front_desk.DEMO_FACTS)
RULES = rulebook.rules_from(SET_UP, ZONE)
MAY_BE = "A family approves a replacement: off, or the family is given 5 to 60 minutes to answer."


def changed(change: dict, settings: dict | None = None):
    return rulebook.check(rulebook.rules_from(SET_UP if settings is None else settings, ZONE),
                          change)


def test_check_394_with_nothing_set_no_family_is_asked() -> None:
    assert rulebook.rules_from({}, ZONE).family_approval is None
    assert RULES.family_approval is None
    assert rulebook.values(RULES)["family_approval"] is None
    assert rulebook.shown(RULES)["family_approval"] == "Off"


@pytest.mark.parametrize("minutes", [5, 60])
def test_check_394_each_end_of_the_range_is_accepted(minutes: int) -> None:
    rules, problems = changed({"family_approval": minutes})

    assert problems == [] and rules is not None
    assert (rules.family_approval, rules.family_approval_seconds) == (minutes, minutes * 60)
    assert rulebook.shown(rules)["family_approval"] == (
        f"On: the family is given {minutes} minutes")
    # It is saved, and read back, as the settings hold it.
    again = rulebook.rules_from(SET_UP | rulebook.to_settings(rules), ZONE)
    assert again.family_approval == minutes


@pytest.mark.parametrize("sent", [4, 61, 15.0, "15", True, False, [15], {"minutes": 15}, 0, -5])
def test_check_394_anything_else_is_refused_in_a_sentence_that_repeats_nothing(sent) -> None:
    rules, problems = changed({"family_approval": sent})

    assert rules is None
    assert problems == [MAY_BE]


def test_check_394_it_is_turned_off_again_and_that_is_a_change() -> None:
    on = SET_UP | {"family_approval_minutes": 15, "rules_version": 1}
    rules, problems = changed({"family_approval": None}, on)

    assert problems == [] and rules is not None and rules.family_approval is None
    was = rulebook.rules_from(on, ZONE)
    assert rulebook.changes(was, rules) == {"family_approval": {"old": 15, "new": None}}
    assert rulebook.rules_from(on | rulebook.to_settings(rules), ZONE).family_approval is None
    # And a version of the rules is rebuilt with it, like any other rule.
    now = rulebook.rules_from(on | {"rules_version": 2} | rulebook.to_settings(rules), ZONE)
    history = [{"version": 2, "changes": {"family_approval": {"old": 15, "new": None}}}]
    assert rulebook.rules_at(now, history, 1).family_approval == 15


def test_check_394_one_bad_part_beside_it_saves_neither() -> None:
    rules, problems = changed({"family_approval": 15, "wave_wait": 1})
    assert rules is None and len(problems) == 1 and problems[0].startswith("Wait between waves")


def test_check_395_the_tenth_rule_comes_with_its_sentences() -> None:
    book = rulebook.described(RULES, RULES)

    assert len(book["rules"]) == 10 and rulebook.NAMES[-1] == "family_approval"
    tenth = book["rules"][-1]
    assert tenth == {
        "name": "family_approval", "title": "A family approves a replacement",
        "value": None, "unchanged": None, "shown": "Off",
        "may_be": "off, or the family is given 5 to 60 minutes to answer",
        "does": "Whether a client's family is asked before a replacement the agent found "
                "is confirmed, and how long the family is given to answer.",
        "takes_effect": "From the next caregiver who says yes. A family already asked "
                        "keeps its time.",
        # It is not a rule of hours, so it offers no list of them.
        "choices": None,
    }


# --- check 396: the decision ----------------------------------------------------

ASK = dict(wait=15, has_family=True, after_no_show=False, quiet=False,
           seconds_to_start=3 * 3600.0, chat_with_owner=False, already_asked=False)


def step(**seen):
    return approvals.next_step(approvals.Seen(**(ASK | seen)))


def test_check_396_with_everything_in_place_the_family_is_asked() -> None:
    assert step() == approvals.Step("ask", None)


# Each line of section 3.2 where it is the only line that applies.
ALONE = [
    (dict(wait=None), approvals.Step("confirm", None)),
    (dict(has_family=False), approvals.Step("confirm", "no_family")),
    (dict(after_no_show=True), approvals.Step("confirm", "no_show")),
    (dict(quiet=True), approvals.Step("confirm", "quiet_hours")),
    (dict(seconds_to_start=15 * 60 - 1.0), approvals.Step("confirm", "too_soon")),
    (dict(chat_with_owner=True), approvals.Step("to_owner", "chat_with_owner")),
    (dict(already_asked=True), approvals.Step("to_owner", "already_asked")),
]


@pytest.mark.parametrize("seen, wanted", ALONE)
def test_check_396_each_line_where_it_is_the_only_one_that_applies(seen, wanted) -> None:
    assert step(**seen) == wanted


def test_check_396_the_minutes_must_all_fit_before_the_visit_starts() -> None:
    assert step(seconds_to_start=15 * 60.0).kind == "ask", "exactly enough is enough"
    assert step(seconds_to_start=0.0) == approvals.Step("confirm", "too_soon")
    assert step(seconds_to_start=-600.0) == approvals.Step("confirm", "too_soon"), (
        "a visit that has started")
    assert step(wait=60, seconds_to_start=3599.0) == approvals.Step("confirm", "too_soon")


# The order is the design: with two lines applying, the earlier one wins.
PAIRS = [
    (dict(wait=None, has_family=False), None),
    (dict(wait=None, quiet=True, after_no_show=True, already_asked=True), None),
    (dict(has_family=False, after_no_show=True), "no_family"),
    (dict(after_no_show=True, quiet=True), "no_show"),
    (dict(quiet=True, seconds_to_start=60.0), "quiet_hours"),
    (dict(quiet=True, chat_with_owner=True), "quiet_hours"),
    (dict(seconds_to_start=60.0, already_asked=True), "too_soon"),
    (dict(chat_with_owner=True, already_asked=True), "chat_with_owner"),
]


@pytest.mark.parametrize("seen, why", PAIRS)
def test_check_396_the_first_line_that_applies_wins(seen, why) -> None:
    assert step(**seen).why == why


def test_check_396_with_the_rule_off_nothing_else_is_looked_at() -> None:
    off = step(wait=None, has_family=False, after_no_show=True, quiet=True,
               seconds_to_start=-1.0, chat_with_owner=True, already_asked=True)
    assert off == approvals.Step("confirm", None), "and its step says nothing new"


def test_check_396_every_reason_has_its_sentence_for_the_timeline() -> None:
    assert set(approvals.NOT_ASKED) == {"no_family", "no_show", "quiet_hours", "too_soon"}
    assert set(approvals.TO_OWNER) >= {"chat_with_owner", "already_asked"}
    for sentence in [*approvals.NOT_ASKED.values(), *approvals.TO_OWNER.values()]:
        assert sentence[0].isupper() and not sentence.endswith(".")
