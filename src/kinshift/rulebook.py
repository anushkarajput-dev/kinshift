"""The rulebook: the agency's own rules, checked by code (spec 013).

How many caregivers are asked at once, how long to wait, how long to search,
when the night starts, how many offers one caregiver may get, the rate card,
the office hours and the areas served. Every one is a number, or a choice from
a list this code already holds: nothing typed is ever a rule (R87).

The top half has no database in it. `rules_from` reads an agency's settings
and gives one frozen `Rules`; where a setting is missing it gives the constant
the product had before there was a rulebook, which is why an agency that has
changed nothing behaves as it always did (R81). `check` takes the rules and a
change and gives back the new rules, or every problem as a sentence.

The bottom half saves. It locks the agency's own row and nothing else, so the
rulebook adds nothing to the one lock order.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from kinshift import events
from kinshift.db import from_json, to_json
from kinshift.enquiries import HOURS, rate_line

# With nothing changed. These were constants in the shift monitor until spec 013.
WAVE_SIZES = (3, 5, 10)
WAVE_WAIT = 10            # minutes
SEARCH_TIME = 45          # minutes
NO_SHOW_SEARCH_TIME = 30  # minutes
QUIET_FROM, QUIET_UNTIL = 22, 6

# What each rule may be: (least, most), both allowed.
WAVES = (1, 5)
WAVE_SIZE = (1, 20)
WAIT = (2, 60)
SEARCH = (10, 240)
NO_SHOW_SEARCH = (10, 120)
FROM = (19, 23)
UNTIL = (4, 9)
LIMIT = (1, 20)
RUPEES = (100, 20_000)
OPENS = (6, 12)
CLOSES = (13, 22)
# The limit on offers counts back this far from now, not a calendar day: a
# calendar day would let someone be asked at 11:50 pm and again at 12:10 am.
LIMIT_HOURS = 24
# How long a family is given to say yes or no to a replacement (spec 014).
APPROVAL = (5, 60)        # minutes
# The two rules whose parts are hours of the day, each part with the hours
# it may be. The check and the list a screen offers both read this.
HOUR_PARTS = {"quiet_hours": {"from": FROM, "until": UNTIL},
              "office_hours": {"opens": OPENS, "closes": CLOSES}}

# In the order they are listed, told about and checked.
NAMES = ("wave_sizes", "wave_wait", "search_time", "no_show_search_time", "quiet_hours",
         "offer_limit", "rate_card", "office_hours", "areas", "family_approval")

TITLES = {
    "wave_sizes": "Wave sizes",
    "wave_wait": "Wait between waves",
    "search_time": "Search time",
    "no_show_search_time": "Search time after a no-show",
    "quiet_hours": "Quiet hours",
    "offer_limit": "Offers to one caregiver",
    "rate_card": "Rate card",
    "office_hours": "Office hours",
    "areas": "Areas served",
    "family_approval": "A family approves a replacement",
}

MAY_BE = {
    "wave_sizes": "one to five waves, each of 1 to 20 caregivers",
    "wave_wait": "a whole number of minutes from 2 to 60",
    "search_time": "a whole number of minutes from 10 to 240",
    "no_show_search_time": "a whole number of minutes from 10 to 120",
    "quiet_hours": "from 7 pm to 11 pm, until 4 am to 9 am, on the hour",
    "offer_limit": "no limit, or 1 to 20 offers in any 24 hours",
    "rate_card": "for day, night and 24-hour care, no line or a whole number of rupees "
                 "from 100 to 20,000 a day",
    "office_hours": "opens from 6 am to 12 pm, closes from 1 pm to 10 pm, on the hour",
    "areas": "each of the agency's own areas on or off, with at least one on",
    "family_approval": "off, or the family is given 5 to 60 minutes to answer",
}

DOES = {
    "wave_sizes": "How many caregivers are asked in the first wave of a search, the second, "
                  "and so on.",
    "wave_wait": "How long a wave is given to answer before the next one is asked.",
    "search_time": "How long a search runs before the shift goes to the owner.",
    "no_show_search_time": "How long a search runs when the caregiver did not arrive.",
    "quiet_hours": "When a family is not written to, and a caregiver is asked only if they "
                   "agreed to night-time offers.",
    "offer_limit": "The most offers one caregiver is sent in any 24 hours.",
    "rate_card": "What the front desk tells a family that care costs.",
    "office_hours": "When the front desk offers a callback.",
    "areas": "Which of the agency's areas the front desk says yes to.",
    "family_approval": "Whether a client's family is asked before a replacement the agent "
                       "found is confirmed, and how long the family is given to answer.",
}

# When a change of each rule takes effect (spec 013, section 3.4). A change
# touches nothing that exists, so each sentence says what the next thing is.
TAKES_EFFECT = {
    "wave_sizes": "From the next wave sent. A wave already sent stands.",
    "wave_wait": "From the next wave sent. A wait already running keeps its time.",
    "search_time": "From the next search started. A search under way keeps its deadline.",
    "no_show_search_time": "From the next search started after a no-show. A search under "
                           "way keeps its deadline.",
    "quiet_hours": "From the next decision. A note or a family's line already moved to "
                   "the morning keeps its time.",
    "offer_limit": "From the next wave chosen. Offers already sent stand, and count.",
    "rate_card": "From the next price told. A family already told a price keeps it.",
    "office_hours": "From the next callback times offered. A callback already booked stands.",
    "areas": "From the next enquiry read.",
    "family_approval": "From the next caregiver who says yes. A family already asked keeps "
                       "its time.",
}

NO_SUCH_RULE = "There is no such rule."
NAMES_NOTHING = "A change names at least one rule."


@dataclass(frozen=True)
class Rules:
    """One reading of an agency's rules. A decision takes every rule it needs
    from one of these, and records `version` in its step."""

    version: int
    wave_sizes: tuple[int, ...]
    wave_wait: int             # minutes on the agency's own clock
    search_time: int           # minutes
    no_show_search_time: int   # minutes
    quiet_from: int            # an hour of the day, in the agency's time zone
    quiet_until: int
    offer_limit: int | None    # None: no limit
    rate_card: Mapping[str, int]
    opens: int
    closes: int
    areas: tuple[str, ...]      # the areas that are on, in the agency's own order
    area_list: tuple[str, ...]  # every area the agency has ever served
    zone: ZoneInfo
    # None: no family is asked. A number: a family approves a replacement the
    # agent found, and is given this many minutes (spec 014).
    family_approval: int | None = None

    @property
    def wave_wait_seconds(self) -> int:
        return self.wave_wait * 60

    @property
    def search_seconds(self) -> int:
        return self.search_time * 60

    @property
    def no_show_search_seconds(self) -> int:
        return self.no_show_search_time * 60

    @property
    def family_approval_seconds(self) -> int | None:
        return None if self.family_approval is None else self.family_approval * 60

    def quiet(self, hour: int) -> bool:
        """Is this hour of the day inside the quiet hours?"""
        return hour >= self.quiet_from or hour < self.quiet_until

    @property
    def stamp(self) -> dict[str, int]:
        """What a decision adds to its step: the version it read. Nothing for
        an agency whose rules were never changed, so its timeline is the same
        to the letter as before there was a rulebook (R81)."""
        return {"rules": self.version} if self.version else {}

    def stamp_at(self, now: datetime) -> dict[str, Any]:
        """The same, for a decision that depends on the time of day: with the
        moment it read the clock. A step's own time is when it was written,
        and with several workers a hand-set clock can move between the two."""
        return {**self.stamp, "decided_at": now.isoformat()} if self.version else {}


def rules_from(settings: Mapping[str, Any], timezone: str) -> Rules:
    quiet = settings.get("quiet_hours") or (QUIET_FROM, QUIET_UNTIL)
    opens, closes = settings.get("office_hours") or (0, 0)
    areas = tuple(settings.get("areas_served") or ())
    limit = settings.get("offer_limit")
    approval = settings.get("family_approval_minutes")
    return Rules(
        version=int(settings.get("rules_version") or 0),
        wave_sizes=tuple(int(size) for size in settings.get("wave_sizes") or WAVE_SIZES),
        wave_wait=int(settings.get("wave_wait_minutes") or WAVE_WAIT),
        search_time=int(settings.get("search_minutes") or SEARCH_TIME),
        no_show_search_time=int(settings.get("no_show_search_minutes") or NO_SHOW_SEARCH_TIME),
        quiet_from=int(quiet[0]), quiet_until=int(quiet[1]),
        offer_limit=int(limit) if limit is not None else None,
        rate_card={hours: int(amount) for hours, amount in
                   (settings.get("rate_card") or {}).items() if hours in HOURS},
        opens=int(opens), closes=int(closes),
        areas=areas,
        area_list=tuple(settings.get("areas_all") or areas),
        zone=ZoneInfo(timezone),
        family_approval=int(approval) if approval is not None else None,
    )


def to_settings(rules: Rules) -> dict[str, Any]:
    """The rules as the agency's settings hold them. The rate card, the office
    hours and the areas keep the names the front desk has always read."""
    return {
        "wave_sizes": list(rules.wave_sizes),
        "wave_wait_minutes": rules.wave_wait,
        "search_minutes": rules.search_time,
        "no_show_search_minutes": rules.no_show_search_time,
        "quiet_hours": [rules.quiet_from, rules.quiet_until],
        "offer_limit": rules.offer_limit,
        "rate_card": dict(rules.rate_card),
        "office_hours": [rules.opens, rules.closes],
        "areas_served": list(rules.areas),
        "areas_all": list(rules.area_list),
        "family_approval_minutes": rules.family_approval,
    }


# --- a rule's value, as a change and a step hold it ----------------------------


def values(rules: Rules) -> dict[str, Any]:
    """Every rule's value in the shape a change names it in."""
    return {
        "wave_sizes": list(rules.wave_sizes),
        "wave_wait": rules.wave_wait,
        "search_time": rules.search_time,
        "no_show_search_time": rules.no_show_search_time,
        "quiet_hours": {"from": rules.quiet_from, "until": rules.quiet_until},
        "offer_limit": rules.offer_limit,
        "rate_card": {hours: rules.rate_card.get(hours) for hours in HOURS},
        "office_hours": {"opens": rules.opens, "closes": rules.closes},
        "areas": {area: area in rules.areas for area in rules.area_list},
        "family_approval": rules.family_approval,
    }


def _with(rules: Rules, name: str, value: Any) -> Rules:
    """The rules with one rule's whole value put in. The value is one `values`
    gave or `check` built, so nothing is judged here."""
    if name == "wave_sizes":
        return replace(rules, wave_sizes=tuple(value))
    if name in ("wave_wait", "search_time", "no_show_search_time", "offer_limit",
                "family_approval"):
        return replace(rules, **{name: value})
    if name == "quiet_hours":
        return replace(rules, quiet_from=value["from"], quiet_until=value["until"])
    if name == "rate_card":
        return replace(rules, rate_card={hours: value[hours] for hours in HOURS
                                         if value.get(hours) is not None})
    if name == "office_hours":
        return replace(rules, opens=value["opens"], closes=value["closes"])
    if name == "areas":
        return replace(rules, areas=tuple(a for a in rules.area_list if value.get(a)))
    raise KeyError(name)


def hour_words(hour: int) -> str:
    return f"{hour % 12 or 12} {'am' if hour < 12 else 'pm'}"


def night_words(rules: Rules) -> str:
    """The quiet hours as a sentence says them: "10 pm and 6 am"."""
    return f"{hour_words(rules.quiet_from)} and {hour_words(rules.quiet_until)}"


_NUMBERS = ("twelve", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
            "ten", "eleven")


def morning_word(rules: Rules) -> str:
    """The hour the quiet hours end, as a reason on the timeline says it: "six"."""
    return _NUMBERS[rules.quiet_until % 12]


def shown(rules: Rules) -> dict[str, str]:
    """Every rule's value as a person reads it. A screen formats nothing."""
    minutes = "{} minutes".format
    return {
        "wave_sizes": ", then ".join(str(size) for size in rules.wave_sizes),
        "wave_wait": minutes(rules.wave_wait),
        "search_time": minutes(rules.search_time),
        "no_show_search_time": minutes(rules.no_show_search_time),
        "quiet_hours": f"{hour_words(rules.quiet_from)} to {hour_words(rules.quiet_until)}",
        "offer_limit": ("No limit" if rules.offer_limit is None
                        else f"{rules.offer_limit} in any {LIMIT_HOURS} hours"),
        "rate_card": "; ".join(rate_line(hours, rules.rate_card[hours])
                               for hours in HOURS if hours in rules.rate_card) or "No lines",
        "office_hours": f"{hour_words(rules.opens)} to {hour_words(rules.closes)}",
        "areas": ", ".join(rules.areas) or "None",
        "family_approval": ("Off" if rules.family_approval is None else
                            f"On: the family is given {rules.family_approval} minutes"),
    }


def choices(name: str) -> dict[str, list[dict[str, Any]]] | None:
    """For a rule whose parts are hours: every hour each part may be, in
    order, with the words for it. For any other rule, nothing. A screen
    that offers hours to pick offers these, so it formats no hour and knows
    no range; they are the range `check` judges by."""
    parts = HOUR_PARTS.get(name)
    if parts is None:
        return None
    return {part: [{"value": hour, "words": hour_words(hour)}
                   for hour in range(least, most + 1)]
            for part, (least, most) in parts.items()}


def described(rules: Rules, unchanged: Rules) -> dict[str, Any]:
    """The rulebook as a screen needs it: the version, and for each rule its
    value, its value with nothing changed, the words to show it in, what it
    may be, what it does, when a change of it takes effect and, for a rule
    of hours, the hours to choose from. A screen formats nothing and
    decides nothing."""
    now, before, words = values(rules), values(unchanged), shown(rules)
    return {
        "version": rules.version,
        "rules": [{"name": name, "title": TITLES[name], "value": now[name],
                   "unchanged": before[name], "shown": words[name],
                   "may_be": MAY_BE[name], "does": DOES[name],
                   "takes_effect": TAKES_EFFECT[name], "choices": choices(name)}
                  for name in NAMES],
    }


# --- checking a change ----------------------------------------------------------


def _whole(value: Any, least: int, most: int) -> bool:
    # `True` is an int in Python, and 10.0 is not a whole number anyone typed.
    return type(value) is int and least <= value <= most


def _parts(value: Any, ranges: Mapping[str, tuple[int, int]]) -> bool:
    """A change to a rule with named parts: at least one part, every part one
    of the rule's own, and each inside its range."""
    return (isinstance(value, Mapping) and bool(value) and all(
        isinstance(part, str) and part in ranges and _whole(number, *ranges[part])
        for part, number in value.items()))


_BAD = object()  # not None: "no limit" and "no line" are None, and are allowed


def _new_value(rules: Rules, name: str, value: Any) -> Any:
    """The rule's whole new value if this change to it is allowed, or `_BAD`.
    A change to a rule with parts names only the parts it changes."""
    now = values(rules)[name]
    ok = False
    if name == "wave_sizes":
        ok = (isinstance(value, list) and WAVES[0] <= len(value) <= WAVES[1]
              and all(_whole(size, *WAVE_SIZE) for size in value))
    elif name == "wave_wait":
        ok = _whole(value, *WAIT)
    elif name == "search_time":
        ok = _whole(value, *SEARCH)
    elif name == "no_show_search_time":
        ok = _whole(value, *NO_SHOW_SEARCH)
    elif name == "offer_limit":
        ok = value is None or _whole(value, *LIMIT)
    elif name == "family_approval":
        ok = value is None or _whole(value, *APPROVAL)
    elif name in HOUR_PARTS:
        ok = _parts(value, HOUR_PARTS[name])
    elif name == "rate_card":
        ok = (isinstance(value, Mapping) and bool(value) and all(
            isinstance(hours, str) and hours in HOURS
            and (amount is None or _whole(amount, *RUPEES))
            for hours, amount in value.items()))
    elif name == "areas":
        ok = (isinstance(value, Mapping) and bool(value) and all(
            isinstance(area, str) and area in now and type(on) is bool
            for area, on in value.items()) and any({**now, **value}.values()))
    if not ok:
        return _BAD
    # A rule with parts keeps the parts the change did not name.
    return {**now, **value} if isinstance(now, dict) else value


def _clashes(rules: Rules, judged: set[str]) -> list[str]:
    """The rules judged against each other. Only a check that one of the
    rules in `judged` takes part in is made, so an agency set up with odd
    hours can still change its waves."""
    found = []
    waves, wait = len(rules.wave_sizes), rules.wave_wait
    needs = (waves - 1) * wait
    for name, limit, called in (
            ("search_time", rules.search_time, "the search time"),
            ("no_show_search_time", rules.no_show_search_time,
             "the search time after a no-show")):
        if judged & {"wave_sizes", "wave_wait", name} and needs >= limit:
            found.append(
                f"{TITLES['wave_sizes']} and {TITLES['wave_wait'].lower()}: {waves} waves "
                f"{wait} minutes apart take {needs} minutes, which must be less than "
                f"{called}, {limit} minutes.")
    if "office_hours" in judged and rules.opens >= rules.closes:
        found.append(f"{TITLES['office_hours']}: the office must open before it closes.")
    return found


def check(rules: Rules, change: Any) -> tuple[Rules | None, list[str]]:
    """The rules after this change, or every problem with it as a sentence.

    A problem names the rule and what it may be. It repeats nothing of what
    was sent, because what was sent may be a stranger's words. One bad part
    spoils the whole change: there is no "saved the parts that were fine"."""
    if not isinstance(change, Mapping) or not change:
        return None, [NAMES_NOTHING]
    problems: list[str] = []
    if any(name not in NAMES for name in change):
        problems.append(NO_SUCH_RULE)
    new, bad = rules, set()
    for name in NAMES:
        if name not in change:
            continue
        value = _new_value(rules, name, change[name])
        if value is _BAD:
            problems.append(f"{TITLES[name]}: {MAY_BE[name]}.")
            bad.add(name)
        else:
            new = _with(new, name, value)
    # A rule that is itself outside its range is not then judged against the
    # others: one sentence about it is enough.
    judged = {name for name in change if name in NAMES} - bad
    if not bad & {"wave_sizes", "wave_wait", "search_time", "no_show_search_time"}:
        problems += _clashes(new, judged & {"wave_sizes", "wave_wait", "search_time",
                                           "no_show_search_time"})
    problems += _clashes(new, judged & {"office_hours"})
    return (None, problems) if problems else (new, [])


def problems(rules: Rules) -> list[str]:
    """Everything wrong with a whole set of rules, each judged as if it had
    just been changed to what it is. Empty for anything `check` let through."""
    found = []
    for name, value in values(rules).items():
        if _new_value(rules, name, value) is _BAD:
            found.append(f"{TITLES[name]}: {MAY_BE[name]}.")
    return found + _clashes(rules, set(NAMES))


# --- the history ----------------------------------------------------------------


def changes(old: Rules, new: Rules) -> dict[str, dict[str, Any]]:
    """Each rule that differs, with its old and its new value."""
    before, after = values(old), values(new)
    return {name: {"old": before[name], "new": after[name]}
            for name in NAMES if before[name] != after[name]}


def rules_at(now: Rules, history: list[Mapping[str, Any]], version: int) -> Rules:
    """The rules as they stood at `version`, from the rules now and the
    `rules.changed` steps. A rule that was never changed is in no step, which
    is why the rules now are needed: every change newer than the version
    asked for is taken back, newest first."""
    if not 0 <= version <= now.version:
        raise ValueError(f"There is no version {version} of these rules.")
    rules = now
    for step in sorted(history, key=lambda step: -int(step["version"])):
        if int(step["version"]) <= version:
            break
        for name, was in step["changes"].items():
            rules = _with(rules, name, was["old"])
    return replace(rules, version=version)


# --- saving ---------------------------------------------------------------------


class Stale(Exception):
    """The rules have changed since the person changing them last looked."""


class NotAllowed(Exception):
    """The change failed the check. `problems` has every sentence."""

    def __init__(self, found: list[str]) -> None:
        super().__init__(" ".join(found))
        self.problems = found


STALE = ("The rules have changed since you looked. Nothing was saved: look at them again, "
         "then make your change.")


async def read(conn: AsyncConnection, tenant_id: UUID) -> Rules:
    """The agency's rules as they stand, with no lock. A decision calls this
    once and takes every rule it needs from the answer."""
    row = (
        await conn.execute(text("SELECT settings, timezone FROM tenants WHERE id = :t"),
                           {"t": tenant_id})
    ).one()
    return rules_from(from_json(row.settings), row.timezone)


async def save(conn: AsyncConnection, tenant_id: UUID, change: Any, *,
               version: int) -> Rules:
    """Change the agency's rules. `version` is the one the change's maker last
    saw: if the rules have moved on since, nothing is saved (R84).

    The agency's row is locked, and nothing else. It is locked the way an
    ordinary UPDATE locks a row, not `FOR UPDATE`: every row an agency owns
    points at this one, and `FOR UPDATE` would make every insert of a step, an
    offer or a message wait for the save, and the save wait for them."""
    row = (
        await conn.execute(
            text("SELECT settings, timezone FROM tenants WHERE id = :t FOR NO KEY UPDATE"),
            {"t": tenant_id})
    ).one()
    rules = rules_from(from_json(row.settings), row.timezone)
    if type(version) is not int or version != rules.version:
        raise Stale(STALE)
    new, found = check(rules, change)
    if new is None:
        raise NotAllowed(found)
    what = changes(rules, new)
    if not what:
        return rules  # a change that changes nothing saves nothing
    new = replace(new, version=rules.version + 1)
    await conn.execute(
        text("UPDATE tenants SET settings = settings || CAST(:rules AS jsonb) WHERE id = :t"),
        {"t": tenant_id, "rules": to_json(to_settings(new) | {"rules_version": new.version})},
    )
    said = shown(rules), shown(new)
    await events.record(
        conn, tenant_id, "rules.changed", subject_type="rules", subject_id=str(tenant_id),
        reason="The owner changed " + _listed([TITLES[name].lower() for name in what]),
        data={"version": new.version, "changes": {
            name: {**was, "was": said[0][name], "now": said[1][name]}
            for name, was in what.items()}},
    )
    return new


def _listed(names: list[str]) -> str:
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


async def history(conn: AsyncConnection, tenant_id: UUID) -> list[dict[str, Any]]:
    """Every change, newest first: its version, when, and each rule's old and
    new value."""
    rows = await conn.execute(
        text("SELECT data, reason, occurred_at FROM events WHERE tenant_id = :t "
             "AND type = 'rules.changed' ORDER BY id DESC"),
        {"t": tenant_id},
    )
    return [{**from_json(row.data), "reason": row.reason, "at": row.occurred_at.isoformat()}
            for row in rows]
