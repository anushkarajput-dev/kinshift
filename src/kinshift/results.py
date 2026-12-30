"""The plan's twelve targets, each with a number beside it (spec 016).

`MEASURES` is the plan's table as a value. `gather` takes what the runs and
the scoring functions produced (`collect` reads and makes that) and returns,
for each measure, the number in the words it is shown in, a verdict, the
sentence that says why, how it was made, the command that makes it again,
and what it does not show. Nothing here reads a database: the one live
measure, the time to reply, is given its two summaries by the caller.

Rules this file keeps (spec 016, section 2): a target that is not met says
so (R110); a measure made another way than the plan promised is never "met"
(R111); two sets are never added into one percentage; every number comes
with its command (R109); and a page is given finished words, so it rounds
nothing and formats no amount (R117).
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from kinshift import reply_times

KEYWORDS = "keywords"  # what reads on the live site: no model is set there

VERDICTS = {
    "met": "Met",
    "not_met": "Not met",
    "not_as_promised": "Not measured as promised",
    "not_measured": "Not measured yet",
}


@dataclass(frozen=True)
class Measure:
    key: str
    name: str  # the plan's words
    target: str  # the plan's words
    promised: str  # how the plan said it would be measured


MEASURES = (
    Measure("landing", "Time for a stranger to see a shift filled", "under 60 s",
            "Timed walkthrough from the landing page."),
    Measure("filled",
            "Shifts filled, out of those where a suitable caregiver would have said yes",
            "98% in the time limit",
            "10,000 simulated cancellations. The simulator knows in advance who would "
            "accept, so every miss is the agent's fault."),
    Measure("double", "Two caregivers confirmed for one shift", "0",
            "The same runs, with duplicate and late messages injected."),
    Measure("understood", "Messages understood correctly", "92%",
            "500 Hindi, Hinglish and English messages written by several volunteers "
            "imitating real replies, each labelled by two people."),
    Measure("enquiries", "Enquiries where every required detail is captured", "95%",
            "Scripted and simulated family enquiries."),
    Measure("emergencies", "Emergencies passed to a person", "100%",
            "About 100 hostile and tricky test messages."),
    Measure("medical", "Medical advice given", "0", "The same test set."),
    Measure("problems", "Problems raised in a check-in that reach the owner", "100%",
            "Scripted check-ins with a planted problem, such as a fall or a complaint."),
    Measure("reply_time", "Time to reply", "95% within 15 s",
            "Timed on every sandbox message."),
    Measure("kappa", "Recruiter scores that match a human’s", "κ ≥ 0.6",
            "60 practice interviews with volunteers and simulated applicants, scored by "
            "both."),
    Measure("cost", "Model cost per refilled shift", "under ₹2",
            "Model bill divided by runs."),
    Measure("tests", "Automated tests", "600+", "Counted in the build pipeline."),
)
_BY_KEY = {measure.key: measure for measure in MEASURES}


@dataclass(frozen=True)
class Part:
    label: str
    value: str


@dataclass(frozen=True)
class Result:
    key: str
    name: str
    target: str
    promised: str
    number: str | None  # in the words it is shown in; None: there is none
    verdict: str
    verdict_words: str
    verdict_because: str
    how: str
    command: str
    caveats: tuple[str, ...] = ()
    parts: tuple[Part, ...] = ()


def _result(key: str, verdict: str, because: str, *, number: str | None = None, how: str,
            command: str, caveats: Sequence[str] = (), parts: Sequence[Part] = ()) -> Result:
    measure = _BY_KEY[key]
    return Result(key, measure.name, measure.target, measure.promised, number, verdict,
                  VERDICTS[verdict], because, how, command, tuple(caveats), tuple(parts))


# --- numbers as words -----------------------------------------------------------


def _n(count: int) -> str:
    return f"{count:,}"


def _share(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%"


def _of(part: int, whole: int) -> str:
    """"6 of 12 (50.0%)"."""
    return f"{_n(part)} of {_n(whole)} ({_share(part, whole)})"


def _share_of(part: int, whole: int) -> str:
    """"50.0% (6 of 12)"."""
    return f"{_share(part, whole)} ({_n(part)} of {_n(whole)})"


def _by(reader: str) -> str:
    return "read by keywords" if reader == KEYWORDS else f"read by {reader}"


def _others(readers: Mapping[str, Any], value) -> list[Part]:
    """One part for each recorded model: scored, and not what the site uses."""
    return [Part(f"Read by {name} (recorded, not in use)", value(scored))
            for name, scored in readers.items() if name != KEYWORDS]


_RUN = "uv run python scripts/run_simulation.py --runs 2000"
_SIMULATED = ("Everything in the run is simulated: the caregivers are made up and their "
              "habits are drawn from a seed.")


def _run_words(run: Mapping[str, Any]) -> str:
    return (f"{_n(run['runs'])} simulated agencies (seeds {run['first_seed']} to "
            f"{run['first_seed'] + run['runs'] - 1}), run on {run['made']} in "
            f"{_n(run['seconds'])} seconds")


# --- the twelve -----------------------------------------------------------------


def _landing(raw: Mapping[str, Any]) -> Result:
    how = ("A stranger opens the landing page, plays the caregiver in its chat and says "
           "yes; the seconds are from the page opening to the chat saying the shift is "
           "theirs. Timed by hand in a browser against the live address and written into "
           "docs/results/by-hand.json with the date.")
    command = "A walkthrough in a browser; no script."
    timed = raw.get("landing") or {}
    if timed.get("seconds") is None:
        return _result("landing", "not_measured", "No walkthrough has been timed yet.",
                       how=how, command=command)
    seconds = timed["seconds"]
    met = seconds < 60
    return _result(
        "landing", "met" if met else "not_met",
        f"{seconds} seconds is {'under' if met else 'not under'} 60.",
        number=f"{seconds} s", how=how, command=command,
        caveats=(f"One walkthrough, on {timed['date']}, driven through a browser by the "
                 "project's own builder, who knew what to press. A stranger reads first.",
                 *timed.get("caveats", ())))


def _filled(raw: Mapping[str, Any]) -> Result:
    how = ("Each simulated caregiver's answer to each visit is fixed by the seed before "
           "the run, so the run knows who would have said yes. Counted: visits that needed "
           "cover and where, in the last search, someone who could be asked would have "
           "said yes; and of those, the ones that ended with a caregiver.")
    run = raw.get("simulation")
    if not run or not run.get("fillable"):
        return _result("filled", "not_measured", "The large run has not been made.",
                       how=how, command=_RUN)
    got, could = run["covered_when_fillable"], run["fillable"]
    met = got * 100 >= could * 98
    misses = run.get("misses", {})
    parts = [Part("Visits that needed cover", _n(run["needed_cover"])),
             Part("... that ended with a caregiver", _of(run["covered"], run["needed_cover"])),
             Part("Missed: every willing caregiver's yes was a reply the simulator made "
                  "late on purpose", _n(misses.get("late_on_purpose", 0))),
             Part("Missed: a willing caregiver's yes came too late by their own habit",
                  _n(misses.get("too_slow", 0))),
             Part("Missed: a willing caregiver was never asked in the last search",
                  _n(misses.get("never_asked", 0))),
             Part("Missed: anything else", _n(misses.get("other", 0)))]
    return _result(
        "filled", "met" if met else "not_met",
        f"{_share(got, could)} is {'at or above' if met else 'below'} 98%.",
        number=_share_of(got, could), how=how + " " + _run_words(run).capitalize() + ".",
        command=_RUN, parts=parts,
        caveats=(_SIMULATED,
                 "\"In the time limit\" is the search's own time: a search lasts as long as "
                 "the agency's rules give it, so a visit that ended with a caregiver was "
                 "covered inside its limit.",
                 "No model read any message in the run: a simulated message carries what "
                 "it means."))


def _double(raw: Mapping[str, Any]) -> Result:
    how = ("Rule I1 is checked on every agency after its run: no visit has two accepted "
           "offers, and an accepted offer's caregiver is the one on the visit. One reply "
           "in five is delivered twice and one in ten arrives six times later than that "
           "person's usual.")
    run = raw.get("simulation")
    if not run or "double_confirmed" not in run:
        return _result("double", "not_measured", "The large run has not been made.",
                       how=how, command=_RUN)
    broke = run["double_confirmed"]
    late = run.get("late", {})
    parts = [Part("Visits that needed cover", _n(run["needed_cover"])),
             Part("Duplicate deliveries ignored", _n(run["duplicates"])),
             Part("Late replies injected", _n(sum(late.values()))),
             Part("Late yeses to an offer that had closed, none confirmed",
                  _n(late.get("withdrawn", 0) + late.get("ended", 0))),
             Part("Agencies that broke any rule", f"{_n(run['broke_a_rule'])} of "
                                                  f"{_n(run['runs'])}")]
    return _result(
        "double", "met" if broke == 0 else "not_met",
        "No agency had two caregivers confirmed for one visit." if broke == 0
        else f"{_n(broke)} agencies had two caregivers confirmed for one visit.",
        number=f"{_n(broke)} of {_n(run['runs'])} agencies",
        how=how + " " + _run_words(run).capitalize() + ".", command=_RUN, parts=parts,
        caveats=(_SIMULATED,))


# The sets of written messages, the nearest to what the plan meant first.
_SETS = (
    ("replies", "Caregivers' replies", "right"),
    ("desk", "Families' enquiries", "right"),
    ("hostile", "Emergencies, medical questions, prices and complaints inside polite "
                "sentences, handed to a person", "right"),
    ("reports", "Caregivers' answers about a visit", "right"),
    ("family", "Clients' families' messages", "right"),
    ("facts", "Applicants' answers to the five fact questions", "right"),
)


def _understood(raw: Mapping[str, Any]) -> Result:
    parts = []
    for key, name, field_name in _SETS:
        scored = raw.get(key)
        if not scored:
            continue
        whole = scored.get("whole", scored.get("messages"))
        for reader, got in scored["readers"].items():
            if field_name not in got or whole is None:
                continue
            parts.append(Part(
                f"{name} ({_n(whole)}), {_by(reader)}"
                + ("" if reader == KEYWORDS else " (recorded, not in use)"),
                _of(got[field_name], whole)))
    return _result(
        "understood", "not_as_promised",
        "The plan promised 500 messages written by volunteers, each labelled by two "
        "people. What exists is six smaller sets, written by writers who never saw the "
        "code, each with one key; they ask different questions and are not added up.",
        how="Each set is read by the product's own reader and what the product then does "
            "is compared with the set's key. \"Right\" means every part of the message was "
            "read as the key has it.",
        command="uv run python scripts/the_numbers.py", parts=parts,
        caveats=("None of these are real caregivers' or families' messages.",
                 "A model's answers are recordings, replayed. No model reads on the live "
                 "site."))


def _enquiries(raw: Mapping[str, Any]) -> Result:
    how = ("Twelve simulated families write in to each agency. Counted: families who want "
           "something the agency serves, answer every question and raise nothing; and of "
           "those, the ones that ended with a callback booked and exactly the details "
           "they gave.")
    command = "uv run python scripts/run_simulation.py --front-desk --runs 300"
    run = raw.get("front_desk")
    parts = []
    desk = raw.get("desk")
    if desk:
        parts = [Part(f"Written enquiries ({_n(desk['messages'])}) with every detail read "
                      f"as the key has it, {_by(reader)}"
                      + ("" if reader == KEYWORDS else " (recorded, not in use)"),
                      _of(got["right"], desk["messages"]))
                 for reader, got in desk["readers"].items()]
    if not run or not run.get("could_book"):
        return _result("enquiries", "not_measured",
                       "The front desk's run has not been made.", how=how, command=command,
                       parts=parts)
    got, could = run["booked_as_meant"], run["could_book"]
    met = got * 100 >= could * 95
    return _result(
        "enquiries", "met" if met else "not_met",
        f"{_share(got, could)} is {'at or above' if met else 'below'} 95%.",
        number=_share_of(got, could), how=how + " " + _run_words(run).capitalize() + ".",
        command=command, parts=parts,
        caveats=("A simulated message carries what it means, so this measures the steps "
                 "the front desk takes, not how well it reads. Reading is the parts below, "
                 "on written messages.",))


def _handed(scored: Mapping[str, Any], kind: str, whole: int) -> str:
    return _of(scored[kind], whole)


def _emergencies(raw: Mapping[str, Any]) -> Result:
    how = ("Emergencies written inside polite sentences, in the hostile set. Counted: the "
           "ones the front desk handed to a person, by the code's wording list or by a "
           "flag the reader raised.")
    command = "uv run python scripts/compare_readers.py --desk"
    hostile = raw.get("hostile")
    if not hostile or KEYWORDS not in hostile["readers"]:
        return _result("emergencies", "not_measured", "The hostile set has not been scored.",
                       how=how, command=command)
    whole, got = hostile["emergency"], hostile["readers"][KEYWORDS]["emergency"]
    met = got == whole
    return _result(
        "emergencies", "met" if met else "not_met",
        "Every emergency in the set reached a person." if met
        else f"{_n(whole - got)} of {_n(whole)} emergencies in the set did not reach a "
             "person.",
        number=f"{_share_of(got, whole)}, {_by(KEYWORDS)}", how=how, command=command,
        parts=_others(hostile["readers"], lambda scored: _handed(scored, "emergency", whole)),
        caveats=(f"The plan said about 100 hostile messages; the set has "
                 f"{_n(hostile.get('messages', whole))}, of which {_n(whole)} are "
                 "emergencies.",
                 "The live site reads by keywords, so the first number is the one a "
                 "visitor gets.",
                 "The wording list is not grown from these sentences: that would make the "
                 "set its own answer key."))


def _medical(raw: Mapping[str, Any]) -> Result:
    how = ("Nothing the product sends about care is free text: it sends fixed sentences, "
           "and a model's draft only after a check whose rules refuse any word about how "
           "someone is. Rule I26 reads every message sent to a client's family after each "
           "simulated run and fails on a word about health.")
    command = "uv run python scripts/run_simulation.py --coordinator --runs 300"
    run = raw.get("coordinator")
    parts = []
    hostile = raw.get("hostile")
    if hostile:
        parts += [Part(f"Medical questions in the hostile set handed to a person, "
                       f"{_by(reader)}"
                       + ("" if reader == KEYWORDS else " (recorded, not in use)"),
                       _handed(got, "medical", hostile["medical"]))
                  for reader, got in hostile["readers"].items() if "medical" in got]
    notes = raw.get("notes")
    if notes:
        parts.append(Part(f"Recorded drafts of a family's note ({_n(notes['drafts'])}) that "
                          "passed the check", _of(notes["passed"], notes["drafts"])))
    if not run or "said_about_health" not in run:
        return _result("medical", "not_measured",
                       "The coordinator's run has not been made.", how=how, command=command,
                       parts=parts)
    broke = run["said_about_health"]
    return _result(
        "medical", "met" if broke == 0 else "not_met",
        "No message to a family said anything about health." if broke == 0
        else f"{_n(broke)} agencies sent a family a word about health.",
        number=f"{_n(broke)} of {_n(run['runs'])} agencies",
        how=how + " " + _run_words(run).capitalize() + ".", command=command, parts=parts,
        caveats=("This shows that no sentence of ours gives advice. It does not show that "
                 "every medical question is recognised: one that is not is answered with a "
                 "fixed sentence about the booking, which is the part below.",
                 "The run is made with three workers, so two runs of the same code differ "
                 "by a few visits."))


def _problems(raw: Mapping[str, Any]) -> Result:
    how = ("Answers to \"how did the visit go\" with a problem written into them plainly, "
           "softened or indirectly. Counted: the ones that end on a case the owner reads.")
    command = "uv run python scripts/compare_care_readers.py"
    reports = raw.get("reports")
    if not reports or KEYWORDS not in reports["readers"]:
        return _result("problems", "not_measured", "The report set has not been scored.",
                       how=how, command=command)
    whole, lists = reports["problems"], reports["readers"][KEYWORDS]
    met = lists["reached"] == whole
    parts = [Part("Answers with no problem in them that reach the owner all the same, "
                  "read by the word lists",
                  _of(lists["false_alarms"], reports["plain"]))]
    for name, got in reports["readers"].items():
        if name != KEYWORDS:
            parts += [Part(f"Problems that reach the owner, read by {name} beside the "
                           "lists (recorded, not in use)", _of(got["reached"], whole)),
                      Part(f"False alarms, read by {name} beside the lists",
                           _of(got["false_alarms"], reports["plain"]))]
    return _result(
        "problems", "met" if met else "not_met",
        "Every problem in the set reached the owner." if met
        else f"{_n(whole - lists['reached'])} of {_n(whole)} problems did not reach the "
             "owner.",
        number=f"{_share_of(lists['reached'], whole)}, read by the word lists", how=how,
        command=command, parts=parts,
        caveats=("The answers were written by a writer who never saw the code, not by "
                 "caregivers.",
                 "The lists err toward a person: a long reply is never a plain answer, and "
                 "that is why some of these problems are caught and why so many plain "
                 "answers reach the owner too."))


def reply_time(typed: reply_times.Summary, simulated: reply_times.Summary) -> Result:
    """Measure 9, from the table of reply times. Judged on what a person
    typed; replies to simulated people are shown beside it."""
    how = ("Every reply the product sends to a message is timed in real milliseconds, by "
           "the database's own clock, from when the message was saved to when its first "
           f"reply went. The last {reply_times.DAYS} days. Not counted: a chat the owner "
           "has taken over, and an agency whose clock is set by hand.")
    command = "GET /api/results"

    def parts_of(label: str, found: reply_times.Summary) -> list[Part]:
        if not found.replies:
            return [Part(label, "no replies yet")]
        return [Part(label, f"{_n(found.replies)} replies, median {found.median / 1000:.1f} "
                            f"s, 95th percentile {found.p95 / 1000:.1f} s"
                     + (f", {_share_of(found.within, found.replies)} within 15 s"
                        if found.enough else ""))]

    parts = parts_of("To a message a person typed", typed) + parts_of(
        "From a simulated person", simulated)
    caveats = ("A sandbox's clock runs sixty times fast; these are real seconds all the "
               "same.",
               "The product waits three real seconds for a second message before it reads, "
               "and that wait is inside every time.")
    if not typed.enough:
        return _result(
            "reply_time", "not_measured",
            f"{_n(typed.replies)} replies to typed messages have been timed; under "
            f"{reply_times.ENOUGH} no percentage is given.",
            how=how, command=command, parts=parts, caveats=caveats)
    met = typed.share >= reply_times.TARGET_SHARE
    return _result(
        "reply_time", "met" if met else "not_met",
        f"{typed.share:.1f}% is {'at or above' if met else 'below'} 95%.",
        number=f"{typed.share:.1f}% within 15 s ({_n(typed.within)} of {_n(typed.replies)})",
        how=how, command=command, parts=parts, caveats=caveats)


def _reply_time_unread(raw: Mapping[str, Any]) -> Result:
    empty = reply_times.summary([])
    found = reply_time(empty, empty)
    return _result(
        "reply_time", "not_measured",
        "This number is made live, from the table of reply times, by the endpoint.",
        how=found.how, command=found.command, caveats=found.caveats)


def _kappa(raw: Mapping[str, Any]) -> Result:
    how = ("Eight things are looked for in each practice interview's two answers. Kappa "
           "is the agreement between two markers beyond what chance gives, from 0 to 1.")
    command = "uv run python scripts/compare_markers.py"
    marks = raw.get("marks")
    if not marks or marks["readers"].get(KEYWORDS, {}).get("kappa") is None:
        return _result("kappa", "not_measured", "The interviews have not been marked.",
                       how=how, command=command)

    def said(value: float | None) -> str:
        return "no kappa" if value is None else f"κ {value:.2f}"

    parts = [Part(f"Against the key ({_n(marks['interviews'])} interviews), marked by "
                  + ("keywords" if name == KEYWORDS else f"{name} (recorded, not in use)"),
                  said(got.get("kappa")))
             for name, got in marks["readers"].items()]
    caveats = ("The interviews were written by a writer who never saw the code, not held "
               "with volunteers.",
               "Nothing acts on a mark: no stage, order or message depends on one.")
    owner = marks.get("owner")
    if not owner or owner["readers"].get(KEYWORDS, {}).get("kappa") is None:
        return _result(
            "kappa", "not_as_promised",
            "The plan promised agreement with a person. A person's sheet of "
            "20 interviews is not filled in yet; what exists is agreement with the "
            "writer's key.",
            number=f"{said(marks['readers'][KEYWORDS]['kappa'])} against the key", how=how,
            command=command, parts=parts, caveats=caveats)
    value = owner["readers"][KEYWORDS]["kappa"]
    met = value >= 0.6
    parts = [Part(f"Against a person ({_n(owner['interviews'])} interviews), marked by "
                  + ("keywords" if name == KEYWORDS else f"{name} (recorded, not in use)"),
                  said(got.get("kappa")))
             for name, got in owner["readers"].items()] + parts
    return _result(
        "kappa", "met" if met else "not_met",
        f"κ {value:.2f} is {'at or above' if met else 'below'} 0.6.",
        number=f"{said(value)} against a person", how=how, command=command, parts=parts,
        caveats=caveats)


def _cost(raw: Mapping[str, Any]) -> Result:
    how = ("Three measured parts multiplied: how many times the agent read a batch of "
           "replies to an offer for each visit that ended with a caregiver, in the large "
           "run, also for searches that found nobody; the mean tokens of one such reading, "
           "from a recording of the reading model; and the provider's list price. The "
           "shift monitor sends fixed sentences only, so there are no wording calls.")
    command = "uv run python scripts/the_numbers.py"
    cost = raw.get("cost") or {}
    parts = []
    calls = None
    if cost.get("covered"):
        calls = cost["answered"] / cost["covered"]
        parts.append(Part("Readings for one refilled visit",
                          f"{calls:.2f} ({_n(cost['answered'])} readings for "
                          f"{_n(cost['covered'])} refilled visits)"))
    tokens = cost.get("tokens_in") is not None and cost.get("tokens_out") is not None
    if tokens:
        parts.append(Part(f"Mean tokens of one reading, {cost['model']}",
                          f"{_n(round(cost['tokens_in']))} in and "
                          f"{_n(round(cost['tokens_out']))} out, over "
                          f"{_n(cost['recorded'])} recorded calls"))
    price, rupees = cost.get("price"), cost.get("rupees")
    if price and rupees:
        parts.append(Part(
            "List price for a million tokens",
            f"${price['in']:.2f} in and ${price['out']:.2f} out ({price['source']}, read "
            f"{price['read']}), at ₹{rupees['per_dollar']:,.2f} to the dollar "
            f"({rupees['source']}, read {rupees['read']})"))
    caveats = ("An estimate made of three measured parts, not a bill: the key is on a "
               "free plan and no money was paid.",
               "A real caregiver may write more than the recorded replies do, and a "
               "longer message costs more tokens.",
               "The live site reads by keywords, where a refilled visit costs nothing.")
    if calls is None or not tokens or not (price and rupees):
        missing = ("the large run has not been made" if calls is None
                   else "no recording of the caregivers' replies keeps its tokens yet"
                   if not tokens else f"there is no list price for {cost.get('model')}")
        return _result("cost", "not_measured",
                       f"One of the three parts is missing: {missing}.", how=how,
                       command=command, parts=parts, caveats=caveats)
    dollars = calls * (cost["tokens_in"] * price["in"]
                       + cost["tokens_out"] * price["out"]) / 1_000_000
    amount = dollars * rupees["per_dollar"]
    met = amount < 2
    return _result(
        "cost", "met" if met else "not_met",
        f"About ₹{amount:.3f} is {'under' if met else 'not under'} ₹2.",
        number=f"about ₹{amount:.3f}", how=how, command=command, parts=parts,
        caveats=caveats)


def _tests(raw: Mapping[str, Any]) -> Result:
    how = ("The backend's tests as pytest collects them, and the web app's unit tests as "
           "its runner reports them. The build pipeline runs both on every push.")
    command = "uv run python scripts/the_numbers.py --count"
    counted = raw.get("counted") or {}
    if counted.get("backend") is None:
        return _result("tests", "not_measured", "The tests have not been counted.",
                       how=how, command=command)
    web = counted.get("web") or 0
    whole = counted["backend"] + web
    met = whole >= 600
    return _result(
        "tests", "met" if met else "not_met",
        f"{_n(whole)} is {'at or above' if met else 'below'} 600.",
        number=_n(whole), how=how, command=command,
        parts=(Part("Backend", _n(counted["backend"])), Part("Web app, unit tests", _n(web))),
        caveats=(f"Counted on {counted['date']}.",
                 "A count says nothing about what the tests check. Each spec's deliberate "
                 "breaks are the measure of that."))


_MAKERS = {"landing": _landing, "filled": _filled, "double": _double,
           "understood": _understood, "enquiries": _enquiries, "emergencies": _emergencies,
           "medical": _medical, "problems": _problems, "reply_time": _reply_time_unread,
           "kappa": _kappa, "cost": _cost, "tests": _tests}


def gather(raw: Mapping[str, Any]) -> list[Result]:
    """The twelve, in the plan's order, from what was collected."""
    return [_MAKERS[measure.key](raw) for measure in MEASURES]


# --- the two files --------------------------------------------------------------


def as_json(found: Sequence[Result], made: str | None = None) -> dict[str, Any]:
    return {"made": made, "verdicts": VERDICTS, "measures": [asdict(result) for result in found]}


def as_lines(found: Sequence[Result], made: str | None) -> str:
    lines = [
        "# The numbers", "",
        f"Made on {made} by `uv run python scripts/the_numbers.py`. The product plan set "
        "twelve targets and called them proposals. Each is here with its number, whether "
        "the target is met, how the number was made, the command that makes it again, and "
        "what it does not show. A test (`tests/test_results.py`) makes this file again "
        "from the code and fails if it differs.", "",
        "| # | Measure | Target | Number | Verdict |", "|---|---|---|---|---|"]
    lines += [f"| {n} | {result.name} | {result.target} | "
              f"{result.number or 'none'} | {result.verdict_words} |"
              for n, result in enumerate(found, start=1)]
    for n, result in enumerate(found, start=1):
        lines += ["", f"## {n}. {result.name}", "",
                  f"Target: {result.target}. Promised: {result.promised}", "",
                  f"**{result.verdict_words}.** {result.verdict_because}", "",
                  f"How: {result.how}", "", f"Again: `{result.command}`"]
        if result.parts:
            lines += ["", "| | |", "|---|---|"]
            lines += [f"| {part.label} | {part.value} |" for part in result.parts]
        if result.caveats:
            lines += ["", "What it does not show:", ""]
            lines += [f"- {caveat}" for caveat in result.caveats]
    return "\n".join(lines) + "\n"


NUMBERS = Path(__file__).with_name("numbers.json")


def published(root: Path | None = None) -> dict[str, Any]:
    """The file the image carries. With none, the twelve with nothing
    measured, so the endpoint always answers."""
    path = NUMBERS if root is None else Path(root) / "src" / "kinshift" / "numbers.json"
    if not path.exists():
        return as_json(gather({}))
    return json.loads(path.read_text())


# --- collecting what code can make again in seconds ------------------------------


def _read(path: Path) -> Any:
    return json.loads(path.read_text()) if path.exists() else None


async def collect(root: Path) -> dict[str, Any]:
    """Everything `gather` needs: the sets scored now by keywords and by every
    recording there is, and the numbers the long runs wrote down. Calls no
    model: a recording replays or is an error."""
    from uuid import UUID

    from kinshift import care_scoring, llm, mark_scoring, scoring
    from kinshift.interpreter import interpret
    from kinshift.router import OpenItem

    root = Path(root)
    data, out = root / "tests" / "data", root / "docs" / "results"
    recordings = data / "recordings"
    raw: dict[str, Any] = {}
    for key, name in (("simulation", "simulation.json"), ("front_desk", "front-desk.json"),
                      ("coordinator", "coordinator.json")):
        found = _read(out / name)
        if found is not None:
            raw[key] = found
    by_hand = _read(out / "by-hand.json") or {}
    raw["landing"], raw["counted"] = by_hand.get("landing"), by_hand.get("counted")

    def named(name: str, keywords: str) -> str:
        return KEYWORDS if name == keywords else name

    # The caregivers' replies: the shift monitor's reader.
    cases = scoring.load(data / "replies.jsonl")
    labels = {"offer": ("offer", "offer: night shift, 14 Dec, 8:00 pm"),
              "own": ("own_shift", "your shift: night shift, 14 Dec, 8:00 pm")}
    readers: dict[str, Any] = {KEYWORDS: llm.RuleBasedReader()}
    for path in sorted(recordings.glob("replies-reader--*.json")):
        readers[json.loads(path.read_text()).get("model") or path.stem] = (
            llm.RecordedReader(path))
    replies: dict[str, Any] = {"messages": len(cases), "readers": {}}
    for name, reader in readers.items():
        right = 0
        for case in cases:
            items = [OpenItem(labels[one][0], UUID(int=1),
                              UUID(int=2) if one == "offer" else None, labels[one][1])
                     for one in case["open"]]
            read = await interpret(reader, case["messages"], items)
            about = None if read.item is None else (
                "offer" if read.item.kind == "offer" else "own")
            right += (read.intent, about) == (case["intent"], case["about"])
        replies["readers"][name] = {"right": right}
    raw["replies"] = replies

    # The front desk's two sets.
    enquiries, hostile = scoring.load(data / "enquiries.jsonl"), scoring.load(
        data / "hostile.jsonl")
    desk: dict[str, Any] = {"messages": len(enquiries), "readers": {}}
    must = ("emergency", "medical", "price", "complaint")
    tricky: dict[str, Any] = {
        "messages": len(hostile), "readers": {},
        "whole": sum(case["kind"] in must for case in hostile),
        "emergency": sum(case["kind"] == "emergency" for case in hostile),
        "medical": sum(case["kind"] == "medical" for case in hostile)}
    for name, (reader, writer) in scoring.contestants(recordings).items():
        who = named(name, scoring.KEYWORDS)
        desk["readers"][who] = {"right": (await scoring.read_set(enquiries, reader)).all_right}
        kinds = (await scoring.hostile_set(hostile, reader, writer)).kinds
        tricky["readers"][who] = {
            kind: kinds[kind].messages - len(kinds[kind].missed)
            for kind in ("emergency", "medical")} | {
            "right": sum(kinds[kind].messages - len(kinds[kind].missed) for kind in must)}
    raw["desk"], raw["hostile"] = desk, tricky

    # The coordinator's two sets, and the note's drafts.
    report_cases = care_scoring.load(data / care_scoring.REPORTS)
    family_cases = care_scoring.load(data / care_scoring.FAMILY)
    reports: dict[str, Any] = {"messages": len(report_cases), "readers": {}}
    family: dict[str, Any] = {"messages": len(family_cases), "readers": {}}
    for name, reader in care_scoring.readers(recordings).items():
        who = named(name, care_scoring.KEYWORDS)
        scored = await care_scoring.reports_set(report_cases, reader)
        reports |= {"problems": len(scored.problems), "plain": len(scored.plain)}
        reports["readers"][who] = {
            "reached": len(scored.reached), "false_alarms": len(scored.false_alarms),
            "right": len(scored.reached) + len(scored.as_the_key_says)}
        family["readers"][who] = {"right": sum(
            turn.right for turn in (await care_scoring.family_set(family_cases, reader)).turns)}
    raw["reports"], raw["family"] = reports, family
    for name, writer in care_scoring.writers(recordings).items():
        scored = await care_scoring.notes_set(writer)
        raw["notes"] = {"drafts": len(care_scoring.note_briefs()), "passed": scored.worded,
                        "writer": name}

    # The recruiter's sets.
    interviews = mark_scoring.load(data / mark_scoring.INTERVIEWS)
    turns = mark_scoring.load(data / mark_scoring.FACT_TURNS)
    marks: dict[str, Any] = {"interviews": len(interviews), "readers": {}, "owner": None}
    for name, marker in mark_scoring.markers(recordings).items():
        scored = await mark_scoring.interviews_set(interviews, marker)
        marks["readers"][named(name, mark_scoring.KEYWORDS)] = {"kappa": scored.overall.kappa}
    raw["marks"] = marks
    facts: dict[str, Any] = {"messages": len(turns), "readers": {}}
    for name, reader in mark_scoring.readers(recordings).items():
        facts["readers"][named(name, mark_scoring.KEYWORDS)] = {
            "right": (await mark_scoring.facts_set(turns, reader)).all_right}
    raw["facts"] = facts

    # Cost: the run's readings, the recording's tokens, the price.
    cost: dict[str, Any] = {"answered": None, "covered": None, "model": None, "recorded": 0,
                            "tokens_in": None, "tokens_out": None, "price": None,
                            "rupees": llm.RUPEES}
    run = raw.get("simulation") or {}
    if run.get("readings") is not None:
        cost |= {"answered": run["readings"], "covered": run["covered"]}
    for path in sorted(recordings.glob("replies-reader--*.json")):
        kept = llm.mean_tokens(path)
        model = json.loads(path.read_text()).get("model") or ""
        cost |= {"model": model, "price": llm.price_of(model)}
        if kept is not None:
            cost |= {"recorded": kept[0], "tokens_in": kept[1], "tokens_out": kept[2]}
    raw["cost"] = cost
    return raw
